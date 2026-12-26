import pymupdf
from pathlib import Path
from collections import Counter

files = sorted(Path("data/raw/labeled").glob("*.pdf"))
distribution = Counter()

for file in files:
    doc = pymupdf.open(file)
    page_count = len(doc)

    text = doc[0].get_text().strip()
    density = (
        "low" if len(text) < 500
        else "medium" if len(text) < 1500
        else "high"
    )

    page_group = (
        "1 page" if page_count == 1
        else "2 pages" if page_count == 2
        else "3+ pages"
    )

    distribution[(page_group, density)] += 1
    doc.close()

print("Page count and text density distribution:")
print("-" * 45)

for page_group in ["1 page", "2 pages", "3+ pages"]:
    for density in ["low", "medium", "high"]:
        count = distribution[(page_group, density)]
        print(f"{page_group:10} | {density:6} | {count}")

print("-" * 45)
print("Total:", sum(distribution.values()))
