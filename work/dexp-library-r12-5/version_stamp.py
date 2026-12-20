"""Extend the factory software version on the B458 information panel."""
from pathlib import Path
import sys
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'work/menu-editor'))
import firmware as fw


PATH = 'RESOURCE/BID/BMP0.BIN'
FONT = ROOT / 'pressstart.ttf'
RECORD = 0x458
VERSION = "21'06'02 - R12.5"
SUFFIX = ' - R12.5'
RECT = (152, 108, 280, 124)  # x1, y1 exclusive


def apply(bm: bytearray) -> dict:
    """Draw only the new suffix. Keep the original text, header and RKR layout."""
    off, size = fw.bitmap_record(bm, RECORD)
    if (off, size) != (87405787, 255374):
        raise ValueError('Unexpected B458 record layout')
    record = memoryview(bm)[off:off + size]
    original = fw.digest(record)
    if original != '2c757c0761af325be9a9fe62fa08c50fc4182411bc2477d1124ab0ad0bae1bb8':
        raise ValueError('Expected the original R11.1 information panel')
    panel = Image.frombytes('L', (560, 456), bytes(record[14:]))
    if panel.crop(RECT).getextrema() != (255, 255):
        raise ValueError('The version suffix would cover existing pixels')
    font = ImageFont.truetype(str(FONT), 16)
    x, y, x1, y1 = RECT
    glyphs = Image.new('L', (x1 - x, y1 - y), 255)
    # Draw once to retain the hyphen and period on the common baseline.
    ImageDraw.Draw(glyphs).text((0, 0), SUFFIX, font=font, anchor='lt', fill=0)
    ink = glyphs.tobytes()
    if fw.digest(ink) != '57138a2b9ebf2a0c7d79fd15b248144e953d40c450998980b8c9beb65a027325':
        raise ValueError('Unexpected Press Start glyphs for R12.5')
    for row in range(glyphs.height):
        dst = 14 + (row + y) * panel.width + x
        src = row * glyphs.width
        record[dst:dst + glyphs.width] = ink[src:src + glyphs.width]
    return dict(path=PATH, record=hex(RECORD), offset=off, size=size,
                version=VERSION, suffix=SUFFIX, rect=list(RECT),
                changed_pixels=ink.count(0), original_record_sha256=original,
                updated_record_sha256=fw.digest(record))
