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

## Milestone 13 - Stage 4C v2 Label Studio human-review preparation

Date: 26 December 2026

### Scope and preservation

- Added `src/cmul8_invoice_ai/label_studio_prep.py`,
  `scripts/prepare_label_studio.py`, `scripts/validate_label_studio.py`, and
  `tests/test_label_studio_prep.py`.
- The package reads the frozen manifest through the existing development-only
  loader, the existing Stage 4C v2 proposal JSONL, development word output for
  layout metadata, and only selected development PDFs.
- Stage 4C v1/v2 source files and outputs were not modified. The frozen
  manifest remains unchanged. No test PDFs, annotations, or predictions were
  accessed.
- No Label Studio package or SDK was installed in the project environment, and
  no saved project labeling configuration was present. A local project XML
  configuration was created from the documented Image, RectangleLabels, and
  per-region TextArea controls.

### Selection and rendering

The review subset contains exactly 30 unique development IDs. Selection is
reproducible with seed `20261226` and is recorded in
`artifacts/label_studio/selected_documents.json`. It is a seeded stratified
selection over v2 proposal metadata, with quotas for page-count groups,
proposal-count groups, maximum-confidence groups, and fields with proposals;
unused slots are filled by a seeded shuffle. This provides variation without
reading annotation values or using test results.

The selected subset contains 21 one-page, 4 two-page, and 5 three-or-more-page
documents. It contains 5 documents with zero proposals, 9 with 1-5 proposals,
and 16 with 6 or more proposals. The maximum-confidence strata are 5 none,
2 low, 2 medium, and 21 high; the field-availability strata are 5 with zero,
19 with one or two, and 6 with three or more fields containing proposals.

Every page of every selected development PDF was rendered with PyMuPDF at
144 DPI (`Matrix(2, 2)`). The package preserves one-based page numbers and
records actual PNG dimensions. V2 boxes are originally in
`rendered_pdf_144dpi` pixels; the generator scales X and Y independently to
the actual rendered dimensions and then emits Label Studio percentage
coordinates. It never invents a page or a box.

### Label Studio schema and validation

Each page is one import task because each task displays one invoice page. The
task includes document ID, filename, page number, page count, image path, and
image dimensions. A non-empty task prediction contains two results per v2
proposal: a `rectanglelabels` result and a `textarea` result with the same
region ID, as required for a per-region text control. Proposal ID, field,
value, method, confidence, evidence, source words, original v2 box, converted
box, and conversion scale are retained in result metadata.

The validator checks that all 30 selected IDs are unique members of the
development split; every selected page has an image and a task; all seven
field labels are supported; every region has one rectangle and one linked
textarea; proposal IDs are unique per region and retained in both linked
results; pixel boxes are within image dimensions; normalized coordinates are
within Label Studio's 0-100 percentage range; and separate predictions match
the predictions embedded in tasks.

Actual preparation results:

| Measure | Result |
|---|---:|
| Selected development documents | 30 |
| Page-image tasks/images | 55 |
| Non-empty prediction objects | 39 |
| Proposal rectangle regions | 223 |
| Linked textarea regions | 223 |
| Failed documents | 0 |
| Test IDs present | 0 |

The complete automated suite passed 46 tests with `OK`. The package validator
also passed with the frozen manifest hash
`0f8ccb41607c3ffa07d138540aaa0625870f1d28bbe86ae81e5803dceb4b11ca`.

### Local serving instructions

Label Studio is not a project dependency. After installing or starting it
separately, serve only `artifacts/label_studio` from PowerShell:

```powershell
$env:LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED = "true"
$env:LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT = "C:\\Users\\divya\\Documents\\CMUL8-Invoice-AI\\artifacts\\label_studio"
label-studio start
```

The tasks use `/data/local-files/?d=images/<document_id>/page-<page>.png`.
Import `tasks.json` after creating a Label Studio project with
`labeling_config.xml` and enabling use of predictions to pre-label tasks. The
root is intentionally limited to the review-package directory; raw PDFs are
not included. `artifacts/label_studio/reproduce.ps1` and the two scripts record
the reproduction commands.

