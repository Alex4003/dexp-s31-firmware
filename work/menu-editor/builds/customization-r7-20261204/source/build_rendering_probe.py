"""Device test for independent dialog layout, text rendering and draw surfaces."""

import argparse
import copy
import json
from pathlib import Path
import struct

from PIL import ImageDraw

import firmware as fw
from build_graphics_probe import bitmap_image
from options_firmware import branch


def patch_dialog_bitmap(original, config):
    data = bytearray(fw.patch_bitmap(original, config))
    offset, size = fw.bitmap_record(data, 0x255)
    panel = bitmap_image(data, 0x255)
    icon_box = (128, 57, 193, 139)
    icon = panel.crop(icon_box)
    draw = ImageDraw.Draw(panel)
    draw.rectangle((128, 57, 192, 138), fill=panel.getpixel((120, 87)))
    draw.rectangle((16, 54, 305, 143), outline=40, width=2)
    panel.paste(icon, (182, 57))
    pixels = panel.tobytes()
    fw.require(len(pixels) == size-14, 'Размер панели изменился')
    data[offset+14:offset+size] = pixels
    return bytes(data)


def patch_rendering_base(original, variant, config):
    data = bytearray(fw.patch_base(original, variant, config))
    system00 = variant == 'SYSTEM00'
    ui_shift = -12 if system00 else 0
    core_shift = -28 if system00 else 0
    start = 0x600501e8+core_shift
    limit = 0x60050424+core_shift
    draw_sid = 0x600799fc+core_shift
    draw_bitmap = 0x6007882c+core_shift
    draw_bitmap_in_context = 0x600783b4+core_shift
    glyph = 0x60075c04+core_shift
    font_init = 0x60083770 if system00 else 0x600836c8
    font_settings = 0x60359ea0 if system00 else 0x60359c4c
    payload = bytearray()

    def checked_edit(address, old, new):
        offset = address-fw.BIAS
        fw.require(len(old) == len(new) and data[offset:offset+len(old)] == old,
                   f'{variant}: не совпал адрес {address:#x}')
        data[offset:offset+len(new)] = new

    def edit_word(address, old, new):
        checked_edit(address, struct.pack('<I', old), struct.pack('<I', new))

    def here():
        return start+len(payload)

    def emit(*words):
        payload.extend(struct.pack(f'<{len(words)}I', *words))

    def call(target, cond=14):
        emit(branch(here(), target, condition=cond, link=True))

    def hook(site, original_target, replacement):
        edit_word(site, branch(site, original_target, link=True), branch(site, replacement, link=True))

    # Temporarily select the firmware's Times face (index 2) for the Information
    # title. Use the vendor initializer and reload the saved font immediately.
    # Its success return is 1. On failure reload the original before drawing.
    font_hook = here()
    fw.require(struct.unpack_from('<I', original, font_init-fw.BIAS)[0] == 0xe92d41f0,
               f'{variant}: не совпала функция загрузки шрифта')
    emit(0xe92d407f, 0xe24dd010, 0xe59f4054, 0xe5944000, 0xe5945064,
         0xe3a00002, 0xe5840064)
    call(font_init)
    emit(0xe1a06000, 0xe3560001, 0x15845064)
    call(font_init, 1)
    emit(0xe28dc030, 0xe89c000f, 0xe88d000f, 0xe28dc010, 0xe89c000f)
    call(draw_sid)
    emit(0xe58d0010, 0xe3560001, 0x05845064)
    call(font_init, 0)
    emit(0xe59d0010, 0xe28dd014, 0xe8bd807e, font_settings)
    hook(0x600223dc, draw_sid, font_hook)

    # Only Date / Cancel supplies our metadata tag. The other strings retain
    # the stock glyph writer. The 8-bit clone maps coverage to 128–255.
    tint_entry = here()
    emit(0xe28fc004, 0xe58dc008, branch(here()+8, draw_sid), 0x00e200ff)
    hook(0x600249d0+ui_shift, draw_sid, tint_entry)
    dispatcher = here()
    clone = dispatcher+16
    emit(0xe5d3c002, 0xe35c00e2,
         branch(dispatcher+8, clone, condition=0), branch(dispatcher+12, glyph))
    body = bytearray(original[glyph-fw.BIAS:glyph-fw.BIAS+0xd0])
    fw.require(struct.unpack_from('<I', body, 0x94)[0] == 0xe26550ff,
               f'{variant}: не совпала отрисовка оттенков')
    for offset in range(0, len(body), 4):
        word = struct.unpack_from('<I', body, offset)[0]
        if word & 0x0e000000 == 0x0a000000:
            displacement = (word & 0xffffff) - ((word >> 23 & 1) << 24)
            fw.require(0 <= offset+8+4*displacement < len(body), 'Внешний переход в копии')
    struct.pack_into('<I', body, 0x94, branch(clone+0x94, clone+len(body)))
    payload.extend(body)
    emit(0xe1a050a5, 0xe26550ff, branch(here()+8, clone+0x98))
    hook(0x60079288+core_shift, glyph, dispatcher)

    # Draw the ordinary triangular marker first (surface 4), then its copies
    # at x-44 and x-88 via the native context-aware draw routine. That routine
    # reads only context+0x40 and skips surfaces absent from its table.
    buffer_hook = here()
    emit(0xe92d407f, 0xe24dd050, 0xe59d4070, 0xe58d4000)
    call(draw_bitmap)
    for surface, delta in ((0, 44), (3, 88)):
        emit(0xe28d5050, 0xe895000f, 0xe1a03002, 0xe1a02001, 0xe2401000 | delta,
             0xe3a00000, 0xe58d0000, 0xe58d4004, 0xe3a00c00 | surface,
             0xe58d0048, 0xe28d0008)
        call(draw_bitmap_in_context)
    emit(0xe28dd050, 0xe8bd807f)
    for site in (0x6002ae08, 0x6002ae60, 0x6002af00):
        hook(site+ui_shift, draw_bitmap, buffer_hook)

    # Change spacing on both clock formats without changing their arguments.
    for address, pattern in (
        (0x60024648, b' <%02d>      <%02d> '),
        (0x60024664, b' <%02d>      <%02d>    <%s>'),
        (0x60024684, b' <%02d>      <%02d>     <%s>'),
    ):
        revised = pattern.replace(b'>      <', b'>    <', 1)
        if b'%s' in revised:
            revised = revised.replace(b'<%s>', b'  <%s>')
        checked_edit(address+ui_shift, pattern+b'\x00', revised+b'\x00'+bytes(len(pattern)-len(revised)))
    date = b'  <%02d>      <%02d>    <%04d>\x00'
    changed = b'  <%02d>    <%02d>      <%04d>\x00'
    checked_edit(0x60024b24+ui_shift, date, changed)
    edit_word(0x600244bc+ui_shift, 0xe240006e, 0xe2400064)
    edit_word(0x6002453c+ui_shift, 0xe28020ff, 0xe28020f1)

    fw.require(here() <= limit, 'Код теста отрисовки не помещается')
    site = 0x600501e4+core_shift
    edit_word(site, struct.unpack_from('<I', original, site-fw.BIAS)[0], branch(site, limit))
    data[start-fw.BIAS:here()-fw.BIAS] = payload
    struct.pack_into('<I', data, len(data)-8, fw.crc(data[0x41ac:-8]))
    struct.pack_into('<I', data, len(data)-4, fw.crc(data[:-4]))
    fw.require(fw.check_crc(data), f'{variant}: ошибка CRC')
    return bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    manifest = fw.build(copy.deepcopy(fw.FIVE_DEFAULT), args.output,
                        lambda stage: print(stage, flush=True),
                        base_patcher=patch_rendering_base, bitmap_patcher=patch_dialog_bitmap)
    manifest['rendering_experiment'] = {
        'clock_and_date': 'minutes/month shifted left; standalone 24h and OK moved',
        'panel_bitmap': '0xb255: icon moved right and inset frame added',
        'font_sample': 'Information heading: temporary Times (firmware font index 2)',
        'tone_sample': 'Date / Cancel: half of stock glyph coverage on the 8-bit path',
        'surface_sample': 'Refresh: stock marker on 4, extra copies on 0 and 3',
    }
    manifest['checks']['other_resources_equal'] = False
    (args.output/'manifest.json').write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    print(manifest['image_filename'], manifest['output_sha256'], flush=True)


if __name__ == '__main__':
    main()
