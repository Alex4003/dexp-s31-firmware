"""Build concept-v1 firmware: 5-item menu + new header/menu background + new digits/battery.

Adapted from work/dexp-menu-test-v1/build.py. Source IMG is hash-verified.
"""
from pathlib import Path
import hashlib
import importlib.util
import json
import struct
import sys

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = next(p for p in ROOT.iterdir() if p.is_dir() and p.name.startswith('FW_L31'))
FW = SOURCE / 'firmware'
OUT = HERE / 'output'
OUT.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT / 'work/dexp-menu-audit'))
from audit_menu import VARIANTS, BIAS, CODE_OFFSET, crc_rkw, checksums, require

spec = importlib.util.spec_from_file_location('fat_reader', ROOT / 'work/dexp-s31-ui/fat16_replace.py')
fat_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fat_module)
Fat16 = fat_module.Fat16


def digest(data):
    return hashlib.sha256(data).hexdigest()


def branch(source, target):
    delta = target - source - 8
    require(delta % 4 == 0 and -(1 << 25) <= delta < (1 << 25), 'Branch out of range')
    return struct.pack('<I', 0xEA000000 | ((delta >> 2) & 0xFFFFFF))


# ---------------------------------------------------------------- sprites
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


def draw_battery(level, w=32, h=16, ink=0):
    im = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(im)
    d.rectangle((1, 1, w - 5, h - 2), outline=ink, width=2)
    d.rectangle((w - 4, 5, w - 2, h - 6), fill=ink)
    fw = int(round((w - 7 - 4) * level))
    if fw > 0:
        d.rectangle((4, 4, 4 + fw - 1, h - 5), fill=ink)
    return im


def draw_bolt(w=32, h=16, ink=0):
    im = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(im)
    d.polygon([(17, 1), (10, 8), (15, 8), (12, 15), (21, 7), (16, 7)], fill=ink)
    return im


def make_background():
    W, H = 758, 1024
    bg = Image.new('L', (W, H), 255)
    d = ImageDraw.Draw(bg)
    d.rectangle((0, 0, 386, 62), fill=0)          # header band (title drawn white by code)
    for x in range(32, 726, 4):                   # dotted header separator
        d.rectangle((x, 64, x + 1, 65), fill=0)
    for y in [184, 299, 414, 529, 644]:           # dotted menu separators
        for x in range(32, 726, 4):
            d.rectangle((x, y, x + 1, y + 1), fill=0)
    return bg


def fill_fraction(im):
    inner = im.crop((3, 3, im.width - 3, im.height - 3))
    return sum(1 for p in inner.getdata() if p < 128) / (inner.width * inner.height)


