"""Build a separate DEXP main-menu test image from hash-verified originals."""
from pathlib import Path
import hashlib
import importlib.util
import json
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = ROOT / 'FW_L31&amp;amp;S31_xcd_v21.06.02'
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


def main():
    replacements = {}
    manifest = {'name': 'DEXP main menu test v1', 'runtime_tested': False,
                'menu': ['История', 'Книги', 'Поиск книг', 'Файлы', 'Опции'],
                'style': 'White background, left aligned text, dotted dividers, original font and underline focus',
                'patches': {}, 'verification': {}}
    asm_plan = {'items': []}
    for directory, (table, count, expected) in VARIANTS.items():
        name = directory + '/BASE.RKW'
        original = (FW / name).read_bytes()
        require(digest(original) == expected, 'Unexpected original ' + name)
        require(all(v['computed'] == v['stored'] for v in checksums(original).values()), 'Original CRC failure')
        data = bytearray(original)
        edits = []

        def edit(offset, before, after, purpose, asm=False):
            require(data[offset:offset + len(before)] == before, f'{name}: unexpected bytes at {offset:x}')
            require(len(before) == len(after), 'Size-changing edit')
            data[offset:offset + len(after)] = after
            edits.append({'offset': hex(offset), 'va': hex(offset + BIAS), 'before': before.hex(),
                          'after': after.hex(), 'purpose': purpose})
            if asm:
                asm_plan['items'].append({'addr': hex(offset + BIAS), 'bytes': after.hex()})

        records = [original[table + i * 16:table + (i + 1) * 16] for i in range(8)]
        require([struct.unpack_from('<I', r, 12)[0] for r in records] == [0, 1, 10, 3, 2, 13, 14, 5], 'Unexpected actions')
        new_rows = bytearray()
        for slot, source_index in enumerate([0, 1, 2, 3, 7]):
            r = bytearray(records[source_index])
            struct.pack_into('<HH', r, 4, 0, [108, 224, 340, 455, 570][slot])
            new_rows.extend(r)
        edit(table, original[table:table + 80], bytes(new_rows), 'Five full menu records, x=0; text offset added by renderer')
        edit(count, bytes.fromhex('0820a0e3'), bytes.fromhex('0520a0e3'), 'Menu count 8 to 5', True)
        shift = 0 if directory == 'SYSTEM' else -0x1C
        edit(0x6004FF58 + shift - BIAS, bytes.fromhex('5f1080e2'), bytes.fromhex('301080e2'), 'Text left inset 95 to 48', True)
        edit(0x6004FF94 + shift - BIAS, bytes.fromhex('280080e2'), bytes.fromhex('300080e2'), 'Underline left inset 40 to 48', True)
        src, dst = 0x60050354 + shift, 0x60050424 + shift
        edit(src - BIAS, bytes.fromhex('00005ee3'), branch(src, dst), 'Ignore removed coordinate rows 6-8; return normally', True)
        edit(len(data) - 8, original[-8:-4], struct.pack('<I', crc_rkw(data[CODE_OFFSET:-8])), 'Refresh body CRC')
        edit(len(data) - 4, original[-4:], struct.pack('<I', crc_rkw(data[:-4])), 'Refresh file CRC')
        crc = checksums(data)
        require(all(v['computed'] == v['stored'] for v in crc.values()), 'Output CRC failure')
        require([struct.unpack_from('<I', data, table + i * 16 + 12)[0] for i in range(5)] == [0, 1, 10, 3, 5], 'Output actions')
        require(len(data) == len(original), 'BASE size changed')
        replacements[name] = bytes(data)
        manifest['patches'][name] = {'source_sha256': expected, 'output_sha256': digest(data), 'edits': edits, 'checksums': crc}

    # New code-native UI geometry. Raster and SVG are generated from the same rectangles.
    # No existing image is retouched. The resource container's headers and dimensions stay intact.
    shapes = [(16, 8, 368, 54, 0)]
    for y in [184, 299, 414, 529, 644]:
        shapes.extend((x, y, 2, 2, 0) for x in range(32, 726, 4))
    background = Image.new('L', (758, 1024), 255)
    painter = ImageDraw.Draw(background)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="758" height="1024" viewBox="0 0 758 1024">', '<rect width="758" height="1024" fill="white"/>']
    for x, y, width, height, color in shapes:
        painter.rectangle((x, y, x + width - 1, y + height - 1), fill=color)
        svg.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="black"/>')
    svg.append('</svg>')
    (OUT / 'main-background.svg').write_text('\n'.join(svg), encoding='utf-8')
    background.save(OUT / 'main-background.png')
    bitmap_path = 'RESOURCE/BID/BMP0.BIN'
    original = (FW / bitmap_path).read_bytes()
    require(digest(original) == 'cecf7ebb7fe1c0fa707cd93c39b1da1eb4d98da050c3991b0d82c6d9b3ced29c', 'Unexpected bitmap source')
    size, offset = struct.unpack_from('<II', original, 0x800 + 0x1F8 * 8)
    require((size, offset) == (776206, 0x3EC1494), 'Unexpected background resource')
    require(struct.unpack_from('<4H', original, offset) == (758, 1024, 8, 4), 'Unexpected pixels')
    pixels = background.tobytes()
    data = original[:offset + 14] + pixels + original[offset + size:]
    require(len(data) == len(original), 'Bitmap size changed')
    require(data[:offset + 14] == original[:offset + 14] and data[offset + size:] == original[offset + size:], 'Other resources changed')
    replacements[bitmap_path] = data
    manifest['patches'][bitmap_path] = {'source_sha256': digest(original), 'output_sha256': digest(data),
        'resource_id': '0xB1F8', 'changed_pixel_span': [hex(offset + 14), hex(offset + size)],
        'all_other_bytes_identical': True}

    # Preview is a schematic: native device font metrics and live clock are not emulated.
    preview = background.copy()
    draw = ImageDraw.Draw(preview)
    font = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 32)
    draw.text((48, 14), 'Меню', fill=255, font=font)
    for label, y in zip(manifest['menu'], [108, 224, 340, 455, 570]):
        draw.text((48, y), label, fill=0, font=font)
    draw.rectangle((48, 176, 327, 181), fill=0)
    preview.save(OUT / 'menu-preview.png')

    image_source = SOURCE / 'Dexp_S31_xcd_v21.06.02.img'
    image = image_source.read_bytes()
    require(image[:4] == b'RKFW', 'Wrong outer container')
    require(hashlib.md5(image[:-32]).hexdigest().encode() == image[-32:] == b'523fda67ce031b1f85dcbddf2f1a522d', 'Unexpected original IMG checksum')
    volume_start = 148348
    sector_count = struct.unpack_from('<I', image, volume_start + 32)[0]
    volume_end = volume_start + sector_count * 512
    require(volume_end == len(image) - 32, 'Unexpected FAT bounds')
    volume = Fat16(bytearray(image[volume_start:volume_end]))
    # Track every allowed cluster span, including file slack, for an independent byte audit.
    allowed = []
    for name, replacement in replacements.items():
        cluster, length = volume.find(name)
        require(length == len(replacement), 'File length mismatch')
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
    output_image = OUT / 'Dexp_S31_v21.06.02_main-menu-test-v1.img'
    require(not output_image.exists(), 'Output exists; preserve it and use a new version directory')
    output_image.write_bytes(result)
    written = output_image.read_bytes()
    reread = Fat16(bytearray(written[volume_start:volume_end]))
    for name, replacement in replacements.items():
        cluster, length = reread.find(name)
        require(reread.read_chain(cluster, length) == replacement, 'Re-extraction failed: ' + name)
        destination = OUT / 'files' / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(replacement)
    require(hashlib.md5(written[:-32]).hexdigest().encode() == written[-32:], 'Final MD5 failed')
    manifest['verification'] = {'re_extracted_files_equal': True, 'only_selected_file_clusters_changed': True,
        'boot_and_container_headers_unchanged': True, 'bitmap_other_resources_unchanged': True,
        'outer_md5': written[-32:].decode(), 'size': len(written),
        'source_img_sha256': digest(image), 'output_img_sha256': digest(written)}
    (OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT / 'asm-plan.json').write_text(json.dumps(asm_plan, indent=2), encoding='utf-8')
    (OUT / 'SHA256SUMS.txt').write_text(digest(written) + '  ' + output_image.name + '\n', encoding='ascii')
    print('Built:', output_image)
    print('SHA256:', digest(written))
    print('Verified: internal CRCs, outer MD5, re-extraction, bounded file changes.')


if __name__ == '__main__':
    main()