No human review, reviewed annotation, or Label Studio decision is claimed by
this milestone.

## Milestone 14 - Label Studio export, review evidence, and readiness workflow

Date: 26 December 2026

### Scope and safety

- Added `src/cmul8_invoice_ai/label_studio_review.py` and the scripts
  `export_label_studio_review.py`, `preserve_label_studio_download.py`,
  `validate_label_studio_review.py`,
  `generate_label_studio_review_checklist.py`, and
  `check_submission_readiness.py`.
- The workflow reads the API token from `LABEL_STUDIO_API_KEY` and never
  prints or persists the token. Each API export is written to a new timestamped
  directory and is preserved byte-for-byte with a SHA-256 hash and metadata.
- Existing `artifacts/label_studio/tasks.json`, `predictions.json`, and
  `labeling_config.xml` are read-only inputs. Stage 4C v1/v2 outputs, the
  frozen split manifest, and source annotations are not overwritten. No test
  PDFs, annotations, or predictions were accessed.

### Recovered export and actual validation

The previously downloaded file
`C:\Users\divya\Downloads\project-1-at-2026-12-26-19-27-caee439a.json` was
preserved at
`artifacts/label_studio_review/recovered/project-1-at-2026-12-26-19-27-caee439a.json`.
Its SHA-256 is
`1e89ab064ec35e9465a34a979378fffd6a3ecc12568a1fbfe9536e6876d9132e`.
It contains one development task (`fydc0210`), one annotation, and five
regions. The original package has no explicit review-decision control, so the
export contains zero explicit accepted/rejected/corrected/added decisions.
The derived evidence consequently marks reviewed regions and omitted proposal
regions as `unreviewed`; it does not infer rejection from absence.

Validation output is under
`artifacts/label_studio_review/derived/project-1-at-2026-12-26-19-27-caee439a/`.
The validator checked task identity, development-only document membership,
page identity, target labels, percentage coordinates, region IDs, text values,
and prediction-to-review relationships. Actual counts were: 55 original
tasks, 1 exported task, 1 annotation, 5 review regions, 0 explicit decisions,
and 0 test IDs.

The local API export was not executed in this environment because
`LABEL_STUDIO_API_KEY` was absent and the shell could not reach the local
service. The exact command to run locally after setting the token is:

```powershell
$env:LABEL_STUDIO_API_KEY = "<your-token>"
.\.venv\Scripts\python.exe scripts\export_label_studio_review.py --project-id 1 --base-url http://localhost:8080
```

### Explicit review control and checklist

`artifacts/label_studio_review/merged_review_labeling_config.xml` is the
merged, minimal configuration variant that preserves the original controls and
adds a required per-region choice named `review_decision`. It has not been
applied to Project 1 automatically. After
preserving the current project/export, the reviewer may update the existing
project configuration through the Label Studio UI and use
`artifacts/label_studio_review/review_checklist.md` for four genuine actions:
accept a correct suggestion, reject an incorrect suggestion, correct a value
and box, and add a missed field. The checklist is procedural only and does not
claim that any action occurred.

After review, export all project tasks through the API, preserve the raw JSON,
then run `validate_label_studio_review.py` on that raw file. Derived
`review_evidence.jsonl` records explicit decisions and keeps unreviewed
regions distinct from accepted/rejected/corrected/added evidence.

The merged XML was accepted by the installed Label Studio 1.23.2
`validate_label_config` parser. The original
`artifacts/label_studio/labeling_config.xml` was not overwritten; its supplied
SHA-256 remains
`9480714a7c5de965c24e8e0f7765f5455bd8f5498634a3cae1d6d3fab0fbdec3`.

### Readiness and remaining work

`scripts/check_submission_readiness.py` created
`artifacts/label_studio_review/readiness_summary.json`. It verified the
manifest and all three supplied original Label Studio input hashes, found zero
explicit review decisions, and correctly reported `final_submission_ready` as
false. Final extraction, frozen-test evaluation, metrics, and submission
reporting remain blocked until genuine review evidence exists and the final
evaluation is explicitly authorized. No test evaluation was run.

