from __future__ import annotations

import json
import unittest

from cmul8_invoice_ai.field_extraction import (
    TARGET_FIELDS,
    evaluate_candidates,
    normalize_amount,
    normalize_date,
    pdf_bbox_to_image_pixels,
    run_document_experiment,
)
from cmul8_invoice_ai.manifest import ManifestValidationError


def _word(text: str, x0: float, y0: float, line: int) -> dict:
    width = max(12.0, len(text) * 7.0)
    return {
        "text": text,
        "bbox_pdf": {"x0": x0, "y0": y0, "x1": x0 + width, "y1": y0 + 12.0},
        "block_number": 0,
        "line_number": line,
        "word_number": 0,
        "page_number": 1,
    }


def _synthetic_record(*, include_values: bool = True, duplicate_invoice: bool = False) -> dict:
    lines = [
        ["Invoice", "Number", "12345"],
        ["PO", "Number", "PO-99"],
        ["Invoice", "Date", "01/02/2024"],
        ["Due", "Date", "02/02/2024"],
        ["Amount", "Due", "$10.00"],
        ["Total", "Amount", "$12.00"],
        ["Total", "Tax", "$2.00"],
    ]
    words = []
    y = 40.0
    for line_number, values in enumerate(lines):
        x = 40.0
        for value in values:
            words.append(_word(value if include_values else value if line_number == 0 else "", x, y, line_number))
            x += max(45.0, len(value) * 7.0 + 8.0)
        y += 30.0
    if duplicate_invoice:
        words.extend([
            _word("Invoice", 40, 300, 20),
            _word("Number", 105, 300, 20),
            _word("99999", 170, 300, 20),
        ])
    return {
        "document_id": "dev-001",
        "filename": "dev-001.pdf",
        "page_count": 1,
        "pages": [
            {
                "page_number": 1,
                "page_width_points": 600.0,
                "page_height_points": 800.0,
                "words": words,
            }
        ],
    }


class FieldExtractionTests(unittest.TestCase):
    def test_date_and_amount_normalization(self) -> None:
        self.assertEqual(normalize_date("12/16/88"), "1988-12-16")
        self.assertEqual(normalize_date("December 16, 1988"), "1988-12-16")
        self.assertEqual(normalize_amount("$1,234.5"), "1234.50")
        self.assertEqual(normalize_amount("(€25.00)"), "-25.00")

    def test_every_target_field_is_represented(self) -> None:
        proposals, candidates = run_document_experiment("dev-001", _synthetic_record(), ["dev-001"])
        self.assertEqual(set(proposals["fields"]), set(TARGET_FIELDS))
        self.assertEqual(set(candidates["fields"]), set(TARGET_FIELDS))
        self.assertTrue(all("combined_rule_based" in value for value in candidates["fields"].values()))

    def test_missing_fields_are_abstentions(self) -> None:
        record = _synthetic_record(include_values=False)
        proposals, _ = run_document_experiment("dev-001", record, ["dev-001"])
        self.assertIn("Invoice_number", proposals["fields"])
        self.assertTrue(proposals["fields"]["due_date"]["abstained"])
        self.assertEqual(proposals["fields"]["due_date"]["proposals"], [])

    def test_multiple_candidates_are_preserved(self) -> None:
        proposals, _ = run_document_experiment(
            "dev-001", _synthetic_record(duplicate_invoice=True), ["dev-001"]
        )
        invoice_proposals = proposals["fields"]["Invoice_number"]["proposals"]
        values = {proposal["candidate_value"] for proposal in invoice_proposals}
        self.assertGreaterEqual(len(values), 2)
        self.assertTrue(all(proposal["page_number"] == 1 for proposal in invoice_proposals))

    def test_invalid_coordinates_are_skipped(self) -> None:
        self.assertIsNone(pdf_bbox_to_image_pixels(None, 600, 800))
        record = _synthetic_record()
        record["pages"][0]["words"][0]["bbox_pdf"] = {"x0": "bad"}
        proposals, _ = run_document_experiment("dev-001", record, ["dev-001"])
        self.assertEqual(proposals["processing_status"], "completed")

    def test_test_id_is_rejected(self) -> None:
        with self.assertRaises(ManifestValidationError):
            run_document_experiment("test-001", _synthetic_record(), ["dev-001"])

    def test_evaluation_distinguishes_matches_and_missing_candidates(self) -> None:
        _, candidate_record = run_document_experiment("dev-001", _synthetic_record(), ["dev-001"])
        gold = {
            "dev-001": {
                "Invoice_number": [{"raw_value": "12345", "normalized_value": "12345"}],
                "Purchase_order": [{"raw_value": "PO-99", "normalized_value": "po99"}],
            }
        }
        summary = evaluate_candidates([candidate_record], gold)
        invoice = summary["per_field"]["Invoice_number"]["methods"]["combined_rule_based"]
        self.assertGreaterEqual(invoice["exact_normalized_matches"], 1)
        self.assertIn("precision", invoice)
        self.assertIn("recall", invoice)
        self.assertIn("f1", invoice)

    def test_outputs_are_json_serializable_and_reproducible(self) -> None:
        first = run_document_experiment("dev-001", _synthetic_record(), ["dev-001"])
        second = run_document_experiment("dev-001", _synthetic_record(), ["dev-001"])
        first_json = json.dumps(first, sort_keys=True)
        second_json = json.dumps(second, sort_keys=True)
        self.assertEqual(first_json, second_json)
        json.loads(first_json)


if __name__ == "__main__":
    unittest.main()
