# CMUL8 — Invoice Understanding and Extraction

## Project Overview
This project explores a local invoice understanding and information extraction pipeline using the INV-CDIP labelled invoice dataset.

## Dataset
- Total documents: 350
- Development split: 200 documents
- Test split: 150 documents
- Split method: Stratified random sampling
- Random seed: 42
- Manifest: `artifacts/split_manifest.json`

## Selected Fields
1. Invoice number
2. Purchase order
3. Invoice date
4. Due date
5. Amount due
6. Total amount
7. Total tax

## Environment
- Python 3.12
- Dependency management: uv
- PDF processing: PyMuPDF and pypdf
- Image processing: Pillow
- OCR engine: Tesseract OCR 5.4.0.20240606 (UB Mannheim Windows package)
- Python OCR wrapper: pytesseract 0.3.13

### Windows OCR setup

Tesseract is a native executable; `pytesseract` is the Python wrapper and does
not include the OCR engine. The recommended Windows distribution for this
project is the 64-bit UB Mannheim installer. Upstream Tesseract documentation
links to UB Mannheim because there is no current official upstream Windows
installer.

For PowerShell, the reproducible installation route is:

```powershell
winget install --exact --id UB-Mannheim.TesseractOCR --source winget
```

Accept the package and source agreements when prompted, then open a new
PowerShell window. The default executable location is:
`C:\Program Files\Tesseract-OCR\tesseract.exe`.

Verify the native installation:

```powershell
tesseract --version
tesseract --list-langs
```

The baseline requires the `eng` language pack. The verified installation also
contains `osd` for orientation and script detection. If PowerShell reports
that `tesseract` is not recognized, use the full executable path or add
`C:\Program Files\Tesseract-OCR` to the user PATH, then reopen PowerShell.
The following PowerShell snippet adds that directory to the user PATH without
duplicating it:

```powershell
$tesseractDir = 'C:\Program Files\Tesseract-OCR'
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if ([string]::IsNullOrWhiteSpace($userPath)) {
    $userPath = $tesseractDir
} elseif (($userPath -split ';') -notcontains $tesseractDir) {
    $userPath = $userPath.TrimEnd(';') + ';' + $tesseractDir
}
[Environment]::SetEnvironmentVariable('Path', $userPath, 'User')
```

Close and reopen PowerShell after changing PATH.

The Python wrapper is pinned in `pyproject.toml` and `uv.lock`:

```powershell
uv sync --locked
```

If `uv` is not on PATH, the project installation used
`$env:USERPROFILE\.local\bin\uv.exe`.

References:

- Tesseract Windows installation: https://tesseract-ocr.github.io/tessdoc/Installation.html
- UB Mannheim Windows builds: https://github.com/UB-Mannheim/tesseract/wiki
- Python wrapper: https://pypi.org/project/pytesseract/

Milestone 1 verification used only a temporary synthetic invoice-like PNG;
no dataset PDF or test document was processed.

## Setup
Run `uv sync --locked` to install dependencies.

## Manifest-controlled development data

All development processing must load data through
`cmul8_invoice_ai.manifest.load_development_data`. The loader:

1. Verifies the exact SHA-256 of `artifacts/split_manifest.json` before parsing
   its JSON.
2. Requires exactly 350 total IDs, with 200 development IDs and 150 test IDs.
3. Checks uniqueness, disjointness, and the 350-ID union.
4. Returns only development IDs and their local PDF paths.
5. Fails if any development PDF is missing.

The test partition is available only for split validation and is never returned
by the development data loader. Test IDs are explicitly rejected by the
development ID guard.

Run the validation command from PowerShell:

```powershell
uv run python scripts/validate_development_data.py
```

Expected validation output includes:

```text
Manifest SHA-256: 0f8ccb41607c3ffa07d138540aaa0625870f1d28bbe86ae81e5803dceb4b11ca
Development IDs: 200
Development PDFs available: 200/200
Test IDs in development set: 0
Test IDs excluded: 150
Validation: PASSED
```

