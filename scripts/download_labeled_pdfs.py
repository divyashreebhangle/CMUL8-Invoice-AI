import argparse
import csv
import io
import time
import urllib.request
from pathlib import Path

from pypdf import PdfReader

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ID_FILE = PROJECT_ROOT / "dataset_reference" / "test_set.txt"
OUTPUT_DIR = PROJECT_ROOT / "data" / "raw" / "labeled"
LOG_FILE = PROJECT_ROOT / "artifacts" / "download_log.csv"

BASE_URL = "https://ucsf-idl-dataset.s3.amazonaws.com"


def validate_pdf(path):
    try:
        reader = PdfReader(str(path))
        return len(reader.pages) > 0 and not reader.is_encrypted, len(reader.pages)
    except Exception:
        return False, 0


def download_pdf(doc_id):
    output_path = OUTPUT_DIR / f"{doc_id}.pdf"

    if output_path.exists():
        valid, pages = validate_pdf(output_path)
        if valid:
            return "already_valid", pages

    prefix = "/".join(doc_id[:4])
    url = f"{BASE_URL}/{prefix}/{doc_id}/{doc_id}.pdf"
    temp_path = output_path.with_suffix(".pdf.tmp")

    for attempt in range(1, 4):
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "CMUL8-Invoice-AI/1.0"}
            )
            with urllib.request.urlopen(request, timeout=60) as response:
                content = response.read()

            if not content.startswith(b"%PDF-"):
                raise ValueError("Downloaded content is not a PDF")

            reader = PdfReader(io.BytesIO(content))
            if reader.is_encrypted or len(reader.pages) == 0:
                raise ValueError("PDF is encrypted or has no pages")

            temp_path.write_bytes(content)
            temp_path.replace(output_path)
            return "downloaded", len(reader.pages)

        except Exception as error:
            if temp_path.exists():
                temp_path.unlink()
            if attempt == 3:
                return f"failed: {error}", 0
            time.sleep(2 * attempt)

    return "failed: unknown error", 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)

    ids = [line.strip() for line in ID_FILE.read_text().splitlines() if line.strip()]
    if args.limit:
        ids = ids[:args.limit]

    results = []
    for index, doc_id in enumerate(ids, 1):
        status, pages = download_pdf(doc_id)
        results.append({
            "document_id": doc_id,
            "status": status,
            "pages": pages
        })
        print(f"[{index}/{len(ids)}] {doc_id}: {status}, pages={pages}")

    with LOG_FILE.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file, fieldnames=["document_id", "status", "pages"]
        )
        writer.writeheader()
        writer.writerows(results)

    print("\nDownload summary")
    print(f"Total processed: {len(results)}")
    print(f"Downloaded: {sum(r['status'] == 'downloaded' for r in results)}")
    print(f"Already valid: {sum(r['status'] == 'already_valid' for r in results)}")
    print(f"Failed: {sum(r['status'].startswith('failed:') for r in results)}")
    print(f"Log saved to: {LOG_FILE}")


if __name__ == "__main__":
    main()
