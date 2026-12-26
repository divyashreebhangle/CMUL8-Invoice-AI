# Project Process Log

## 2026-12-22 — Day 1

### Milestone 1: Environment Setup — Completed

- Verified Python 3.12.10.
- Verified Git installation.
- Installed uv 0.14.0 and configured PATH.
- Initialized the project using `uv init --python 3.12`.
- Generated the initial `uv.lock`.
- Created the initial project structure.

### Milestone 2: Dataset Discovery and Validation — Completed

- Identified the official Salesforce INV-CDIP dataset.
- Cloned the repository into `dataset_reference/`.
- Confirmed 350 labelled annotation JSON files.
- Confirmed 350 labelled document IDs.
- Verified that all labelled IDs have corresponding annotation files.
- Confirmed zero duplicate document IDs.
- Inspected the annotation JSON structure, including field labels, values and bounding boxes.

### Milestone 3: Field Selection — Completed

Selected all seven available fields:

| Field | Annotated documents |
|---|---:|
| Invoice number | 337 |
| Purchase order | 85 |
| Invoice date | 343 |
| Due date | 55 |
| Amount due | 147 |
| Total amount | 223 |
| Total tax amount | 73 |

- Created `artifacts/chosen_fields.json`.
- Selection rationale: evaluate both high-coverage and low-coverage fields.

### Current Decisions

- Use the 350 labelled documents.
- Keep invoice scans out of the public repository unless redistribution is permitted.
- Target a 200-document development split and 150-document test split.
- Proposed random seed: 42.
- No extraction experiments have been performed.

### Next Milestone

Investigate duplicate and near-duplicate documents, finalize the split methodology, generate and validate the frozen manifest.

### Time Tracking

Actual working duration: To be recorded at the end of the session.

### Milestone 4: Dataset Access and PDF Verification — Partially Completed

- Investigated the official INV-CDIP download script.
- Identified that its download URL is a placeholder.
- Identified that its PDF conversion processes only the first page.
- Confirmed that the UCSF Industry Documents Library provides original PDF downloads.
- Successfully downloaded sample invoice `lkxd0060.pdf`.
- Copied the sample into `data/raw/labeled/`.
- Verified the PDF signature (`%PDF-1.3`).
- Installed `pypdf` 7.4.2 using uv.
- Successfully read the PDF using Python.
- Confirmed that the sample contains one page and is not encrypted.

### Technical Decisions

- Do not rely on the original repository downloader.
- Preserve original PDF files.
- Build a custom downloader with explicit success and failure logging.
- Support all pages rather than only the first page.

### Pending
- Verify automated access to the remaining labelled documents.
- Investigate duplicate and near-duplicate invoices.
- Complete and freeze the 200/150 split.


### Milestone 4: Dataset Acquisition — Completed

- Verified all 350 labelled document IDs.
- Confirmed all IDs are unique and eight characters long.
- Investigated the public UCSF AWS dataset.
- Verified the PDF download URL using a sample invoice.
- Created scripts/download_labeled_pdfs.py.
- Implemented retry handling and PDF validation.
- Successfully downloaded or verified all 350 labelled PDFs.
- Newly downloaded: 345.
- Previously downloaded and verified: 5.
- Failed downloads: 0.
- Confirmed that all 350 PDFs are present.
- Confirmed support for multi-page PDFs.
- Saved download results in artifacts/download_log.csv.

### Technical Decisions

- Use the public UCSF AWS dataset for PDF acquisition.
- Preserve original PDF files locally.
- Keep raw invoice documents out of the public Git repository.
- Use PDF-based duplicate detection before freezing the split.


### Milestone 5: Duplicate and Near-Duplicate Investigation — Completed

- Checked SHA-256 hashes for all 350 PDFs: 350 unique files.
- Compared normalized extracted-text fingerprints: 350 unique fingerprints.
- Compared text-shingle similarity across 61,075 document pairs.
- Identified 6 candidate pairs at a similarity threshold of 0.35.
- Visually reviewed the first pages of all 7 candidate documents.
- The candidates share recurring vendor layouts but contain different invoice details.
- No confirmed duplicate groups were identified.
- Decision: retain all 350 documents as separate records for split creation.
- No annotation values were used during duplicate investigation.


