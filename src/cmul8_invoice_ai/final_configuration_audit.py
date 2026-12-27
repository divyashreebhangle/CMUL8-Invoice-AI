"""Read-only audit helpers for the proposed final development configuration.

This module consumes existing development-only outputs.  It never runs the
extractors and never reads outside the development IDs supplied by the frozen
manifest.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

from .coordinate_alignment import bbox_iou
from .field_extraction import POINT_TO_RENDER_PIXEL, TARGET_FIELDS, normalize_field_value
from .manifest import load_split_manifest
from .unified_evaluation import (
    LOCATION_IOU_THRESHOLD,
    _candidate_value,
    _edge_score,
    _pixel_box_to_pdf,
    evaluate_records,
    load_candidate_jsonl,
    load_development_gold,
)

AUDIT_SCHEMA_VERSION = "cmul8.final_configuration_audit.v1"
CONFIGS = ("original_final", "field_specific", "targeted_weak_fields")
FIELD_CONFIGURATION = {
    "Invoice_number": {
        "method": "targeted_ranker",
        "fallback": "abstain",
        "reason": "Best measured weak-field result; requires explicit label, same-line/right geometry, rejects date-like identifiers, and abstains on close alternatives.",
    },
    "Purchase_order": {
        "method": "targeted_ranker",
        "fallback": "abstain",
        "reason": "Best measured result, but precision remains low; retain conservative label-backed ranking and require review for ambiguous output.",
    },
    "Invoice_date": {
        "method": "field_specific",
        "fallback": "abstain",
        "reason": "Field-specific contextual policy has the best measured F1 among retained configurations without generic-date expansion.",
    },
    "due_date": {
        "method": "field_specific_conservative",
        "fallback": "abstain",
        "reason": "The targeted strict variant did not improve measured results; generic due/date evidence is not used as an automatic fallback.",
    },
    "amount_due": {
        "method": "field_specific",
        "fallback": "abstain",
        "reason": "Retain the measured field-specific policy with monetary normalization and split-currency support.",
    },
    "total_amount": {
        "method": "field_specific",
        "fallback": "abstain",
        "reason": "Retain the best measured field-specific policy; generic total candidates remain a known false-positive risk.",
    },
    "total_tax_amount": {
        "method": "field_specific",
        "fallback": "abstain",
        "reason": "Retain the best measured field-specific policy with explicit tax-label evidence.",
    },
}


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def _canonical_sha256(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _records_by_id(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(record["document_id"]): record for record in records}


def validate_development_records(
    records_by_config: dict[str, list[dict[str, Any]]],
    development_ids: Iterable[str],
    test_ids: Iterable[str],
) -> dict[str, Any]:
    expected = set(development_ids)
    test = set(test_ids)
    result: dict[str, Any] = {"expected_development_documents": len(expected), "configs": {}}
    for name, records in records_by_config.items():
        ids = [str(record.get("document_id")) for record in records]
        duplicates = sorted(item for item, count in Counter(ids).items() if count > 1)
        actual = set(ids)
        result["configs"][name] = {
            "record_count": len(records),
            "unique_document_count": len(actual),
            "missing_development_ids": sorted(expected - actual),
            "outside_development_ids": sorted(actual - expected),
            "test_id_intersection": sorted(actual & test),
            "duplicate_document_ids": duplicates,
            "valid": actual == expected and not duplicates and not (actual & test),
        }
    result["all_configs_share_identical_ids"] = all(item["valid"] for item in result["configs"].values())
    return result


def _candidate_box(candidate: dict[str, Any]) -> dict[str, float] | None:
    return _pixel_box_to_pdf(candidate)


def _candidate_items(record: dict[str, Any], field: str) -> list[dict[str, Any]]:
    payload = record.get("fields", {}).get(field, {})
    if isinstance(payload, dict) and isinstance(payload.get("candidates"), list):
        return [item for item in payload["candidates"] if isinstance(item, dict)]
    return []


def _same_candidate(left: dict[str, Any], right: dict[str, Any]) -> bool:
    if left.get("page_number") != right.get("page_number"):
        return False
    if left.get("normalized_value") != right.get("normalized_value"):
        return False
    left_box = _candidate_box(left)
    right_box = _candidate_box(right)
    if left_box is None or right_box is None:
        return left_box is None and right_box is None
    return bbox_iou(left_box, right_box) >= 0.90


def audit_candidate_duplicates(candidate_records_by_config: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for config, records in candidate_records_by_config.items():
        by_field: dict[str, Any] = {}
        for field in TARGET_FIELDS:
            duplicate_groups = 0
            duplicate_items = 0
            examples: list[dict[str, Any]] = []
            for record in records:
                candidates = _candidate_items(record, field)
                groups: list[list[dict[str, Any]]] = []
                for candidate in candidates:
                    group = next((group for group in groups if _same_candidate(group[0], candidate)), None)
                    if group is None:
                        groups.append([candidate])
                    else:
                        group.append(candidate)
                for group in groups:
                    if len(group) > 1:
                        duplicate_groups += 1
                        duplicate_items += len(group) - 1
                        if len(examples) < 3:
                            examples.append({
                                "document_id": record.get("document_id"),
                                "normalized_value": group[0].get("normalized_value"),
                                "page_number": group[0].get("page_number"),
                                "proposal_ids": [item.get("proposal_id") for item in group],
                            })
            by_field[field] = {"candidate_count": sum(len(_candidate_items(record, field)) for record in records), "duplicate_groups": duplicate_groups, "duplicate_items_beyond_first": duplicate_items, "examples": examples}
        output[config] = by_field
    return output


def _selected_field(record: dict[str, Any], field: str) -> dict[str, Any]:
    value = record.get("fields", {}).get(field, {})
    return value if isinstance(value, dict) else {}


def _selected_match(selected: dict[str, Any], gold: dict[str, Any], field: str, mode: str = "location_aware") -> bool:
    return _edge_score(selected, gold, mode, field) is not None


def _field_diagnostics(
    selected_records: list[dict[str, Any]],
    candidate_records: list[dict[str, Any]],
    gold: dict[str, dict[str, list[dict[str, Any]]]],
) -> dict[str, Any]:
    selected_by_id = _records_by_id(selected_records)
    candidate_by_id = _records_by_id(candidate_records)
    output: dict[str, Any] = {}
    for field in TARGET_FIELDS:
        candidate_generated = 0
        selected_correct = 0
        ranking_errors = 0
        never_generated = 0
        unresolved = 0
        false_positive_examples: list[dict[str, Any]] = []
        false_negative_examples: list[dict[str, Any]] = []
        wrong_field_assignments: list[dict[str, Any]] = []
        for document_id, annotations_by_field in gold.items():
            annotations = annotations_by_field.get(field, [])
            if not annotations:
                continue
            selected = _selected_field(selected_by_id[document_id], field)
            candidates = _candidate_items(candidate_by_id[document_id], field)
            selected_has_match = any(_selected_match(selected, annotation, field) for annotation in annotations)
            if selected_has_match:
                selected_correct += 1
            for annotation in annotations:
                if annotation.get("page_number") is None or not annotation.get("bbox_pdf"):
                    unresolved += 1
                text_candidates = [candidate for candidate in candidates if _candidate_value(candidate, field) == annotation.get("normalized_value")]
                if text_candidates:
                    candidate_generated += 1
                    if not selected_has_match:
                        ranking_errors += 1
                else:
                    never_generated += 1
                if not selected_has_match and len(false_negative_examples) < 8:
                    false_negative_examples.append({
                        "document_id": document_id,
                        "gold_value": annotation.get("raw_value"),
                        "gold_normalized_value": annotation.get("normalized_value"),
                        "gold_page": annotation.get("page_number"),
                        "alignment_status": annotation.get("alignment_status"),
                        "candidate_value_present": bool(text_candidates),
                        "selected_value": selected.get("value"),
                        "selected_page": selected.get("page_number"),
                    })
            if selected.get("value") is not None and not selected_has_match:
                if len(false_positive_examples) < 8:
                    false_positive_examples.append({
                        "document_id": document_id,
                        "selected_value": selected.get("value"),
                        "selected_normalized_value": selected.get("normalized_value"),
                        "selected_page": selected.get("page_number"),
                        "label_alias": (selected.get("evidence") or {}).get("label_alias"),
                        "confidence": selected.get("confidence"),
                    })
                selected_norm = selected.get("normalized_value")
                for other_field in TARGET_FIELDS:
                    if other_field == field:
                        continue
                    if any(selected_norm == item.get("normalized_value") for item in annotations_by_field.get(other_field, [])):
                        wrong_field_assignments.append({"document_id": document_id, "target_field": field, "selected_value": selected.get("value"), "matched_other_field": other_field})
        output[field] = {
            "annotation_occurrences": sum(len(items.get(field, [])) for items in gold.values()),
            "text_candidate_generated_occurrences": candidate_generated,
            "selected_location_correct_occurrences": selected_correct,
            "candidate_generated_but_not_selected_location_correct": ranking_errors,
            "no_text_candidate_generated": never_generated,
            "unresolved_annotation_occurrences": unresolved,
            "false_positive_examples": false_positive_examples,
            "false_negative_examples": false_negative_examples,
            "possible_same_value_other_field_assignments": wrong_field_assignments[:8],
            "possible_same_value_other_field_assignment_count": len(wrong_field_assignments),
        }
    return output


def audit_confidence(selected_records_by_config: dict[str, list[dict[str, Any]]], gold: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, Any]:
    bins = ((0.0, 0.6, "<0.60"), (0.6, 0.7, "0.60-0.69"), (0.7, 0.8, "0.70-0.79"), (0.8, 0.9, "0.80-0.89"), (0.9, 1.000001, "0.90-1.00"))
    output: dict[str, Any] = {}
    for config, records in selected_records_by_config.items():
        by_id = _records_by_id(records)
        config_result: dict[str, Any] = {}
        for field in TARGET_FIELDS:
            bucket_result: dict[str, Any] = {}
            selected_count = 0
            for record in records:
                selected = _selected_field(record, field)
                if selected.get("value") is None or selected.get("confidence") is None:
                    continue
                selected_count += 1
                confidence = float(selected["confidence"])
                label = next((label for low, high, label in bins if low <= confidence < high), ">1.00")
                bucket = bucket_result.setdefault(label, {"selected": 0, "location_correct": 0})
                bucket["selected"] += 1
                annotations = gold.get(record["document_id"], {}).get(field, [])
                if any(_selected_match(selected, annotation, field) for annotation in annotations):
                    bucket["location_correct"] += 1
            for item in bucket_result.values():
                item["empirical_location_accuracy"] = round(item["location_correct"] / item["selected"], 6) if item["selected"] else None
            config_result[field] = {"selected_count": selected_count, "bins": bucket_result, "confidence_is_calibrated_probability": False}
        output[config] = config_result
    return output


def run_audit(
    *,
    manifest_path: Path,
    annotations: Path,
    alignment: Path,
    output_dir: Path,
    paths: dict[str, dict[str, Path]],
) -> dict[str, Any]:
    manifest = load_split_manifest(manifest_path)
    selected_records = {name: load_candidate_jsonl(spec["fields"]) for name, spec in paths.items()}
    candidate_records = {name: load_candidate_jsonl(spec["candidates"]) for name, spec in paths.items()}
    gold = load_development_gold(annotations, alignment, manifest.development_ids)
    validation = validate_development_records(selected_records, manifest.development_ids, manifest.test_ids)
    evaluations = {name: evaluate_records(records, gold, method=None, method_label=f"{name}:selected") for name, records in selected_records.items()}
    comparison = {
        name: {field: evaluations[name]["per_field"][field]["location_aware"] for field in TARGET_FIELDS}
        for name in CONFIGS
    }
    payload = {
        "schema_version": AUDIT_SCHEMA_VERSION,
        "manifest_sha256": manifest.sha256,
        "development_documents": len(manifest.development_ids),
        "test_ids_processed": 0,
        "evaluation_rules": {"evaluator": "cmul8_invoice_ai.unified_evaluation.evaluate_records", "modes": ["text_only", "page_aware", "location_aware"], "location_iou_threshold": LOCATION_IOU_THRESHOLD, "matching": "one-to-one maximum bipartite matching", "gold_source": "development annotations and existing coordinate alignment only"},
        "input_fingerprints": {name: {kind: hashlib.sha256(path.read_bytes()).hexdigest() for kind, path in spec.items()} for name, spec in paths.items()},
        "development_record_validation": validation,
        "evaluation": evaluations,
        "location_aware_comparison": comparison,
        "candidate_duplicates": audit_candidate_duplicates(candidate_records),
        "field_diagnostics": {name: _field_diagnostics(selected_records[name], candidate_records[name], gold) for name in CONFIGS},
        "confidence_diagnostics": audit_confidence(selected_records, gold),
        "proposed_configuration": FIELD_CONFIGURATION,
        "limitations": ["Confidence values are heuristic ranking scores, not calibrated probabilities.", "Annotation absence does not prove field absence.", "Location-aware scores exclude annotations without page/valid-box evidence.", "Possible field-confusion counts are diagnostics based on equal normalized values and are not ground truth assignment labels.", "No statistical significance test or test-set evaluation was performed."],
    }
    payload["audit_content_sha256"] = _canonical_sha256(payload)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "audit_report.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload


__all__ = ["AUDIT_SCHEMA_VERSION", "CONFIGS", "FIELD_CONFIGURATION", "audit_candidate_duplicates", "audit_confidence", "run_audit", "validate_development_records"]