Run the automated loader tests with:

```powershell
uv run python -m unittest discover -s tests -v
```

The tests use temporary synthetic manifests and placeholder files for failure
cases. They do not inspect annotation values or run OCR.

## OCR baseline

Run the development-only OCR baseline with:

```powershell
uv run python scripts/run_ocr_baseline.py
```

The script always loads IDs through the frozen manifest loader and processes
only the 200 development PDFs. It processes every page and writes:

- `artifacts/ocr_baseline/development_ocr.jsonl` — one structured record per
  development document, including page count, page-level text, extraction
  method, page status, and processing timings.
- `artifacts/ocr_baseline/failures.jsonl` — document/page failures; an empty
  file means no failures were recorded.
- `artifacts/ocr_baseline/run_summary.json` — manifest hash, counts, method
  totals, Tesseract path, strategy, and total runtime.

Baseline strategy: use PyMuPDF text when a page has at least 20 stripped text
characters. Otherwise render that page at 200 DPI and run Tesseract `eng` with
`--psm 3`. A page-level failure is recorded and does not stop later documents.

Actual development run:

- Documents attempted/completed: 200/200
- Pages attempted/completed: 330/330
- Document failures: 0
- Page failures: 0
- PyMuPDF text pages: 330
- Tesseract fallback pages: 0
- Total processing time: 5.611727 seconds
- Test IDs processed: 0

The Tesseract fallback is covered by a synthetic image-only PDF test. The real
development run did not need fallback OCR because all 330 pages had sufficient
embedded PDF text. No test PDF or annotation was opened.

## Stage 4A/4B: word extraction and coordinate alignment

Run page-aware word extraction first:

```powershell
uv run python scripts/run_word_extraction.py
```

Then run development-only annotation alignment:

```powershell
uv run python scripts/run_coordinate_alignment.py
```

Stage 4A writes:

- `artifacts/word_extraction/development_words.jsonl`
- `artifacts/word_extraction/failures.jsonl`
- `artifacts/word_extraction/run_summary.json`

Each page uses one-based page numbering and records page dimensions in PDF
points. Each word preserves raw text, PDF-point coordinates, source coordinate
space, block number, line number, word number, and page number. PyMuPDF words
use `get_text("words")`. Image-only pages use Tesseract `image_to_data`; raw
rendered-image pixel boxes and transformed PDF-point boxes are both retained.

Stage 4B writes:

- `artifacts/coordinate_alignment/development_alignment.jsonl`
- `artifacts/coordinate_alignment/failures.jsonl`
- `artifacts/coordinate_alignment/alignment_summary.json`

Annotation `image_dims` is parsed as `[height, width, channels]`. Scale factors
are calculated independently from each actual PDF page width and height. The
original annotation pixel box, transformed PDF box, candidate page numbers,
matched words, combined word box, and IoU are retained separately.

Actual development results:

- Word extraction: 200 documents, 330 pages, 72,432 words, zero failures.
- Word methods: 330 PyMuPDF pages, 0 Tesseract fallback pages.
- Coordinate alignment: 200 documents, 727 field occurrences, zero failures.
- All 727 fields had at least one page whose dimensions matched `image_dims`.
- 587 fields had only page 1 as a dimension candidate.
- The revised evidence-based page-mapping status counts are:
  `text_and_geometry_agree` = 519, `geometry_only_unique_page` = 106,
  `text_match_multiple_pages` = 55, `text_geometry_ambiguous` = 17,
  `text_geometry_conflict` = 16, and `no_text_or_geometry_evidence` = 14.
- All 727 occurrences remain represented. Inferred page numbers are null for
  conflicts and unresolved ambiguities; they are not ground-truth labels.