## Milestone 6 — Development/Test Split Frozen

Date: 26 December 2026

- Created and committed the frozen 350-document split.
- Development partition: 200 documents.
- Test partition: 150 documents.
- Split strategy: proportional stratified random allocation using page-count group and first-page text density.
- Random seed: 42.
- No annotation values were used to create the split.
- Near-duplicate candidates were investigated before splitting; no confirmed duplicate documents were identified.
- Verified that no PDF files were included in the Git commit.
- Verified that the Git working tree was clean after the commit.

Frozen split commit:
3b01c6463fb0bdd409df67f90b07a3e90af81104

Manifest SHA-256:
0f8ccb41607c3ffa07d138540aaa0625870f1d28bbe86ae81e5803dceb4b11ca

Decision: The split manifest is frozen. It must not be regenerated or modified. All development experiments must use only development IDs. Test annotations must remain untouched until final evaluation.

## Milestone 7 — OCR Environment Preparation

Date: 26 December 2026

### Installation

- Confirmed that no Tesseract executable was available before setup.
- Confirmed that the official Tesseract documentation directs Windows users to
  the UB Mannheim Windows builds; current upstream documentation does not
  provide a current official Windows installer.
- Installed the 64-bit UB Mannheim package from the Windows Package Manager:
  `UB-Mannheim.TesseractOCR`, package version `5.4.0.20240606`.
- Installed the Python wrapper with the existing project dependency manager:
  `pytesseract==0.3.13` using uv `0.14.0`.
- Preserved the existing dependencies and regenerated the lockfile only through
  uv's dependency update. `uv lock --check` must remain clean after this change.

### Verified software

| Component | Version or result |
|---|---|
| Python | 3.12.10 |
| uv | 0.14.0 |
| Tesseract OCR | 5.4.0.20240606 |
| Leptonica | 1.84.1 |
| pytesseract | 0.3.13 |
| Pillow | 13.0.0 |
| PyMuPDF | 2.3 |
| pypdf | 7.4.2 |
| Tesseract language packs | `eng`, `osd` |

### Synthetic verification

- Created an invoice-like image only in a temporary directory, with synthetic
  text and no dataset content.
- `pytesseract.image_to_string` returned the expected sample text.
- `pytesseract.image_to_data` returned seven non-empty word records, each with
  left, top, width, height, and confidence values.
- Smoke test result: passed.
- No OCR was run on development or test invoices during this milestone.

### Windows user instructions

In a new PowerShell window, install Tesseract with:

```powershell
winget install --exact --id UB-Mannheim.TesseractOCR --source winget
```

Accept the prompts, then verify with `tesseract --version` and
`tesseract --list-langs`. If the command is not recognized, use
`C:\Program Files\Tesseract-OCR\tesseract.exe` directly or add
`C:\Program Files\Tesseract-OCR` to the user PATH and reopen PowerShell.
For a PowerShell-only PATH update, use:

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

The project wrapper is installed reproducibly with:

```powershell
uv sync --locked
```

If uv is not on PATH, use
`$env:USERPROFILE\.local\bin\uv.exe sync --locked`.

No dataset annotations were opened and no split files were changed.

## Milestone 8 — Strict Development Data Loader

Date: 26 December 2026

### Implementation

- Added `src/cmul8_invoice_ai/manifest.py` as the reusable manifest-controlled
  data loader.
- The loader hashes the manifest bytes and rejects a SHA-256 mismatch before
  parsing JSON or exposing IDs.
- It enforces the frozen 350-document structure: exactly 200 development IDs
  and 150 test IDs.
- It validates uniqueness within each partition, no cross-partition overlap,
  and a 350-ID union.
- `load_development_data` returns only development IDs and development PDF
  paths. It rejects missing development PDFs and has an explicit guard against
  test IDs.
- Added `scripts/validate_development_data.py` for concise command-line
  validation.
- Added six standard-library `unittest` cases covering correct loading, hash
  mismatch, missing development PDF, duplicate IDs, test-ID rejection, and
  incorrect split sizes.
- Synthetic test manifests and placeholder files are used for failure cases;
  no annotation values are inspected.

