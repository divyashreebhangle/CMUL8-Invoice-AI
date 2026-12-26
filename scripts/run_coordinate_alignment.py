"""Run Stage 4B coordinate alignment on development annotations only."""

from __future__ import annotations

import argparse
from pathlib import Path

from cmul8_invoice_ai.coordinate_alignment import (
    DEFAULT_OUTPUT_DIR,
    DEFAULT_WORDS_PATH,
    run_coordinate_alignment,
)
from cmul8_invoice_ai.manifest import DEFAULT_MANIFEST_PATH, DEFAULT_PDF_DIR


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH)
    parser.add_argument("--pdf-dir", type=Path, default=DEFAULT_PDF_DIR)
    parser.add_argument("--words", type=Path, default=DEFAULT_WORDS_PATH)
    parser.add_argument(
        "--annotation-dir",
        type=Path,
        default=Path("dataset_reference") / "annotation",
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()
    run_coordinate_alignment(
        manifest_path=args.manifest,
        pdf_dir=args.pdf_dir,
        words_path=args.words,
        annotation_dir=args.annotation_dir,
        output_dir=args.output_dir,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