The annotation files contain no page numbers. Page 1 is strongly supported by
the image-dimension correspondence, but repeated page layouts and repeated
values make page association uncertain for some multi-page documents. The
revised policy normalizes annotation and word text case-insensitively and
alphanumerically, evaluates every dimension-compatible page, and combines text
match evidence with IoU geometry. A page is assigned only when the evidence
agrees or when a single compatible page is available without a text match.
Conflicting or ambiguous records retain all candidate evidence and do not
receive a silent page assignment.

The previous audit identified 15 highest-IoU/text conflicts and 10 cases with
no convincing text match. After the revised policy, all 15 conflicts are
`text_geometry_conflict` with no inferred page. Nine of the ten no-match cases
are `no_text_or_geometry_evidence`; `syng0129 / amount_due / 0` is now also
retained unassigned as a conflict because exact short-token matching found the
value on a page different from the geometric winner. The regression
`ffcy0002 / Invoice_number / 17795` is therefore not assigned to page 2.

Alignment quality is geometric IoU against combined PyMuPDF word boxes, not
field extraction accuracy. Mean best IoU by field remains: `Invoice_number` 0.601837,
`Purchase_order` 0.522313, `Invoice_date` 0.614102, `due_date` 0.619298,
`amount_due` 0.493332, `total_amount` 0.539169, and `total_tax_amount` 0.514226.
No final seven-field extraction engine has been implemented; Stage 4C
experiments are documented below.

## Stage 4C: development field extraction experiments

Run the development-only field experiments with:

```powershell
uv run python scripts/run_field_extraction.py
```

The run uses the existing manifest-controlled development loader and the
existing word-extraction JSONL. It does not read test PDFs, test annotations,
or test predictions. Candidate generation is annotation-independent; the
development annotations are loaded only by the evaluation step.
The coordinate-informed method uses the existing word-level PDF-point boxes
and the Stage 4 coordinate convention. The annotation-derived alignment JSONL
is not consumed for proposal generation, because doing so would leak
evaluation annotations into extraction.

The modular methods are:

- `keyword_label`: field-specific labels and reasonable synonyms, including a
  limited visual-OCR correction for common label substitutions.
- `nearby_spatial`: regex candidates near a matched label on the same line or
  nearby in page coordinates.
- `regex`: field-specific date, currency, and identifier patterns.
- `coordinate_informed`: candidate ranking using word boxes, label distance,
  same-line evidence, and right-of-label geometry.
- `combined_rule_based`: deduplicated candidates with provenance and combined
  evidence scores; multiple candidates are retained when evidence is not
  decisive.

Dates are normalized to ISO `YYYY-MM-DD` when parseable. Monetary values are
normalized to a two-decimal decimal string. Other values use case-insensitive
alphanumeric normalization. Missing or unsupported fields are represented as
abstentions rather than fabricated values.

Stage 4C outputs are written only under `artifacts/field_extraction/`:

- `development_proposals.jsonl` — combined proposals with unique IDs,
  one-based pages, 144-DPI rendered-page pixel boxes, dimensions, method,
  confidence, and evidence.
- `candidate_results.jsonl` — candidate-level results for every method and
  target field.
- `evaluation_summary.json` — development-only per-field and per-method
  coverage, exact normalized matches, incorrect candidates, missing candidates,
  precision, recall, and F1.
- `run_config.json` — method versions, aliases, normalization rules, input
  paths, and manifest hash.
- `failures.jsonl` — per-document failures; the completed run has no failures.

The combined-rule development results from the recorded run were:

| Field | Annotated docs | Occurrences | Candidate docs | Exact matches | Incorrect | Missing | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `Invoice_number` | 191 | 191 | 200 | 132 | 640 | 59 | 0.170984 | 0.691099 | 0.274143 |
| `Purchase_order` | 55 | 55 | 200 | 21 | 809 | 34 | 0.025301 | 0.381818 | 0.047458 |
| `Invoice_date` | 194 | 195 | 154 | 124 | 121 | 71 | 0.506122 | 0.635897 | 0.563636 |
| `due_date` | 26 | 26 | 139 | 16 | 260 | 10 | 0.057971 | 0.615385 | 0.105960 |
| `amount_due` | 91 | 91 | 200 | 30 | 834 | 61 | 0.034722 | 0.329670 | 0.062827 |
| `total_amount` | 125 | 125 | 199 | 39 | 686 | 86 | 0.053793 | 0.312000 | 0.091765 |
| `total_tax_amount` | 44 | 44 | 200 | 27 | 855 | 17 | 0.030612 | 0.613636 | 0.058315 |

