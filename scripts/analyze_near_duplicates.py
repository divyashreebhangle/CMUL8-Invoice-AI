import re
import csv
from pathlib import Path
from itertools import combinations
from pypdf import PdfReader

DATA_DIR = Path("data/raw/labeled")
OUTPUT = Path("artifacts/near_duplicate_candidates.csv")
THRESHOLD = 0.35


def shingles(text, size=5):
    words = re.findall(r"[a-z0-9]+", text.lower())
    if len(words) < size:
        return {" ".join(words)} if words else set()
    return {
        " ".join(words[i:i + size])
        for i in range(len(words) - size + 1)
    }


documents = {}

for pdf in sorted(DATA_DIR.glob("*.pdf")):
    reader = PdfReader(str(pdf))
    text = " ".join(page.extract_text() or "" for page in reader.pages)
    documents[pdf.stem] = shingles(text)

candidates = []

for (id_a, set_a), (id_b, set_b) in combinations(documents.items(), 2):
    union = set_a | set_b
    similarity = len(set_a & set_b) / len(union) if union else 0

    if similarity >= THRESHOLD:
        candidates.append({
            "document_a": id_a,
            "document_b": id_b,
            "similarity": round(similarity, 4)
        })

candidates.sort(key=lambda x: x["similarity"], reverse=True)

OUTPUT.parent.mkdir(parents=True, exist_ok=True)

with OUTPUT.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(
        f, fieldnames=["document_a", "document_b", "similarity"]
    )
    writer.writeheader()
    writer.writerows(candidates)

print("Documents compared:", len(documents))
print("Pairs compared:", len(documents) * (len(documents) - 1) // 2)
print("Candidate pairs:", len(candidates))
print("Similarity threshold:", THRESHOLD)
print("Report saved:", OUTPUT)

for item in candidates[:10]:
    print(item)