The complete automated suite passed 50 tests with `OK`. Syntax compilation of
the new source and scripts also passed.

## Milestone 16 - Human-review evidence regeneration fix

Date: 27 December 2026

The saved `artifacts/label_studio/human_review_export.json` was audited without
modifying it or its backup. It contains four development tasks and eight
explicit `review_decision` results: 3 accepted, 3 rejected, 1 corrected, and 1
added. The previous zero count came from two defects: readiness selected an
older derived export by default, and validation rejected a legitimate corrected
region because its field label changed while the Label Studio region ID stayed
stable.

The validator now permits a corrected region to change its field label while
still requiring valid labels, linked rectangle/text controls, coordinates, and
stable task/region relationships. Readiness now uses the canonical
`derived/human_review_export/review_evidence.jsonl` when present, or an
explicit `--evidence` path; it no longer selects an arbitrary older derived
file.

Regeneration commands:

```powershell
.\.venv\Scripts\python.exe scripts\validate_label_studio_review.py artifacts\label_studio\human_review_export.json
.\.venv\Scripts\python.exe scripts\check_submission_readiness.py --evidence artifacts\label_studio_review\derived\human_review_export\review_evidence.jsonl --overwrite
```

Actual regenerated results: 4 exported tasks, 4 annotations, 8 explicit
decisions, 28 evidence records, and 0 test IDs. The readiness summary reports
the decision count as 8 while leaving final submission readiness false because
final test evaluation has intentionally not run. The raw export and backup
remain byte-for-byte unchanged.

## Milestone 15 - Label Studio PAT authentication fix

Date: 26 December 2026

The export workflow now treats `LABEL_STUDIO_API_KEY` as a Label Studio
Personal Access Token. It POSTs `{"refresh": "<PAT>"}` to
`/api/token/refresh/`, reads the returned `access` value, and sends
`Authorization: Bearer <access>` on the project export request. Neither token
is printed, logged, or written to export metadata. Raw export preservation and
hashing are unchanged.

Added tests cover successful refresh plus Bearer export authentication and
HTTP 401 refresh failure without exposing the PAT. The full suite passed 52
tests with `OK`. No original Label Studio artifacts, annotations, manifest, or
test data were accessed or changed.

## Milestone 17 - Final development extraction pipeline

Date: 27 December 2026

Implemented a separate final development pipeline without changing Stage 4C
v1/v2 source or outputs. `unified_evaluation.py` provides a shared one-to-one
bipartite evaluator for v1, v2, and final records in text-only, page-aware,
and location-aware modes. The location IoU threshold is 0.10; unresolved
spatial annotation occurrences are excluded from the scorable FN denominator
and counted explicitly. `final_extraction.py` applies field-specific strict
aliases, label-first evidence, monetary/identifier filters, spatial
deduplication, ranking, and conservative abstention. `analyze_final_development.py`
creates failure and abstention diagnostics. The eight human-review decisions
are diagnostics/regression context only and are not used for inference.

Commands used:

```powershell
.\.venv\Scripts\python.exe scripts\validate_label_studio_review.py artifacts\label_studio\human_review_export.json --overwrite
.\.venv\Scripts\python.exe scripts\check_submission_readiness.py --evidence artifacts\label_studio_review\derived\human_review_export\review_evidence.jsonl --overwrite
.\.venv\Scripts\python.exe scripts\run_final_development_extraction.py
.\.venv\Scripts\python.exe scripts\run_unified_evaluation.py
.\.venv\Scripts\python.exe scripts\analyze_final_development.py
```

Actual results: evidence regeneration reported 4 exported tasks, 4
annotations, 8 explicit decisions (3 accepted, 3 rejected, 1 corrected, 1
added), 28 evidence records, and 0 test IDs. Final extraction processed
200/200 development documents and 330 pages with 0 failed documents and 0
test IDs. Selected counts were Invoice_number 119, Purchase_order 15,
Invoice_date 63, due_date 6, amount_due 33, total_amount 27, and
total_tax_amount 11. The candidate output retained 2,582 supported ranked
candidate occurrences across the seven fields.

