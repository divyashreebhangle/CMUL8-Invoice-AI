"""Conservative Stage 4C v2 development-only field extraction experiments.

This module is intentionally separate from ``field_extraction.py``. V1 source
and artifacts remain unchanged. Candidate generation uses development word
records only; annotations and coordinate-alignment records are loaded only for
the evaluation phase.
"""

from __future__ import annotations

import json
import math
import re
import time
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable

from .coordinate_alignment import bbox_iou, load_word_records, transform_bbox_to_pdf, union_bboxes
from .field_extraction import (
    DEFAULT_ANNOTATION_DIR,
    DEFAULT_WORD_OUTPUT,
    TARGET_FIELDS,
    normalize_alphanumeric,
    normalize_amount,
    normalize_date,
    normalize_field_value,
    pdf_bbox_to_image_pixels,
)
from .manifest import (
    DEFAULT_MANIFEST_PATH,
    DEFAULT_PDF_DIR,
    ManifestValidationError,
    load_development_data,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ALIGNMENT_OUTPUT = PROJECT_ROOT / "artifacts" / "coordinate_alignment" / "development_alignment.jsonl"
DEFAULT_V1_SUMMARY = PROJECT_ROOT / "artifacts" / "field_extraction" / "evaluation_summary.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "artifacts" / "field_extraction_v2"

V2_METHOD_VERSION = "stage4c-v2"
LOCATION_IOU_THRESHOLD = 0.10

V2_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "Invoice_number": ("invoice number", "invoice no", "invoice #", "invoice id", "inv no", "inv #"),
    "Purchase_order": (
        "purchase order number",
        "purchase order",
        "po number",
        "po no",
        "po #",
        "your order number",
        "customer po",
        "order number",
    ),
    "Invoice_date": ("date of invoice", "invoice date", "invoice dt"),
    "due_date": ("payment due", "due date", "pay by"),
    "amount_due": ("amount payable", "balance payable", "amount due", "balance due", "total due"),
    "total_amount": ("grand total", "invoice total", "total amount"),
    "total_tax_amount": ("total tax", "tax amount", "sales tax", "vat amount", "gst amount"),
}

_DATE_NUMERIC_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:\d{1,4}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{1,4})(?![A-Za-z0-9])"
)
_DATE_MONTH_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|"
    r"Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?)[a-z]*\s+\d{1,2}(?:,|\s+)\s*\d{2,4}(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_DATE_FRAGMENT_RE = re.compile(r"^\d{1,4}\s*[/.-]\s*\d{1,2}(?:\s*[/.-]\s*\d{0,4})?$")
_MONEY_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:\(?\s*[-+]?\s*(?:[$€£]|USD|EUR|GBP)?\s*"
    r"\d{1,3}(?:(?:,|\s)\d{3})*(?:\.\d{1,2})?\s*\)?)(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_IDENTIFIER_RE = re.compile(
    r"(?<![A-Za-z])(?=[A-Za-z0-9#./-]*\d)[A-Za-z0-9][A-Za-z0-9#./-]{1,}(?![A-Za-z])"
)


def _ocr_label_normalize(value: str | None) -> str:
    normalized = normalize_alphanumeric(value)
    return normalized.translate(str.maketrans({"0": "o", "1": "i", "5": "s", "8": "b"}))


def _valid_bbox(bbox: Any) -> bool:
    if not isinstance(bbox, dict):
        return False
    try:
        values = [float(bbox[key]) for key in ("x0", "y0", "x1", "y1")]
    except (KeyError, TypeError, ValueError):
        return False
    return all(math.isfinite(value) for value in values) and values[2] >= values[0] and values[3] >= values[1]


def _word_bbox(words: Iterable[dict[str, Any]]) -> dict[str, float] | None:
    boxes = [word.get("bbox_pdf") for word in words if _valid_bbox(word.get("bbox_pdf"))]
    return union_bboxes(boxes) if boxes else None


def _pixel_bbox_dict(box: list[int]) -> dict[str, float]:
    return {"x0": float(box[0]), "y0": float(box[1]), "x1": float(box[2]), "y1": float(box[3])}


