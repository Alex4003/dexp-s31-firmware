"""Verify preview.html embeds and that compact fonts render Cyrillic."""
import base64
import hashlib
import io
import os
import re

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, "preview", "preview.html")
COMPACT = os.path.join(ROOT, "fonts", "compact")
FONTS = os.path.join(ROOT, "fonts")

ALPHA = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя"


def main():
    html = open(HTML, encoding="utf-8").read()
    blobs = re.findall(r"base64,([A-Za-z0-9+/=]+)\)", html)
    print(f"@font-face blocks: {len(blobs)}")
    by_hash = {}
    for name in os.listdir(COMPACT):
        data = open(os.path.join(COMPACT, name), "rb").read()
        by_hash[hashlib.sha256(data).hexdigest()] = name
    for blob in blobs:
        raw = base64.b64decode(blob)
        h = hashlib.sha256(raw).hexdigest()
        print(f"  embedded {len(raw):>7} B  -> {by_hash.get(h, 'NO MATCH')}")

    print("\nrender smoke test (compact fonts):")
    for name in sorted(os.listdir(COMPACT)):
        path = os.path.join(COMPACT, name)
        data = open(path, "rb").read()
        f = TTFont(io.BytesIO(data))
        cmap = f.getBestCmap()
        missing = [ch for ch in ALPHA if ord(ch) not in cmap]
        fstype = f["OS/2"].fsType
        img = Image.new("L", (720, 34), 255)
        d = ImageDraw.Draw(img)
        font = ImageFont.truetype(io.BytesIO(data), 20)
        d.text((2, 2), "Съешь ещё этих мягких булок — 0123456789", font=font, fill=0)
        ink = sum(1 for p in img.getdata() if p < 128)
        print(f"  {name:<28} glyphs={f['maxp'].numGlyphs:<4} missing={''.join(missing) or '-':<4} "
              f"fsType={fstype} ink_px={ink}")
    for name in sorted(os.listdir(FONTS)):
        path = os.path.join(FONTS, name)
        if not os.path.isfile(path) or not name.lower().endswith(".ttf"):
            continue
        f = TTFont(path, lazy=True)
        print(f"  full {name:<30} fsType={f['OS/2'].fsType} glyphs={f['maxp'].numGlyphs}")


if __name__ == "__main__":
    main()
