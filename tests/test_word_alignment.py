from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import pymupdf

from cmul8_invoice_ai.coordinate_alignment import (
    _align_field,
    bbox_iou,
    combine_words_for_bbox,
    parse_image_dims,
    transform_bbox_to_pdf,
    union_bboxes,
)
from cmul8_invoice_ai.manifest import ManifestValidationError, load_split_manifest
from cmul8_invoice_ai.coordinate_alignment import load_word_records
from cmul8_invoice_ai.word_extraction import extract_document_words


class WordExtractionAndAlignmentTests(unittest.TestCase):
    def test_parse_image_dims(self) -> None:
        self.assertEqual(parse_image_dims("[2100, 1600, 1]"), (2100, 1600, 1))
        self.assertEqual(parse_image_dims([100, 200]), (100, 200, None))

    def test_coordinate_conversion_uses_actual_dimensions(self) -> None:
        transformed = transform_bbox_to_pdf(
            {"xmin": 100, "ymin": 50, "xmax": 300, "ymax": 150},
            image_height_pixels=1000,
            image_width_pixels=2000,
            page_width_points=600,
            page_height_points=800,
        )
        self.assertEqual(transformed, {"x0": 30.0, "y0": 40.0, "x1": 90.0, "y1": 120.0})

    def test_iou_and_multiple_word_union(self) -> None:
        first = {"x0": 0.0, "y0": 0.0, "x1": 10.0, "y1": 10.0}
        second = {"x0": 5.0, "y0": 0.0, "x1": 15.0, "y1": 10.0}
        self.assertAlmostEqual(bbox_iou(first, second), 1 / 3, places=5)
        words = [
            {"text": "TOTAL", "bbox_pdf": {"x0": 1, "y0": 1, "x1": 4, "y1": 4}},
            {"text": "DUE", "bbox_pdf": {"x0": 5, "y0": 1, "x1": 9, "y1": 4}},
        ]
        selected, combined = combine_words_for_bbox(
            words, {"x0": 0, "y0": 0, "x1": 10, "y1": 5}
        )
        self.assertEqual([word["text"] for word in selected], ["TOTAL", "DUE"])
        self.assertEqual(combined, {"x0": 1, "y0": 1, "x1": 9, "y1": 4})
        self.assertEqual(union_bboxes([]), None)

    def test_alignment_preserves_candidates_when_page_is_ambiguous(self) -> None:
        field = {
            "key": {"tag": "TOTAL", "bbox": {"xmin": 0, "ymin": 0, "xmax": 10, "ymax": 10}},
            "value": {
                "label": "total_amount",
                "tag": "100.00",
                "bbox": {"xmin": 20, "ymin": 20, "xmax": 80, "ymax": 40},
            },
        }
        page_records = [
            {
                "page_number": 1,
                "page_width_points": 200,
                "page_height_points": 100,
                "words": [
                    {"text": "100", "bbox_pdf": {"x0": 20, "y0": 20, "x1": 50, "y1": 40}},
                    {"text": ".00", "bbox_pdf": {"x0": 50, "y0": 20, "x1": 80, "y1": 40}},
                ],
            },
            {
                "page_number": 2,
                "page_width_points": 200,
                "page_height_points": 100,
                "words": [
                    {"text": "100", "bbox_pdf": {"x0": 20, "y0": 20, "x1": 50, "y1": 40}},
                    {"text": ".00", "bbox_pdf": {"x0": 50, "y0": 20, "x1": 80, "y1": 40}},
                ],
            },
        ]
        aligned = _align_field(
            field,
            image_height=100,
            image_width=200,
            page_records=page_records,
        )
        self.assertEqual(aligned["candidate_pages"], [1, 2])
        self.assertEqual(aligned["page_mapping_status"], "text_match_multiple_pages")
        self.assertIsNone(aligned["inferred_page_number"])
        self.assertEqual(aligned["page_evaluations"][0]["matched_word_count"], 2)
        self.assertEqual(aligned["page_evaluations"][0]["iou"], 1.0)

    def test_text_and_geometry_agree(self) -> None:
        field = {
            "key": {"tag": "TOTAL", "bbox": {"xmin": 0, "ymin": 0, "xmax": 10, "ymax": 10}},
            "value": {
                "label": "total_amount",
                "tag": "$100.00",
                "bbox": {"xmin": 20, "ymin": 20, "xmax": 80, "ymax": 40},
            },
        }
        aligned = _align_field(
            field,
            image_height=100,
            image_width=200,
            page_records=[
                {
                    "page_number": 1,
                    "page_width_points": 200,
                    "page_height_points": 100,
                    "words": [
                        {"text": "$100.00", "bbox_pdf": {"x0": 20, "y0": 20, "x1": 80, "y1": 40}}
                    ],
                }
            ],
        )
        self.assertEqual(aligned["page_mapping_status"], "text_and_geometry_agree")
        self.assertEqual(aligned["inferred_page_number"], 1)
        self.assertEqual(aligned["value_text_match_pages"], [1])

    def test_multiple_text_matches_use_unique_key_and_geometry(self) -> None:
        field = {
            "key": {"tag": "TOTAL", "bbox": {"xmin": 0, "ymin": 0, "xmax": 60, "ymax": 20}},
            "value": {
                "label": "total_amount",
                "tag": "100.00",
                "bbox": {"xmin": 20, "ymin": 20, "xmax": 80, "ymax": 40},
            },
        }
        page_records = []
        for page_number in (1, 2):
            words = [{"text": "100.00", "bbox_pdf": {"x0": 20, "y0": 20, "x1": 80 if page_number == 1 else 60, "y1": 40}}]
            if page_number == 1:
                words.append({"text": "TOTAL", "bbox_pdf": {"x0": 0, "y0": 0, "x1": 60, "y1": 20}})
            page_records.append(
                {
                    "page_number": page_number,
                    "page_width_points": 200,
                    "page_height_points": 100,
                    "words": words,
                }
            )
        aligned = _align_field(
            field,
            image_height=100,
            image_width=200,
            page_records=page_records,
        )
        self.assertEqual(aligned["value_text_match_pages"], [1, 2])
        self.assertEqual(aligned["key_text_match_pages"], [1])
        self.assertEqual(aligned["page_mapping_status"], "text_and_geometry_agree")
        self.assertEqual(aligned["inferred_page_number"], 1)

    def test_text_geometry_conflict_does_not_assign_page(self) -> None:
        field = {
            "key": {"tag": "TOTAL", "bbox": {"xmin": 0, "ymin": 0, "xmax": 10, "ymax": 10}},
            "value": {
                "label": "total_amount",
                "tag": "TARGET",
                "bbox": {"xmin": 20, "ymin": 20, "xmax": 80, "ymax": 40},
            },
        }
        aligned = _align_field(
            field,
            image_height=100,
            image_width=200,
            page_records=[
                {
                    "page_number": 1,
                    "page_width_points": 200,
                    "page_height_points": 100,
                    "words": [{"text": "TARGET", "bbox_pdf": {"x0": 30, "y0": 20, "x1": 60, "y1": 40}}],
                },
                {
                    "page_number": 2,
                    "page_width_points": 200,
                    "page_height_points": 100,
                    "words": [{"text": "OTHER", "bbox_pdf": {"x0": 20, "y0": 20, "x1": 80, "y1": 40}}],
                },
            ],
        )
        self.assertEqual(aligned["page_mapping_status"], "text_geometry_conflict")
        self.assertIsNone(aligned["inferred_page_number"])
        self.assertEqual(aligned["value_text_match_pages"], [1])
        self.assertEqual(aligned["geometric_best_page"], 2)

    def test_single_text_match_without_geometric_agreement_is_ambiguous(self) -> None:
        field = {
            "key": {"tag": "TOTAL", "bbox": {"xmin": 0, "ymin": 0, "xmax": 10, "ymax": 10}},
            "value": {
                "label": "total_amount",
                "tag": "Target-Value",
                "bbox": {"xmin": 20, "ymin": 20, "xmax": 80, "ymax": 40},
            },
        }
        aligned = _align_field(
            field,
            image_height=100,
            image_width=200,
            page_records=[
                {
                    "page_number": 1,
                    "page_width_points": 200,
                    "page_height_points": 100,
                    "words": [{"text": "target value", "bbox_pdf": {"x0": 20, "y0": 20, "x1": 50, "y1": 40}}],
                },
                {
                    "page_number": 2,
                    "page_width_points": 200,
                    "page_height_points": 100,
                    "words": [{"text": "OTHER", "bbox_pdf": {"x0": 20, "y0": 20, "x1": 51, "y1": 40}}],
                },
            ],
        )
        self.assertEqual(aligned["value_text_match_pages"], [1])
        self.assertEqual(aligned["page_mapping_status"], "text_geometry_ambiguous")
        self.assertIsNone(aligned["inferred_page_number"])

    def test_no_dimension_candidate_status(self) -> None:
        field = {
            "key": {"tag": "TOTAL", "bbox": {"xmin": 0, "ymin": 0, "xmax": 10, "ymax": 10}},
            "value": {
                "label": "total_amount",
                "tag": "100",
                "bbox": {"xmin": 20, "ymin": 20, "xmax": 80, "ymax": 40},
            },
        }
        aligned = _align_field(
            field,
            image_height=100,
            image_width=200,
            page_records=[
                {
                    "page_number": 1,
                    "page_width_points": 300,
                    "page_height_points": 100,
                    "words": [{"text": "100", "bbox_pdf": {"x0": 20, "y0": 20, "x1": 80, "y1": 40}}],
                }
            ],
        )
        self.assertEqual(aligned["candidate_pages"], [])
        self.assertEqual(aligned["page_mapping_status"], "no_dimension_match")
        self.assertIsNone(aligned["inferred_page_number"])

    def test_no_text_unique_and_multiple_candidates(self) -> None:
        field = {
            "key": {"tag": "TOTAL", "bbox": {"xmin": 0, "ymin": 0, "xmax": 10, "ymax": 10}},
            "value": {
                "label": "total_amount",
                "tag": "ABSENT",
                "bbox": {"xmin": 20, "ymin": 20, "xmax": 80, "ymax": 40},
            },
        }
        one_page = [{"page_number": 1, "page_width_points": 200, "page_height_points": 100, "words": [{"text": "OTHER", "bbox_pdf": {"x0": 20, "y0": 20, "x1": 80, "y1": 40}}]}]
        unique = _align_field(field, image_height=100, image_width=200, page_records=one_page)
        self.assertEqual(unique["page_mapping_status"], "geometry_only_unique_page")
        self.assertEqual(unique["inferred_page_number"], 1)
        multiple = _align_field(field, image_height=100, image_width=200, page_records=one_page + [{"page_number": 2, "page_width_points": 200, "page_height_points": 100, "words": [{"text": "OTHER", "bbox_pdf": {"x0": 20, "y0": 20, "x1": 80, "y1": 40}}]}])
        self.assertEqual(multiple["page_mapping_status"], "no_text_or_geometry_evidence")
        self.assertIsNone(multiple["inferred_page_number"])

    def test_ffcy_invoice_number_does_not_infer_page_two(self) -> None:
        root = Path.cwd()
        document_id = "ffcy0002"
        manifest = load_split_manifest()
        self.assertIn(document_id, manifest.development_ids)
        annotation = json.loads(
            (root / "dataset_reference" / "annotation" / f"{document_id}.json").read_text(encoding="utf-8")
        )
        field = next(
            field for field in annotation["Fields"]
            if field.get("value", {}).get("label") == "Invoice_number"
            and field.get("value", {}).get("tag") == "17795"
        )
        record = extract_document_words(
            document_id,
            root / "data" / "raw" / "labeled" / f"{document_id}.pdf",
        )
        aligned = _align_field(
            field,
            image_height=2100,
            image_width=1600,
            page_records=record["pages"],
        )
        self.assertEqual(aligned["page_mapping_status"], "text_geometry_conflict")
        self.assertIsNone(aligned["inferred_page_number"])
        self.assertIn(1, aligned["value_text_match_pages"])
        self.assertNotIn(2, aligned["value_text_match_pages"])

    def test_word_extraction_uses_one_based_page_numbers(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            pdf_path = Path(temp) / "synthetic.pdf"
            document = pymupdf.open()
            for number in (1, 2):
                page = document.new_page()
                page.insert_text((72, 72), f"Synthetic page {number}")
            document.save(pdf_path)
            document.close()

            record = extract_document_words("dev-synthetic", pdf_path)

            self.assertEqual(record["processing_status"], "completed")
            self.assertEqual([page["page_number"] for page in record["pages"]], [1, 2])
            self.assertTrue(
                all(
                    word["page_number"] == page["page_number"]
                    for page in record["pages"]
                    for word in page["words"]
                )
            )
            self.assertTrue(
                all(
                    {"block_number", "line_number", "word_number"}.issubset(word)
                    for page in record["pages"]
                    for word in page["words"]
                )
            )

    def test_word_output_rejects_test_id(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "words.jsonl"
            path.write_text(
                json.dumps({"document_id": "test-001"}) + "\n", encoding="utf-8"
            )
            with self.assertRaisesRegex(ManifestValidationError, "non-development"):
                load_word_records(path, ["dev-001"])


if __name__ == "__main__":
    unittest.main()
