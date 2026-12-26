from __future__ import annotations

import unittest

from cmul8_invoice_ai.field_extraction_v2 import (
    _dedupe_candidates,
    _finalize_candidates,
    _find_label_anchors,
    _maximum_matching,
    _metric,
    extract_v2_field_candidates,
    run_v2_document_experiment,
)


def word(text: str, x0: float, y0: float = 40.0, line: int = 0, number: int = 0) -> dict:
    width = max(12.0, len(text) * 7.0)
    return {
        "text": text,
        "bbox_pdf": {"x0": x0, "y0": y0, "x1": x0 + width, "y1": y0 + 12.0},
        "block_number": 0,
        "line_number": line,
        "word_number": number,
        "page_number": 1,
    }


def page(words: list[dict]) -> dict:
    return {"page_number": 1, "page_width_points": 600.0, "page_height_points": 800.0, "words": words}


class FieldExtractionV2Tests(unittest.TestCase):
    def test_longest_overlapping_alias_wins(self) -> None:
        anchors = _find_label_anchors(
            "total_amount",
            page([word("Total", 40, number=0), word("Amount", 85, number=1), word("$10.00", 160, number=2)]),
        )
        self.assertEqual([anchor["alias"] for anchor in anchors], ["total amount"])

    def test_candidates_are_deduplicated_by_spatial_overlap(self) -> None:
        candidate = {
            "page_number": 1,
            "normalized_value": "12345",
            "bbox_pdf": {"x0": 10, "y0": 10, "x1": 50, "y1": 20},
            "confidence": 0.5,
            "extraction_method": "regex",
            "source_methods": ["regex"],
            "evidence": {},
        }
        duplicate = {**candidate, "confidence": 0.8, "source_methods": ["keyword_label"]}
        deduped = _dedupe_candidates([candidate, duplicate])
        self.assertEqual(len(deduped), 1)
        self.assertEqual(deduped[0]["source_methods"], ["keyword_label", "regex"])

    def test_combined_abstains_without_reliable_label(self) -> None:
        methods = extract_v2_field_candidates(
            "Invoice_number",
            [page([word("12345", 40), word("99999", 120, line=1)])],
            "dev-001",
        )
        self.assertTrue(methods["regex"])
        self.assertEqual(methods["coordinate_informed"], [])
        self.assertEqual(methods["combined_rule_based"], [])

    def test_split_currency_is_reconstructed(self) -> None:
        methods = extract_v2_field_candidates(
            "amount_due",
            [page([
                word("Amount", 40, number=0),
                word("Due", 90, number=1),
                word("$15,726", 150, number=2),
                word(".56", 205, number=3),
            ])],
            "dev-001",
        )
        values = [candidate["value"] for candidate in methods["combined_rule_based"]]
        self.assertIn("$15,726.56", values)
        self.assertNotIn(".56", values)

    def test_identifier_filter_rejects_date_like_and_unlabelled_short_values(self) -> None:
        methods = extract_v2_field_candidates(
            "Invoice_number",
            [page([word("12/16/88", 40), word("123", 120), word("12345", 180)])],
            "dev-001",
        )
        values = [candidate["value"] for candidate in methods["regex"]]
        self.assertNotIn("12/16/88", values)
        self.assertNotIn("123", values)
        self.assertIn("12345", values)

    def test_final_pixel_conversion_deduplicates_colliding_boxes(self) -> None:
        candidates = [
            {
                "page_number": 1,
                "normalized_value": "12345",
                "value": "12345",
                "bbox_pdf": {"x0": 10.01, "y0": 10.01, "x1": 20.01, "y1": 20.01},
                "confidence": 0.5,
                "source_methods": ["regex"],
                "evidence": {},
                "field_name": "Invoice_number",
            },
            {
                "page_number": 1,
                "normalized_value": "12345",
                "value": "12345",
                "bbox_pdf": {"x0": 10.02, "y0": 10.02, "x1": 20.02, "y1": 20.02},
                "confidence": 0.6,
                "source_methods": ["keyword_label"],
                "evidence": {},
                "field_name": "Invoice_number",
            },
        ]
        finalized = _finalize_candidates(candidates, {1: page([])}, "dev-001", "Invoice_number", "combined_rule_based")
        self.assertEqual(len(finalized), 1)
        self.assertEqual(finalized[0]["source_methods"], ["keyword_label", "regex"])

    def test_page_and_location_matching_are_stricter_than_text_matching(self) -> None:
        candidates = [{"normalized_value": "12345", "page_number": 2, "bbox_pdf": {"x0": 100, "y0": 100, "x1": 120, "y1": 120}}]
        gold = [{"normalized_value": "12345", "page_number": 1, "bbox_pdf": {"x0": 100, "y0": 100, "x1": 120, "y1": 120}}]
        self.assertEqual(_maximum_matching(candidates, gold, "text_only")[0], 1)
        self.assertEqual(_maximum_matching(candidates, gold, "page_aware")[0], 0)
        self.assertEqual(_maximum_matching(candidates, gold, "location_aware")[0], 0)

    def test_matching_is_one_to_one_for_repeated_gold_values(self) -> None:
        candidates = [{"normalized_value": "12345", "page_number": 1, "bbox_pdf": {"x0": 1, "y0": 1, "x1": 5, "y1": 5}}]
        gold = [
            {"normalized_value": "12345", "page_number": 1, "bbox_pdf": {"x0": 1, "y0": 1, "x1": 5, "y1": 5}},
            {"normalized_value": "12345", "page_number": 1, "bbox_pdf": {"x0": 20, "y0": 20, "x1": 25, "y1": 25}},
        ]
        matched, matched_candidates, matched_gold = _maximum_matching(candidates, gold, "text_only")
        self.assertEqual(matched, 1)
        self.assertEqual(len(matched_candidates), 1)
        self.assertEqual(len(matched_gold), 1)

    def test_metric_reports_both_coverage_denominators(self) -> None:
        records = [
            {"document_id": "dev-001", "fields": {"Invoice_number": {"combined_rule_based": [{"normalized_value": "12345", "page_number": 1, "bbox_pdf": {"x0": 1, "y0": 1, "x1": 5, "y1": 5}}]}}},
            {"document_id": "dev-002", "fields": {"Invoice_number": {"combined_rule_based": []}}},
        ]
        gold = {"dev-001": {"Invoice_number": [{"normalized_value": "12345", "page_number": 1, "bbox_pdf": {"x0": 1, "y0": 1, "x1": 5, "y1": 5}}]}, "dev-002": {"Invoice_number": []}}
        metric = _metric(records, gold, "Invoice_number", "combined_rule_based", "location_aware")
        self.assertEqual(metric["candidate_coverage_over_all_documents"], 0.5)
        self.assertEqual(metric["candidate_coverage_over_annotated_documents"], 1.0)

    def test_document_experiment_contains_all_fields(self) -> None:
        record = {"document_id": "dev-001", "filename": "dev-001.pdf", "page_count": 1, "pages": [page([word("Invoice", 40), word("Number", 90), word("12345", 160)])]}
        proposal, candidates = run_v2_document_experiment("dev-001", record, ["dev-001"])
        self.assertEqual(len(proposal["fields"]), 7)
        self.assertEqual(len(candidates["fields"]), 7)


if __name__ == "__main__":
    unittest.main()