def _line_groups(page: dict[str, Any]) -> list[list[dict[str, Any]]]:
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for word in page.get("words", []):
        if _valid_bbox(word.get("bbox_pdf")):
            grouped[(int(word.get("block_number", 0)), int(word.get("line_number", 0)))].append(word)
    return [
        sorted(words, key=lambda word: (float(word["bbox_pdf"]["x0"]), int(word.get("word_number", 0))))
        for _, words in sorted(grouped.items())
    ]


def _line_text_spans(line: list[dict[str, Any]]) -> tuple[str, list[tuple[int, int, dict[str, Any]]]]:
    pieces: list[str] = []
    spans: list[tuple[int, int, dict[str, Any]]] = []
    offset = 0
    for index, word in enumerate(line):
        if index:
            pieces.append(" ")
            offset += 1
        text = str(word.get("text", ""))
        start = offset
        pieces.append(text)
        offset += len(text)
        spans.append((start, offset, word))
    return "".join(pieces), spans


def _find_label_anchors(field_name: str, page: dict[str, Any]) -> list[dict[str, Any]]:
    """Find longest non-overlapping compound aliases on each line."""

    aliases = [(alias, _ocr_label_normalize(alias)) for alias in V2_FIELD_ALIASES[field_name]]
    anchors: list[dict[str, Any]] = []
    for line in _line_groups(page):
        hits: list[tuple[int, int, str, dict[str, float]]] = []
        for start in range(len(line)):
            for width in range(1, min(5, len(line) - start) + 1):
                words = line[start : start + width]
                joined = _ocr_label_normalize(" ".join(word.get("text", "") for word in words))
                for alias, alias_normalized in aliases:
                    if joined == alias_normalized:
                        bbox = _word_bbox(words)
                        if bbox is not None:
                            hits.append((start, start + width, alias, bbox))
        used: set[int] = set()
        for start, end, alias, bbox in sorted(hits, key=lambda hit: (hit[0], -(hit[1] - hit[0]), hit[2])):
            if any(index in used for index in range(start, end)):
                continue
            used.update(range(start, end))
            anchors.append({"alias": alias, "bbox_pdf": bbox, "line": line, "start": start, "end": end})
    return anchors


def _field_pattern(field_name: str) -> re.Pattern[str]:
    if field_name in {"Invoice_date", "due_date"}:
        return re.compile(f"(?:{_DATE_NUMERIC_RE.pattern}|{_DATE_MONTH_RE.pattern})", re.IGNORECASE)
    if field_name in {"amount_due", "total_amount", "total_tax_amount"}:
        return _MONEY_RE
    return _IDENTIFIER_RE


def _supported_money(value: str, *, reconstructed: bool = False) -> bool:
    if reconstructed:
        return True
    text = value.strip()
    return bool(re.search(r"[$€£]|\b(?:USD|EUR|GBP)\b", text, re.IGNORECASE) or "." in text or "," in text or "(" in text)


def _plausible(field_name: str, value: str, *, label_supported: bool = False, reconstructed: bool = False) -> bool:
    text = value.strip()
    if not text or len(text) > 80:
        return False
    if field_name in {"Invoice_date", "due_date"}:
        return normalize_date(text) is not None
    if field_name in {"amount_due", "total_amount", "total_tax_amount"}:
        return normalize_amount(text) is not None and _supported_money(text, reconstructed=reconstructed)
    normalized = normalize_alphanumeric(text)
    if _DATE_FRAGMENT_RE.fullmatch(text) or normalize_date(text) is not None:
        return False
    if len(normalized) < 4 and not label_supported:
        return False
    if len(normalized) < 2 or not any(char.isdigit() for char in normalized):
        return False
    return True


def _raw_regex_candidates(
    field_name: str,
    page: dict[str, Any],
    *,
    label_supported: bool,
) -> list[dict[str, Any]]:
    pattern = _field_pattern(field_name)
    candidates: list[dict[str, Any]] = []
    for line in _line_groups(page):
        line_text, spans = _line_text_spans(line)
        for match in pattern.finditer(line_text):
            value = match.group(0).strip()
            selected = [word for start, end, word in spans if start < match.end() and end > match.start()]
            bbox = _word_bbox(selected)
            if bbox is None or not _plausible(field_name, value, label_supported=label_supported):
                continue
            candidates.append(
                {
                    "value": value,
                    "normalized_value": normalize_field_value(field_name, value),
                    "bbox_pdf": bbox,
                    "source_words": [word.get("text", "") for word in selected],
                    "page_number": int(page["page_number"]),
                    "field_name": field_name,
                    "document_id": None,
                    "method_version": V2_METHOD_VERSION,
                    "evidence": {"pattern_family": "date" if field_name in {"Invoice_date", "due_date"} else "money" if field_name in {"amount_due", "total_amount", "total_tax_amount"} else "identifier"},
                    "confidence": 0.5,
                }
            )
    return candidates


