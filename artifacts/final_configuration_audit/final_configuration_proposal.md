# Final development configuration proposal

Status: proposed, not locked. This report uses only the 200 development
documents, their development annotations, existing alignment output, and the
existing v1/v2/final development outputs. No frozen-test evaluation was run.

## Common comparison rules

All three configurations were re-evaluated with
`cmul8_invoice_ai.unified_evaluation.evaluate_records` and the same gold
loader. The evaluator uses text-only, page-aware, and location-aware modes,
one-to-one maximum bipartite matching, and a PDF-coordinate IoU threshold of
0.10 for location-aware matches. Page/location modes exclude unresolved gold
occurrences from the scorable false-negative denominator and report that count
separately. Candidate coverage is candidate-producing documents divided by
all 200 development documents. Missing annotations are not treated as proof
that a field is absent.

The three compared inputs are:

| Configuration | Existing input |
|---|---|
| original_final | `artifacts/final_extraction_development/development_fields.jsonl` |
| field_specific | `artifacts/field_extraction_experiments/field_specific/development_fields.jsonl` |
| targeted_weak_fields | `artifacts/field_extraction_experiments/optimized_weak_fields/development_fields.jsonl` |

All three contain exactly the same 200 development IDs, with no test-ID
intersection or duplicate document IDs.

## Location-aware development results

| Field | Original F1 / P / R / coverage | Field-specific F1 / P / R / coverage | Targeted F1 / P / R / coverage |
|---|---:|---:|---:|
| Invoice_number | 0.151 / 0.186 / 0.127 / 0.595 | 0.163 / 0.168 / 0.158 / 0.815 | **0.401 / 0.439 / 0.370 / 0.755** |
| Purchase_order | 0.034 / 0.077 / 0.022 / 0.075 | 0.034 / 0.077 / 0.022 / 0.075 | **0.145 / 0.109 / 0.217 / 0.470** |
| Invoice_date | 0.409 / 0.865 / 0.268 / 0.315 | **0.521 / 0.711 / 0.411 / 0.540** | **0.521 / 0.711 / 0.411 / 0.540** |
| due_date | 0.435 / 1.000 / 0.278 / 0.030 | **0.435 / 1.000 / 0.278 / 0.030** | **0.435 / 1.000 / 0.278 / 0.030** |
| amount_due | **0.425 / 0.774 / 0.293 / 0.165** | **0.425 / 0.774 / 0.293 / 0.165** | **0.425 / 0.774 / 0.293 / 0.165** |
| total_amount | 0.076 / 0.192 / 0.047 / 0.135 | **0.226 / 0.247 / 0.208 / 0.460** | **0.226 / 0.247 / 0.208 / 0.460** |
| total_tax_amount | 0.157 / 0.364 / 0.100 / 0.055 | **0.351 / 0.382 / 0.325 / 0.170** | **0.351 / 0.382 / 0.325 / 0.170** |

The targeted configuration is the recommended proposal because it retains the
field-specific policy on the four stable fields and improves both weak
identifier fields under the identical evaluator. It is not locked until the
user approves it.

## Proposed field policies

| Field | Primary policy | Fallback | Decision |
|---|---|---|---|
| Invoice_number | Targeted label/spatial ranker | Abstain | Use; best measured F1, but still 78 FP and 104 FN at location-aware level. |
| Purchase_order | Targeted label/spatial ranker | Abstain | Use provisionally; F1 improves, but precision is only 0.109 and requires review. |
| Invoice_date | Field-specific contextual policy | Abstain | Retain; best measured F1. |
| due_date | Conservative field-specific policy | Abstain | Retain; targeted/generic alternatives did not improve F1. |
| amount_due | Field-specific monetary policy | Abstain | Retain; measured precision is relatively strong. |
| total_amount | Field-specific contextual monetary policy | Abstain | Retain; generic total evidence remains a known false-positive risk. |
| total_tax_amount | Field-specific explicit tax-label policy | Abstain | Retain; candidate coverage remains limited. |

All policies preserve alternatives for review and abstain when the top score is
below threshold or the top alternatives are too close. They do not use the
eight human-review decisions as training data; those decisions remain
diagnostic/regression evidence only.

## Audit findings and risks

- The selected field outputs contain one selected value or an explicit
  abstention per field, so selection itself is not duplicated.
- The retained candidate JSONL files do contain repeated same-page,
  same-normalized-value, overlapping proposals from different source methods.
  The audit counted these as candidate duplicate groups: original 634 groups
  (657 extra items), field-specific 1,810 groups (5,830 extra items), and
  targeted 1,451 groups (5,570 extra items). The unified selected-output
  metrics do not count these ranked alternatives as predictions, but they are a
  review/noise risk and should be collapsed before any proposal export.
- Targeted Invoice_number has 66 annotation occurrences for which the value
  was generated but the selected location was not correct, versus 64 with no
  text candidate generated. Targeted Purchase_order has 12 generated-but-not-
  selected cases versus 33 with no text candidate. These counts distinguish
  ranking/selection errors from candidate-generation gaps; unresolved page or
  box annotations are retained as an uncertainty category.
- Confidence is not calibrated probability. In the targeted output, 151
  Invoice_number and 94 Purchase_order values were selected, all in the
  0.90–1.00 heuristic score bin, with empirical location accuracy of 0.404 and
  0.106 respectively. This is confidence saturation, not evidence of high
  reliability. Purchase_order especially needs human review or a stricter
  abstention threshold before production use.
- Representative weak-field failures include invoice identifiers selected as
  `12/16/`, `000`, `1986`, `01I4096`, and `576---`; purchase-order values such
  as `P0.`, `31`, `21688`, and `346--A1` were selected despite incorrect gold
  occurrences. OCR character confusion and label proximity remain unresolved.
- Equal normalized values across different fields are only a diagnostic for
  possible field confusion, not proof of an incorrect assignment.
- The eight human-review decisions are preserved and counted, but are not a
  representative sample and do not justify a learned calibration model.

## Reproduction

```powershell
uv run python scripts/audit_final_configuration.py
uv run pytest -q
```

The audit writes `audit_report.json` in this directory. Running the command
does not run extraction, access test data, or modify the existing experiment
outputs.