# ---------------------------------------------------------------- build
def main():
    manifest = {'name': 'DEXP concept v3 (reading fonts +33%)', 'runtime_tested': False,
                'menu': ['История', 'Книги', 'Поиск книг', 'Файлы', 'Опции'],
                'style': 'Concept: black header band, dotted separators, new pixel clock digits and battery',
                'patches': {}, 'sprite_ids': {}, 'verification': {}}
    replacements = {}

    # 1) BASE.RKW: five-item patch (same as test-v1)
    for directory, (table, count, expected) in VARIANTS.items():
        name = directory + '/BASE.RKW'
        original = (FW / name).read_bytes()
        require(digest(original) == expected, 'Unexpected original ' + name)
        require(all(v['computed'] == v['stored'] for v in checksums(original).values()), 'Original CRC failure')
        data = bytearray(original)
        edits = []

        def edit(offset, before, after, purpose):
            require(data[offset:offset + len(before)] == before, f'{name}: unexpected bytes at {offset:x}')
            require(len(before) == len(after), 'Size-changing edit')
            data[offset:offset + len(after)] = after
            edits.append({'offset': hex(offset), 'before': before.hex(), 'after': after.hex(), 'purpose': purpose})

        records = [original[table + i * 16:table + (i + 1) * 16] for i in range(8)]
        new_rows = bytearray()
        for slot, source_index in enumerate([0, 1, 2, 3, 7]):
            r = bytearray(records[source_index])
            struct.pack_into('<HH', r, 4, 0, [108, 224, 340, 455, 570][slot])
            new_rows.extend(r)
        edit(table, original[table:table + 80], bytes(new_rows), 'Five full menu records, x=0')
        edit(count, bytes.fromhex('0820a0e3'), bytes.fromhex('0520a0e3'), 'Menu count 8 to 5')
        shift = 0 if directory == 'SYSTEM' else -0x1C
        edit(0x6004FF58 + shift - BIAS, bytes.fromhex('5f1080e2'), bytes.fromhex('301080e2'), 'Text left inset 95 to 48')
        edit(0x6004FF94 + shift - BIAS, bytes.fromhex('280080e2'), bytes.fromhex('300080e2'), 'Underline left inset 40 to 48')
        src, dst = 0x60050354 + shift, 0x60050424 + shift
        edit(src - BIAS, bytes.fromhex('00005ee3'), branch(src, dst), 'Ignore removed coordinate rows 6-8')
        edit(len(data) - 8, original[-8:-4], struct.pack('<I', crc_rkw(data[CODE_OFFSET:-8])), 'Refresh body CRC')
        edit(len(data) - 4, original[-4:], struct.pack('<I', crc_rkw(data[:-4])), 'Refresh file CRC')
        require(all(v['computed'] == v['stored'] for v in checksums(data).values()), 'Output CRC failure')
        require(len(data) == len(original), 'BASE size changed')
        replacements[name] = bytes(data)
        manifest['patches'][name] = {'source_sha256': expected, 'output_sha256': digest(data), 'edits': edits}

    # 2) BMP0.BIN: background + digits + battery
    bitmap_path = 'RESOURCE/BID/BMP0.BIN'
    original = (FW / bitmap_path).read_bytes()
    require(digest(original) == 'cecf7ebb7fe1c0fa707cd93c39b1da1eb4d98da050c3991b0d82c6d9b3ced29c', 'Unexpected bitmap source')
    bmp = bytearray(original)

    def sprite_meta(idv):
        size, offset = struct.unpack_from('<II', original, 0x800 + (idv - 0xB000) * 8)
        w, h, bpp, fmt = struct.unpack_from('<4H', original, offset)
        return size, offset, w, h

    def replace(idv, im, label):
        size, offset, w, h = sprite_meta(idv)
        require((w, h) == im.size, f'{label}: dimension mismatch {hex(idv)}')
        require(size == 14 + w * h, f'{label}: size mismatch {hex(idv)}')
        bmp[offset + 14:offset + size] = im.tobytes()
        manifest['sprite_ids'][hex(idv)] = label

    # background
    replace(0xB1F8, make_background(), 'main-menu background')

    # clock digits: black set (B17E..B187) and white set (B0B3..B0BC)
    for i, sid in enumerate(range(0xB17E, 0xB188)):
        replace(sid, draw_digit(str(i), ink=0), f'black digit {i}')
    for i, sid in enumerate(range(0xB0B3, 0xB0BD)):
        replace(sid, draw_digit(str(i), ink=255), f'white digit {i}')
    replace(0xB18F, draw_slash(0), 'slash')

    # battery: both sets, levels from current fill fraction; bolts kept as bolts
    bolts = {0xB213, 0xB214, 0xB27B}
    for idv in list(range(0xB209, 0xB215)) + list(range(0xB276, 0xB27C)):
        im = Image.frombytes('L', (32, 16), original[sprite_meta(idv)[1] + 14:sprite_meta(idv)[1] + 14 + 32 * 16])
        if idv in bolts:
            replace(idv, draw_bolt(), f'bolt {hex(idv)}')
        else:
            replace(idv, draw_battery(fill_fraction(im)), f'battery {hex(idv)}')

    require(len(bmp) == len(original), 'BMP0 size changed')
    replacements[bitmap_path] = bytes(bmp)
    manifest['patches'][bitmap_path] = {'source_sha256': digest(original), 'output_sha256': digest(bytes(bmp))}

    # 2c) reading CSS: body +33%, tags with explicit font-size < 100% x1.2
    import re as _re

    def fit_css(text: str, orig_len: int) -> str:
        t = _re.sub(r'/\*.*?\*/', '', text, flags=_re.S)
        m = _re.search(r'body\s*\{([^}]*)\}', t)
        if m:
            inner = m.group(1).rstrip()
            if not inner.endswith(';'):
                inner += ';'
            t = t[:m.start(1)] + inner + ' font-size: 133%' + t[m.end(1):]
        t = _re.sub(r'font-size\s*:\s*70%', 'font-size: 84%', t)
        t = _re.sub(r'font-size\s*:\s*80%', 'font-size: 96%', t)
        if len(t) > orig_len:
            t = _re.sub(r'[ \t]+', ' ', t)
            t = _re.sub(r'\n+', '\n', t)
        require(len(t) <= orig_len, 'CSS too big: ' + str(len(t)))
        return t + ' ' * (orig_len - len(t))

    for css in ['fb2.CSS', 'epub.CSS', 'txt.CSS', 'htm.CSS', 'mobi.CSS', 'rtf.CSS', 'pdb.CSS', 'chm.CSS']:
        path = 'FONT/' + css
        orig_bytes = (FW / path).read_bytes()
        orig_len = len(orig_bytes)
        new_text = fit_css(orig_bytes.decode('latin1'), orig_len)
        repl = new_text.encode('latin1')
        require(len(repl) == orig_len, 'CSS length mismatch: ' + css)
        replacements[path] = repl
        manifest['patches'][path] = {'size': orig_len, 'body_font_size': '133%',
                                      'adjusted': {'70%': '84%', '80%': '96%'}}

    # 3) rebuild IMG
    image_source = SOURCE / 'Dexp_S31_xcd_v21.06.02.img'
    image = image_source.read_bytes()
    require(image[:4] == b'RKFW', 'Wrong outer container')
    require(hashlib.md5(image[:-32]).hexdigest().encode() == image[-32:] == b'523fda67ce031b1f85dcbddf2f1a522d', 'Unexpected original IMG checksum')
    volume_start = 148348
    sector_count = struct.unpack_from('<I', image, volume_start + 32)[0]
    volume_end = volume_start + sector_count * 512
    require(volume_end == len(image) - 32, 'Unexpected FAT bounds')
    volume = Fat16(bytearray(image[volume_start:volume_end]))
    allowed = []
    for name, replacement in replacements.items():
        cluster, length = volume.find(name)
        require(length == len(replacement), 'File length mismatch: ' + name)
        for c in volume.clusters(cluster):
            allowed.append((volume.cluster_offset(c), volume.cluster_offset(c) + volume.spc * volume.bps))
        volume.replace(name, (FW / name).read_bytes(), replacement)
    before = image[volume_start:volume_end]
    after = bytes(volume.data)
    cursor = 0
    for start, end in sorted(allowed):
        require(before[cursor:start] == after[cursor:start], 'Change outside selected file clusters')
        cursor = max(cursor, end)
    require(before[cursor:] == after[cursor:], 'Unexpected trailing volume change')
    result = bytearray(image)
    result[volume_start:volume_end] = after
    result[-32:] = hashlib.md5(result[:-32]).hexdigest().encode('ascii')
    require(len(result) == len(image) and result[:volume_start] == image[:volume_start], 'Boot/container headers changed')
    output_image = OUT / 'Dexp_S31_v21.06.02_concept-v3.img'
    require(not output_image.exists(), 'Output exists; use a new version')
    output_image.write_bytes(result)
    written = output_image.read_bytes()
    reread = Fat16(bytearray(written[volume_start:volume_end]))
    for name, replacement in replacements.items():
        cluster, length = reread.find(name)
        require(reread.read_chain(cluster, length) == replacement, 'Re-extraction failed: ' + name)
    require(hashlib.md5(written[:-32]).hexdigest().encode() == written[-32:], 'Final MD5 failed')
    manifest['verification'] = {'re_extracted_files_equal': True, 'outer_md5': written[-32:].decode(),
                                 'size': len(written), 'output_img_sha256': digest(written)}
    (OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT / 'SHA256SUMS.txt').write_text(digest(written) + '  ' + output_image.name + '\n', encoding='ascii')
    print('Built:', output_image)
    print('SHA256:', digest(written))


if __name__ == '__main__':
    main()
