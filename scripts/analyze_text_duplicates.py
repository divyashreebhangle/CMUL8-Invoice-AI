import re
import hashlib
import csv
from pathlib import Path
from pypdf import PdfReader
from collections import defaultdict

DATA_DIR = Path("data/raw/labeled")
OUTPUT = Path("artifacts/text_fingerprints.csv")


def normalize(text):
    text = text.lower()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[^a-z0-9 ]", "", text)
    return text.strip()


results = []

for pdf in sorted(DATA_DIR.glob("*.pdf")):
    reader = PdfReader(str(pdf))
    page_texts = [
        normalize(page.extract_text() or "")
        for page in reader.pages
    ]

    combined = " ".join(page_texts)
    fingerprint = hashlib.sha256(combined.encode()).hexdigest()

    results.append({
        "document_id": pdf.stem,
        "pages": len(reader.pages),
        "characters": len(combined),
        "fingerprint": fingerprint
    })

OUTPUT.parent.mkdir(parents=True, exist_ok=True)

with OUTPUT.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(
        f, fieldnames=["document_id", "pages", "characters", "fingerprint"]
    )
    writer.writeheader()
    writer.writerows(results)

groups = defaultdict(list)
for item in results:
    groups[item["fingerprint"]].append(item["document_id"])

duplicates = [ids for ids in groups.values() if len(ids) > 1]

print("Documents processed:", len(results))
print("Unique text fingerprints:", len(groups))
print("Exact text duplicate groups:", len(duplicates))
print("Report saved:", OUTPUT)
