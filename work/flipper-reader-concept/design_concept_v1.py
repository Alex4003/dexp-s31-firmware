"""Concept v1: new digits/battery (transparent 127), clean header, dotted menu."""
import struct
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
FW = next(p for p in ROOT.iterdir() if p.is_dir() and p.name.startswith("FW_L31")) / "firmware"
OUT = Path(__file__).resolve().parent

data = (FW / "RESOURCE/BID/BMP0.BIN").read_bytes()
index = struct.unpack_from("<I", data, 0x30)[0]


def get_img(idv):
    size, off = struct.unpack_from("<II", data, index + (idv - 0xB000) * 8)
    w, h = struct.unpack_from("<2H", data, off)
    return Image.frombytes("L", (w, h), data[off + 14:off + size])


def blit(canvas, sprite, x, y, key=127):
    if canvas.mode != "L":
        canvas = canvas.convert("L")
    sp = sprite.load()
    cp = canvas.load()
    for yy in range(sprite.height):
        for xx in range(sprite.width):
            v = sp[xx, yy]
            if v != key:
                cp[x + xx, y + yy] = v
    return canvas


GLYPHS = {
    "0": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11111", "00010", "00100", "00010", "00001", "10001", "01110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
}


def draw_digit(ch, ink=0, scale=2):
    im = Image.new("L", (12, 19), 127)
    d = ImageDraw.Draw(im)
    rows = GLYPHS[ch]
    gw, gh = 5 * scale, 7 * scale
    ox, oy = (12 - gw) // 2, (19 - gh) // 2
    for ry, row in enumerate(rows):
        for rx, c in enumerate(row):
            if c == "1":
                d.rectangle((ox + rx * scale, oy + ry * scale,
                             ox + rx * scale + scale - 1, oy + ry * scale + scale - 1), fill=ink)
    return im


def draw_slash(ink=0):
    im = Image.new("L", (12, 19), 127)
    d = ImageDraw.Draw(im)
    for i in range(10, 19):
        d.rectangle((8 - (i - 10), i, 8 - (i - 10) + 1, i + 1), fill=ink)
    return im


def draw_battery(level, size=(32, 16), ink=0):
    w, h = size
    im = Image.new("L", (w, h), 127)
    d = ImageDraw.Draw(im)
    d.rectangle((1, 1, w - 5, h - 2), outline=ink, width=2)
    d.rectangle((w - 4, 5, w - 2, h - 6), fill=ink)
    ix0, ix1 = 4, w - 7
    iy0, iy1 = 4, h - 5
    fw = int(round((ix1 - ix0) * level))
    if fw > 0:
        d.rectangle((ix0, iy0, ix0 + fw - 1, iy1), fill=ink)
    return im


new = {}
BLACK_DIGITS = list(range(0xB17E, 0xB188))
WHITE_DIGITS = list(range(0xB0B3, 0xB0BD))
for i, sid in enumerate(BLACK_DIGITS):
    new[sid] = draw_digit(str(i), ink=0)
for i, sid in enumerate(WHITE_DIGITS):
    new[sid] = draw_digit(str(i), ink=255)
new[0xB18F] = draw_slash(0)
for idv in range(0xB276, 0xB27B):
    im = get_img(idv)
    inner = im.crop((3, 3, 29, 13))
    f = sum(1 for p in inner.getdata() if p < 128) / (inner.width * inner.height)
    new[idv] = draw_battery(min(1.0, max(0.0, f)))
bolt = Image.new("L", (32, 16), 127)
bd = ImageDraw.Draw(bolt)
bd.polygon([(17, 1), (10, 8), (15, 8), (12, 15), (21, 7), (16, 7)], fill=0)
new[0xB27B] = bolt

# background
W, H = 758, 1024
bg = Image.new("L", (W, H), 255)
d = ImageDraw.Draw(bg)
d.rectangle((0, 0, 386, 62), fill=0)
for x in range(32, 726, 4):
    d.rectangle((x, 64, x + 1, 65), fill=0)
for y in [184, 299, 414, 529, 644]:
    for x in range(32, 726, 4):
        d.rectangle((x, y, x + 1, y + 1), fill=0)
bg.save(OUT / "new_background.png")


def digits_text(canvas, text, x, y, ink=0):
    cx = x
    for ch in text:
        if ch.isdigit():
            blit(canvas, new[BLACK_DIGITS[int(ch)]], cx, y)
            cx += 12
        elif ch == "/":
            blit(canvas, new[0xB18F], cx, y)
            cx += 12
        elif ch == ":":
            dd = ImageDraw.Draw(canvas)
            dd.rectangle((cx + 4, y + 5, cx + 5, y + 6), fill=ink)
            dd.rectangle((cx + 4, y + 12, cx + 5, y + 13), fill=ink)
            cx += 8
        elif ch == "-":
            dd = ImageDraw.Draw(canvas)
            dd.rectangle((cx + 2, y + 10, cx + 9, y + 11), fill=ink)
            cx += 12
        else:
            cx += 8


prev = bg.copy()
pd = ImageDraw.Draw(prev)
try:
    font_t = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 30)
    font_m = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 26)
except Exception:
    font_t = font_m = ImageFont.load_default()
pd.text((20, 13), "Меню", fill=255, font=font_t)
digits_text(prev, "29-05-2022 08:43", 400, 22, ink=0)
blit(prev, new[0xB27A], 700, 22, key=127)
for i, y in enumerate([108, 224, 340, 455, 570]):
    pd.text((48, y), ["История", "Книги", "Поиск книг", "Файлы", "Опции"][i], fill=0, font=font_m)
prev.save(OUT / "concept_preview.png")

# digits sheet
sh = Image.new("L", (10 * 52 + 20, 2 * 80 + 40), 255)
for i, sid in enumerate(BLACK_DIGITS):
    blit(sh, new[sid].resize((48, 76), Image.NEAREST), 10 + i * 52, 4)
for i, sid in enumerate(WHITE_DIGITS):
    tile = Image.new("L", (52, 80), 0)
    blit(tile, new[sid].resize((48, 76), Image.NEAREST), 2, 2)
    sh.paste(tile, (10 + i * 52, 84))
sh.save(OUT / "new_digits.png")

# battery sheet
bs = Image.new("L", (6 * 210 + 10, 100), 255)
for i, idv in enumerate(range(0xB276, 0xB27A + 1)):
    blit(bs, new[idv].resize((160, 80), Image.NEAREST), 10 + i * 210, 10)
blit(bs, new[0xB27B].resize((160, 80), Image.NEAREST), 10 + 5 * 210, 10)
bs.save(OUT / "new_battery.png")
print("ok")
