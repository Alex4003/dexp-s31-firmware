"""Device probe for new bitmap IDs, extra text and drawing order."""

import argparse
import copy
import json
import math
from pathlib import Path
import struct

from PIL import Image, ImageDraw, ImageFont

import firmware as fw
from options_firmware import branch


FONT = Path('C:/Windows/Fonts/arial.ttf')
NEW_FIRST = 0xb2a0
ORIGINAL_COUNT = 672
NEW_COUNT = 8
CAVE_START = 0x600501e8
CAVE_END = 0x60050424
LIVE_TEXT = 'НОВЫЙ ТЕКСТ'
MAIN_DRAWS = (
    (32, 720, NEW_FIRST+6, 8),
    (40, 214, NEW_FIRST+1, 8),
    (520, 730, NEW_FIRST, 8),
    (666, 730, 0xb253, 8),
    (48, 902, NEW_FIRST+4, 8),
    (104, 924, NEW_FIRST+5, 8),
    (310, 912, NEW_FIRST+2, 8),
    (448, 912, NEW_FIRST+2, 7),
    (586, 912, NEW_FIRST+3, 8),
    (710, 996, NEW_FIRST, 8),
)
LIST_DRAWS = (
    (32, 720, NEW_FIRST+6, 8),
    (300, 320, NEW_FIRST, 8),
    (520, 730, NEW_FIRST, 8),
    (666, 730, 0xb253, 8),
    (104, 924, NEW_FIRST+5, 8),
    (48, 902, NEW_FIRST+4, 8),
    (310, 912, NEW_FIRST+2, 8),
    (448, 912, NEW_FIRST+2, 7),
    (586, 912, NEW_FIRST+3, 8),
)


def font(size):
    return ImageFont.truetype(str(FONT), size)


def label(draw, xy, text, size=16, fill=0):
    draw.text(xy, text, font=font(size), fill=fill)


def assets():
    stamp = Image.new('L', (128, 64), 255)
    d = ImageDraw.Draw(stamp)
    d.rounded_rectangle((1, 1, 126, 62), radius=9, outline=0, width=3)
    d.polygon([(10, 14), (26, 19), (42, 14), (42, 42), (26, 47), (10, 42)], outline=0)
    d.line((26, 20, 26, 46), fill=0, width=2)
    label(d, (50, 20), 'NEW', 22)
    top = Image.new('L', (260, 55), 127)
    d = ImageDraw.Draw(top)
    d.line((4, 28, 180, 28), fill=0, width=3)
    d.rectangle((95, 10, 110, 45), fill=255)
    label(d, (188, 12), 'TOP', 20)
    transparent = Image.new('L', (112, 54), 127)
    d = ImageDraw.Draw(transparent)
    d.ellipse((6, 4, 54, 50), outline=0, width=3)
    d.rectangle((62, 16, 100, 38), fill=255)
    opaque = Image.new('L', transparent.size, 255)
    d = ImageDraw.Draw(opaque)
    d.ellipse((6, 4, 54, 50), outline=0, width=3)
    d.rectangle((62, 16, 100, 38), fill=0)
    a = Image.new('L', (100, 48), 255)
    d = ImageDraw.Draw(a)
    d.rectangle((0, 0, 99, 47), outline=0, width=3)
    label(d, (10, 6), 'AAAA', 25)
    b = Image.new('L', (100, 48), 0)
    label(ImageDraw.Draw(b), (10, 6), 'BBBB', 25, fill=255)
    board = Image.new('L', (694, 256), 255)
    d = ImageDraw.Draw(board)
    d.rectangle((0, 0, 693, 255), outline=0, width=1)
    label(d, (16, 56), 'LINES', 14)
    for i, width in enumerate((1, 2, 4, 8)):
        y = 82+i*13
        d.line((16, y, 142, y), fill=0, width=width)
        label(d, (148, y-7), str(width), 12)
    label(d, (198, 56), 'CIRCLES', 14)
    d.ellipse((200, 80, 246, 126), outline=0, width=2)
    d.ellipse((258, 88, 288, 118), fill=0)
    label(d, (320, 56), 'DOTS', 14)
    for x, radius in ((328, 1), (354, 2), (384, 4), (420, 7)):
        d.ellipse((x-radius, 103-radius, x+radius, 103+radius), fill=0)
    label(d, (470, 56), 'SHAPES', 14)
    d.rectangle((472, 82, 518, 122), outline=0, width=2)
    d.polygon([(542, 122), (564, 82), (586, 122)], fill=0)
    d.rounded_rectangle((610, 82, 660, 122), radius=10, outline=0, width=3)
    tones = (0, 32, 64, 96, 128, 160, 192, 224, 255)
    for i, tone in enumerate(tones):
        x=16+i*73
        d.rectangle((x, 140, x+72, 158), fill=tone)
        label(d, (x+12, 161), str(tone), 12)
    label(d, (16, 174), 'A / B', 14)
    for x, title in ((278, '127 / MODE 8'), (416, '127 / MODE 7'), (554, '255 / MODE 8')):
        label(d, (x, 174), title, 12)
        for row in range(7):
            for col in range(14):
                shade = 208 if (row+col)%2 else 255
                d.rectangle((x+col*8, 192+row*8, x+col*8+7, 192+row*8+7), fill=shade)
    return [stamp, top, transparent, opaque, a, b, board]


