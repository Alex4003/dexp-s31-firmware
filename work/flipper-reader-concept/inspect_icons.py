"""Export candidate icon groups from BMP0.BIN (digits, battery, small icons)."""
import struct
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
FW = next(p for p in ROOT.iterdir() if p.is_dir() and p.name.startswith("FW_L31")) / "firmware"
OUT = Path(__file__).resolve().parent

data = (FW / "RESOURCE/BID/BMP0.BIN").read_bytes()
index = struct.unpack_from("<I", data, 0x30)[0]
count = struct.unpack_from("<H", data, 0x3E)[0]

imgs = []
for i in range(count):
    size, offset = struct.unpack_from("<II", data, index + i * 8)
    w, h, bpp, fmt = struct.unpack_from("<4H", data, offset)
    imgs.append((0xB000 + i, w, h, size, offset))


def sheet(group, name, scale, cols):
    if not group:
        return
    cell_w = max(w for _, w, h, _, _ in group) * scale + 8
    cell_h = max(h for _, w, h, _, _ in group) * scale + 22
    rows = (len(group) + cols - 1) // cols
    canvas = Image.new("L", (cols * cell_w, rows * cell_h), 255)
    d = ImageDraw.Draw(canvas)
    for k, (idv, w, h, size, off) in enumerate(group):
        im = Image.frombytes("L", (w, h), data[off + 14:off + size])
        im = im.resize((w * scale, h * scale), Image.NEAREST)
        inv = Image.eval(im, lambda v: 255 - v)
        cx, cy = (k % cols) * cell_w, (k // cols) * cell_h
        canvas.paste(inv.convert("L"), (cx + 4, cy + 2))
        d.text((cx + 2, cy + h * scale + 4), f"{idv:04X} {w}x{h}", fill=0)
    canvas.save(OUT / name)
    print("wrote", name, len(group))


# group by dimensions of interest
sheet([im for im in imgs if im[1] == 12 and im[2] == 19], "g_12x19.png", 8, 11)
sheet([im for im in imgs if im[1] == 32 and im[2] == 16], "g_32x16.png", 6, 9)
sheet([im for im in imgs if im[1] == 12 and im[2] == 11], "g_12x11.png", 10, 7)
sheet([im for im in imgs if im[1] == 16 and im[2] == 16], "g_16x16.png", 8, 8)
sheet([im for im in imgs if im[1] == 22 and im[2] == 22], "g_22x22.png", 10, 4)
sheet([im for im in imgs if im[1] == 14 and im[2] == 14], "g_14x14.png", 12, 4)
