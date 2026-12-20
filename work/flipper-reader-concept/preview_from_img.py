"""Render preview from the BUILT firmware's BMP0 to verify sprites landed."""
import struct
import sys
import importlib.util
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
spec = importlib.util.spec_from_file_location('fat', ROOT / 'work/dexp-s31-ui/fat16_replace.py')
fm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fm)
Fat16 = fm.Fat16

img = (HERE / 'output/Dexp_S31_v21.06.02_concept-v1.img').read_bytes()
vs = 148348
sc = struct.unpack_from('<I', img, vs + 32)[0]
vol = Fat16(bytearray(img[vs:vs + sc * 512]))
cluster, length = vol.find('RESOURCE/BID/BMP0.BIN')
bmp = vol.read_chain(cluster, length)


def get(idv):
    size, off = struct.unpack_from('<II', bmp, 0x800 + (idv - 0xB000) * 8)
    w, h = struct.unpack_from('<2H', bmp, off)
    return Image.frombytes('L', (w, h), bmp[off + 14:off + size])


def blit(canvas, sprite, x, y, key=127):
    sp = sprite.load()
    cp = canvas.load()
    for yy in range(sprite.height):
        for xx in range(sprite.width):
            v = sp[xx, yy]
            if v != key:
                cp[x + xx, y + yy] = v
    return canvas


bg = get(0xB1F8)
prev = bg.copy()
pd = ImageDraw.Draw(prev)
ft = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 30)
fm2 = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 26)
pd.text((20, 13), 'Меню', fill=255, font=ft)
# clock using built black digits B17E..B187
BLACK = list(range(0xB17E, 0xB188))
cx = 400
for ch in '29-05-2022 08:43':
    if ch.isdigit():
        blit(prev, get(BLACK[int(ch)]), cx, 22)
        cx += 12
    elif ch == ':':
        pd.rectangle((cx + 4, 27, cx + 5, 28), fill=0)
        pd.rectangle((cx + 4, 34, cx + 5, 35), fill=0)
        cx += 8
    elif ch == '-':
        pd.rectangle((cx + 2, 32, cx + 9, 33), fill=0)
        cx += 12
    else:
        cx += 8
b = get(0xB27A)
prev.paste(b, (700, 22), Image.eval(b, lambda v: 0 if v == 255 else 255))
for i, y in enumerate([108, 224, 340, 455, 570]):
    pd.text((48, y), ['История', 'Книги', 'Поиск книг', 'Файлы', 'Опции'][i], fill=0, font=fm2)
prev.save(HERE / 'preview_from_img.png')
print('ok', prev.size)
