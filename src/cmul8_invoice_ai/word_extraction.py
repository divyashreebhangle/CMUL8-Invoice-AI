"""Page-aware word extraction for the manifest-controlled development split."""

from __future__ import annotations

import json
import os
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
    load_development_data,
)
from .ocr_baseline import resolve_tesseract_cmd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "artifacts" / "word_extraction"
DEFAULT_WORDS_NAME = "development_words.jsonl"
DEFAULT_FAILURES_NAME = "failures.jsonl"
DEFAULT_SUMMARY_NAME = "run_summary.json"
OCR_MIN_TEXT_CHARS = 20
OCR_DPI = 200


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _pdf_bbox(x0: float, y0: float, x1: float, y1: float) -> dict[str, float]:
    return {
        "x0": round(float(x0), 6),
        "y0": round(float(y0), 6),
        "x1": round(float(x1), 6),
        "y1": round(float(y1), 6),
    }


def _pymupdf_words(page: pymupdf.Page, page_number: int) -> list[dict[str, Any]]:
    words: list[dict[str, Any]] = []
    for raw in page.get_text("words"):
        x0, y0, x1, y1, text, block_number, line_number, word_number = raw[:8]
        words.append(
            {
                "text": str(text),
                "bbox_pdf": _pdf_bbox(x0, y0, x1, y1),
                "bbox_source": _pdf_bbox(x0, y0, x1, y1),
                "source_coordinate_space": "pdf_points",
                "block_number": int(block_number),
                "line_number": int(line_number),
                "word_number": int(word_number),
                "page_number": page_number,
            }
        )
    return words


def _tesseract_words(
    page: pymupdf.Page,
    page_number: int,
    *,
    tesseract_cmd: str,
    dpi: int,
) -> tuple[list[dict[str, Any]], str, dict[str, int]]:
    scale = dpi / 72.0
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    image = Image.frombytes(
        "RGB", (pixmap.width, pixmap.height), pixmap.samples
    )
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    data = pytesseract.image_to_data(
        image,
        lang="eng",
        config="--psm 3",
        output_type=Output.DICT,
    )
    words: list[dict[str, Any]] = []
    lines: dict[tuple[int, int, int], list[str]] = defaultdict(list)
    for index, raw_text in enumerate(data.get("text", [])):
        text = str(raw_text).strip()
        if not text:
            continue
        left = float(data["left"][index])
        top = float(data["top"][index])
        width = float(data["width"][index])
        height = float(data["height"][index])
        source_bbox = _pdf_bbox(left, top, left + width, top + height)
        pdf_bbox = _pdf_bbox(
            left * page.rect.width / pixmap.width,
            top * page.rect.height / pixmap.height,
            (left + width) * page.rect.width / pixmap.width,
            (top + height) * page.rect.height / pixmap.height,
        )
        block_number = int(data["block_num"][index])
        line_number = int(data["line_num"][index])
        word_number = int(data["word_num"][index])
        words.append(
            {
                "text": text,
                "bbox_pdf": pdf_bbox,
                "bbox_source": source_bbox,
                "source_coordinate_space": "rendered_image_pixels",
                "block_number": block_number,
                "line_number": line_number,
                "word_number": word_number,
                "page_number": page_number,
                "ocr_confidence": float(data["conf"][index]),
                "ocr_dpi": dpi,
                "rendered_image_width_pixels": pixmap.width,
                "rendered_image_height_pixels": pixmap.height,
            }
        )
        lines[(block_number, line_number, word_number)].append(text)

    page_text = "\n".join(
        " ".join(words_for_line)
        for _, words_for_line in sorted(lines.items())
    )
    return words, page_text, {
        "rendered_image_width_pixels": pixmap.width,
        "rendered_image_height_pixels": pixmap.height,
    }


