"""Development-only invoice field extraction experiments.

Candidate generation deliberately uses only the validated development word
records. Development annotations are loaded by the evaluation functions after
proposal generation and are never used to create proposals.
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

from .coordinate_alignment import union_bboxes
from .manifest import (
    DEFAULT_MANIFEST_PATH,
    DEFAULT_PDF_DIR,
    EXPECTED_MANIFEST_SHA256,
    ManifestValidationError,
    load_development_data,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WORD_OUTPUT = PROJECT_ROOT / "artifacts" / "word_extraction" / "development_words.jsonl"
DEFAULT_ANNOTATION_DIR = PROJECT_ROOT / "dataset_reference" / "annotation"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "artifacts" / "field_extraction"

TARGET_FIELDS = (
    "Invoice_number",
    "Purchase_order",
    "Invoice_date",
    "due_date",
    "amount_due",
    "total_amount",
    "total_tax_amount",
)
AMOUNT_FIELDS = {"amount_due", "total_amount", "total_tax_amount"}
DATE_FIELDS = {"Invoice_date", "due_date"}
METHOD_VERSION = "stage4c-v1"
RENDER_DPI = 144
POINTS_PER_INCH = 72
POINT_TO_RENDER_PIXEL = RENDER_DPI / POINTS_PER_INCH

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "Invoice_number": (
        "invoice number",
        "invoice no",
        "invoice #",
        "invoice id",
        "inv no",
        "inv #",
    ),
    "Purchase_order": (
        "purchase order",
        "purchase order number",
        "po number",
        "po no",
        "po #",
        "your order number",
        "customer po",
        "order number",
    ),
    "Invoice_date": ("invoice date", "date of invoice", "invoice dt", "date"),
    "due_date": ("due date", "payment due", "pay by", "due"),
    "amount_due": (
        "amount due",
        "total due",
        "balance due",
        "amount payable",
        "balance payable",
    ),
    "total_amount": ("total amount", "invoice total", "grand total", "total"),
    "total_tax_amount": (
        "total tax",
        "tax amount",
        "sales tax",
        "vat",
        "gst",
        "tax",
    ),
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
_MONEY_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:\(?\s*[-+]?\s*(?:[$€£]|USD|EUR|GBP)?\s*"
    r"\d{1,3}(?:(?:,|\s)\d{3})*(?:\.\d{1,2})?\s*\)?)(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_IDENTIFIER_RE = re.compile(r"(?<![A-Za-z])(?=[A-Za-z0-9#./-]*\d)[A-Za-z0-9][A-Za-z0-9#./-]{1,}(?![A-Za-z])")
_MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}


def normalize_alphanumeric(value: str | None) -> str:
    """Return case-insensitive alphanumeric text for identifier matching."""

    return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())


def _normalize_label_for_ocr(value: str | None) -> str:
    """Apply limited visual OCR substitutions only for label matching."""

    normalized = normalize_alphanumeric(value)
    return normalized.translate(str.maketrans({"0": "o", "1": "i", "5": "s", "8": "b"}))


def normalize_date(value: str | None) -> str | None:
    """Normalize common numeric and month-name dates to ISO format."""

    text = str(value or "").strip()
    match = _DATE_NUMERIC_RE.search(text)
    if match:
        parts = [int(part) for part in re.split(r"\s*[/.-]\s*", match.group(0))]
        if len(parts) != 3:
            return None
        first, second, year = parts
        if first > 12 and second <= 12:
            day, month = first, second
        else:
            month, day = first, second
        if year < 100:
            year += 1900 if year >= 69 else 2000
        try:
            return date(year, month, day).isoformat()
        except ValueError:
            return None

    match = _DATE_MONTH_RE.search(text)
    if not match:
        return None
    cleaned = re.sub(r",", " ", match.group(0)).split()
    if len(cleaned) != 3:
        return None
    month = _MONTHS.get(cleaned[0].casefold())
    if month is None:
        return None
    try:
        day = int(cleaned[1])
        year = int(cleaned[2])
        if year < 100:
            year += 1900 if year >= 69 else 2000
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def normalize_amount(value: str | None) -> str | None:
    """Normalize common currency strings to a two-decimal numeric string."""

    text = str(value or "").strip()
    if not text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    text = re.sub(r"[A-Za-z$€£]", "", text).replace(",", "")
    text = text.replace("(", "").replace(")", "").replace(" ", "")
    try:
        amount = Decimal(text)
    except InvalidOperation:
        return None
    if negative:
        amount = -amount
    return f"{amount:.2f}"


def normalize_field_value(field_name: str, value: str | None) -> str:
    if field_name in DATE_FIELDS:
        return normalize_date(value) or normalize_alphanumeric(value)
    if field_name in AMOUNT_FIELDS:
        return normalize_amount(value) or normalize_alphanumeric(value)
    return normalize_alphanumeric(value)


def _bbox_is_valid(bbox: Any) -> bool:
    if not isinstance(bbox, dict):
        return False
    try:
        x0, y0, x1, y1 = (
            float(bbox["x0"]),
            float(bbox["y0"]),
            float(bbox["x1"]),
            float(bbox["y1"]),
        )
    except (KeyError, TypeError, ValueError):
        return False
    return all(math.isfinite(value) for value in (x0, y0, x1, y1)) and x1 >= x0 and y1 >= y0


def pdf_bbox_to_image_pixels(
    bbox_pdf: dict[str, float] | None,
    page_width_points: float,
    page_height_points: float,
    *,
    render_dpi: int = RENDER_DPI,
) -> tuple[list[int], dict[str, int]] | None:
    """Convert a real PDF-point box to a deterministic rendered-page pixel box."""

    if not _bbox_is_valid(bbox_pdf) or page_width_points <= 0 or page_height_points <= 0:
        return None
    scale = render_dpi / POINTS_PER_INCH
    width = int(round(page_width_points * scale))
    height = int(round(page_height_points * scale))
    x0 = max(0, min(width, int(round(float(bbox_pdf["x0"]) * scale))))
    y0 = max(0, min(height, int(round(float(bbox_pdf["y0"]) * scale))))
    x1 = max(0, min(width, int(round(float(bbox_pdf["x1"]) * scale))))
    y1 = max(0, min(height, int(round(float(bbox_pdf["y1"]) * scale))))
    return [x0, y0, x1, y1], {"width_pixels": width, "height_pixels": height}


def _word_bbox(words: Iterable[dict[str, Any]]) -> dict[str, float] | None:
    boxes = [word.get("bbox_pdf") for word in words if _bbox_is_valid(word.get("bbox_pdf"))]
    return union_bboxes(boxes) if boxes else None


def _line_groups(page: dict[str, Any]) -> list[list[dict[str, Any]]]:
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for word in page.get("words", []):
        if _bbox_is_valid(word.get("bbox_pdf")):
            key = (int(word.get("block_number", 0)), int(word.get("line_number", 0)))
            grouped[key].append(word)
    return [
        sorted(words, key=lambda word: (float(word["bbox_pdf"]["x0"]), int(word.get("word_number", 0))))
        for _, words in sorted(grouped.items())
    ]


def _anchors_for_field(field_name: str, page: dict[str, Any]) -> list[dict[str, Any]]:
    anchors: list[dict[str, Any]] = []
    aliases = [(alias, _normalize_label_for_ocr(alias)) for alias in FIELD_ALIASES[field_name]]
    for line in _line_groups(page):
        for start in range(len(line)):
            for width in range(1, min(5, len(line) - start) + 1):
                words = line[start : start + width]
                joined = _normalize_label_for_ocr(" ".join(word.get("text", "") for word in words))
                for alias, alias_normalized in aliases:
                    if joined == alias_normalized:
                        bbox = _word_bbox(words)
                        if bbox is not None:
                            anchors.append({"alias": alias, "bbox_pdf": bbox, "words": words})
    return anchors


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


def _field_regex(field_name: str) -> re.Pattern[str]:
    if field_name in DATE_FIELDS:
        return re.compile(f"(?:{_DATE_NUMERIC_RE.pattern}|{_DATE_MONTH_RE.pattern})", re.IGNORECASE)
    if field_name in AMOUNT_FIELDS:
        return _MONEY_RE
    return _IDENTIFIER_RE


def _candidate_is_plausible(field_name: str, value: str) -> bool:
    clean = value.strip()
    if not clean or len(clean) > 80:
        return False
    if field_name in DATE_FIELDS:
        return normalize_date(clean) is not None
    if field_name in AMOUNT_FIELDS:
        return normalize_amount(clean) is not None
    normalized = normalize_alphanumeric(clean)
    return len(normalized) >= 2 and any(character.isdigit() for character in normalized)


def _regex_candidates(field_name: str, page: dict[str, Any]) -> list[dict[str, Any]]:
    pattern = _field_regex(field_name)
    candidates: list[dict[str, Any]] = []
    for line in _line_groups(page):
        line_text, spans = _line_text_spans(line)
        for match in pattern.finditer(line_text):
            value = match.group(0).strip()
            selected = [word for start, end, word in spans if start < match.end() and end > match.start()]
            bbox = _word_bbox(selected)
            if bbox is None or not _candidate_is_plausible(field_name, value):
                continue
            candidates.append(
                {
                    "value": value,
                    "normalized_value": normalize_field_value(field_name, value),
                    "bbox_pdf": bbox,
                    "source_words": [word.get("text", "") for word in selected],
                    "line_words": line,
                }
            )
    return candidates


def _distance(anchor: dict[str, Any], candidate: dict[str, Any]) -> tuple[float, bool, bool]:
    a = anchor["bbox_pdf"]
    c = candidate["bbox_pdf"]
    same_line = abs(float(a["y0"]) - float(c["y0"])) <= 24
    right = float(c["x0"]) >= float(a["x1"]) - 12
    dx = max(0.0, float(c["x0"]) - float(a["x1"])) if right else abs(float(c["x0"]) - float(a["x0"]))
    dy = abs(float(c["y0"]) - float(a["y1"]))
    return dx + dy, same_line, right


def _annotate_candidate(
    field_name: str,
    page: dict[str, Any],
    candidate: dict[str, Any],
    method: str,
    evidence: dict[str, Any],
    confidence: float,
) -> dict[str, Any]:
    output = {
        "field_name": field_name,
        "candidate_value": candidate["value"],
        "normalized_value": candidate["normalized_value"],
        "page_number": int(page["page_number"]),
        "bbox_pdf": candidate["bbox_pdf"],
        "extraction_method": method,
        "method_version": METHOD_VERSION,
        "confidence": round(max(0.0, min(1.0, confidence)), 6),
        "evidence": evidence,
        "source_words": candidate.get("source_words", []),
    }
    return output


def _keyword_label_candidates(field_name: str, page: dict[str, Any]) -> list[dict[str, Any]]:
    regex_candidates = _regex_candidates(field_name, page)
    results: list[dict[str, Any]] = []
    for anchor in _anchors_for_field(field_name, page):
        nearby = []
        for candidate in regex_candidates:
            distance, same_line, right = _distance(anchor, candidate)
            if same_line and right and distance <= 360:
                nearby.append((distance, candidate))
        for distance, candidate in sorted(nearby, key=lambda item: item[0])[:3]:
            results.append(
                _annotate_candidate(
                    field_name,
                    page,
                    candidate,
                    "keyword_label",
                    {"label_alias": anchor["alias"], "distance_points": round(distance, 3), "same_line": True},
                    0.85,
                )
            )
    return results


def _nearby_spatial_candidates(field_name: str, page: dict[str, Any]) -> list[dict[str, Any]]:
    regex_candidates = _regex_candidates(field_name, page)
    results: list[dict[str, Any]] = []
    for anchor in _anchors_for_field(field_name, page):
        ranked = []
        for candidate in regex_candidates:
            distance, same_line, right = _distance(anchor, candidate)
            if (same_line and right and distance <= 420) or (distance <= 100 and right):
                ranked.append((distance, same_line, right, candidate))
        for distance, same_line, right, candidate in sorted(ranked, key=lambda item: item[0])[:4]:
            confidence = 0.72 if same_line and right else 0.55
            results.append(
                _annotate_candidate(
                    field_name,
                    page,
                    candidate,
                    "nearby_spatial",
                    {
                        "label_alias": anchor["alias"],
                        "distance_points": round(distance, 3),
                        "same_line": same_line,
                        "right_of_label": right,
                    },
                    confidence,
                )
            )
    return results


def _regex_method_candidates(field_name: str, page: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        _annotate_candidate(
            field_name,
            page,
            candidate,
            "regex",
            {"pattern_family": "date" if field_name in DATE_FIELDS else "money" if field_name in AMOUNT_FIELDS else "identifier"},
            0.5,
        )
        for candidate in _regex_candidates(field_name, page)
    ]


def _coordinate_informed_candidates(field_name: str, page: dict[str, Any]) -> list[dict[str, Any]]:
    anchors = _anchors_for_field(field_name, page)
    regex_candidates = _regex_candidates(field_name, page)
    ranked: list[tuple[float, dict[str, Any], dict[str, Any]]] = []
    for candidate in regex_candidates:
        if anchors:
            distances = [_distance(anchor, candidate) + (anchor,) for anchor in anchors]
            distance, same_line, right, anchor = min(distances, key=lambda item: item[0])
            if distance > 520:
                continue
            confidence = 0.65 if same_line and right else 0.42
            evidence = {
                "label_alias": anchor["alias"],
                "distance_points": round(distance, 3),
                "same_line": same_line,
                "right_of_label": right,
            }
        else:
            distance, same_line, right, evidence = 0.0, False, False, {"label_alias": None, "anchor_available": False}
            confidence = 0.25
        ranked.append((distance, candidate, {"confidence": confidence, **evidence}))
    return [
        _annotate_candidate(field_name, page, candidate, "coordinate_informed", evidence, evidence["confidence"])
        for _, candidate, evidence in sorted(ranked, key=lambda item: item[0])[:5]
    ]


def _dedupe_candidates(candidates: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[tuple[Any, ...], dict[str, Any]] = {}
    for candidate in candidates:
        bbox = candidate.get("bbox_pdf") or {}
        key = (
            candidate.get("page_number"),
            candidate.get("normalized_value"),
            round(float(bbox.get("x0", -1)), 2),
            round(float(bbox.get("y0", -1)), 2),
            round(float(bbox.get("x1", -1)), 2),
            round(float(bbox.get("y1", -1)), 2),
        )
        current = merged.get(key)
        if current is None:
            merged[key] = {**candidate, "source_methods": [candidate["extraction_method"]]}
        else:
            current["source_methods"] = sorted(set(current["source_methods"]) | {candidate["extraction_method"]})
            current["confidence"] = max(current["confidence"], candidate["confidence"])
            current["evidence"] = {**current.get("evidence", {}), **candidate.get("evidence", {})}
    return sorted(merged.values(), key=lambda item: (item["page_number"], item["bbox_pdf"]["y0"], item["bbox_pdf"]["x0"], item["normalized_value"]))


def _combined_candidates(field_name: str, method_candidates: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    all_candidates = _dedupe_candidates(candidate for values in method_candidates.values() for candidate in values)
    scored: list[dict[str, Any]] = []
    for candidate in all_candidates:
        methods = set(candidate.get("source_methods", []))
        score = min(1.0, 0.18 + sum({"keyword_label": 0.35, "nearby_spatial": 0.25, "regex": 0.12, "coordinate_informed": 0.25}.get(method, 0.0) for method in methods))
        scored.append({**candidate, "extraction_method": "combined_rule_based", "confidence": round(score, 6), "evidence": {**candidate.get("evidence", {}), "source_methods": sorted(methods)}})
    scored.sort(key=lambda item: (-item["confidence"], item["page_number"], item["bbox_pdf"]["y0"], item["bbox_pdf"]["x0"]))
    if not scored:
        return []
    top = scored[0]["confidence"]
    return [candidate for candidate in scored if candidate["confidence"] >= max(0.35, top - 0.2)][:5]


def extract_field_candidates(field_name: str, pages: Iterable[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Run every independent candidate strategy for one field."""

    if field_name not in TARGET_FIELDS:
        raise ValueError(f"Unsupported target field: {field_name}")
    methods: dict[str, list[dict[str, Any]]] = {
        "keyword_label": [],
        "nearby_spatial": [],
        "regex": [],
        "coordinate_informed": [],
    }
    for page in pages:
        methods["keyword_label"].extend(_keyword_label_candidates(field_name, page))
        methods["nearby_spatial"].extend(_nearby_spatial_candidates(field_name, page))
        methods["regex"].extend(_regex_method_candidates(field_name, page))
        methods["coordinate_informed"].extend(_coordinate_informed_candidates(field_name, page))
    methods["combined_rule_based"] = _combined_candidates(field_name, methods)
    return methods


