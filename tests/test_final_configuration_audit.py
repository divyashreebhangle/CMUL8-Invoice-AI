from __future__ import annotations

from cmul8_invoice_ai.final_configuration_audit import FIELD_CONFIGURATION, audit_candidate_duplicates, validate_development_records


def test_proposed_configuration_covers_exactly_the_seven_fields():
    assert set(FIELD_CONFIGURATION) == {
        "Invoice_number", "Purchase_order", "Invoice_date", "due_date",
        "amount_due", "total_amount", "total_tax_amount",
    }
    assert all(item["fallback"] == "abstain" for item in FIELD_CONFIGURATION.values())
    assert FIELD_CONFIGURATION["Invoice_number"]["method"] == "targeted_ranker"
    assert FIELD_CONFIGURATION["Purchase_order"]["method"] == "targeted_ranker"
    for field in ("Invoice_date", "due_date", "amount_due", "total_amount", "total_tax_amount"):
        assert FIELD_CONFIGURATION[field]["method"].startswith("field_specific")


def test_development_record_validation_rejects_duplicates_and_test_ids():
    records = {"cfg": [{"document_id": "dev-a"}, {"document_id": "dev-b"}, {"document_id": "dev-b"}, {"document_id": "test-x"}]}
    result = validate_development_records(records, ("dev-a", "dev-b"), ("test-x",))
    assert not result["configs"]["cfg"]["valid"]
    assert result["configs"]["cfg"]["duplicate_document_ids"] == ["dev-b"]
    assert result["configs"]["cfg"]["test_id_intersection"] == ["test-x"]


def test_candidate_duplicate_audit_uses_page_value_and_overlap():
    base = {"document_id": "dev-a", "fields": {"Invoice_number": {"candidates": [
        {"proposal_id": "a", "page_number": 1, "normalized_value": "abc123", "bbox_pdf": {"x0": 10, "y0": 10, "x1": 30, "y1": 20}},
        {"proposal_id": "b", "page_number": 1, "normalized_value": "abc123", "bbox_pdf": {"x0": 10, "y0": 10, "x1": 30, "y1": 20}},
        {"proposal_id": "c", "page_number": 2, "normalized_value": "abc123", "bbox_pdf": {"x0": 10, "y0": 10, "x1": 30, "y1": 20}},
    ]}}}
    result = audit_candidate_duplicates({"cfg": [base]})
    assert result["cfg"]["Invoice_number"]["duplicate_groups"] == 1
    assert result["cfg"]["Invoice_number"]["duplicate_items_beyond_first"] == 1
