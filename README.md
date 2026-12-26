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
