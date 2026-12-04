"""Make a synthetic handwritten-style prescription photo for tests (no real patient, no patient name).
Run from backend/:  python scripts/make_test_prescription.py
Writes tests/fixtures/prescriptions/rx_synthetic.jpg. Uses the Windows "Ink Free" handwriting font."""
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "prescriptions" / "rx_synthetic.jpg"
FONT = Path("C:/Windows/Fonts/Inkfree.ttf")

LINES = [
    ("Rx", 64),
    ("1) Syp Levocetirizine 2.5mg/5ml", 44),
    ("      0+0+1   x 5 days", 44),
    ("2) Tab Augmentin 625mg", 44),
    ("      1+0+1   x 7 days   after meals", 44),
    ("3) Tab Panadol 500mg", 44),
    ("      SOS", 44),
]


def main() -> None:
    random.seed(7)
    img = Image.new("RGB", (1100, 900), (250, 248, 240))
    d = ImageDraw.Draw(img)
    d.text((60, 30), "Dr. Demo Clinic  (synthetic test prescription)", font=ImageFont.truetype(str(FONT), 30),
           fill=(40, 40, 90))
    d.line((60, 80, 1040, 80), fill=(120, 120, 160), width=2)
    y = 110
    for text, size in LINES:
        font = ImageFont.truetype(str(FONT), size)
        d.text((70 + random.randint(-6, 6), y), text, font=font, fill=(25, 35, 110))
        y += size + 40
    img = img.rotate(-1.2, expand=False, fillcolor=(250, 248, 240)).filter(ImageFilter.GaussianBlur(0.6))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, "JPEG", quality=88)
    print(OUT)


if __name__ == "__main__":
    main()