### Validation results

Commands run:

```powershell
uv run python -m unittest discover -s tests -v
uv run python scripts/validate_development_data.py
```

Results:

- Automated tests: 6 passed.
- Manifest SHA-256:
  `0f8ccb41607c3ffa07d138540aaa0625870f1d28bbe86ae81e5803dceb4b11ca`.
- Development IDs: 200.
- Development PDFs available: 200/200.
- Test IDs returned in the development set: 0.
- Test IDs excluded: 150.
- Validation status: PASSED.
- No OCR was run and no field extraction was implemented.
- The frozen manifest was not modified.

## Milestone 9 — Development OCR Baseline

Date: 26 December 2026

### Implementation

- Added `src/cmul8_invoice_ai/ocr_baseline.py` for reproducible page-level
  processing.
- Added `scripts/run_ocr_baseline.py` as the development-only command-line
  entry point.
- The baseline calls the existing manifest loader before processing any PDF;
  therefore the manifest hash and 200/150 split invariants are checked first.
- Every development PDF is opened with PyMuPDF and every page is represented
  in the JSONL record. Page failures are recorded without stopping later
  documents.
- Strategy decision: use PyMuPDF text when stripped page text has at least 20
  characters. For shorter/empty pages, render at 200 DPI and run Tesseract
  English with `--psm 3` through pytesseract.
- Each document record includes document ID, filename, page count, page-level
  text, extraction method, page/document status, and timings.
- Added failure JSONL logging and a run summary containing document/page counts,
  method counts, Tesseract executable, manifest hash, and total runtime.
- Added synthetic tests for all-page representation, JSONL structure, test-ID
  exclusion, corrupt-document continuation, manifest rejection, and the
  image-only Tesseract fallback.

### Commands and actual results

```powershell
uv run python -m unittest discover -s tests -v
uv run python scripts/run_ocr_baseline.py
```

Test result: 11 tests passed with exit code 0.

Real development baseline result:

| Measure | Result |
|---|---:|
| Development documents attempted | 200 |
| Development documents completed | 200 |
| Pages attempted | 330 |
| Pages completed | 330 |
| Document failures | 0 |
| Page failures | 0 |
| PyMuPDF text pages | 330 |
| Tesseract fallback pages | 0 |
| Total processing time | 5.611727 seconds |
| Test IDs processed | 0 |

Output locations:

- `artifacts/ocr_baseline/development_ocr.jsonl`
- `artifacts/ocr_baseline/failures.jsonl`
- `artifacts/ocr_baseline/run_summary.json`

The Tesseract fallback was exercised only by a temporary synthetic image-only
PDF test. All real development pages had at least 20 embedded text characters,
so the real run used PyMuPDF text for all 330 pages. No test PDFs or
annotations were accessed, and the frozen manifest SHA-256 remained
`0f8ccb41607c3ffa07d138540aaa0625870f1d28bbe86ae81e5803dceb4b11ca`.

### Limitations and decisions

- This is an OCR/text acquisition baseline only; it does not extract the seven
  invoice fields, normalize values, generate bounding boxes, or evaluate
  predictions.
- The fallback threshold and Tesseract page segmentation mode are fixed and
  recorded in the run summary for reproducibility.
- The output contains extracted document text and is intentionally left for
  review; raw PDFs remain excluded from Git.

## Milestone 10 — Stage 4A/4B Word Extraction and Coordinate Alignment

Date: 26 December 2026

### Stage 4A implementation

- Added `src/cmul8_invoice_ai/word_extraction.py` and
  `scripts/run_word_extraction.py`.
- The implementation uses the existing manifest loader and processes only the
  200 development IDs.
- Every page is processed with one-based page numbering and PDF-point page
  dimensions.
- PyMuPDF `get_text("words")` preserves word text, bounding boxes, block,
  line, word, and page numbers.
- Tesseract `image_to_data` is the documented fallback for pages with no word
  output or fewer than 20 extracted text characters. Its raw image-pixel boxes
  and transformed PDF-point boxes are retained separately.
- Page/document failures are recorded and do not stop subsequent documents.

### Stage 4B implementation