def extract_document_words(
    document_id: str,
    pdf_path: Path,
    *,
    tesseract_cmd: str | Path | None = None,
    dpi: int = OCR_DPI,
    min_text_chars: int = OCR_MIN_TEXT_CHARS,
) -> dict[str, Any]:
    """Extract words from every page of one development PDF."""

    started = time.perf_counter()
    resolved_tesseract = resolve_tesseract_cmd(tesseract_cmd)
    record: dict[str, Any] = {
        "schema_version": "cmul8.word_extraction.v1",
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
                page_number = page_index + 1
                page_started = time.perf_counter()
                page_record: dict[str, Any] = {
                    "page_number": page_number,
                    "page_width_points": round(float(document[page_index].rect.width), 6),
                    "page_height_points": round(float(document[page_index].rect.height), 6),
                    "text": "",
                    "words": [],
                    "word_count": 0,
                    "extraction_method": "",
                    "processing_status": "failed",
                    "processing_time_seconds": 0.0,
                }
                try:
                    page = document[page_index]
                    pdf_text = page.get_text("text") or ""
                    pdf_words = _pymupdf_words(page, page_number)
                    if pdf_words and len(pdf_text.strip()) >= min_text_chars:
                        page_record.update(
                            {
                                "text": pdf_text,
                                "words": pdf_words,
                                "word_count": len(pdf_words),
                                "extraction_method": "pymupdf_words",
                                "processing_status": "completed",
                            }
                        )
                    else:
                        if resolved_tesseract is None:
                            raise RuntimeError(
                                "Tesseract executable not found for word fallback"
                            )
                        ocr_words, ocr_text, render_dims = _tesseract_words(
                            page,
                            page_number,
                            tesseract_cmd=resolved_tesseract,
                            dpi=dpi,
                        )
                        page_record.update(
                            {
                                "text": ocr_text,
                                "words": ocr_words,
                                "word_count": len(ocr_words),
                                "extraction_method": "tesseract_words",
                                "processing_status": "completed",
                                "ocr_dpi": dpi,
                                **render_dims,
                            }
                        )
                except Exception as error:  # continue to the next page
                    page_record["error"] = f"{type(error).__name__}: {error}"
                page_record["processing_time_seconds"] = round(
                    time.perf_counter() - page_started, 6
                )
                record["pages"].append(page_record)
    except Exception as error:
        record["error"] = f"{type(error).__name__}: {error}"

    record["completed_page_count"] = sum(
        page["processing_status"] == "completed" for page in record["pages"]
    )
    record["failed_page_count"] = sum(
        page["processing_status"] == "failed" for page in record["pages"]
    )
    if record["page_count"] > 0:
        record["processing_status"] = (
            "completed" if record["failed_page_count"] == 0 else "partial"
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


def run_word_extraction(
    *,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    pdf_dir: Path = DEFAULT_PDF_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    expected_sha256: str = EXPECTED_MANIFEST_SHA256,
    tesseract_cmd: str | Path | None = None,
    dpi: int = OCR_DPI,
    min_text_chars: int = OCR_MIN_TEXT_CHARS,
) -> dict[str, Any]:
    """Extract words for exactly the validated development split."""

    data: DevelopmentData = load_development_data(
        manifest_path, pdf_dir, expected_sha256=expected_sha256
    )
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    words_path = output_dir / DEFAULT_WORDS_NAME
    failures_path = output_dir / DEFAULT_FAILURES_NAME
    summary_path = output_dir / DEFAULT_SUMMARY_NAME
    started = time.perf_counter()
    summary: dict[str, Any] = {
        "schema_version": "cmul8.word_extraction.summary.v1",
        "manifest_path": str(data.manifest_path),
        "manifest_sha256": data.manifest_sha256,
        "development_id_count": len(data.document_ids),
        "test_id_count": data.test_count,
        "test_ids_processed": 0,
        "extraction_strategy": (
            "Use PyMuPDF get_text('words') when page text has at least "
            f"{min_text_chars} characters; otherwise render at {dpi} DPI "
            "and use Tesseract image_to_data."
        ),
        "started_at_utc": _utc_now(),
    }
    counters = {
        "attempted_documents": 0,
        "completed_documents": 0,
        "partial_documents": 0,
        "failed_documents": 0,
        "attempted_pages": 0,
        "completed_pages": 0,
        "failed_pages": 0,
        "pymupdf_words_pages": 0,
        "tesseract_words_pages": 0,
        "total_words": 0,
    }

    with words_path.open("w", encoding="utf-8", newline="\n") as words_file, failures_path.open(
        "w", encoding="utf-8", newline="\n"
    ) as failures_file:
        for index, (document_id, pdf_path) in enumerate(
            zip(data.document_ids, data.pdf_paths), start=1
        ):
            counters["attempted_documents"] += 1
            record = extract_document_words(
                document_id,
                pdf_path,
                tesseract_cmd=tesseract_cmd,
                dpi=dpi,
                min_text_chars=min_text_chars,
            )
            words_file.write(
                json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n"
            )
            for failure in _failure_records(record):
                failures_file.write(
                    json.dumps(failure, ensure_ascii=False, sort_keys=True) + "\n"
                )
            counters["attempted_pages"] += record["page_count"]
            counters["completed_pages"] += record["completed_page_count"]
            counters["failed_pages"] += record["failed_page_count"]
            counters["total_words"] += sum(
                page["word_count"] for page in record["pages"]
            )
            for page in record["pages"]:
                if page["extraction_method"] == "pymupdf_words":
                    counters["pymupdf_words_pages"] += 1
                elif page["extraction_method"] == "tesseract_words":
                    counters["tesseract_words_pages"] += 1
            if record["processing_status"] == "completed":
                counters["completed_documents"] += 1
            elif record["processing_status"] == "partial":
                counters["partial_documents"] += 1
            else:
                counters["failed_documents"] += 1
            print(
                f"[{index}/{len(data.document_ids)}] {document_id}: "
                f"{record['processing_status']}, pages={record['page_count']}, "
                f"words={sum(page['word_count'] for page in record['pages'])}"
            )

    summary.update(counters)
    summary["finished_at_utc"] = _utc_now()
    summary["total_processing_time_seconds"] = round(
        time.perf_counter() - started, 6
    )
    summary["output_jsonl"] = str(words_path)
    summary["failure_log"] = str(failures_path)
    summary["summary_path"] = str(summary_path)
    with summary_path.open("w", encoding="utf-8", newline="\n") as file:
        json.dump(summary, file, ensure_ascii=False, indent=2, sort_keys=True)
        file.write("\n")
    print("\nWord extraction summary")
    for key in (
        "attempted_documents",
        "completed_documents",
        "failed_documents",
        "attempted_pages",
        "completed_pages",
        "failed_pages",
        "pymupdf_words_pages",
        "tesseract_words_pages",
        "total_words",
        "total_processing_time_seconds",
    ):
        print(f"{key}: {summary[key]}")
    print(f"JSONL output: {words_path}")
    print(f"Failure log: {failures_path}")
    return summary


__all__ = ["extract_document_words", "run_word_extraction"]