def _finalize_candidate(candidate: dict[str, Any], page_lookup: dict[int, dict[str, Any]], proposal_id: str) -> dict[str, Any] | None:
    page = page_lookup.get(int(candidate["page_number"]))
    if page is None:
        return None
    converted = pdf_bbox_to_image_pixels(
        candidate.get("bbox_pdf"),
        float(page.get("page_width_points", 0)),
        float(page.get("page_height_points", 0)),
    )
    if converted is None:
        return None
    bbox_pixels, dimensions = converted
    return {
        "proposal_id": proposal_id,
        "document_id": None,
        "filename": None,
        "field_name": candidate["field_name"],
        "candidate_value": candidate["candidate_value"],
        "normalized_value": candidate["normalized_value"],
        "page_number": int(candidate["page_number"]),
        "bbox_page_image_pixels": bbox_pixels,
        "page_image_dimensions": dimensions,
        "coordinate_space": f"rendered_pdf_{RENDER_DPI}dpi",
        "extraction_method": candidate["extraction_method"],
        "method_version": candidate["method_version"],
        "confidence": candidate["confidence"],
        "evidence": candidate.get("evidence", {}),
        "source_methods": candidate.get("source_methods", [candidate["extraction_method"]]),
    }


def run_document_experiment(document_id: str, word_record: dict[str, Any], development_ids: Iterable[str]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Generate proposals for one validated development document."""

    development_set = set(development_ids)
    if document_id not in development_set:
        raise ManifestValidationError(f"Document ID {document_id!r} is not in the development split")
    pages = word_record.get("pages", [])
    page_lookup = {int(page["page_number"]): page for page in pages}
    candidate_fields: dict[str, dict[str, list[dict[str, Any]]]] = {}
    proposal_fields: dict[str, dict[str, Any]] = {}
    for field_name in TARGET_FIELDS:
        methods = extract_field_candidates(field_name, pages)
        candidate_fields[field_name] = methods
        combined = methods["combined_rule_based"]
        proposals: list[dict[str, Any]] = []
        for index, candidate in enumerate(combined):
            proposal = _finalize_candidate(candidate, page_lookup, f"{document_id}:{field_name}:combined:{index:03d}")
            if proposal is not None:
                proposal["document_id"] = document_id
                proposal["filename"] = word_record.get("filename")
                proposals.append(proposal)
        proposal_fields[field_name] = {
            "proposals": proposals,
            "abstained": not proposals,
            "abstention_reason": "no_supported_candidate" if not proposals else None,
        }
        for method_name, candidates in methods.items():
            finalized = []
            for index, candidate in enumerate(candidates):
                proposal = _finalize_candidate(candidate, page_lookup, f"{document_id}:{field_name}:{method_name}:{index:03d}")
                if proposal is not None:
                    proposal["document_id"] = document_id
                    proposal["filename"] = word_record.get("filename")
                    finalized.append(proposal)
            candidate_fields[field_name][method_name] = finalized
    proposal_record = {
        "schema_version": "cmul8.field_extraction.proposals.v1",
        "document_id": document_id,
        "filename": word_record.get("filename"),
        "page_count": int(word_record.get("page_count", len(pages))),
        "processing_status": "completed",
        "fields": proposal_fields,
    }
    candidate_record = {
        "schema_version": "cmul8.field_extraction.candidates.v1",
        "document_id": document_id,
        "filename": word_record.get("filename"),
        "page_count": int(word_record.get("page_count", len(pages))),
        "processing_status": "completed",
        "fields": candidate_fields,
    }
    return proposal_record, candidate_record


def _read_annotation_gold(annotation_dir: Path, development_ids: Iterable[str]) -> dict[str, dict[str, list[dict[str, str]]]]:
    development_set = set(development_ids)
    gold: dict[str, dict[str, list[dict[str, str]]]] = defaultdict(lambda: defaultdict(list))
    for document_id in sorted(development_set):
        path = annotation_dir / f"{document_id}.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        for field in payload.get("Fields", []):
            value = field.get("value", {})
            field_name = value.get("label")
            if field_name in TARGET_FIELDS and value.get("tag") is not None:
                raw = str(value["tag"])
                gold[document_id][field_name].append(
                    {"raw_value": raw, "normalized_value": normalize_field_value(field_name, raw)}
                )
    return gold


def _metrics_for_method(
    method_name: str,
    field_name: str,
    candidate_records: list[dict[str, Any]],
    gold: dict[str, dict[str, list[dict[str, str]]]],
) -> dict[str, Any]:
    document_ids = [record["document_id"] for record in candidate_records]
    annotation_docs = {doc for doc in document_ids if gold.get(doc, {}).get(field_name)}
    candidate_docs: set[str] = set()
    candidate_count = 0
    true_positive = 0
    false_positive = 0
    missing = 0
    for record in candidate_records:
        candidates = record.get("fields", {}).get(field_name, {}).get(method_name, [])
        if candidates:
            candidate_docs.add(record["document_id"])
        candidate_count += len(candidates)
        unmatched = list(gold.get(record["document_id"], {}).get(field_name, []))
        for candidate in candidates:
            candidate_value = candidate.get("normalized_value", "")
            match_index = next((index for index, item in enumerate(unmatched) if item["normalized_value"] == candidate_value), None)
            if match_index is None:
                false_positive += 1
            else:
                true_positive += 1
                unmatched.pop(match_index)
        missing += len(unmatched)
    annotation_occurrences = sum(len(gold.get(doc, {}).get(field_name, [])) for doc in document_ids)
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / annotation_occurrences if annotation_occurrences else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "method": method_name,
        "field": field_name,
        "documents_processed": len(document_ids),
        "documents_with_annotations": len(annotation_docs),
        "annotation_occurrences": annotation_occurrences,
        "documents_with_candidates": len(candidate_docs),
        "candidate_coverage_over_all_documents": round(len(candidate_docs) / len(document_ids), 6) if document_ids else 0.0,
        "candidate_occurrences": candidate_count,
        "exact_normalized_matches": true_positive,
        "incorrect_candidates": false_positive,
        "missing_candidates": missing,
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
    }


def evaluate_candidates(candidate_records: list[dict[str, Any]], gold: dict[str, dict[str, list[dict[str, str]]]]) -> dict[str, Any]:
    methods = ("keyword_label", "nearby_spatial", "regex", "coordinate_informed", "combined_rule_based")
    per_field: dict[str, Any] = {}
    for field_name in TARGET_FIELDS:
        per_field[field_name] = {
            "documents_with_annotations": sum(bool(gold.get(record["document_id"], {}).get(field_name)) for record in candidate_records),
            "methods": {
                method: _metrics_for_method(method, field_name, candidate_records, gold) for method in methods
            },
        }
    return {
        "schema_version": "cmul8.field_extraction.evaluation.v1",
        "target_fields": list(TARGET_FIELDS),
        "documents_processed": len(candidate_records),
        "per_field": per_field,
    }


def _write_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def run_field_extraction(
    *,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    word_output: Path = DEFAULT_WORD_OUTPUT,
    annotation_dir: Path = DEFAULT_ANNOTATION_DIR,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    pdf_dir: Path = DEFAULT_PDF_DIR,
) -> dict[str, Any]:
    """Run Stage 4C on exactly the validated development partition."""

    started = time.perf_counter()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    data = load_development_data(manifest_path, pdf_dir)
    from .coordinate_alignment import load_word_records

    word_records = load_word_records(Path(word_output), data.document_ids)
    proposal_records: list[dict[str, Any]] = []
    candidate_records: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    for document_id in data.document_ids:
        try:
            proposal_record, candidate_record = run_document_experiment(document_id, word_records[document_id], data.document_ids)
            proposal_records.append(proposal_record)
            candidate_records.append(candidate_record)
        except Exception as error:  # noqa: BLE001 - per-document continuation is required.
            failures.append({"document_id": document_id, "error_type": type(error).__name__, "error": str(error)})
            failure_record = {
                "schema_version": "cmul8.field_extraction.proposals.v1",
                "document_id": document_id,
                "filename": f"{document_id}.pdf",
                "page_count": 0,
                "processing_status": "failed",
                "fields": {field: {"proposals": [], "abstained": True, "abstention_reason": "document_failure"} for field in TARGET_FIELDS},
            }
            proposal_records.append(failure_record)
    proposal_records.sort(key=lambda record: record["document_id"])
    candidate_records.sort(key=lambda record: record["document_id"])
    completed_candidates = [record for record in candidate_records if record["processing_status"] == "completed"]
    gold = _read_annotation_gold(Path(annotation_dir), data.document_ids)
    evaluation = evaluate_candidates(completed_candidates, gold)
    total_pages = sum(int(record.get("page_count", 0)) for record in proposal_records if record["processing_status"] == "completed")
    _write_jsonl(output_dir / "development_proposals.jsonl", proposal_records)
    _write_jsonl(output_dir / "candidate_results.jsonl", candidate_records)
    _write_jsonl(output_dir / "failures.jsonl", failures)
    runtime = round(time.perf_counter() - started, 6)
    summary = {
        **evaluation,
        "manifest_sha256": data.manifest_sha256,
        "development_documents_attempted": len(data.document_ids),
        "development_documents_completed": len(completed_candidates),
        "development_pages_processed": total_pages,
        "failed_documents": len(failures),
        "test_ids_processed": 0,
        "target_field_count": len(TARGET_FIELDS),
        "proposal_output": str(output_dir / "development_proposals.jsonl"),
        "candidate_output": str(output_dir / "candidate_results.jsonl"),
        "failure_log": str(output_dir / "failures.jsonl"),
        "total_processing_time_seconds": runtime,
    }
    with (output_dir / "evaluation_summary.json").open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(summary, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")
    config = {
        "schema_version": "cmul8.field_extraction.config.v1",
        "method_version": METHOD_VERSION,
        "target_fields": list(TARGET_FIELDS),
        "methods": ["keyword_label", "nearby_spatial", "regex", "coordinate_informed", "combined_rule_based"],
        "field_aliases": FIELD_ALIASES,
        "date_normalization": "ISO YYYY-MM-DD with two-digit years mapped 69-99 to 19xx and 00-68 to 20xx",
        "amount_normalization": "Decimal currency value with commas/currency symbols removed and two decimals",
        "proposal_coordinate_space": f"PDF-point word boxes converted to rendered_pdf_{RENDER_DPI}dpi pixels",
        "manifest_path": str(data.manifest_path),
        "manifest_sha256": data.manifest_sha256,
        "word_output": str(word_output),
        "annotation_dir_evaluation_only": str(annotation_dir),
        "test_ids_processed": 0,
    }
    with (output_dir / "run_config.json").open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(config, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write("\n")
    return summary


__all__ = [
    "FIELD_ALIASES",
    "METHOD_VERSION",
    "TARGET_FIELDS",
    "evaluate_candidates",
    "extract_field_candidates",
    "normalize_amount",
    "normalize_date",
    "normalize_field_value",
    "pdf_bbox_to_image_pixels",
    "run_document_experiment",
    "run_field_extraction",
]
