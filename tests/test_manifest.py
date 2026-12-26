from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from cmul8_invoice_ai.manifest import (
    ManifestValidationError,
    load_development_data,
    load_split_manifest,
)


class ManifestLoaderTests(unittest.TestCase):
    def make_payload(
        self,
        *,
        development_count: int = 200,
        test_count: int = 150,
        declared_development_count: int = 200,
        declared_test_count: int = 150,
    ) -> dict[str, object]:
        return {
            "total_documents": 350,
            "development_count": declared_development_count,
            "test_count": declared_test_count,
            "development_ids": [
                f"dev-{index:03d}" for index in range(development_count)
            ],
            "test_ids": [f"test-{index:03d}" for index in range(test_count)],
        }

    def write_manifest(
        self, directory: Path, payload: dict[str, object]
    ) -> tuple[Path, str]:
        path = directory / "split_manifest.json"
        content = json.dumps(payload, indent=2) + "\n"
        content_bytes = content.encode("utf-8")
        path.write_bytes(content_bytes)
        digest = hashlib.sha256(content_bytes).hexdigest()
        return path, digest

    def write_development_pdfs(self, directory: Path, count: int = 200) -> None:
        for index in range(count):
            (directory / f"dev-{index:03d}.pdf").write_bytes(b"synthetic pdf")

    def test_correct_development_id_loading(self) -> None:
        data = load_development_data()

        self.assertEqual(len(data.document_ids), 200)
        self.assertEqual(len(data.pdf_paths), 200)
        self.assertEqual(data.test_count, 150)
        self.assertTrue(all(path.is_file() for path in data.pdf_paths))

        manifest = load_split_manifest()
        self.assertTrue(set(data.document_ids).isdisjoint(manifest.test_ids))

    def test_manifest_hash_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path, _ = self.write_manifest(Path(temp), self.make_payload())

            with self.assertRaisesRegex(ManifestValidationError, "SHA-256 mismatch"):
                load_split_manifest(path, expected_sha256="0" * 64)

    def test_missing_development_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest_path, digest = self.write_manifest(root, self.make_payload())
            pdf_dir = root / "pdfs"
            pdf_dir.mkdir()
            self.write_development_pdfs(pdf_dir, count=199)

            with self.assertRaisesRegex(ManifestValidationError, "Missing 1"):
                load_development_data(
                    manifest_path, pdf_dir, expected_sha256=digest
                )

    def test_duplicate_ids(self) -> None:
        payload = self.make_payload()
        development_ids = payload["development_ids"]
        assert isinstance(development_ids, list)
        development_ids[1] = development_ids[0]

        with tempfile.TemporaryDirectory() as temp:
            path, digest = self.write_manifest(Path(temp), payload)

            with self.assertRaisesRegex(ManifestValidationError, "not unique"):
                load_split_manifest(path, expected_sha256=digest)

    def test_test_id_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path, digest = self.write_manifest(root, self.make_payload())
            manifest = load_split_manifest(path, expected_sha256=digest)

            with self.assertRaisesRegex(ManifestValidationError, "not in the development split"):
                manifest.require_development_id(manifest.test_ids[0])

    def test_incorrect_split_sizes(self) -> None:
        payload = self.make_payload(development_count=199)

        with tempfile.TemporaryDirectory() as temp:
            path, digest = self.write_manifest(Path(temp), payload)

            with self.assertRaisesRegex(ManifestValidationError, "Expected 200"):
                load_split_manifest(path, expected_sha256=digest)


if __name__ == "__main__":
    unittest.main()
