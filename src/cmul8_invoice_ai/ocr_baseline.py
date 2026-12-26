"""Deterministic, manifest-controlled OCR baseline processing."""

from __future__ import annotations

import json
import os
import shutil
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pymupdf
import pytesseract
from PIL import Image
from pytesseract import Output

from .manifest import (
    DEFAULT_MANIFEST_PATH,
    DEFAULT_PDF_DIR,
    EXPECTED_MANIFEST_SHA256,
    DevelopmentData,
    ManifestValidationError,
    load_development_data,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "artifacts" / "ocr_baseline"
DEFAULT_JSONL_NAME = "development_ocr.jsonl"
DEFAULT_FAILURES_NAME = "failures.jsonl"
DEFAULT_SUMMARY_NAME = "run_summary.json"
OCR_MIN_TEXT_CHARS = 20
OCR_DPI = 200


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def resolve_tesseract_cmd(explicit: str | Path | None = None) -> str | None:
    """Find Tesseract without requiring it to be on the current PATH."""

    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    configured = os.environ.get("TESSERACT_CMD")
    if configured:
        candidates.append(Path(configured))
    on_path = shutil.which("tesseract")
    if on_path:
        candidates.append(Path(on_path))
    candidates.extend(
        [
            Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
            Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
        ]
    )

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def _ocr_page(
    image: Image.Image,
    *,
    tesseract_cmd: str,
) -> tuple[str, int, float | None]:
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    data = pytesseract.image_to_data(
        image,
        lang="eng",
        config="--psm 3",
        output_type=Output.DICT,
    )

    lines: dict[tuple[int, int, int], list[str]] = defaultdict(list)
    confidences: list[float] = []
    word_count = 0
    for index, raw_word in enumerate(data.get("text", [])):
        word = str(raw_word).strip()
        if not word:
            continue
        word_count += 1
        key = (
            int(data["block_num"][index]),
            int(data["par_num"][index]),
            int(data["line_num"][index]),
        )
        lines[key].append(word)
        try:
            confidence = float(data["conf"][index])
        except (TypeError, ValueError):
            confidence = -1.0
        if confidence >= 0:
            confidences.append(confidence)

    text = "\n".join(" ".join(words) for _, words in sorted(lines.items()))
    mean_confidence = (
        sum(confidences) / len(confidences) if confidences else None
    )
    return text, word_count, mean_confidence


def _process_page(
    page: pymupdf.Page,
    page_number: int,
    *,
    tesseract_cmd: str | None,
    dpi: int,
    min_text_chars: int,
) -> dict[str, Any]:
    started = time.perf_counter()
    page_record: dict[str, Any] = {
        "page_number": page_number,
        "text": "",
        "extraction_method": "",
        "processing_status": "failed",
        "text_characters": 0,
        "processing_time_seconds": 0.0,
    }

    try:
        pdf_text = page.get_text("text") or ""
        if len(pdf_text.strip()) >= min_text_chars:
            page_record.update(
                {
                    "text": pdf_text,
                    "extraction_method": "pymupdf_text",
                    "processing_status": "completed",
                }
            )
        else:
            if tesseract_cmd is None:
                raise RuntimeError(
                    "Tesseract executable not found for OCR fallback"
                )
            scale = dpi / 72.0
            pixmap = page.get_pixmap(
                matrix=pymupdf.Matrix(scale, scale), alpha=False
            )
            image = Image.frombytes(
                "RGB", (pixmap.width, pixmap.height), pixmap.samples
            )
            ocr_text, word_count, mean_confidence = _ocr_page(
                image, tesseract_cmd=tesseract_cmd
            )
            page_record.update(
                {
                    "text": ocr_text,
                    "extraction_method": "tesseract_ocr",
                    "processing_status": "completed",
                    "ocr_word_count": word_count,
                    "ocr_mean_confidence": mean_confidence,
                    "ocr_dpi": dpi,
                }
            )
    except Exception as error:  # individual page failures must not stop the run
        page_record["error"] = f"{type(error).__name__}: {error}"

    page_record["text_characters"] = len(page_record["text"])
    page_record["processing_time_seconds"] = round(
        time.perf_counter() - started, 6
    )
    return page_record


def _process_document(
    document_id: str,
    pdf_path: Path,
    *,
    tesseract_cmd: str | None,
    dpi: int,
    min_text_chars: int,
) -> dict[str, Any]:
    started = time.perf_counter()
    record: dict[str, Any] = {
        "schema_version": "cmul8.ocr_baseline.v1",
        "document_id": document_id,
        "filename": pdf_path.name,
        "page_count": 0,
        "pages": [],
        "processing_status": "failed",
        "completed_page_count": 0,
        "failed_page_count": 0,
        "processing_time_seconds": 0.0,
    }

    try:
        with pymupdf.open(pdf_path) as document:
            record["page_count"] = len(document)
            for page_index in range(len(document)):
                page_record = _process_page(
                    document[page_index],
                    page_index + 1,
                    tesseract_cmd=tesseract_cmd,
                    dpi=dpi,
                    min_text_chars=min_text_chars,
                )
                record["pages"].append(page_record)
    except Exception as error:
        record["error"] = f"{type(error).__name__}: {error}"

    page_records = record["pages"]
    record["completed_page_count"] = sum(
        page["processing_status"] == "completed" for page in page_records
    )
    record["failed_page_count"] = sum(
        page["processing_status"] == "failed" for page in page_records
    )
    if record["page_count"] > 0:
        record["processing_status"] = (
            "completed"
            if record["failed_page_count"] == 0
            else "partial"
        )
    record["processing_time_seconds"] = round(time.perf_counter() - started, 6)
    return record


def _failure_records(record: dict[str, Any]) -> list[dict[str, Any]]:
    failures: list[dict[str, Any]] = []
    if record["processing_status"] == "failed" and record.get("error"):
        failures.append(
            {
                "document_id": record["document_id"],
                "filename": record["filename"],
                "scope": "document",
                "error": record["error"],
            }
        )
    for page in record["pages"]:
        if page["processing_status"] == "failed":
            failures.append(
                {
                    "document_id": record["document_id"],
                    "filename": record["filename"],
                    "scope": "page",
                    "page_number": page["page_number"],
                    "error": page.get("error", "unknown page failure"),
                }
            )
    return failures


def run_ocr_baseline(
    *,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    pdf_dir: Path = DEFAULT_PDF_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    expected_sha256: str = EXPECTED_MANIFEST_SHA256,
    tesseract_cmd: str | Path | None = None,
    dpi: int = OCR_DPI,
    min_text_chars: int = OCR_MIN_TEXT_CHARS,
) -> dict[str, Any]:
    """Process exactly the development IDs from the validated manifest."""

    if dpi <= 0:
        raise ValueError("dpi must be positive")
    if min_text_chars < 0:
        raise ValueError("min_text_chars cannot be negative")

    data: DevelopmentData = load_development_data(
        manifest_path,
        pdf_dir,
        expected_sha256=expected_sha256,
    )
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = output_dir / DEFAULT_JSONL_NAME
    failures_path = output_dir / DEFAULT_FAILURES_NAME
    summary_path = output_dir / DEFAULT_SUMMARY_NAME

    resolved_tesseract = resolve_tesseract_cmd(tesseract_cmd)
    started_at = _utc_now()
    started = time.perf_counter()
    summary: dict[str, Any] = {
        "schema_version": "cmul8.ocr_baseline.summary.v1",
        "manifest_path": str(data.manifest_path),
        "manifest_sha256": data.manifest_sha256,
        "development_id_count": len(data.document_ids),
        "test_id_count": data.test_count,
        "test_ids_processed": 0,
        "tesseract_executable": resolved_tesseract,
        "ocr_strategy": (
            "Use PyMuPDF text when stripped page text has at least "
            f"{min_text_chars} characters; otherwise render at {dpi} DPI "
            "and run Tesseract eng with --psm 3."
        ),
        "started_at_utc": started_at,
    }

    counters = {
        "attempted_documents": 0,
        "completed_documents": 0,
        "partial_documents": 0,
        "failed_documents": 0,
        "documents_with_failures": 0,
        "attempted_pages": 0,
        "completed_pages": 0,
        "failed_pages": 0,
        "pymupdf_text_pages": 0,
        "tesseract_ocr_pages": 0,
    }

    with jsonl_path.open("w", encoding="utf-8", newline="\n") as jsonl_file, failures_path.open(
        "w", encoding="utf-8", newline="\n"
    ) as failures_file:
        for index, (document_id, pdf_path) in enumerate(
            zip(data.document_ids, data.pdf_paths), start=1
        ):
            counters["attempted_documents"] += 1
            record = _process_document(
                document_id,
                pdf_path,
                tesseract_cmd=resolved_tesseract,
                dpi=dpi,
                min_text_chars=min_text_chars,
            )
            jsonl_file.write(
                json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n"
            )
            failures = _failure_records(record)
            for failure in failures:
                failures_file.write(
                    json.dumps(failure, ensure_ascii=False, sort_keys=True) + "\n"
                )

            counters["attempted_pages"] += record["page_count"]
            counters["completed_pages"] += record["completed_page_count"]
            counters["failed_pages"] += record["failed_page_count"]
            for page in record["pages"]:
                if page["extraction_method"] == "pymupdf_text":
                    counters["pymupdf_text_pages"] += 1
                elif page["extraction_method"] == "tesseract_ocr":
                    counters["tesseract_ocr_pages"] += 1

            if record["processing_status"] == "completed":
                counters["completed_documents"] += 1
            elif record["processing_status"] == "partial":
                counters["partial_documents"] += 1
                counters["documents_with_failures"] += 1
            else:
                counters["failed_documents"] += 1
                counters["documents_with_failures"] += 1

            print(
                f"[{index}/{len(data.document_ids)}] {document_id}: "
                f"{record['processing_status']}, pages={record['page_count']}"
            )

    summary.update(counters)
    summary["finished_at_utc"] = _utc_now()
    summary["total_processing_time_seconds"] = round(
        time.perf_counter() - started, 6
    )
    summary["output_jsonl"] = str(jsonl_path)
    summary["failure_log"] = str(failures_path)
    summary["summary_path"] = str(summary_path)
    with summary_path.open("w", encoding="utf-8", newline="\n") as summary_file:
        json.dump(summary, summary_file, ensure_ascii=False, indent=2, sort_keys=True)
        summary_file.write("\n")

    print("\nOCR baseline summary")
    print(f"Attempted documents: {summary['attempted_documents']}")
    print(f"Completed documents: {summary['completed_documents']}")
    print(f"Failed documents: {summary['failed_documents']}")
    print(f"Attempted pages: {summary['attempted_pages']}")
    print(f"Failed pages: {summary['failed_pages']}")
    print(f"Total processing time (seconds): {summary['total_processing_time_seconds']}")
    print(f"JSONL output: {jsonl_path}")
    print(f"Failure log: {failures_path}")
    return summary


__all__ = ["run_ocr_baseline", "resolve_tesseract_cmd"]
