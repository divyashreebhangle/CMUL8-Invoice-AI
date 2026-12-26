import json
import random
import hashlib
from pathlib import Path
from collections import defaultdict

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
PDF_DIR = ROOT / "data" / "raw" / "labeled"
ANNOTATION_DIR = ROOT / "dataset_reference" / "annotation"
OUTPUT = ROOT / "artifacts" / "split_manifest.json"

SEED = 42
DEV_COUNT = 200
TEST_COUNT = 150

# Get all labelled document IDs.
ids = sorted(path.stem for path in ANNOTATION_DIR.glob("*.json"))

if len(ids) != 350 or len(set(ids)) != 350:
    raise ValueError(f"Expected 350 unique annotation IDs, found {len(ids)}")

# Verify that every annotation has a corresponding PDF.
pdf_ids = {path.stem for path in PDF_DIR.glob("*.pdf")}

if set(ids) != pdf_ids:
    raise ValueError("PDF IDs and annotation IDs do not match.")

# Group documents using PDF characteristics only.
strata = defaultdict(list)

for doc_id in ids:
    pdf_path = PDF_DIR / f"{doc_id}.pdf"

    with pymupdf.open(pdf_path) as doc:
        page_count = len(doc)
        text_length = len(doc[0].get_text().strip())

    page_group = (
        "1_page" if page_count == 1
        else "2_pages" if page_count == 2
        else "3plus_pages"
    )

    density = (
        "low" if text_length < 500
        else "medium" if text_length < 1500
        else "high"
    )

    strata[(page_group, density)].append(doc_id)

# Calculate proportional development allocations.
total = len(ids)
allocations = {}

for key, group_ids in strata.items():
    allocations[key] = len(group_ids) * DEV_COUNT // total

# Distribute remaining development places by largest remainder.
remaining = DEV_COUNT - sum(allocations.values())

remainders = sorted(
    strata,
    key=lambda key: (
        -(len(strata[key]) * DEV_COUNT % total),
        key
    )
)

for key in remainders[:remaining]:
    allocations[key] += 1

# Randomly select development IDs within each stratum.
rng = random.Random(SEED)
development_ids = []
test_ids = []
stratum_report = {}

for key in sorted(strata):
    group_ids = sorted(strata[key])
    rng.shuffle(group_ids)

    dev_size = allocations[key]

    development_ids.extend(group_ids[:dev_size])
    test_ids.extend(group_ids[dev_size:])

    stratum_report[f"{key[0]}_{key[1]}"] = {
        "total": len(group_ids),
        "development": dev_size,
        "test": len(group_ids) - dev_size
    }

development_ids.sort()
test_ids.sort()

# Validate the split.
assert len(development_ids) == DEV_COUNT
assert len(test_ids) == TEST_COUNT
assert set(development_ids).isdisjoint(test_ids)
assert set(development_ids) | set(test_ids) == set(ids)

manifest = {
    "dataset": "INV-CDIP labelled set",
    "seed": SEED,
    "selection_method": (
        "Proportional stratified random sampling using PDF page count "
        "and first-page extracted-text density. Largest-remainder "
        "allocation for exactly 200 development and 150 test documents."
    ),
    "characteristics": {
        "page_groups": {
            "1_page": "Exactly one page",
            "2_pages": "Exactly two pages",
            "3plus_pages": "Three or more pages"
        },
        "text_density": {
            "low": "Fewer than 500 first-page characters",
            "medium": "500 to 1499 first-page characters",
            "high": "1500 or more first-page characters"
        }
    },
    "total_documents": total,
    "development_count": DEV_COUNT,
    "test_count": TEST_COUNT,
    "strata": stratum_report,
    "development_ids": development_ids,
    "test_ids": test_ids
}

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
content = json.dumps(manifest, indent=2) + "\n"
OUTPUT.write_text(content, encoding="utf-8")

digest = hashlib.sha256(OUTPUT.read_bytes()).hexdigest()
hash_path = OUTPUT.with_suffix(".sha256")
hash_path.write_text(f"{digest}  {OUTPUT.name}\n", encoding="utf-8")

print("Split manifest created:", OUTPUT)
print("Development documents:", len(development_ids))
print("Test documents:", len(test_ids))
print("Total documents:", total)
print("Random seed:", SEED)
print("\nStratum allocation:")

for name, counts in sorted(stratum_report.items()):
    print(
        f"{name:25} total={counts['total']:3} "
        f"development={counts['development']:3} "
        f"test={counts['test']:3}"
    )

print("\nManifest SHA-256:", digest)
print("Hash saved:", hash_path)
print("\nAll validation checks passed.")
