"""Strict access to the frozen CMUL8 development/test split."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


EXPECTED_MANIFEST_SHA256 = (
    "0f8ccb41607c3ffa07d138540aaa0625870f1d28bbe86ae81e5803dceb4b11ca"
)
EXPECTED_TOTAL_DOCUMENTS = 350
EXPECTED_DEVELOPMENT_COUNT = 200
EXPECTED_TEST_COUNT = 150

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MANIFEST_PATH = PROJECT_ROOT / "artifacts" / "split_manifest.json"
DEFAULT_PDF_DIR = PROJECT_ROOT / "data" / "raw" / "labeled"


class ManifestValidationError(ValueError):
    """Raised when the frozen manifest or development data is invalid."""


@dataclass(frozen=True)
class SplitManifest:
    """Validated metadata from the frozen split manifest.

    The manifest object contains both partitions for validation purposes. Code
    that processes development data should use ``DevelopmentData`` instead;
    that object exposes only development IDs and their PDF paths.
    """

    path: Path
    sha256: str
    total_documents: int
    development_ids: tuple[str, ...]
    test_ids: tuple[str, ...]

    def require_development_id(self, document_id: str) -> None:
        """Reject an ID unless it belongs to the development partition."""

        if document_id not in self.development_ids:
            raise ManifestValidationError(
                f"Document ID {document_id!r} is not in the development split"
            )


@dataclass(frozen=True)
class DevelopmentData:
    """The only data contract exposed to development processing code."""

    manifest_path: Path
    manifest_sha256: str
    document_ids: tuple[str, ...]
    pdf_paths: tuple[Path, ...]
    test_count: int

    def require_development_id(self, document_id: str) -> None:
        """Reject a test or unknown ID from development processing."""

        if document_id not in self.document_ids:
            raise ManifestValidationError(
                f"Document ID {document_id!r} is not in the development split"
            )


def _read_and_verify_manifest(
    manifest_path: Path,
    expected_sha256: str,
) -> tuple[bytes, str]:
    try:
        content = manifest_path.read_bytes()
    except FileNotFoundError as error:
        raise ManifestValidationError(
            f"Manifest file does not exist: {manifest_path}"
        ) from error

    actual_sha256 = hashlib.sha256(content).hexdigest()
    if actual_sha256 != expected_sha256.lower():
        raise ManifestValidationError(
            "Manifest SHA-256 mismatch: "
            f"expected {expected_sha256.lower()}, got {actual_sha256}"
        )

    return content, actual_sha256


def _required_list(payload: dict[str, Any], name: str) -> list[Any]:
    value = payload.get(name)
    if not isinstance(value, list):
        raise ManifestValidationError(f"Manifest field {name!r} must be a list")
    return value


def _validated_ids(payload: dict[str, Any], name: str) -> tuple[str, ...]:
    values = _required_list(payload, name)
    if any(not isinstance(value, str) or not value for value in values):
        raise ManifestValidationError(
            f"Manifest field {name!r} must contain non-empty strings"
        )
    return tuple(values)


def _require_integer(payload: dict[str, Any], name: str, expected: int) -> None:
    value = payload.get(name)
    if value != expected or isinstance(value, bool):
        raise ManifestValidationError(
            f"Manifest field {name!r} must equal {expected}; got {value!r}"
        )


def load_split_manifest(
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    *,
    expected_sha256: str = EXPECTED_MANIFEST_SHA256,
) -> SplitManifest:
    """Verify and load the frozen manifest before exposing any IDs."""

    manifest_path = Path(manifest_path)
    content, actual_sha256 = _read_and_verify_manifest(
        manifest_path, expected_sha256
    )

    try:
        payload = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ManifestValidationError(
            f"Manifest is not valid UTF-8 JSON: {manifest_path}"
        ) from error

    if not isinstance(payload, dict):
        raise ManifestValidationError("Manifest root must be a JSON object")

    _require_integer(payload, "total_documents", EXPECTED_TOTAL_DOCUMENTS)
    _require_integer(payload, "development_count", EXPECTED_DEVELOPMENT_COUNT)
    _require_integer(payload, "test_count", EXPECTED_TEST_COUNT)

    development_ids = _validated_ids(payload, "development_ids")
    test_ids = _validated_ids(payload, "test_ids")

    if len(development_ids) != EXPECTED_DEVELOPMENT_COUNT:
        raise ManifestValidationError(
            f"Expected {EXPECTED_DEVELOPMENT_COUNT} development IDs; "
            f"got {len(development_ids)}"
        )
    if len(test_ids) != EXPECTED_TEST_COUNT:
        raise ManifestValidationError(
            f"Expected {EXPECTED_TEST_COUNT} test IDs; got {len(test_ids)}"
        )

    development_set = set(development_ids)
    test_set = set(test_ids)
    if len(development_set) != len(development_ids):
        raise ManifestValidationError("Development IDs are not unique")
    if len(test_set) != len(test_ids):
        raise ManifestValidationError("Test IDs are not unique")
    overlap = development_set & test_set
    if overlap:
        raise ManifestValidationError(
            f"Development/test split overlap detected ({len(overlap)} IDs)"
        )
    if len(development_set | test_set) != EXPECTED_TOTAL_DOCUMENTS:
        raise ManifestValidationError(
            "Development/test ID union does not contain exactly "
            f"{EXPECTED_TOTAL_DOCUMENTS} documents"
        )

    return SplitManifest(
        path=manifest_path,
        sha256=actual_sha256,
        total_documents=EXPECTED_TOTAL_DOCUMENTS,
        development_ids=development_ids,
        test_ids=test_ids,
    )


def resolve_development_pdfs(
    manifest: SplitManifest,
    pdf_dir: Path = DEFAULT_PDF_DIR,
) -> tuple[Path, ...]:
    """Return paths for development IDs, failing if any PDF is unavailable."""

    pdf_dir = Path(pdf_dir)
    paths = tuple(pdf_dir / f"{document_id}.pdf" for document_id in manifest.development_ids)
    missing = tuple(path for path in paths if not path.is_file())
    if missing:
        preview = ", ".join(path.name for path in missing[:5])
        suffix = "" if len(missing) <= 5 else ", ..."
        raise ManifestValidationError(
            f"Missing {len(missing)} development PDF(s): {preview}{suffix}"
        )
    return paths


def load_development_data(
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    pdf_dir: Path = DEFAULT_PDF_DIR,
    *,
    expected_sha256: str = EXPECTED_MANIFEST_SHA256,
) -> DevelopmentData:
    """Load only the validated development IDs and their local PDF paths."""

    manifest = load_split_manifest(
        manifest_path, expected_sha256=expected_sha256
    )
    pdf_paths = resolve_development_pdfs(manifest, pdf_dir)
    return DevelopmentData(
        manifest_path=manifest.path,
        manifest_sha256=manifest.sha256,
        document_ids=manifest.development_ids,
        pdf_paths=pdf_paths,
        test_count=len(manifest.test_ids),
    )
