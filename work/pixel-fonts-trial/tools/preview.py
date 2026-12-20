"""Render contact sheets / e-ink page mocks for candidate pixel fonts."""
import io
import os
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw")
OUT = os.path.join(ROOT, "preview")

PANG = "Съешь же ещё этих мягких французских булок, да выпей чаю."
ALPH = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ абвгдеёжзийклмнопрстуфхцчшщъыьэюя 0123456789 «№»"
LATIN = "The quick brown fox jumps over the lazy dog 0123456789"

SYSTEM = "C:/Windows/Fonts/segoeui.ttf"


def load(path, size):
    """Load via bytes: FreeType on Windows chokes on non-ASCII paths."""
    with open(path, "rb") as fh:
        return ImageFont.truetype(io.BytesIO(fh.read()), size)


def bit(img):
    """Simulate 1-bit e-ink: grayscale then threshold."""
    g = img.convert("L").point(lambda v: 0 if v < 128 else 255)
    return g.convert("1")


def sheet(fonts, path, width=1000):
    rows = []
    height = 0
    label_h = 26
    for f in fonts:
        font16 = load(f["path"], 16)
        font22 = load(f["path"], 22)
        h = label_h + 16 + 4 + 22 + 12
        rows.append((f, font16, font22, height, h))
        height += h + 14
    img = Image.new("L", (width, height + 20), 255)
    d = ImageDraw.Draw(img)
    small = load(SYSTEM, 13)
    y = 10
    for f, font16, font22, _top, h in rows:
        d.text((12, y), f["title"], font=small, fill=90)
        d.line((12, y + label_h - 6, width - 12, y + label_h - 6), fill=200)
        d.text((12, y + label_h), PANG, font=font16, fill=0)
        d.text((12, y + label_h + 20), ALPH, font=font16, fill=0)
        d.text((12, y + label_h + 24 + 22), PANG, font=font22, fill=0)
        y += h + 14
    bit(img).save(path)
    print("wrote", path)


def page(font, path, size=22, w=800, h=600):
    f = load(font["path"], size)
    small = load(font["path"], 14)
    img = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(img)
    d.text((30, 24), "Глава 1", font=load(font["path"], 30), fill=0)
    text = (
        "Иван Ильич, прокуратор Иудеи, вышел на балкон, и первый луч солнца, "
        "пробившийся сквозь утреннюю дымку, коснулся его лица. Он долго смотрел "
        "на город, раскинувшийся внизу, и думал о том, что этот день будет "
        "непохож на все предыдущие."
    )
    # naive wrap
    words = text.split()
    line, lines = "", []
    maxw = w - 60
    for word in words:
        probe = (line + " " + word).strip()
        if d.textlength(probe, font=f) <= maxw:
            line = probe
        else:
            lines.append(line)
            line = word
    lines.append(line)
    y = 80
    for ln in lines:
        d.text((30, y), ln, font=f, fill=0)
        y += int(f.size * 1.45)
    d.text((30, h - 30), "стр. 12 / 240", font=small, fill=0)
    bit(img).save(path)
    print("wrote", path)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    name = sys.argv[1] if len(sys.argv) > 1 else "sheet"
    fonts = []
    for line in sys.stdin.read().strip().splitlines():
        parts = line.split("|")
        if len(parts) < 3:
            continue
        fonts.append({"title": parts[0], "path": os.path.join(RAW, parts[1]), "key": parts[2]})
    sheet(fonts, os.path.join(OUT, f"{name}.png"))
    for f in fonts:
        page(f, os.path.join(OUT, f"page_{f['key']}.png"))