- Added `src/cmul8_invoice_ai/coordinate_alignment.py` and
  `scripts/run_coordinate_alignment.py`.
- Annotation `image_dims` is parsed from its stored string representation.
- X and Y scale factors are calculated from each actual page rectangle and the
  annotation image dimensions; no fixed 2.778 scale is used.
- Original annotation pixel boxes and transformed PDF-point boxes are both
  preserved.
- Word boxes whose centers fall inside an annotation box are combined, with an
  overlap fallback, before IoU is calculated.
- All dimension-compatible PDF pages are evaluated as candidates. Annotation
  and word text are compared using case-insensitive alphanumeric normalization.
  Candidate-page records retain normalized text, text-match pages, key-match
  pages, transformed boxes, matched words, combined boxes, IoU, and the
  geometric winner/margin.
- The revised page policy assigns `text_and_geometry_agree` only when a unique
  value match and the geometric winner agree. A conflict is retained as
  `text_geometry_conflict` with a null inferred page. Multiple text-match
  pages remain `text_match_multiple_pages` unless key-label and geometry
  evidence jointly identify one page. A single dimension-compatible page with
  no text match is `geometry_only_unique_page`; multiple candidates with no
  text match remain `no_text_or_geometry_evidence`. `text_geometry_ambiguous`
  records retain evidence but remain unassigned when a single text match and
  geometry do not provide enough agreement.
- Added unit and regression tests for every decision status, including
  `ffcy0002 / Invoice_number / 17795`, which must not be assigned to page 2.
  Tests also cover image-dimension parsing, coordinate conversion, IoU,
  multi-word unions, one-based page numbers, unique/multiple candidates,
  conflicts, no-text cases, and test-ID rejection.

### Commands and actual results

```powershell
uv run python -m unittest discover -s tests -v
uv run python scripts/run_word_extraction.py
uv run python scripts/run_coordinate_alignment.py
```

The complete automated test suite passed after the policy revision.

Stage 4A result:

- Documents attempted/completed: 200/200.
- Pages attempted/completed: 330/330.
- Words extracted: 72,432.
- PyMuPDF word pages: 330.
- Tesseract word fallback pages: 0.
- Failures: 0.
- Runtime: 6.708976 seconds.

Stage 4B result:

- Documents aligned: 200/200.
- Annotation field occurrences: 727.
- Dimension-match candidates: 727/727.
- Unique page candidates: 587.
- Page-mapping statuses: `text_and_geometry_agree` 519,
  `geometry_only_unique_page` 106, `text_match_multiple_pages` 55,
  `text_geometry_ambiguous` 17, `text_geometry_conflict` 16, and
  `no_text_or_geometry_evidence` 14.
- Inferred pages are evidence-based only. Conflict and unresolved ambiguous
  records have a null inferred page while retaining all candidate evidence.
- No dimension matches: 0.
- Failures: 0.
- Runtime: 1.691963 seconds for the revised alignment run.

Page-number conclusion:

- The annotation schema has no page-number field.
- All 727 annotations include page 1 as a dimension-compatible candidate.
- 587 have only page 1 as a candidate, supporting the first-page hypothesis.
- The output now uses text and geometry together. The 15 conflicts from the
  previous audit are all retained as `text_geometry_conflict` with no inferred
  page. Of the 10 previous no-match cases, 9 are
  `no_text_or_geometry_evidence`; `syng0129 / amount_due / 0` is retained as a
  conflict because a short-token text match disagreed with the geometric
  winner.
- `ffcy0002 / Invoice_number / 17795` has a text match on page 1 and a higher
  IoU on page 2; it is intentionally unassigned rather than inferred to page 2.
- These are alignment inferences, not ground-truth page labels. Candidate
  pages and evidence are retained for review whenever the policy cannot safely
  resolve the mapping.

Outputs:

- `artifacts/word_extraction/development_words.jsonl`
- `artifacts/word_extraction/failures.jsonl`
- `artifacts/word_extraction/run_summary.json`
- `artifacts/coordinate_alignment/development_alignment.jsonl`
- `artifacts/coordinate_alignment/failures.jsonl`
- `artifacts/coordinate_alignment/alignment_summary.json`

