"""Run the OCR baseline on the frozen 200-document development split."""

from __future__ import annotations

import argparse
from pathlib import Path

from cmul8_invoice_ai.manifest import DEFAULT_MANIFEST_PATH, DEFAULT_PDF_DIR
from cmul8_invoice_ai.ocr_baseline import DEFAULT_OUTPUT_DIR, run_ocr_baseline


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run manifest-controlled OCR on development PDFs only."
    )
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH)
    parser.add_argument("--pdf-dir", type=Path, default=DEFAULT_PDF_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--dpi", type=int, default=200)
    parser.add_argument("--min-text-chars", type=int, default=20)
    parser.add_argument("--tesseract-cmd", type=Path, default=None)
    args = parser.parse_args()

    run_ocr_baseline(
        manifest_path=args.manifest,
        pdf_dir=args.pdf_dir,
        output_dir=args.output_dir,
        dpi=args.dpi,
        min_text_chars=args.min_text_chars,
        tesseract_cmd=args.tesseract_cmd,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
