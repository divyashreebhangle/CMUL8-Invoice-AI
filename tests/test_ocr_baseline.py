from __future__ import annotations

import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageFont

from cmul8_invoice_ai.manifest import ManifestValidationError
from cmul8_invoice_ai.ocr_baseline import run_ocr_baseline


class OcrBaselineTests(unittest.TestCase):
    def write_manifest(self, directory: Path) -> tuple[Path, str, list[str], list[str]]:
        development_ids = [f"dev-{index:03d}" for index in range(200)]
        test_ids = [f"test-{index:03d}" for index in range(150)]
        payload = {
            "total_documents": 350,
            "development_count": 200,
            "test_count": 150,
            "development_ids": development_ids,
            "test_ids": test_ids,
        }
        content = (json.dumps(payload, indent=2) + "\n").encode("utf-8")
        path = directory / "split_manifest.json"
        path.write_bytes(content)
        return path, hashlib.sha256(content).hexdigest(), development_ids, test_ids

    def write_pdf(self, path: Path, page_count: int = 1) -> None:
        document = pymupdf.open()
        for page_number in range(page_count):
            page = document.new_page()
            page.insert_text(
                (72, 72),
                f"Synthetic development document page {page_number + 1}",
            )
        document.save(path)
        document.close()

    def write_image_only_pdf(self, path: Path) -> None:
        image = Image.new("RGB", (1600, 350), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 56)
        draw.text((80, 90), "SYNTHETIC OCR FALLBACK", fill="black", font=font)
        image_bytes = io.BytesIO()
        image.save(image_bytes, format="JPEG", quality=95)
        image_document = pymupdf.open()
        page = image_document.new_page(width=800, height=175)
        page.insert_image(page.rect, stream=image_bytes.getvalue())
        image_document.save(path)
        image_document.close()

    def write_development_pdfs(
        self, directory: Path, development_ids: list[str], *, invalid_index: int | None = None
    ) -> None:
        for index, document_id in enumerate(development_ids):
            path = directory / f"{document_id}.pdf"
            if index == invalid_index:
                path.write_bytes(b"not a PDF")
            else:
                self.write_pdf(path, page_count=2 if index == 0 else 1)

    def test_all_development_documents_and_pages_are_represented(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest, digest, development_ids, test_ids = self.write_manifest(root)
            pdf_dir = root / "pdfs"
            pdf_dir.mkdir()
            self.write_development_pdfs(pdf_dir, development_ids)
            output_dir = root / "output"

            summary = run_ocr_baseline(
                manifest_path=manifest,
                pdf_dir=pdf_dir,
                output_dir=output_dir,
                expected_sha256=digest,
            )

            self.assertEqual(summary["attempted_documents"], 200)
            self.assertEqual(summary["completed_documents"], 200)
            self.assertEqual(summary["attempted_pages"], 201)
            self.assertEqual(summary["completed_pages"], 201)
            self.assertEqual(summary["failed_pages"], 0)
            self.assertEqual(summary["test_ids_processed"], 0)

            records = [
                json.loads(line)
                for line in (output_dir / "development_ocr.jsonl").read_text().splitlines()
            ]
            self.assertEqual(len(records), 200)
            self.assertEqual(
                {record["document_id"] for record in records}, set(development_ids)
            )
            self.assertTrue(
                {record["document_id"] for record in records}.isdisjoint(test_ids)
            )
            self.assertEqual(
                sum(len(record["pages"]) for record in records), 201
            )
            for record in records:
                self.assertIn("filename", record)
                self.assertIn("page_count", record)
                self.assertIn("processing_status", record)
                for page in record["pages"]:
                    self.assertIn("page_number", page)
                    self.assertIn("text", page)
                    self.assertIn("extraction_method", page)
                    self.assertIn("processing_status", page)

    def test_document_failure_is_logged_and_processing_continues(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest, digest, development_ids, _ = self.write_manifest(root)
            pdf_dir = root / "pdfs"
            pdf_dir.mkdir()
            self.write_development_pdfs(
                pdf_dir, development_ids, invalid_index=37
            )
            output_dir = root / "output"

            summary = run_ocr_baseline(
                manifest_path=manifest,
                pdf_dir=pdf_dir,
                output_dir=output_dir,
                expected_sha256=digest,
            )

            self.assertEqual(summary["attempted_documents"], 200)
            self.assertEqual(summary["completed_documents"], 199)
            self.assertEqual(summary["failed_documents"], 1)
            self.assertEqual(summary["documents_with_failures"], 1)
            failures = (output_dir / "failures.jsonl").read_text().splitlines()
            self.assertEqual(len(failures), 1)
            self.assertIn(development_ids[37], failures[0])

    def test_test_ids_cannot_enter_the_pipeline(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest, digest, development_ids, test_ids = self.write_manifest(root)
            pdf_dir = root / "pdfs"
            pdf_dir.mkdir()
            self.write_development_pdfs(pdf_dir, development_ids)
            (pdf_dir / f"{test_ids[0]}.pdf").write_bytes(b"synthetic test file")

            summary = run_ocr_baseline(
                manifest_path=manifest,
                pdf_dir=pdf_dir,
                output_dir=root / "output",
                expected_sha256=digest,
            )

            self.assertEqual(summary["test_ids_processed"], 0)
            output = (root / "output" / "development_ocr.jsonl").read_text()
            self.assertNotIn(test_ids[0], output)

    def test_image_only_page_uses_tesseract_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest, digest, development_ids, _ = self.write_manifest(root)
            pdf_dir = root / "pdfs"
            pdf_dir.mkdir()
            for document_id in development_ids:
                self.write_pdf(pdf_dir / f"{document_id}.pdf")
            self.write_image_only_pdf(pdf_dir / f"{development_ids[0]}.pdf")

            summary = run_ocr_baseline(
                manifest_path=manifest,
                pdf_dir=pdf_dir,
                output_dir=root / "output",
                expected_sha256=digest,
            )

            self.assertEqual(summary["tesseract_ocr_pages"], 1)
            records = [
                json.loads(line)
                for line in (root / "output" / "development_ocr.jsonl")
                .read_text()
                .splitlines()
            ]
            first_page = records[0]["pages"][0]
            self.assertEqual(first_page["extraction_method"], "tesseract_ocr")
            self.assertIn("SYNTHETIC", first_page["text"].upper())

    def test_manifest_failure_stops_before_processing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest, _, development_ids, _ = self.write_manifest(root)
            pdf_dir = root / "pdfs"
            pdf_dir.mkdir()
            self.write_development_pdfs(pdf_dir, development_ids)

            with self.assertRaises(ManifestValidationError):
                run_ocr_baseline(
                    manifest_path=manifest,
                    pdf_dir=pdf_dir,
                    output_dir=root / "output",
                    expected_sha256="0" * 64,
                )


if __name__ == "__main__":
    unittest.main()
