"""Inspect BMP0.BIN: enumerate all images, find small icons (battery, clock digits)."""
import struct
from collections import Counter
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
FW = next(p for p in ROOT.iterdir() if p.is_dir() and p.name.startswith("FW_L31")) / "firmware"
OUT = Path(__file__).resolve().parent

data = (FW / "RESOURCE/BID/BMP0.BIN").read_bytes()
index = struct.unpack_from("<I", data, 0x30)[0]
count = struct.unpack_from("<H", data, 0x3E)[0]
print("index", hex(index), "count", count)

imgs = []
for i in range(count):
    size, offset = struct.unpack_from("<II", data, index + i * 8)
    w, h, bpp, fmt = struct.unpack_from("<4H", data, offset)
    imgs.append((0xB000 + i, w, h, bpp, fmt, size, offset))

dims = Counter((w, h) for _, w, h, _, _, _, _ in imgs)
print("distinct dims", len(dims))
print("top dims:")
for (w, h), c in dims.most_common(25):
    print(f"  {w}x{h}: {c}")

print("\nfonts:")
for f in ["ft12.BIN", "ft16.BIN", "ft24.BIN"]:
    d = (FW / "RESOURCE/FONT" / f).read_bytes()
    print(f, len(d), d[:48].hex())

small = [im for im in imgs if im[2] <= 40]
print("\nsmall images (h<=40):", len(small))
for idv, w, h, bpp, fmt, size, off in small:
    print(f"  0x{idv:04X} {w}x{h} bpp={bpp} fmt={fmt} size={size}")

# contact sheet of small images at 3x
SCALE = 3
COLS = 10
CELL = 120
rows = (len(small) + COLS - 1) // COLS
sheet = Image.new("L", (COLS * CELL, rows * CELL + 20), 255)
draw = ImageDraw.Draw(sheet)
for k, (idv, w, h, bpp, fmt, size, off) in enumerate(small):
    im = Image.frombytes("L", (w, h), data[off + 14:off + size])
    im = im.resize((w * SCALE, h * SCALE), Image.NEAREST)
    cx, cy = (k % COLS) * CELL, (k // COLS) * CELL
    # invert for visibility on white
    inv = Image.eval(im, lambda v: 255 - v)
    sheet.paste(inv.convert("L"), (cx + 2, cy + 2))
    draw.text((cx + 2, cy + CELL - 16), f"{idv:04X} {w}x{h}", fill=0)
sheet.save(OUT / "bmp0_small_icons.png")
print("\nwrote bmp0_small_icons.png")