def bitmap_image(data, index):
    off, size = fw.bitmap_record(data, index)
    width, height = struct.unpack_from('<HH', data, off)
    return Image.frombytes('L', (width, height), data[off+14:off+size])


def image_record(image, template):
    return struct.pack('<4H', image.width, image.height, 8, 4)+template[8:14]+image.tobytes()


def refresh_panel(bitmap):
    modal = bitmap_image(bitmap, 0x255)
    d = ImageDraw.Draw(modal)
    d.rectangle((12, 62, 307, 132), outline=0, width=2)
    label(d, (20, 72), 'NEW PANEL', 18)
    d.ellipse((220, 72, 268, 120), outline=0, width=3)
    return modal


def probe_background(config):
    background = fw.background(config)
    d = ImageDraw.Draw(background)
    d.rectangle((36, 98, 420, 154), fill=224)
    d.line((36, 126, 420, 126), fill=0, width=2)
    label(d, (440, 104), 'BEHIND', 18)
    d.ellipse((32, 442, 122, 510), outline=0, width=3)
    label(d, (440, 454), 'BKG', 18)
    return background


def patch_graphics_bitmap(original, config):
    base = fw.patch_bitmap(original, config)
    fw.require(struct.unpack_from('<HH', base, 0x3c) == (8, ORIGINAL_COUNT),
               'Неожиданная таблица картинок')
    images = assets()+[refresh_panel(base)]
    fw.require(len(images) == NEW_COUNT, 'Неверное число новых ресурсов')

    # Expand the contiguous index, then shift every old record by the same amount.
    padding = 0x800
    data = bytearray(base[:0x1d00]+bytes(padding)+base[0x1d00:-8])
    for index in range(ORIGINAL_COUNT):
        size, offset = struct.unpack_from('<II', base, 0x800+index*8)
        struct.pack_into('<II', data, 0x800+index*8, size, offset+padding)
    template = base[fw.bitmap_record(base, 0x252)[0]:][:14]

    replacements = {0x1f8: probe_background(config)}

    # Replace the Options power icon with a custom star using the same ID.
    icon = Image.new('L', (55, 55), 255)
    star = []
    for i in range(10):
        angle = -math.pi/2+i*math.pi/5
        radius = 25 if i%2 == 0 else 11
        star.append((27+round(radius*math.cos(angle)), 27+round(radius*math.sin(angle))))
    ImageDraw.Draw(icon).polygon(star, fill=0)
    replacements[0x252] = icon
    for index, image in replacements.items():
        old_offset, old_size = fw.bitmap_record(base, index)
        record = image_record(image, base[old_offset:old_offset+14])
        fw.require(len(record) == old_size, 'Размер заменяемой картинки изменился')
        offset=old_offset+padding
        data[offset:offset+old_size]=record
    for index, image in enumerate(images, ORIGINAL_COUNT):
        record = image_record(image, template)
        offset = len(data)
        data.extend(record)
        struct.pack_into('<II', data, 0x800+index*8, len(record), offset)
    data.extend(base[-8:])
    struct.pack_into('<I', data, 0x14, len(data)-8)
    struct.pack_into('<I', data, 0x34, 0x1d00+padding)
    struct.pack_into('<H', data, 0x3e, ORIGINAL_COUNT+NEW_COUNT)
    struct.pack_into('<I', data, 0x44, len(data)-8-(0x1d00+padding))
    for index in range(ORIGINAL_COUNT+NEW_COUNT):
        offset, size = fw.bitmap_record(data, index)
        if index < ORIGINAL_COUNT and index not in replacements:
            old_offset, old_size = fw.bitmap_record(base, index)
            fw.require(data[offset:offset+size] == base[old_offset:old_offset+old_size],
                       f'Изменился исходный ресурс {index:#x}')
    return bytes(data)