def _reconstruct_split_currency(field_name: str, page: dict[str, Any], candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if field_name not in {"amount_due", "total_amount", "total_tax_amount"}:
        return candidates
    reconstructed: list[dict[str, Any]] = []
    consumed: set[tuple[float, float, float, float]] = set()
    for line in _line_groups(page):
        for first, second in zip(line, line[1:]):
            first_text = str(first.get("text", "")).strip()
            second_text = str(second.get("text", "")).strip()
            first_box = first.get("bbox_pdf") or {}
            second_box = second.get("bbox_pdf") or {}
            if not re.fullmatch(r"(?:\d{2}|\.\d{2})", second_text) or "." in first_text:
                continue
            gap = float(second_box.get("x0", 0)) - float(first_box.get("x1", 0))
            if gap < -2 or gap > 18:
                continue
            if not (re.search(r"[$€£]|\b(?:USD|EUR|GBP)\b", first_text, re.IGNORECASE) or "," in first_text):
                continue
            value = f"{first_text}{second_text}" if second_text.startswith(".") else f"{first_text}.{second_text}"
            bbox = _word_bbox([first, second])
            if bbox is None or not _plausible(field_name, value, reconstructed=True):
                continue
            reconstructed.append(
                {
                    "value": value,
                    "normalized_value": normalize_field_value(field_name, value),
                    "bbox_pdf": bbox,
                    "source_words": [first_text, second_text],
                    "page_number": int(page["page_number"]),
                    "field_name": field_name,
                    "document_id": None,
                    "method_version": V2_METHOD_VERSION,
                    "evidence": {"pattern_family": "money", "reconstructed_split_currency": True},
                    "confidence": 0.72,
                }
            )
            component_boxes = [first.get("bbox_pdf"), second.get("bbox_pdf")]
            for candidate in candidates:
                if bbox_iou(candidate["bbox_pdf"], bbox) >= 0.8 or any(
                    component_box is not None and bbox_iou(candidate["bbox_pdf"], component_box) >= 0.8
                    for component_box in component_boxes
                ):
                    box = candidate["bbox_pdf"]
                    consumed.add((float(box["x0"]), float(box["y0"]), float(box["x1"]), float(box["y1"])))
    remaining = [candidate for candidate in candidates if tuple(float(candidate["bbox_pdf"][key]) for key in ("x0", "y0", "x1", "y1")) not in consumed]
    return remaining + reconstructed


def _distance(anchor: dict[str, Any], candidate: dict[str, Any]) -> tuple[float, bool, bool]:
    a = anchor["bbox_pdf"]
    c = candidate["bbox_pdf"]
    same_line = abs(float(a["y0"]) - float(c["y0"])) <= 24
    right = float(c["x0"]) >= float(a["x1"]) - 12
    dx = max(0.0, float(c["x0"]) - float(a["x1"])) if right else abs(float(c["x0"]) - float(a["x0"]))
    dy = abs(float(c["y0"]) - float(a["y1"]))
    return dx + dy, same_line, right


def _with_label_evidence(candidate: dict[str, Any], anchor: dict[str, Any], method: str, confidence: float, distance: float, same_line: bool, right: bool) -> dict[str, Any]:
    return {
        **candidate,
        "extraction_method": method,
        "confidence": confidence,
        "evidence": {
            **candidate.get("evidence", {}),
            "label_alias": anchor["alias"],
            "distance_points": round(distance, 3),
            "same_line": same_line,
            "right_of_label": right,
        },
    }


def _dedupe_candidates(candidates: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    kept: list[dict[str, Any]] = []
    for candidate in sorted(candidates, key=lambda item: (-float(item.get("confidence", 0)), int(item["page_number"]), item["bbox_pdf"]["y0"], item["bbox_pdf"]["x0"], item.get("normalized_value", ""))):
        duplicate = next(
            (existing for existing in kept if existing["page_number"] == candidate["page_number"] and existing["normalized_value"] == candidate["normalized_value"] and bbox_iou(existing["bbox_pdf"], candidate["bbox_pdf"]) >= 0.9),
            None,
        )
        if duplicate is None:
            kept.append({**candidate, "source_methods": sorted(set(candidate.get("source_methods", [candidate.get("extraction_method")])))})
        else:
            duplicate["source_methods"] = sorted(set(duplicate.get("source_methods", [])) | set(candidate.get("source_methods", [candidate.get("extraction_method")])) )
            duplicate["confidence"] = max(float(duplicate["confidence"]), float(candidate["confidence"]))
            duplicate["evidence"] = {**duplicate.get("evidence", {}), **candidate.get("evidence", {})}
    return sorted(kept, key=lambda item: (int(item["page_number"]), item["bbox_pdf"]["y0"], item["bbox_pdf"]["x0"], item.get("normalized_value", "")))


def _method_candidates(field_name: str, page: dict[str, Any], method: str) -> list[dict[str, Any]]:
    anchors = _find_label_anchors(field_name, page)
    raw = _reconstruct_split_currency(field_name, page, _raw_regex_candidates(field_name, page, label_supported=bool(anchors)))
    if method == "regex":
        return [{**candidate, "extraction_method": "regex", "source_methods": ["regex"]} for candidate in raw]
    if not anchors:
        return []
    selected: list[dict[str, Any]] = []
    for anchor in anchors:
        ranked: list[tuple[float, bool, bool, dict[str, Any]]] = []
        for candidate in raw:
            distance, same_line, right = _distance(anchor, candidate)
            limit = 360 if method == "keyword_label" else 420
            if ((same_line and right and distance <= limit) or (method == "nearby_spatial" and right and distance <= 100)):
                ranked.append((distance, same_line, right, candidate))
        for distance, same_line, right, candidate in sorted(ranked, key=lambda item: item[0])[:3 if method == "keyword_label" else 4]:
            selected.append(_with_label_evidence(candidate, anchor, method, 0.86 if method == "keyword_label" else 0.72 if same_line and right else 0.55, distance, same_line, right))
    return selected


def _coordinate_candidates(field_name: str, page: dict[str, Any]) -> list[dict[str, Any]]:
    anchors = _find_label_anchors(field_name, page)
    if not anchors:
        return []
    raw = _reconstruct_split_currency(field_name, page, _raw_regex_candidates(field_name, page, label_supported=True))
    selected: list[dict[str, Any]] = []
    for candidate in raw:
        ranked = [(_distance(anchor, candidate), anchor) for anchor in anchors]
        (distance, same_line, right), anchor = min(ranked, key=lambda item: item[0][0])
        if distance > 520:
            continue
        selected.append(_with_label_evidence(candidate, anchor, "coordinate_informed", 0.65 if same_line and right else 0.42, distance, same_line, right))
    return sorted(selected, key=lambda candidate: (-candidate["confidence"], candidate["evidence"]["distance_points"]))[:5]


def extract_v2_field_candidates(field_name: str, pages: Iterable[dict[str, Any]], document_id: str) -> dict[str, list[dict[str, Any]]]:
    if field_name not in TARGET_FIELDS:
        raise ValueError(f"Unsupported target field: {field_name}")
    methods: dict[str, list[dict[str, Any]]] = {"keyword_label": [], "nearby_spatial": [], "regex": [], "coordinate_informed": []}
    for page in pages:
        for method in ("keyword_label", "nearby_spatial", "regex"):
            methods[method].extend(_method_candidates(field_name, page, method))
        methods["coordinate_informed"].extend(_coordinate_candidates(field_name, page))
    for method in methods:
        methods[method] = _dedupe_candidates({**candidate, "document_id": document_id, "field_name": field_name} for candidate in methods[method])
    labelled = [candidate for method in ("keyword_label", "nearby_spatial", "coordinate_informed") for candidate in methods[method]]
    methods["combined_rule_based"] = _dedupe_candidates(labelled)
    for candidate in methods["combined_rule_based"]:
        candidate["extraction_method"] = "combined_rule_based"
        candidate["method_version"] = V2_METHOD_VERSION
        candidate["confidence"] = round(min(1.0, 0.2 + sum({"keyword_label": 0.35, "nearby_spatial": 0.25, "coordinate_informed": 0.25}.get(method, 0.0) for method in candidate.get("source_methods", []))), 6)
        candidate["evidence"] = {**candidate.get("evidence", {}), "label_first": True, "source_methods": candidate.get("source_methods", [])}
    methods["combined_rule_based"] = sorted(
        methods["combined_rule_based"],
        key=lambda candidate: (
            -float(candidate.get("confidence", 0)),
            float(candidate.get("evidence", {}).get("distance_points", 999999)),
            int(candidate["page_number"]),
            candidate["bbox_pdf"]["y0"],
            candidate["bbox_pdf"]["x0"],
        ),
    )[:5]
    return methods


def _finalize_candidates(candidates: Iterable[dict[str, Any]], page_lookup: dict[int, dict[str, Any]], document_id: str, field_name: str, method: str) -> list[dict[str, Any]]:
    finalized: list[dict[str, Any]] = []
    for candidate in candidates:
        page = page_lookup.get(int(candidate["page_number"]))
        if page is None:
            continue
        converted = pdf_bbox_to_image_pixels(candidate.get("bbox_pdf"), float(page.get("page_width_points", 0)), float(page.get("page_height_points", 0)))
        if converted is None:
            continue
        bbox_pixels, dimensions = converted
        finalized.append({
            **candidate,
            "proposal_id": None,
            "document_id": document_id,
            "filename": None,
            "field_name": field_name,
            "candidate_value": candidate["value"],
            "extraction_method": method,
            "method_version": V2_METHOD_VERSION,
            "bbox_page_image_pixels": bbox_pixels,
            "page_image_dimensions": dimensions,
            "coordinate_space": "rendered_pdf_144dpi",
        })
    kept: list[dict[str, Any]] = []
    for candidate in sorted(finalized, key=lambda item: (-float(item.get("confidence", 0)), item["page_number"], item["bbox_page_image_pixels"], item.get("normalized_value", ""))):
        duplicate = next((existing for existing in kept if existing["page_number"] == candidate["page_number"] and existing["normalized_value"] == candidate["normalized_value"] and bbox_iou(_pixel_bbox_dict(existing["bbox_page_image_pixels"]), _pixel_bbox_dict(candidate["bbox_page_image_pixels"])) >= 0.9), None)
        if duplicate is None:
            kept.append(candidate)
        else:
            duplicate["source_methods"] = sorted(set(duplicate.get("source_methods", [])) | set(candidate.get("source_methods", [])))
            duplicate["confidence"] = max(duplicate["confidence"], candidate["confidence"])
    kept.sort(key=lambda item: (item["page_number"], item["bbox_page_image_pixels"][1], item["bbox_page_image_pixels"][0], item.get("normalized_value", "")))
    for index, candidate in enumerate(kept):
        candidate["proposal_id"] = f"{document_id}:{field_name}:{method}:{index:03d}"
    return kept


def run_v2_document_experiment(document_id: str, word_record: dict[str, Any], development_ids: Iterable[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    if document_id not in set(development_ids):
        raise ManifestValidationError(f"Document ID {document_id!r} is not in the development split")
    pages = word_record.get("pages", [])
    page_lookup = {int(page["page_number"]): page for page in pages}
    candidate_fields: dict[str, dict[str, list[dict[str, Any]]]] = {}
    proposal_fields: dict[str, dict[str, Any]] = {}
    for field_name in TARGET_FIELDS:
        methods = extract_v2_field_candidates(field_name, pages, document_id)
        finalized_methods = {method: _finalize_candidates(candidates, page_lookup, document_id, field_name, method) for method, candidates in methods.items()}
        candidate_fields[field_name] = finalized_methods
        combined = finalized_methods["combined_rule_based"]
        proposal_fields[field_name] = {"proposals": combined, "abstained": not combined, "abstention_reason": "no_reliable_label_evidence" if not combined else None}
    base = {
        "document_id": document_id,
        "filename": word_record.get("filename"),
        "page_count": int(word_record.get("page_count", len(pages))),
        "processing_status": "completed",
    }
    proposal_record = {"schema_version": "cmul8.field_extraction_v2.proposals.v1", **base, "fields": proposal_fields}
    candidate_record = {"schema_version": "cmul8.field_extraction_v2.candidates.v1", **base, "fields": candidate_fields}
    return proposal_record, candidate_record


def _load_alignment_records(path: Path) -> dict[str, dict[int, dict[str, Any]]]:
    records: dict[str, dict[int, dict[str, Any]]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        records[record["document_id"]] = {int(field["field_index"]): field for field in record.get("fields", [])}
    return records


def _load_gold(annotation_dir: Path, alignment: dict[str, dict[int, dict[str, Any]]], development_ids: Iterable[str]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    gold: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for document_id in development_ids:
        payload = json.loads((annotation_dir / f"{document_id}.json").read_text(encoding="utf-8"))
        label_occurrence: defaultdict[str, int] = defaultdict(int)
        for field_index, field in enumerate(payload.get("Fields", [])):
            value = field.get("value", {})
            field_name = value.get("label")
            if field_name not in TARGET_FIELDS or value.get("tag") is None:
                continue
            occurrence = label_occurrence[field_name]
            label_occurrence[field_name] += 1
            aligned = alignment.get(document_id, {}).get(field_index, {})
            page_number = aligned.get("inferred_page_number")
            bbox_pdf = None
            for page_eval in aligned.get("page_evaluations", []):
                if page_eval.get("page_number") == page_number:
                    bbox_pdf = page_eval.get("transformed_value_bbox_pdf")
                    break
            raw = str(value["tag"])
            gold[document_id][field_name].append({
                "occurrence": occurrence,
                "raw_value": raw,
                "normalized_value": normalize_field_value(field_name, raw),
                "page_number": page_number,
                "bbox_pdf": bbox_pdf,
                "alignment_status": aligned.get("page_mapping_status"),
            })
    return gold


def _edge_score(candidate: dict[str, Any], gold: dict[str, Any], mode: str) -> float | None:
    if candidate.get("normalized_value") != gold.get("normalized_value"):
        return None
    if mode == "text_only":
        return 1.0
    if gold.get("page_number") is None or candidate.get("page_number") != gold.get("page_number"):
        return None
    if mode == "page_aware":
        return 1.0
    if mode == "location_aware":
        bbox = gold.get("bbox_pdf")
        if not bbox or not candidate.get("bbox_pdf"):
            return None
        overlap = bbox_iou(candidate["bbox_pdf"], bbox)
        return overlap if overlap >= LOCATION_IOU_THRESHOLD else None
    raise ValueError(f"Unsupported evaluation mode: {mode}")


def _maximum_matching(candidates: list[dict[str, Any]], gold: list[dict[str, Any]], mode: str) -> tuple[int, set[int], set[int]]:
    edges: dict[int, list[tuple[int, float]]] = {}
    for candidate_index, candidate in enumerate(candidates):
        edge_list = []
        for gold_index, annotation in enumerate(gold):
            score = _edge_score(candidate, annotation, mode)
            if score is not None:
                edge_list.append((gold_index, score))
        edges[candidate_index] = sorted(edge_list, key=lambda item: (-item[1], item[0]))
    candidate_order = sorted(edges, key=lambda index: (-max((score for _, score in edges[index]), default=-1), index))
    matched_gold: dict[int, int] = {}

    def visit(candidate_index: int, seen: set[int]) -> bool:
        for gold_index, _ in edges[candidate_index]:
            if gold_index in seen:
                continue
            seen.add(gold_index)
            previous = matched_gold.get(gold_index)
            if previous is None or visit(previous, seen):
                matched_gold[gold_index] = candidate_index
                return True
        return False

    for candidate_index in candidate_order:
        visit(candidate_index, set())
    matched_candidates = set(matched_gold.values())
    matched_gold_indices = set(matched_gold)
    return len(matched_gold), matched_candidates, matched_gold_indices


def _metric(candidate_records: list[dict[str, Any]], gold: dict[str, dict[str, list[dict[str, Any]]]], field_name: str, method: str, mode: str) -> dict[str, Any]:
    docs_with_annotations = {record["document_id"] for record in candidate_records if gold.get(record["document_id"], {}).get(field_name)}
    docs_with_candidates = set()
    tp = fp = fn = 0
    annotation_occurrences = 0
    known_pages = 0
    for record in candidate_records:
        candidates = record.get("fields", {}).get(field_name, {}).get(method, [])
        annotations = gold.get(record["document_id"], {}).get(field_name, [])
        annotation_occurrences += len(annotations)
        known_pages += sum(annotation.get("page_number") is not None for annotation in annotations)
        if candidates:
            docs_with_candidates.add(record["document_id"])
        matched, matched_candidates, matched_gold = _maximum_matching(candidates, annotations, mode)
        tp += matched
        fp += len(candidates) - len(matched_candidates)
        fn += len(annotations) - len(matched_gold)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / annotation_occurrences if annotation_occurrences else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    annotated_docs_with_candidates = len(docs_with_candidates & docs_with_annotations)
    return {
        "method": method,
        "field": field_name,
        "evaluation_mode": mode,
        "documents_processed": len(candidate_records),
        "documents_with_annotations": len(docs_with_annotations),
        "documents_with_candidates": len(docs_with_candidates),
        "documents_with_candidates_and_annotations": annotated_docs_with_candidates,
        "candidate_coverage_over_all_documents": round(len(docs_with_candidates) / len(candidate_records), 6) if candidate_records else 0.0,
        "candidate_coverage_over_annotated_documents": round(annotated_docs_with_candidates / len(docs_with_annotations), 6) if docs_with_annotations else 0.0,
        "candidate_occurrences": sum(len(record.get("fields", {}).get(field_name, {}).get(method, [])) for record in candidate_records),
        "annotation_occurrences": annotation_occurrences,
        "page_known_annotation_occurrences": known_pages,
        "page_unresolved_annotation_occurrences": annotation_occurrences - known_pages,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "exact_normalized_matches": tp,
        "incorrect_candidates": fp,
        "missing_candidates": fn,
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
    }


def evaluate_v2(candidate_records: list[dict[str, Any]], gold: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    methods = ("keyword_label", "nearby_spatial", "regex", "coordinate_informed", "combined_rule_based")
    modes = ("text_only", "page_aware", "location_aware")
    per_field: dict[str, Any] = {}
    for field_name in TARGET_FIELDS:
        per_field[field_name] = {
            "documents_with_annotations": sum(bool(gold.get(record["document_id"], {}).get(field_name)) for record in candidate_records),
            "methods": {
                method: {mode: _metric(candidate_records, gold, field_name, method, mode) for mode in modes}
                for method in methods
            },
        }
    return {"schema_version": "cmul8.field_extraction_v2.evaluation.v1", "target_fields": list(TARGET_FIELDS), "documents_processed": len(candidate_records), "location_iou_threshold": LOCATION_IOU_THRESHOLD, "per_field": per_field}


def _comparison(v1_summary: dict[str, Any], v2_summary: dict[str, Any]) -> dict[str, Any]:
    comparison: dict[str, Any] = {"schema_version": "cmul8.field_extraction_v2.comparison.v1", "fields": {}}
    for field_name in TARGET_FIELDS:
        comparison["fields"][field_name] = {"methods": {}}
        for method in v2_summary["per_field"][field_name]["methods"]:
            v1 = v1_summary["per_field"][field_name]["methods"].get(method, {})
            v2 = v2_summary["per_field"][field_name]["methods"][method]["text_only"]
            comparison["fields"][field_name]["methods"][method] = {
                "v1": {key: v1.get(key) for key in ("candidate_occurrences", "documents_with_candidates", "candidate_coverage_over_all_documents", "exact_normalized_matches", "incorrect_candidates", "missing_candidates", "precision", "recall", "f1")},
                "v2_text_only": {key: v2.get(key) for key in ("candidate_occurrences", "documents_with_candidates", "candidate_coverage_over_all_documents", "exact_normalized_matches", "incorrect_candidates", "missing_candidates", "precision", "recall", "f1")},
                "delta_v2_minus_v1": {key: round(float(v2.get(key, 0) or 0) - float(v1.get(key, 0) or 0), 6) for key in ("candidate_occurrences", "documents_with_candidates", "candidate_coverage_over_all_documents", "exact_normalized_matches", "incorrect_candidates", "missing_candidates", "precision", "recall", "f1")},
            }
    return comparison


def _write_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def run_field_extraction_v2(*, output_dir: Path = DEFAULT_OUTPUT_DIR, word_output: Path = DEFAULT_WORD_OUTPUT, annotation_dir: Path = DEFAULT_ANNOTATION_DIR, alignment_output: Path = DEFAULT_ALIGNMENT_OUTPUT, v1_summary_path: Path = DEFAULT_V1_SUMMARY, manifest_path: Path = DEFAULT_MANIFEST_PATH, pdf_dir: Path = DEFAULT_PDF_DIR) -> dict[str, Any]:
    started = time.perf_counter()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    data = load_development_data(manifest_path, pdf_dir)
    word_records = load_word_records(Path(word_output), data.document_ids)
    proposal_records: list[dict[str, Any]] = []
    candidate_records: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for document_id in data.document_ids:
        try:
            proposal, candidates = run_v2_document_experiment(document_id, word_records[document_id], data.document_ids)
            proposal_records.append(proposal)
            candidate_records.append(candidates)
        except Exception as error:  # noqa: BLE001 - per-document continuation is required.
            failures.append({"document_id": document_id, "error_type": type(error).__name__, "error": str(error)})
    proposal_records.sort(key=lambda record: record["document_id"])
    candidate_records.sort(key=lambda record: record["document_id"])
    alignment = _load_alignment_records(Path(alignment_output))
    gold = _load_gold(Path(annotation_dir), alignment, data.document_ids)
    evaluation = evaluate_v2(candidate_records, gold)
    v1_summary = json.loads(Path(v1_summary_path).read_text(encoding="utf-8"))
    comparison = _comparison(v1_summary, evaluation)
    _write_jsonl(output_dir / "development_proposals.jsonl", proposal_records)
    _write_jsonl(output_dir / "candidate_results.jsonl", candidate_records)
    _write_jsonl(output_dir / "failures.jsonl", failures)
    completed = len(candidate_records)
    pages = sum(int(record.get("page_count", 0)) for record in candidate_records)
    runtime = round(time.perf_counter() - started, 6)
    summary = {
        **evaluation,
        "manifest_sha256": data.manifest_sha256,
        "development_documents_attempted": len(data.document_ids),
        "development_documents_completed": completed,
        "development_pages_processed": pages,
        "failed_documents": len(failures),
        "test_ids_processed": 0,
        "proposal_output": str(output_dir / "development_proposals.jsonl"),
        "candidate_output": str(output_dir / "candidate_results.jsonl"),
        "failure_log": str(output_dir / "failures.jsonl"),
        "comparison_output": str(output_dir / "comparison_v1_v2.json"),
        "total_processing_time_seconds": runtime,
    }
    with (output_dir / "evaluation_summary.json").open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")
    with (output_dir / "comparison_v1_v2.json").open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(comparison, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")
    config = {
        "schema_version": "cmul8.field_extraction_v2.config.v1",
        "method_version": V2_METHOD_VERSION,
        "target_fields": list(TARGET_FIELDS),
        "field_aliases": V2_FIELD_ALIASES,
        "generic_aliases_removed": ["date", "total", "due", "tax", "vat", "gst"],
        "combined_policy": "label-first; no reliable compound label means abstention",
        "deduplication": "same document, field, page, normalized value, and bbox IoU >= 0.9; repeated after pixel conversion",
        "money_policy": "currency/decimal/grouped values only; adjacent two-digit cents are reconstructed when geometry supports it",
        "identifier_policy": "date-like values rejected; short identifiers require label support",
        "evaluation_modes": {"text_only": "normalized equality only", "page_aware": "normalized equality plus inferred alignment page", "location_aware": f"page-aware plus bbox IoU >= {LOCATION_IOU_THRESHOLD}"},
        "manifest_path": str(data.manifest_path),
        "manifest_sha256": data.manifest_sha256,
        "word_output": str(word_output),
        "alignment_output_evaluation_only": str(alignment_output),
        "v1_summary": str(v1_summary_path),
        "annotation_dir_evaluation_only": str(annotation_dir),
        "test_ids_processed": 0,
    }
    with (output_dir / "run_config.json").open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(config, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")
    return summary


__all__ = [
    "LOCATION_IOU_THRESHOLD",
    "V2_FIELD_ALIASES",
    "V2_METHOD_VERSION",
    "evaluate_v2",
    "extract_v2_field_candidates",
    "run_field_extraction_v2",
    "run_v2_document_experiment",
]
