"""Explore header banner geometry and battery sprites at high zoom."""
import struct
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
FW = next(p for p in ROOT.iterdir() if p.is_dir() and p.name.startswith("FW_L31")) / "firmware"
OUT = Path(__file__).resolve().parent

data = (FW / "RESOURCE/BID/BMP0.BIN").read_bytes()
index = struct.unpack_from("<I", data, 0x30)[0]
count = struct.unpack_from("<H", data, 0x3E)[0]


def img(idv):
    size, offset = struct.unpack_from("<II", data, index + (idv - 0xB000) * 8)
    w, h, bpp, fmt = struct.unpack_from("<4H", data, offset)
    return Image.frombytes("L", (w, h), data[offset + 14:offset + size])


# top strip of main-menu background
b = img(0xB1F8)
b.crop((0, 0, 758, 120)).save(OUT / "b1f8_top.png")
print("b1f8_top.png written")

# battery sprites at 10x
batt_ids = list(range(0xB209, 0xB215)) + list(range(0xB276, 0xB27C))
SCALE = 10
cell_w = 32 * SCALE + 12
cell_h = 16 * SCALE + 24
cols = 6
rows = (len(batt_ids) + cols - 1) // cols
sheet = Image.new("L", (cols * cell_w, rows * cell_h), 200)
d = ImageDraw.Draw(sheet)
for k, idv in enumerate(batt_ids):
    im = img(idv).resize((32 * SCALE, 16 * SCALE), Image.NEAREST)
    cx, cy = (k % cols) * cell_w, (k // cols) * cell_h
    sheet.paste(im, (cx + 6, cy + 4))
    d.text((cx + 6, cy + cell_h - 18), f"{idv:04X}", fill=0)
sheet.save(OUT / "batt_10x.png")
print("batt_10x.png written", len(batt_ids), "sprites")
