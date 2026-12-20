"""Change only the last digit of the R12.6 software version on B458."""
from pathlib import Path
import sys
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'work/menu-editor'))
import firmware as fw


PATH = 'RESOURCE/BID/BMP0.BIN'
FONT = ROOT / 'pressstart.ttf'
RECORD = 0x458
SUFFIX = ' - R12.7'
VERSION = "21'06'02" + SUFFIX
RECT = (264, 108, 280, 124)  # final digit only, x1 and y1 exclusive


def apply(bm: bytearray) -> dict:
    """Keep the original text, header and RKR layout."""
    off, size = fw.bitmap_record(bm, RECORD)
    if (off, size) != (87405787, 255374):
        raise ValueError('Unexpected B458 record layout')
    record = memoryview(bm)[off:off + size]
    original = fw.digest(record)
    if original != '880ecd640e9cc8114a534c33f62d711d8b07150b5140eb83a7c1bc69a59d5f13':
        raise ValueError('Expected the R12.6 information panel')
    panel = Image.frombytes('L', (560, 456), bytes(record[14:]))
    old = panel.crop(RECT).tobytes()
    font = ImageFont.truetype(str(FONT), 16)
    x, y, x1, y1 = RECT
    glyph = Image.new('L', (x1 - x, y1 - y), 255)
    ImageDraw.Draw(glyph).text((0, 0), SUFFIX[-1], font=font, anchor='lt', fill=0)
    ink = glyph.tobytes()
    if fw.digest(ink) != 'd57658a4776e5be1d076bbab6483be596df67ead6c65e4d27fdfc465050acace':
        raise ValueError('Unexpected Press Start glyph for R12.7')
    for row in range(glyph.height):
        dst = 14 + (row + y) * panel.width + x
        src = row * glyph.width
        record[dst:dst + glyph.width] = ink[src:src + glyph.width]
    return dict(path=PATH, record=hex(RECORD), offset=off, size=size,
                version=VERSION, suffix=SUFFIX, rect=list(RECT),
                changed_pixels=sum(a != b for a, b in zip(old, ink)), original_record_sha256=original,
                updated_record_sha256=fw.digest(record))
