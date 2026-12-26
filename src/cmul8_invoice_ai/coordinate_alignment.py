"""Development-only alignment between annotations and extracted word boxes."""

from __future__ import annotations

import ast
import json
import math
import re
import statistics
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import pymupdf

from .manifest import (
    DEFAULT_MANIFEST_PATH,
    DEFAULT_PDF_DIR,
    EXPECTED_MANIFEST_SHA256,
    DevelopmentData,
    ManifestValidationError,
    load_development_data,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WORDS_PATH = PROJECT_ROOT / "artifacts" / "word_extraction" / "development_words.jsonl"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "artifacts" / "coordinate_alignment"
DEFAULT_ALIGNMENT_NAME = "development_alignment.jsonl"
DEFAULT_FAILURES_NAME = "failures.jsonl"
DEFAULT_SUMMARY_NAME = "alignment_summary.json"
FIELDS = (
    "Invoice_number",
    "Purchase_order",
    "Invoice_date",
    "due_date",
    "amount_due",
    "total_amount",
    "total_tax_amount",
)
PAGE_DIMENSION_TOLERANCE = 0.01
BEST_PAGE_MARGIN = 0.05


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_image_dims(value: str | Iterable[int | float]) -> tuple[int, int, int | None]:
    """Parse annotation image dimensions as height, width, channels."""

    if isinstance(value, str):
        try:
            value = ast.literal_eval(value)
        except (SyntaxError, ValueError) as error:
            raise ManifestValidationError(
                f"Invalid annotation image_dims: {value!r}"
            ) from error
    values = tuple(value)
    if len(values) < 2:
        raise ManifestValidationError(
            f"image_dims must contain height and width: {values!r}"
        )
    height = int(values[0])
    width = int(values[1])
    channels = int(values[2]) if len(values) >= 3 else None
    if height <= 0 or width <= 0 or (channels is not None and channels <= 0):
        raise ManifestValidationError(f"image_dims must be positive: {values!r}")
    return height, width, channels


def transform_bbox_to_pdf(
    bbox_pixels: dict[str, int | float],
    *,
    image_height_pixels: int | float,
    image_width_pixels: int | float,
    page_width_points: int | float,
    page_height_points: int | float,
) -> dict[str, float]:
    """Transform top-left image pixels into top-left PDF points."""

    scale_x = float(page_width_points) / float(image_width_pixels)
    scale_y = float(page_height_points) / float(image_height_pixels)
    return {
        "x0": round(float(bbox_pixels["xmin"]) * scale_x, 6),
        "y0": round(float(bbox_pixels["ymin"]) * scale_y, 6),
        "x1": round(float(bbox_pixels["xmax"]) * scale_x, 6),
        "y1": round(float(bbox_pixels["ymax"]) * scale_y, 6),
    }


def bbox_iou(first: dict[str, float], second: dict[str, float]) -> float:
    """Calculate IoU for two x0/y0/x1/y1 boxes."""

    intersection_width = max(
        0.0, min(first["x1"], second["x1"]) - max(first["x0"], second["x0"])
    )
    intersection_height = max(
        0.0, min(first["y1"], second["y1"]) - max(first["y0"], second["y0"])
    )
    intersection = intersection_width * intersection_height
    first_area = max(0.0, first["x1"] - first["x0"]) * max(
        0.0, first["y1"] - first["y0"]
    )
    second_area = max(0.0, second["x1"] - second["x0"]) * max(
        0.0, second["y1"] - second["y0"]
    )
    union = first_area + second_area - intersection
    return round(intersection / union, 6) if union else 0.0


def union_bboxes(boxes: Iterable[dict[str, float]]) -> dict[str, float] | None:
    boxes = list(boxes)
    if not boxes:
        return None
    return {
        "x0": round(min(box["x0"] for box in boxes), 6),
        "y0": round(min(box["y0"] for box in boxes), 6),
        "x1": round(max(box["x1"] for box in boxes), 6),
        "y1": round(max(box["y1"] for box in boxes), 6),
    }


def normalize_alphanumeric(text: str | None) -> str:
    """Normalize text for conservative case-insensitive alphanumeric matching."""

    return re.sub(r"[^a-z0-9]+", "", str(text or "").casefold())


def _words_contain_normalized_text(
    annotation_text: str | None, words: Iterable[dict[str, Any]]
) -> bool:
    normalized_value = normalize_alphanumeric(annotation_text)
    if not normalized_value:
        return False
    normalized_page = "".join(
        normalize_alphanumeric(word.get("text")) for word in words
    )
    if len(normalized_value) < 3:
        return any(
            normalize_alphanumeric(word.get("text")) == normalized_value
            for word in words
        )
    return normalized_value in normalized_page


def _bbox_center_inside(word_box: dict[str, float], target: dict[str, float]) -> bool:
    center_x = (word_box["x0"] + word_box["x1"]) / 2
    center_y = (word_box["y0"] + word_box["y1"]) / 2
    return (
        target["x0"] <= center_x <= target["x1"]
        and target["y0"] <= center_y <= target["y1"]
    )


def combine_words_for_bbox(
    words: Iterable[dict[str, Any]], target_bbox: dict[str, float]
) -> tuple[list[dict[str, Any]], dict[str, float] | None]:
    """Select words in a target box and combine their boxes."""

    words = list(words)
    selected = [
        word for word in words if _bbox_center_inside(word["bbox_pdf"], target_bbox)
    ]
    if not selected:
        selected = [
            word
            for word in words
            if bbox_iou(word["bbox_pdf"], target_bbox) > 0
        ]
    return selected, union_bboxes([word["bbox_pdf"] for word in selected])


def _dimension_match(
    image_height: int,
    image_width: int,
    page_width: float,
    page_height: float,
) -> tuple[bool, float, float]:
    scale_x = image_width / page_width
    scale_y = image_height / page_height
    relative_difference = abs(scale_x - scale_y) / max(scale_x, scale_y)
    aspect_difference = abs(
        (image_width / image_height) - (page_width / page_height)
    )
    return (
        relative_difference <= PAGE_DIMENSION_TOLERANCE
        and aspect_difference <= PAGE_DIMENSION_TOLERANCE,
        page_width / image_width,
        page_height / image_height,
    )


def _geometric_winner(
    candidates: list[dict[str, Any]],
) -> tuple[int | None, float, float]:
    if not candidates:
        return None, 0.0, 0.0
    ranked = sorted(candidates, key=lambda item: item["iou"], reverse=True)
    best_iou = ranked[0]["iou"]
    margin = best_iou - ranked[1]["iou"] if len(ranked) > 1 else best_iou
    if best_iou <= 0:
        return None, best_iou, margin
    if len(ranked) > 1 and margin < BEST_PAGE_MARGIN:
        return None, best_iou, margin
    return ranked[0]["page_number"], best_iou, margin


def _page_mapping_status(
    candidates: list[dict[str, Any]],
) -> tuple[str, int | None, int | None, float, float]:
    """Combine value text, key text, and geometric evidence conservatively."""

    if not candidates:
        return "no_dimension_match", None, None, 0.0, 0.0

    value_pages = [
        page["page_number"] for page in candidates if page["value_text_match"]
    ]
    key_pages = [
        page["page_number"] for page in candidates if page["key_text_match"]
    ]
    geometric_page, geometric_iou, geometric_margin = _geometric_winner(candidates)

    if value_pages:
        if geometric_page is not None and geometric_page not in value_pages:
            return (
                "text_geometry_conflict",
                None,
                geometric_page,
                geometric_iou,
                geometric_margin,
            )
        if len(value_pages) == 1:
            if geometric_page == value_pages[0]:
                return (
                    "text_and_geometry_agree",
                    value_pages[0],
                    geometric_page,
                    geometric_iou,
                    geometric_margin,
                )
            return (
                "text_geometry_ambiguous",
                None,
                geometric_page,
                geometric_iou,
                geometric_margin,
            )

        strong_pages = set(value_pages) & set(key_pages)
        if len(strong_pages) == 1 and geometric_page in strong_pages:
            page_number = next(iter(strong_pages))
            return (
                "text_and_geometry_agree",
                page_number,
                geometric_page,
                geometric_iou,
                geometric_margin,
            )
        return (
            "text_match_multiple_pages",
            None,
            geometric_page,
            geometric_iou,
            geometric_margin,
        )

    if len(candidates) == 1:
        return (
            "geometry_only_unique_page",
            candidates[0]["page_number"],
            geometric_page,
            geometric_iou,
            geometric_margin,
        )
    return (
        "no_text_or_geometry_evidence",
        None,
        geometric_page,
        geometric_iou,
        geometric_margin,
    )


def load_word_records(path: Path, development_ids: Iterable[str]) -> dict[str, dict[str, Any]]:
    expected = set(development_ids)
    records: dict[str, dict[str, Any]] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        document_id = record["document_id"]
        if document_id not in expected:
            raise ManifestValidationError(
                f"Word output contains non-development ID: {document_id}"
            )
        if document_id in records:
            raise ManifestValidationError(
                f"Word output contains duplicate ID: {document_id}"
            )
        records[document_id] = record
    missing = expected - set(records)
    if missing:
        raise ManifestValidationError(
            f"Word output is missing {len(missing)} development ID(s)"
        )
    return records


def _align_field(
    field: dict[str, Any],
    *,
    image_height: int,
    image_width: int,
    page_records: list[dict[str, Any]],
) -> dict[str, Any]:
    value = field.get("value", {})
    key = field.get("key", {})
    value_bbox_pixels = value["bbox"]
    page_evaluations: list[dict[str, Any]] = []
    for page_record in page_records:
        page_width = page_record["page_width_points"]
        page_height = page_record["page_height_points"]
        dimension_match, scale_x, scale_y = _dimension_match(
            image_height, image_width, page_width, page_height
        )
        target_pdf = transform_bbox_to_pdf(
            value_bbox_pixels,
            image_height_pixels=image_height,
            image_width_pixels=image_width,
            page_width_points=page_width,
            page_height_points=page_height,
        )
        selected, combined = combine_words_for_bbox(
            page_record.get("words", []), target_pdf
        )
        key_bbox_pixels = key.get("bbox")
        key_pdf = (
            transform_bbox_to_pdf(
                key_bbox_pixels,
                image_height_pixels=image_height,
                image_width_pixels=image_width,
                page_width_points=page_width,
                page_height_points=page_height,
            )
            if key_bbox_pixels
            else None
        )
        key_selected, key_combined = (
            combine_words_for_bbox(page_record.get("words", []), key_pdf)
            if key_pdf
            else ([], None)
        )
        value_text_match = _words_contain_normalized_text(
            value.get("tag"), page_record.get("words", [])
        )
        key_text_match = _words_contain_normalized_text(
            key.get("tag"), page_record.get("words", [])
        )
        page_evaluations.append(
            {
                "page_number": page_record["page_number"],
                "page_width_points": page_width,
                "page_height_points": page_height,
                "scale_x_pdf_points_per_pixel": round(scale_x, 8),
                "scale_y_pdf_points_per_pixel": round(scale_y, 8),
                "dimension_match": dimension_match,
                "transformed_value_bbox_pdf": target_pdf,
                "matched_word_count": len(selected),
                "matched_word_texts": [word["text"] for word in selected],
                "combined_word_bbox_pdf": combined,
                "iou": bbox_iou(target_pdf, combined) if combined else 0.0,
                "transformed_key_bbox_pdf": key_pdf,
                "matched_key_word_count": len(key_selected),
                "matched_key_word_texts": [word["text"] for word in key_selected],
                "combined_key_bbox_pdf": key_combined,
                "value_text_normalized": normalize_alphanumeric(value.get("tag")),
                "value_text_match": value_text_match,
                "key_text_normalized": normalize_alphanumeric(key.get("tag")),
                "key_text_match": key_text_match,
            }
        )
    candidates = [
        page for page in page_evaluations if page["dimension_match"]
    ]
    (
        status,
        inferred_page,
        geometric_page,
        geometric_iou,
        geometric_margin,
    ) = _page_mapping_status(candidates)
    best_iou = max((page["iou"] for page in candidates), default=0.0)
    return {
        "field_label": value.get("label"),
        "key_tag": key.get("tag"),
        "value_tag": value.get("tag"),
        "annotation_key_bbox_pixels": key.get("bbox"),
        "annotation_value_bbox_pixels": value_bbox_pixels,
        "image_dims": {
            "height_pixels": image_height,
            "width_pixels": image_width,
        },
        "candidate_pages": [page["page_number"] for page in candidates],
        "value_text_match_pages": [
            page["page_number"] for page in candidates if page["value_text_match"]
        ],
        "key_text_match_pages": [
            page["page_number"] for page in candidates if page["key_text_match"]
        ],
        "page_mapping_status": status,
        "inferred_page_number": inferred_page,
        "geometric_best_page": geometric_page,
        "geometric_best_iou": geometric_iou,
        "geometric_iou_margin": geometric_margin,
        "best_candidate_iou": best_iou,
        "page_evaluations": page_evaluations,
    }


def _document_alignment(
    document_id: str,
    annotation_path: Path,
    word_record: dict[str, Any],
) -> dict[str, Any]:
    payload = json.loads(annotation_path.read_text(encoding="utf-8"))
    image_height, image_width, channels = parse_image_dims(payload["image_dims"])
    fields = []
    for field_index, field in enumerate(payload.get("Fields", [])):
        if field.get("value", {}).get("label") not in FIELDS:
            continue
        fields.append(
            {
                "field_index": field_index,
                **_align_field(
                    field,
                    image_height=image_height,
                    image_width=image_width,
                    page_records=word_record.get("pages", []),
                ),
            }
        )
    return {
        "schema_version": "cmul8.coordinate_alignment.v1",
        "document_id": document_id,
        "annotation_filename": annotation_path.name,
        "pdf_filename": word_record["filename"],
        "pdf_page_count": word_record["page_count"],
        "annotation_image_dims": {
            "height_pixels": image_height,
            "width_pixels": image_width,
            "channels": channels,
        },
        "page_number_note": (
            "Annotations do not contain page numbers. Candidate and inferred "
            "pages are recorded as evidence-based alignment metadata."
        ),
        "fields": fields,
    }


def _summary_for_records(
    records: list[dict[str, Any]], *, manifest_sha256: str, data: DevelopmentData
) -> dict[str, Any]:
    by_field: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_document: dict[str, dict[str, Any]] = {}
    status_counts = Counter()
    for record in records:
        field_records = record["fields"]
        for field in field_records:
            by_field[field["field_label"]].append(field)
            status_counts[field["page_mapping_status"]] += 1
        ious = [field["best_candidate_iou"] for field in field_records]
        by_document[record["document_id"]] = {
            "field_occurrences": len(field_records),
            "with_dimension_candidate": sum(
                bool(field["candidate_pages"]) for field in field_records
            ),
            "inferred_page_count": sum(
                field["inferred_page_number"] is not None for field in field_records
            ),
            "status_counts": dict(Counter(field["page_mapping_status"] for field in field_records)),
            "mean_best_iou": round(statistics.mean(ious), 6) if ious else None,
        }

    alignment_by_field: dict[str, Any] = {}
    for label in FIELDS:
        values = by_field[label]
        ious = [field["best_candidate_iou"] for field in values]
        alignment_by_field[label] = {
            "occurrences": len(values),
            "with_dimension_candidate": sum(bool(field["candidate_pages"]) for field in values),
            "inferred_page_count": sum(field["inferred_page_number"] is not None for field in values),
            "value_text_match_count": sum(bool(field["value_text_match_pages"]) for field in values),
            "status_counts": dict(Counter(field["page_mapping_status"] for field in values)),
            "with_matched_words": sum(field["best_candidate_iou"] > 0 for field in values),
            "iou_ge_0_5": sum(iou >= 0.5 for iou in ious),
            "mean_best_iou": round(statistics.mean(ious), 6) if ious else None,
            "median_best_iou": round(statistics.median(ious), 6) if ious else None,
        }
    first_page_only = sum(
        field["candidate_pages"] == [1]
        for record in records
        for field in record["fields"]
    )
    first_page_candidate = sum(
        1 in field["candidate_pages"]
        for record in records
        for field in record["fields"]
    )
    total_fields = sum(len(record["fields"]) for record in records)
    return {
        "schema_version": "cmul8.coordinate_alignment.summary.v1",
        "manifest_sha256": manifest_sha256,
        "development_document_count": len(records),
        "development_page_count": sum(record["pdf_page_count"] for record in records),
        "test_ids_processed": 0,
        "annotation_field_occurrences": total_fields,
        "page_mapping_status_counts": dict(status_counts),
        "first_page_hypothesis": {
            "annotation_has_no_page_metadata": True,
            "fields_with_page_1_dimension_candidate": first_page_candidate,
            "fields_with_only_page_1_dimension_candidate": first_page_only,
            "fields_inferred_to_page_1": sum(
                field["inferred_page_number"] == 1
                for record in records
                for field in record["fields"]
            ),
            "total_fields": total_fields,
            "interpretation": (
                "Page 1 is supported only where text and geometry agree, or "
                "where it is the unique dimension-compatible page without a "
                "text match; conflicts and ambiguous records retain candidate "
                "pages without assigning a page. These are evidence-based "
                "inferences, not ground-truth page labels."
            ),
        },
        "alignment_by_field": alignment_by_field,
        "alignment_by_document": by_document,
        "test_id_count": data.test_count,
    }


def run_coordinate_alignment(
    *,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    pdf_dir: Path = DEFAULT_PDF_DIR,
    words_path: Path = DEFAULT_WORDS_PATH,
    annotation_dir: Path = PROJECT_ROOT / "dataset_reference" / "annotation",
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    expected_sha256: str = EXPECTED_MANIFEST_SHA256,
) -> dict[str, Any]:
    """Align development annotations against development word boxes only."""

    data = load_development_data(
        manifest_path, pdf_dir, expected_sha256=expected_sha256
    )
    word_records = load_word_records(words_path, data.document_ids)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    alignment_path = output_dir / DEFAULT_ALIGNMENT_NAME
    failures_path = output_dir / DEFAULT_FAILURES_NAME
    summary_path = output_dir / DEFAULT_SUMMARY_NAME
    records: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    started = time.perf_counter()
    for document_id in data.document_ids:
        annotation_path = Path(annotation_dir) / f"{document_id}.json"
        try:
            records.append(
                _document_alignment(
                    document_id, annotation_path, word_records[document_id]
                )
            )
        except Exception as error:
            failures.append(
                {
                    "document_id": document_id,
                    "scope": "document",
                    "error": f"{type(error).__name__}: {error}",
                }
            )

    with alignment_path.open("w", encoding="utf-8", newline="\n") as file:
        for record in records:
            file.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    with failures_path.open("w", encoding="utf-8", newline="\n") as file:
        for failure in failures:
            file.write(json.dumps(failure, ensure_ascii=False, sort_keys=True) + "\n")

    summary = _summary_for_records(
        records, manifest_sha256=data.manifest_sha256, data=data
    )
    summary.update(
        {
            "annotation_dir": str(annotation_dir),
            "word_output": str(words_path),
            "output_jsonl": str(alignment_path),
            "failure_log": str(failures_path),
            "summary_path": str(summary_path),
            "failed_documents": len(failures),
            "total_processing_time_seconds": round(time.perf_counter() - started, 6),
        }
    )
    with summary_path.open("w", encoding="utf-8", newline="\n") as file:
        json.dump(summary, file, ensure_ascii=False, indent=2, sort_keys=True)
        file.write("\n")
    print("\nCoordinate alignment summary")
    print(f"Documents aligned: {len(records)}/{len(data.document_ids)}")
    print(f"Annotation field occurrences: {summary['annotation_field_occurrences']}")
    print(f"Page mapping statuses: {summary['page_mapping_status_counts']}")
    print(f"Failed documents: {len(failures)}")
    print(f"Alignment JSONL: {alignment_path}")
    print(f"Summary JSON: {summary_path}")
    return summary


__all__ = [
    "bbox_iou",
    "combine_words_for_bbox",
    "parse_image_dims",
    "run_coordinate_alignment",
    "transform_bbox_to_pdf",
    "union_bboxes",
]