These metrics are candidate/text-experiment metrics, not final production
accuracy. Candidate coverage measures whether a document produced at least one
candidate; exact matching is a normalized candidate-to-annotation comparison.
The high false-candidate counts show that further field-specific ranking,
layout handling, and human review are required before final extraction or test
evaluation.

## Stage 4C v2: conservative development-only extraction

Run v2 separately from v1 with:

```powershell
uv run python scripts/run_field_extraction_v2.py
```

V2 preserves all v1 source files and artifacts and writes only to
`artifacts/field_extraction_v2/`. It removes generic standalone aliases,
prefers the longest non-overlapping compound label, deduplicates candidates
within methods and after pixel conversion, reconstructs adjacent split currency
tokens, rejects date-like identifiers and unsupported plain-integer amounts,
and abstains from combined extraction when no reliable label is present.

V2 reports three evaluation modes:

- `text_only`: exact field-normalized value equality.
- `page_aware`: exact value plus agreement with the inferred development
  annotation page from the existing Stage 4B alignment output.
- `location_aware`: page-aware matching plus value-box IoU of at least 0.10.

Page and location modes are conservative: annotations whose page cannot be
inferred remain unresolved and are reported separately. Missing annotations do
not prove that a field is absent.

V2 combined text-only comparison with v1:

| Field | V1 F1 | V2 F1 | Delta | V1 candidates | V2 candidates |
|---|---:|---:|---:|---:|---:|
| `Invoice_number` | 0.274143 | 0.230366 | -0.043777 | 772 | 955 |
| `Purchase_order` | 0.047458 | 0.076800 | +0.029342 | 830 | 570 |
| `Invoice_date` | 0.563636 | 0.389222 | -0.174414 | 245 | 139 |
| `due_date` | 0.105960 | 0.204082 | +0.098122 | 276 | 23 |
| `amount_due` | 0.062827 | 0.265233 | +0.202406 | 864 | 188 |
| `total_amount` | 0.091765 | 0.117647 | +0.025882 | 725 | 130 |
| `total_tax_amount` | 0.058315 | 0.086957 | +0.028642 | 882 | 71 |

V2 improved text-only F1 for five fields and reduced candidate volume for six
fields, but reduced Invoice_number and Invoice_date F1 because the conservative
label-first policy lowers recall. These are development experiment results,
not evidence of final extraction quality.

V2 outputs:

- `artifacts/field_extraction_v2/development_proposals.jsonl`
- `artifacts/field_extraction_v2/candidate_results.jsonl`
- `artifacts/field_extraction_v2/evaluation_summary.json`
- `artifacts/field_extraction_v2/comparison_v1_v2.json`
- `artifacts/field_extraction_v2/run_config.json`
- `artifacts/field_extraction_v2/failures.jsonl`

## Project Structure
- `artifacts/` — dataset metadata, split manifest and analysis reports
- `data/raw/labeled/` — locally downloaded PDFs (not committed)
- `dataset_reference/` — reference dataset repository (not committed)
- `scripts/` — data preparation and analysis scripts
- `src/` — reusable project code
- `tests/` — manifest-loader tests

## Split Policy
The development and test partitions are frozen in the split manifest. Development experiments must use only the 200 development IDs. The 150 test documents must remain untouched until final evaluation.

The split was stratified by page-count group and first-page text density. Near-duplicate candidates were reviewed separately; no confirmed duplicate documents were identified.

## Dataset Source
Salesforce INV-CDIP:
https://github.com/salesforce/inv-cdip

Raw invoice PDFs are not included in this repository.
