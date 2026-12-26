from pathlib import Path
import fitz
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
PDF_DIR = ROOT / "data" / "raw" / "labeled"
OUTPUT = ROOT / "artifacts" / "near_duplicate_contact_sheet.png"

CANDIDATE_IDS = [
    "fklk0189",
    "pyfm0189",
    "nlbw0181",
    "rxbw0181",
    "jhlk0189",
    "fqxk0189",
    "hgkk0189",
]

TILE_W, TILE_H = 360, 500
LABEL_H = 35
COLS = 3
ROWS = (len(CANDIDATE_IDS) + COLS - 1) // COLS

sheet = Image.new(
    "RGB",
    (COLS * TILE_W, ROWS * (TILE_H + LABEL_H)),
    "white"
)
draw = ImageDraw.Draw(sheet)
font = ImageFont.load_default()

for index, doc_id in enumerate(CANDIDATE_IDS):
    pdf_path = PDF_DIR / f"{doc_id}.pdf"

    if not pdf_path.exists():
        print(f"Missing PDF: {doc_id}")
        continue

    with fitz.open(pdf_path) as pdf:
        page = pdf[0]
        pix = page.get_pixmap(matrix=fitz.Matrix(0.7, 0.7), alpha=False)
        image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

    image.thumbnail((TILE_W - 20, TILE_H - 20))

    col = index % COLS
    row = index // COLS
    x = col * TILE_W
    y = row * (TILE_H + LABEL_H)

    draw.text((x + 10, y + 8), f"{doc_id} (page 1)", fill="black", font=font)

    image_x = x + (TILE_W - image.width) // 2
    image_y = y + LABEL_H + (TILE_H - image.height) // 2
    sheet.paste(image, (image_x, image_y))

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
sheet.save(OUTPUT)

print(f"Contact sheet saved: {OUTPUT}")
print(f"Documents included: {len(CANDIDATE_IDS)}")
