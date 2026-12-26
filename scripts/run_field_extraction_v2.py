"""Run conservative Stage 4C v2 development-only field extraction."""

from __future__ import annotations

from cmul8_invoice_ai.field_extraction_v2 import run_field_extraction_v2


def main() -> int:
    summary = run_field_extraction_v2()
    print("\nStage 4C v2 field extraction summary")
    print(f"Development documents: {summary['development_documents_completed']}/{summary['development_documents_attempted']}")
    print(f"Development pages processed: {summary['development_pages_processed']}")
    print(f"Failed documents: {summary['failed_documents']}")
    print(f"Test IDs processed: {summary['test_ids_processed']}")
    print(f"Runtime seconds: {summary['total_processing_time_seconds']}")
    print(f"Evaluation summary: {summary['proposal_output'].replace('development_proposals.jsonl', 'evaluation_summary.json')}")
    print(f"V1/V2 comparison: {summary['comparison_output']}")
    return 0 if summary["failed_documents"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
