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

## Setup
Run `uv sync --locked` to install dependencies.

## Project Structure
- `artifacts/` — dataset metadata, split manifest and analysis reports
- `data/raw/labeled/` — locally downloaded PDFs (not committed)
- `dataset_reference/` — reference dataset repository (not committed)
- `scripts/` — data preparation and analysis scripts
- `src/` — reusable project code

## Split Policy
The development and test partitions are frozen in the split manifest. Development experiments must use only the 200 development IDs. The 150 test documents must remain untouched until final evaluation.

The split was stratified by page-count group and first-page text density. Near-duplicate candidates were reviewed separately; no confirmed duplicate documents were identified.

## Dataset Source
Salesforce INV-CDIP:
https://github.com/salesforce/inv-cdip

Raw invoice PDFs are not included in this repository.