def graphics_hooks(start, draw_bitmap, draw_text, replay_pointer, main_resume, list_resume):
    words, labels, fixups = [], {}, []

    def mark(name):
        labels[name]=start+4*len(words)

    def emit(*values):
        words.extend(values)

    def jump(name, *, link=False, condition=14):
        fixups.append((len(words), 'branch', name, link, condition))
        emit(0)

    def adr(register, name):
        fixups.append((len(words), 'adr', name, register))
        emit(0)

    def hook(name, table, count, replay, resume):
        mark(name)
        emit(0xe92d500f, 0xe10fc000, 0xe92d5000)  # save caller registers and flags
        adr(0, table)
        emit(0xe3a01000 | count)
        jump('bitmaps', link=True)
        emit(0xe3a00000 | fw.arm_immediate(736))
        jump('text', link=True)
        emit(0xe8bd5000, 0xe128f00c, 0xe8bd500f)
        if name == 'main':
            fixups.append((len(words), 'literal', 'main_pointer', 0))
            emit(0)
        else:
            emit(replay)
        emit(branch(start+4*len(words), resume))

    hook('main', 'main_table', len(MAIN_DRAWS), None, main_resume)
    hook('list', 'list_table', len(LIST_DRAWS), 0xe3a01000, list_resume)
    mark('bitmaps')
    emit(0xe92d407f, 0xe24dd008, 0xe1a04000, 0xe1a05001)
    mark('bitmap_loop')
    emit(0xe1d400f0, 0xe1d410f2, 0xe1d420b4, 0xe1d430b6,
         0xe58d3000, 0xe3a03000)
    emit(branch(start+4*len(words), draw_bitmap, link=True))
    emit(0xe2844008, 0xe2555001)
    jump('bitmap_loop', condition=1)
    emit(0xe28dd008, 0xe8bd807f)
    mark('text')
    emit(0xe92d407f, 0xe24dd030, 0xe1a02000)
    adr(0, 'string')
    emit(0xe58d0000, 0xe3a00000, 0xe58d0004,
         0xe3a0001c, 0xe58d0008, 0xe28d0018, 0xe58d000c,
         0xe3a00000, 0xe58d0010, 0xe3a01030,
         0xe3a03000 | fw.arm_immediate(440))
    emit(branch(start+4*len(words), draw_text, link=True))
    emit(0xe28dd030, 0xe8bd807f)
    mark('main_pointer')
    emit(replay_pointer)
    mark('main_table')
    payload_tables = b''.join(struct.pack('<hhHH', *item) for item in MAIN_DRAWS)
    labels['list_table']=labels['main_table']+len(payload_tables)
    payload_tables+=b''.join(struct.pack('<hhHH', *item) for item in LIST_DRAWS)
    labels['string']=labels['main_table']+len(payload_tables)
    payload_tables+=LIVE_TEXT.encode('utf-16le')+b'\0\0'
    for position, kind, name, *parameters in fixups:
        address=start+position*4
        target=labels[name]
        if kind == 'branch':
            link, condition=parameters
            words[position]=branch(address, target, condition=condition, link=link)
        elif kind == 'adr':
            register=parameters[0]
            words[position]=0xe28f0000 | register << 12 | fw.arm_immediate(target-address-8)
        else:
            register=parameters[0]
            words[position]=0xe59f0000 | register << 12 | (target-address-8)
    return struct.pack(f'<{len(words)}I', *words)+payload_tables, labels