Location-aware final F1 values were 0.151 (Invoice_number), 0.034
(Purchase_order), 0.409 (Invoice_date), 0.435 (due_date), 0.425
(amount_due), 0.076 (total_amount), and 0.157 (total_tax_amount). These are
development measurements, not claims of improvement. Conservative abstention
improved precision for several fields relative to v1 but reduced coverage and
recall. All metric details, TP/FP/FN, abstentions, and failure diagnostics are
in `artifacts/final_extraction_development/`.

The focused new tests passed 17/17. After the final code and documentation
changes, the complete suite passed 63 tests with `OK`.

The manifest SHA remains
`0f8ccb41607c3ffa07d138540aaa0625870f1d28bbe86ae81e5803dceb4b11ca`.
No test PDFs, annotations, predictions, or evaluation outputs were accessed.
This milestone stops before final test evaluation.

## Milestone 18 - Final extraction quality diagnosis and controlled experiments

Date: 27 December 2026

### Diagnosis

The audit used only existing v1/v2 candidates, final development outputs,
development annotations, alignment records, and derived review evidence. It
did not access test PDFs or test annotations.

Correct values were present in the union of raw v1/v2 candidates for
Invoice_number 161/191, Purchase_order 30/55, Invoice_date 130/195, due_date
17/26, amount_due 52/91, total_amount 81/125, and total_tax_amount 32/44.
Only 27, 3, 59, 6, 27, 9, and 4 respectively survived the current final
ranking. The remaining occurrences were filtered by strict method/label policy
or never generated. Common causes were regex-only values without label
evidence, generic `date`/`due`/`total`/`tax` labels, compact dates such as
`FEB22/03`, and OCR-shaped numeric or identifier values.

The best unified location-aware raw methods were v2 keyword for
Invoice_number, Purchase_order, due_date, amount_due, and total_tax_amount;
v1 combined for Invoice_date; and v1 keyword for total_amount. The eight
human-review decisions were diagnostics only and were not used for tuning.

### Controlled experiments

Added `field_extraction_experiments.py` and
`scripts/run_field_extraction_experiments.py`. Existing v1/v2 and final output
trees remain unchanged. Variants include strict method fallbacks, contextual
generic aliases, compact-date word context, broad word context, and a
field-specific combination.

```powershell
.\.venv\Scripts\python.exe scripts\run_field_extraction_experiments.py
```

Actual runs processed 200 development documents with zero experiment failures
and zero test IDs. Results are in
`artifacts/field_extraction_experiments/comparison.json`, with separate JSONL
outputs for every variant.

Compared with the current final location-aware baseline, the field-specific
variant measured:

| Field | Baseline F1 | Experiment F1 | Baseline coverage | Experiment coverage |
|---|---:|---:|---:|---:|
| Invoice_number | 0.151 | 0.163 | 0.595 | 0.815 |
| Purchase_order | 0.034 | 0.034 | 0.075 | 0.075 |
| Invoice_date | 0.409 | 0.521 | 0.315 | 0.540 |
| due_date | 0.435 | 0.435 | 0.030 | 0.030 |
| amount_due | 0.425 | 0.425 | 0.165 | 0.165 |
| total_amount | 0.076 | 0.226 | 0.135 | 0.460 |
| total_tax_amount | 0.157 | 0.351 | 0.055 | 0.170 |

The field-specific variant improved recall and F1 for four fields but also
increased false positives. It is an experiment result, not a locked
configuration. Blanket compact-date and broad word-context variants were not
selected because they reduced F1 in several fields.

No final test evaluation was run. Approval is required before locking a
development configuration or touching the frozen test partition.

## Milestone 19 - Targeted weak-field optimization

Date: 27 December 2026