The frozen manifest SHA-256 remains
`0f8ccb41607c3ffa07d138540aaa0625870f1d28bbe86ae81e5803dceb4b11ca`.
No test PDFs or annotations were accessed, and no seven-field extraction rules
were implemented.

## Milestone 11 — Stage 4C Development Field Extraction Experiments

Date: 26 December 2026

### Scope and data protection

- Added `src/cmul8_invoice_ai/field_extraction.py` and
  `scripts/run_field_extraction.py`.
- The experiment calls the existing manifest-controlled development loader and
  processes only the 200 development IDs.
- Existing OCR baseline, word-extraction, and coordinate-alignment code and
  artifacts were not overwritten.
- Development annotations are loaded only after proposal generation for
  evaluation. They are not used to create candidate proposals. No test PDFs,
  annotations, or predictions are accessed.

### Methods implemented

- `keyword_label` uses field-specific labels and synonyms. A limited visual
  OCR normalization is applied only to labels (`1/i`, `0/o`, `5/s`, and
  `8/b`), not to candidate values.
- `nearby_spatial` selects regex candidates to the right of or close to a
  matched label using PDF-point word geometry.
- `regex` searches page lines using date, monetary, and identifier patterns.
- `coordinate_informed` ranks candidates by label distance, same-line evidence,
  and right-of-label geometry.
- `combined_rule_based` deduplicates candidates, retains provenance from the
  independent methods, and abstains when no supported candidate exists. It
  retains multiple candidates rather than inventing a unique answer.
- Candidate boxes are derived from actual PyMuPDF word boxes and converted to
  deterministic 144-DPI rendered-page pixel coordinates. No raster images are
  stored by this experiment. The output uses one-based page numbers and
  records the derived rendered dimensions and coordinate space.
- The prior coordinate-alignment JSONL was not used to generate candidates,
  because it contains annotation-derived boxes and page evidence. It remains a
  development-only alignment/evaluation artifact; using it for proposal
  generation would violate the annotation-only-for-evaluation restriction.
- Dates and monetary values have field-specific normalization; identifiers use
  case-insensitive alphanumeric normalization.

### Commands and actual results

```powershell
uv run python -m unittest discover -s tests -v
uv run python scripts/run_field_extraction.py
```

The Stage 4C run completed 200/200 development documents and represented 330
pages. It produced 0 failed documents, processed 0 test IDs, and ran in
62.271357 seconds. The complete test suite after implementation passed 32 tests
with `OK` (8 new Stage 4C tests plus the existing project tests).

The combined-rule per-field metrics are recorded in
`artifacts/field_extraction/evaluation_summary.json` and were:

| Field | Annotation occurrences | Candidate occurrences | Exact matches | Incorrect | Missing | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `Invoice_number` | 191 | 772 | 132 | 640 | 59 | 0.170984 | 0.691099 | 0.274143 |
| `Purchase_order` | 55 | 830 | 21 | 809 | 34 | 0.025301 | 0.381818 | 0.047458 |
| `Invoice_date` | 195 | 245 | 124 | 121 | 71 | 0.506122 | 0.635897 | 0.563636 |
| `due_date` | 26 | 276 | 16 | 260 | 10 | 0.057971 | 0.615385 | 0.105960 |
| `amount_due` | 91 | 864 | 30 | 834 | 61 | 0.034722 | 0.329670 | 0.062827 |
| `total_amount` | 125 | 725 | 39 | 686 | 86 | 0.053793 | 0.312000 | 0.091765 |
| `total_tax_amount` | 44 | 882 | 27 | 855 | 17 | 0.030612 | 0.613636 | 0.058315 |

Candidate coverage and exact normalized matching are intentionally reported
separately from accuracy. The experiment produced many false candidates,
particularly for generic monetary and identifier patterns. This is an
expected baseline limitation and indicates that next work should improve
label matching, field-specific candidate ranking, date/OCR repair, and
abstention thresholds before any final model or test evaluation.

### Outputs

- `artifacts/field_extraction/development_proposals.jsonl`
- `artifacts/field_extraction/candidate_results.jsonl`
- `artifacts/field_extraction/evaluation_summary.json`
- `artifacts/field_extraction/run_config.json`
- `artifacts/field_extraction/failures.jsonl`