def patch_graphics_base(original, variant, config):
    data=bytearray(fw.patch_base(original, variant, config))
    main_shift=0 if variant == 'SYSTEM' else -28
    list_shift=0 if variant == 'SYSTEM' else -12
    start=CAVE_START+main_shift
    draw_bitmap=0x6007882c+main_shift
    draw_text=0x600796d0+main_shift
    main_site=0x6004ffb4+main_shift
    list_site=0x6002a094+list_shift
    pointer=struct.unpack_from('<I', original, 0x60050044+main_shift-fw.BIAS)[0]
    payload, labels=graphics_hooks(start, draw_bitmap, draw_text, pointer, main_site+4, list_site+4)
    fw.require(start+len(payload) <= CAVE_END+main_shift, 'Код теста не помещается')

    def edit(address, expected, replacement):
        offset=address-fw.BIAS
        fw.require(struct.unpack_from('<I', data, offset)[0] == expected,
                   f'{variant}: не совпал адрес {address:#x}')
        struct.pack_into('<I', data, offset, replacement)

    # The stock button-only image bypasses this obsolete coordinate handler.
    site=0x600501e4+main_shift
    edit(site, struct.unpack_from('<I', original, site-fw.BIAS)[0],
         branch(site, CAVE_END+main_shift))
    edit(main_site, 0xe59f0088, branch(main_site, labels['main']))
    edit(list_site, 0xe3a01000, branch(list_site, labels['list']))
    # Reuse the stock popup draw call with a new, appended panel resource ID.
    edit(0x6002708c+list_shift, 0xb255, NEW_FIRST+7)
    data[start-fw.BIAS:start-fw.BIAS+len(payload)]=payload
    struct.pack_into('<I', data, len(data)-8, fw.crc(data[0x41ac:-8]))
    struct.pack_into('<I', data, len(data)-4, fw.crc(data[:-4]))
    fw.require(fw.check_crc(data), 'Ошибка CRC графического теста')
    return bytes(data)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args=parser.parse_args()
    manifest=fw.build(copy.deepcopy(fw.FIVE_DEFAULT), args.output,
                      lambda stage: print(stage, flush=True),
                      base_patcher=patch_graphics_base, bitmap_patcher=patch_graphics_bitmap)
    manifest['graphics_experiment']={
        'new_ids': [hex(NEW_FIRST+i) for i in range(NEW_COUNT)],
        'replaced_ids': ['0xb1f8', '0xb252'],
        'live_text': LIVE_TEXT,
        'main_draws': MAIN_DRAWS, 'list_draws': LIST_DRAWS,
        'refresh_panel': hex(NEW_FIRST+7),
        'buffer_selection_tested': False,
    }
    manifest['checks']['other_resources_equal']=False
    (args.output/'manifest.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    for i, image in enumerate(assets()):
        image.save(args.output/f'asset-{NEW_FIRST+i:04x}.png')
    probe_background(fw.validate(fw.FIVE_DEFAULT)).save(args.output/'background.png')
    original_bitmap=(fw.SOURCE/'firmware/RESOURCE/BID/BMP0.BIN').read_bytes()
    refresh_panel(original_bitmap).save(args.output/'asset-b2a7.png')
    print(manifest['output_sha256'], flush=True)


if __name__ == '__main__':
    main()