The `field_specific` development experiment was retained as the comparison
baseline. A separate targeted ranker was added for Invoice_number,
Purchase_order, and due_date. It uses distance-aware label geometry, rejects
date-like identifier candidates, requires same-line/right-of-label evidence
for identifiers, and supports explicit multiword due-date labels. Existing
v1/v2, final, and field-specific artifacts were not overwritten.

The targeted weak-field variant processed all 200 development documents with
zero failures. Location-aware results were:

| Field | Baseline F1 | Targeted F1 | Baseline P/R | Targeted P/R | Baseline coverage | Targeted coverage |
|---|---:|---:|---|---|---:|---:|
| Invoice_number | 0.163 | 0.401 | 0.168/0.158 | 0.439/0.370 | 0.815 | 0.755 |
| Purchase_order | 0.034 | 0.145 | 0.077/0.022 | 0.109/0.217 | 0.075 | 0.470 |
| due_date | 0.435 | 0.435 | 1.000/0.278 | 1.000/0.278 | 0.030 | 0.030 |

Due_date did not improve after adding generic-label candidates; the stricter
explicit-label variant returned to the baseline 0.435 F1. Therefore the
recommended development configuration is targeted ranking for Invoice_number
and Purchase_order, while retaining the existing due_date policy. The other
four fields retain their field-specific settings.

The targeted outputs and full TP/FP/FN, document accuracy, abstention, and
coverage metrics are under
`artifacts/field_extraction_experiments/optimized_weak_fields/` and in
`comparison.json`. This configuration is not locked. No test data or final
test evaluation was accessed.

## Milestone 20 - Final development configuration audit and proposal

Date: 27 December 2026

The existing original-final, field-specific, and optimized weak-field outputs
were re-evaluated with the same development-only unified evaluator. The audit
verified 200 identical development IDs for each configuration, zero test-ID
intersection, one-to-one matching, all three evaluation modes, and the common
0.10 PDF-space IoU threshold. Existing extraction and experiment artifacts
were not overwritten.

Command:

```powershell
uv run python scripts/audit_final_configuration.py
```

The machine-readable report is
`artifacts/final_configuration_audit/audit_report.json`; the proposed field
configuration and risks are in `final_configuration_proposal.md` and
`limitations_and_risks.md`.

Measured location-aware F1 for original / field-specific / targeted was:

| Field | Original | Field-specific | Targeted |
|---|---:|---:|---:|
| Invoice_number | 0.151 | 0.163 | 0.401 |
| Purchase_order | 0.034 | 0.034 | 0.145 |
| Invoice_date | 0.409 | 0.521 | 0.521 |
| due_date | 0.435 | 0.435 | 0.435 |
| amount_due | 0.425 | 0.425 | 0.425 |
| total_amount | 0.076 | 0.226 | 0.226 |
| total_tax_amount | 0.157 | 0.351 | 0.351 |

The proposed configuration therefore selects targeted ranking for
Invoice_number and Purchase_order, and retains field-specific policies for
the other five fields. All fields use abstention as the fallback. The proposal
is not locked pending explicit approval.

The audit found no duplicate selected values, but the ranked candidate JSONLs
contain repeated same-page/same-value/overlapping proposals from multiple
source methods: 634 duplicate groups in original-final, 1,810 in
field-specific, and 1,451 in targeted. These alternatives do not inflate the
selected-output TP/FP/FN counts, but must be deduplicated before review/export.
Confidence is heuristic rather than calibrated: targeted Invoice_number and
Purchase_order selections are saturated in the 0.90-1.00 score bin while
empirical location accuracy is only 0.404 and 0.106. Purchase_order remains a
high-risk, review-gated field.

The audit separated candidate-generation gaps from ranking errors. For the
targeted output, Invoice_number had 66 generated-but-not-selected-location-
correct occurrences and 64 with no text candidate; Purchase_order had 12 and
33 respectively. These diagnostics are subject to unresolved annotation page
and box uncertainty.

No statistical significance test was performed. No test PDFs, annotations,
predictions, or final test evaluation were accessed. The manifest hash remains
`0f8ccb41607c3ffa07d138540aaa0625870f1d28bbe86ae81e5803dceb4b11ca`.

