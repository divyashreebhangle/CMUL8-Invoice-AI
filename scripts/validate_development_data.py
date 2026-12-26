"""Validate the frozen manifest and local development PDFs."""

from __future__ import annotations

import argparse
from pathlib import Path

from cmul8_invoice_ai.manifest import (
    DEFAULT_MANIFEST_PATH,
    DEFAULT_PDF_DIR,
    ManifestValidationError,
    load_development_data,
    load_split_manifest,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate the frozen CMUL8 development split and PDFs."
    )
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH)
    parser.add_argument("--pdf-dir", type=Path, default=DEFAULT_PDF_DIR)
    args = parser.parse_args()

    try:
        manifest = load_split_manifest(args.manifest)
        data = load_development_data(args.manifest, args.pdf_dir)
        test_ids_in_development = set(manifest.test_ids) & set(data.document_ids)
    except ManifestValidationError as error:
        print(f"Validation: FAILED\nReason: {error}")
        return 1

    print("CMUL8 development data validation")
    print(f"Manifest: {manifest.path}")
    print(f"Manifest SHA-256: {manifest.sha256}")
    print(f"Development IDs: {len(data.document_ids)}")
    print(f"Development PDFs available: {len(data.pdf_paths)}/{len(data.document_ids)}")
    print(f"Test IDs in development set: {len(test_ids_in_development)}")
    print(f"Test IDs excluded: {len(manifest.test_ids)}")
    print("Validation: PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