The manifest SHA-256 remained
`0f8ccb41607c3ffa07d138540aaa0625870f1d28bbe86ae81e5803dceb4b11ca`.
No test data was accessed, and no commit or push was performed.

## Milestone 12 — Stage 4C v2 Improved Development-Only Extraction

Date: 26 December 2026

### Scope and preservation

- Added `src/cmul8_invoice_ai/field_extraction_v2.py`,
  `scripts/run_field_extraction_v2.py`, and
  `tests/test_field_extraction_v2.py`.
- Stage 4C v1 source files and outputs were retained unchanged. V2 writes only
  under `artifacts/field_extraction_v2/`.
- V2 uses only the validated 200-document development partition. The existing
  alignment JSONL is used only to evaluate page/location evidence, not to
  generate proposals, because it contains annotation-derived coordinates.

### V2 implementation decisions

- Compound aliases replace generic standalone `date`, `total`, `due`, `tax`,
  `vat`, and `gst` aliases. Overlapping aliases are resolved by preferring the
  longest non-overlapping match.
- Each method deduplicates by document, field, page, normalized value, and
  spatial IoU. Candidates are deduplicated again after conversion to integer
  page-image pixels. The combined method retains at most the five highest
  evidence-ranked label-supported candidates per document and field.
- Combined extraction is label-first. If no reliable compound label is found,
  it abstains even when global regex candidates exist.
- Identifier candidates reject date-like strings and unlabelled short values.
  Monetary candidates require currency, decimal, grouping, or reconstructed
  split-currency evidence; unsupported plain integers are rejected.
- Adjacent currency tokens such as `$15,726` and `56` are reconstructed as
  `$15,726.56` when same-line geometry supports a cents suffix.
- Text-only matching is retained. Page-aware matching additionally requires
  the inferred Stage 4B page, and location-aware matching additionally requires
  value-box IoU >= 0.10. All modes use one-to-one maximum matching.
- Candidate coverage is reported over all 200 documents and separately over
  documents containing an annotation. Annotation absence is not described as
  confirmed field absence.

### Commands and actual results

```powershell
uv run python -m unittest discover -s tests -v
uv run python scripts/run_field_extraction_v2.py
```

The actual v2 execution used the equivalent local virtual-environment commands:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\run_field_extraction_v2.py
```

V2 processed 200/200 development documents and 330 pages, with zero failures
and zero test IDs. Runtime was 26.348657 seconds. The combined method emitted
2,076 proposals across the seven fields; the candidate-level output retains all
five method streams and the combined stream.

The complete automated suite passed 42 tests with `OK`, including 10 new v2
tests. The v2 failure log is empty, all 200 proposal and candidate records are
present, all 2,076 proposals have non-null candidate values and valid boxes,
and no test IDs occur in v2 outputs.

The full text-only v1/v2 comparison is stored in
`artifacts/field_extraction_v2/comparison_v1_v2.json`. V2 F1 improved for
`Purchase_order`, `due_date`, `amount_due`, `total_amount`, and
`total_tax_amount`; it decreased for `Invoice_number` and `Invoice_date`.
Therefore v2 is more conservative and reduces unsupported candidates, but it
is not uniformly more accurate.

The page/location evaluation reports unresolved annotation pages explicitly.
For the combined method, page-known versus unresolved annotation occurrences
are available per field in `evaluation_summary.json`; page-aware and
location-aware scores are not ground truth because Stage 4B page mappings are
evidence-based inferences.

### V2 outputs

- `artifacts/field_extraction_v2/development_proposals.jsonl`
- `artifacts/field_extraction_v2/candidate_results.jsonl`
- `artifacts/field_extraction_v2/evaluation_summary.json`
- `artifacts/field_extraction_v2/comparison_v1_v2.json`
- `artifacts/field_extraction_v2/run_config.json`
- `artifacts/field_extraction_v2/failures.jsonl`

The frozen manifest SHA-256 remains
`0f8ccb41607c3ffa07d138540aaa0625870f1d28bbe86ae81e5803dceb4b11ca`.
No test PDFs, annotations, or predictions were accessed, and no commit or push
was performed.

