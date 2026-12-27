"""Audit proposed final configurations using existing development outputs only."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from cmul8_invoice_ai.final_configuration_audit import CONFIGS, run_audit
from cmul8_invoice_ai.manifest import DEFAULT_MANIFEST_PATH

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH)
    parser.add_argument("--annotations", type=Path, default=PROJECT_ROOT / "dataset_reference/annotation")
    parser.add_argument("--alignment", type=Path, default=PROJECT_ROOT / "artifacts/coordinate_alignment/development_alignment.jsonl")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "artifacts/final_configuration_audit")
    args = parser.parse_args()
    root = PROJECT_ROOT
    paths = {
        "original_final": {"fields": root / "artifacts/final_extraction_development/development_fields.jsonl", "candidates": root / "artifacts/final_extraction_development/development_candidates.jsonl"},
        "field_specific": {"fields": root / "artifacts/field_extraction_experiments/field_specific/development_fields.jsonl", "candidates": root / "artifacts/field_extraction_experiments/field_specific/development_candidates.jsonl"},
        "targeted_weak_fields": {"fields": root / "artifacts/field_extraction_experiments/optimized_weak_fields/development_fields.jsonl", "candidates": root / "artifacts/field_extraction_experiments/optimized_weak_fields/development_candidates.jsonl"},
    }
    report = run_audit(manifest_path=args.manifest, annotations=args.annotations, alignment=args.alignment, output_dir=args.output_dir, paths=paths)
    print(f"Audit report: {args.output_dir / 'audit_report.json'}")
    print(f"Manifest SHA-256: {report['manifest_sha256']}")
    print(f"Development documents: {report['development_documents']}")
    print("Test IDs processed: 0")
    print(f"Identical development IDs: {report['development_record_validation']['all_configs_share_identical_ids']}")
    for field in report["proposed_configuration"]:
        scores = {name: report["location_aware_comparison"][name][field]["f1"] for name in CONFIGS}
        print(f"{field}: " + ", ".join(f"{name} F1={score:.3f}" for name, score in scores.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
