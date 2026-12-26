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

