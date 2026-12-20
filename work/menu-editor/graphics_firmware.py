"""Project graphics, raster composition and bounded ARM overlay adapter."""
import base64
import binascii
import hashlib
from functools import lru_cache
from io import BytesIO
import struct

from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError
from options_firmware import branch

EMPTY = {'assets': [], 'elements': [], 'replacements': []}
MAX_ASSET_BYTES = 2 * 1024 * 1024
MAX_ASSETS_BYTES = 8 * 1024 * 1024
SCREENS = {'main': 0x2a0, 'options': 0x381, 'power': 0x396, 'clock': 0x399}
SUPPORTED_SCREENS = {'main','options','power','clock','refresh','shutdown','economy','language','format','reset','information','time','date'}
TYPES = ('text', 'image', 'resource', 'line', 'rect', 'ellipse', 'triangle', 'point')
HOOK_SIZE = 100


def need(ok, message):
    if not ok:
        raise ValueError(message)


def asset_image(asset):
    try:
        raw = base64.b64decode(asset['data'], validate=True)
        need(0 < len(raw) <= MAX_ASSET_BYTES, 'Картинка должна быть не больше 2 МиБ')
        with Image.open(BytesIO(raw)) as im:
            need(im.format in ('PNG', 'JPEG', 'BMP'), 'Поддерживаются PNG, JPEG и BMP')
            need(0 < im.width <= 2048 and 0 < im.height <= 2048 and im.width * im.height <= 4194304,
                 'Размер картинки — до 2048 × 2048')
            return im.convert('RGBA'), len(raw)
    except (binascii.Error, UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValueError('Не удалось прочитать картинку') from None


def validate_graphics(g):
    need(isinstance(g, dict) and set(g) == set(EMPTY), 'Неверные поля графики')
    need(all(isinstance(g[k], list) for k in EMPTY), 'Неверные списки графики')
    need(len(g['assets']) <= 32 and len(g['elements']) <= 64 and len(g['replacements']) <= 32,
         'Допустимо 32 картинки, 64 элемента и 32 замены ресурсов')
    ids, total = set(), 0
    for a in g['assets']:
        need(isinstance(a, dict) and set(a) == {'id', 'name', 'data'}, 'Неверная картинка проекта')
        need(isinstance(a['id'], str) and 1 <= len(a['id']) <= 80 and a['id'] not in ids,
             'Идентификаторы картинок должны быть уникальными')
        need(isinstance(a['name'], str) and 1 <= len(a['name']) <= 180, 'Неверное имя картинки')
        need(isinstance(a['data'], str) and len(a['data']) <= 4*((MAX_ASSET_BYTES+2)//3), 'Картинка больше 2 МиБ')
        _, size = asset_image(a)
        total += size
        ids.add(a['id'])
    need(total <= MAX_ASSETS_BYTES, 'Суммарный размер картинок — до 8 МиБ')
    names = set()
    common = {'id', 'name', 'screen', 'layer', 'type', 'x', 'y', 'width', 'height', 'visible',
              'tone', 'fill', 'stroke', 'text', 'font_size', 'asset_id', 'resource_id'}
    for e in g['elements']:
        need(isinstance(e, dict) and set(e) <= common, 'Неверные поля элемента графики')
        need(isinstance(e.get('id'), str) and 1 <= len(e['id']) <= 80 and e['id'] not in names,
             'Идентификаторы элементов должны быть уникальными')
        names.add(e['id'])
        need(isinstance(e.get('name'), str) and 1 <= len(e['name']) <= 100, 'Неверное имя элемента')
        need(e.get('screen') in SUPPORTED_SCREENS and e.get('type') in TYPES, 'Неподдерживаемый экран или элемент')
        need(e.get('layer') in ('front', 'back'),'Неверный слой элемента')
        e.setdefault('visible', True)
        e.setdefault('tone', 0)
        e.setdefault('fill', None)
        e.setdefault('stroke', 2)
        for key, lo, hi in (('x', -758, 757), ('y', -1024, 1023), ('width', 1, 758),
                            ('height', 1, 1024), ('tone', 0, 255), ('stroke', 1, 32)):
            need(type(e.get(key)) is int and lo <= e[key] <= hi, f'Графика: {key} от {lo} до {hi}')
        need(type(e['visible']) is bool and (e['fill'] is None or type(e['fill']) is int and 0 <= e['fill'] <= 255),
             'Неверная заливка или видимость')
        if e['type'] == 'text':
            need(isinstance(e.get('text'), str) and 1 <= len(e['text']) <= 512 and '\0' not in e['text'],
                 'Текст: от 1 до 512 символов')
            need(type(e.get('font_size')) is int and 8 <= e['font_size'] <= 144, 'Размер текста: 8–144')
        if e['type'] == 'image':
            need(e.get('asset_id') in ids, 'Картинка элемента не найдена')
        if e['type'] == 'resource':
            need(type(e.get('resource_id')) is int and 0xb000 <= e['resource_id'] <= 0xb29f, 'Ресурс: B000–B29F')
    resources = set()
    for r in g['replacements']:
        need(isinstance(r, dict) and set(r) == {'resource_id', 'asset_id'}, 'Неверная замена ресурса')
        rid = r['resource_id']
        need(type(rid) is int and 0xb000 <= rid <= 0xb29f and rid not in resources, 'Неверный или повторный ресурс')
        need(r['asset_id'] in ids, 'Картинка замены не найдена')
        resources.add(rid)
    return g


@lru_cache(maxsize=1)
def original_bitmap():
    import firmware as fw
    image = (fw.SOURCE/'Dexp_S31_xcd_v21.06.02.img').read_bytes()
    volume = fw.Fat16(image[fw.VOLUME:-32])
    _, chain, size = volume.files()['RESOURCE/BID/BMP0.BIN']
    return volume.read(chain, size)


def resource_image(data, rid):
    import firmware as fw
    off, size = fw.bitmap_record(data, rid-0xb000)
    w, h = struct.unpack_from('<HH', data, off)
    im = Image.frombytes('L', (w, h), data[off+14:off+size])
    result = im.convert('RGBA')
    result.putalpha(im.point(lambda v: 0 if v == 127 else 255))
    return result


def resources():
    data = original_bitmap()
    return [{'id': 0xb000+i, 'width': struct.unpack_from('<H', data, struct.unpack_from('<I', data, 0x804+i*8)[0])[0],
             'height': struct.unpack_from('<H', data, struct.unpack_from('<I', data, 0x804+i*8)[0]+2)[0]}
            for i in range(672)]


def text_font(c, size):
    import firmware as fw
    custom = c.get('fonts',{}).get('system') or c['text'].get('font')
    if custom:
        return ImageFont.truetype(BytesIO(fw.decode_font(custom)), size)
    # Use the same stock font on any host; no dependency on Windows fonts.
    return ImageFont.truetype(BytesIO(stock_font()), size)


@lru_cache(maxsize=1)
def stock_font():
    import firmware as fw
    image = (fw.SOURCE/'Dexp_S31_xcd_v21.06.02.img').read_bytes()
    volume = fw.Fat16(image[fw.VOLUME:-32])
    _, chain, size = volume.files()[fw.FONT_SLOT]
    return volume.read(chain, size)


def render_layer(c, screen, layer, bitmap=None):
    g = c['graphics']
    bitmap = original_bitmap() if bitmap is None else bitmap
    canvas = Image.new('RGBA', (758, 1024))
    assets = {a['id']: a for a in g['assets']}
    replacements = {r['resource_id']: r['asset_id'] for r in g['replacements']}
    for e in g['elements']:
        if not e['visible'] or e['screen'] != screen or e['layer'] != layer:
            continue
        w, h = e['width'], e['height']
        tile = Image.new('RGBA', (w, h))
        d = ImageDraw.Draw(tile)
        tone = (e['tone'],)*3+(255,)
        fill = None if e['fill'] is None else (e['fill'],)*3+(255,)
        box = (0, 0, w-1, h-1)
        kind = e['type']
        if kind == 'image':
            tile = asset_image(assets[e['asset_id']])[0].resize((w, h), Image.Resampling.LANCZOS)
        elif kind == 'resource':
            rid = e['resource_id']
            src = asset_image(assets[replacements[rid]])[0] if rid in replacements else resource_image(bitmap, rid)
            tile = src.resize((w, h), Image.Resampling.LANCZOS)
        elif kind == 'text':
            font = text_font(c, e['font_size'])
            for line, text in enumerate(e['text'].split('\n')):
                d.text((0, line*(e['font_size']+4)), text, font=font, fill=tone, anchor='lt')
        elif kind == 'rect':
            d.rectangle(box, fill=fill, outline=tone, width=e['stroke'])
        elif kind == 'ellipse':
            d.ellipse(box, fill=fill, outline=tone, width=e['stroke'])
        elif kind == 'triangle':
            d.polygon([(w//2, 0), (w-1, h-1), (0, h-1)], fill=fill, outline=tone, width=e['stroke'])
        elif kind == 'line':
            d.line((0, 0, w-1, h-1), fill=tone, width=e['stroke'])
        elif kind == 'point':
            d.ellipse(box, fill=tone)
        if kind=='text' and c['text'].get('contrast')=='enhanced':tile.putalpha(tile.getchannel('A').point(lambda a:255-((255-a)*(256-a)//256)))
        # The device uses a binary colour key, not alpha blending. Apply the
        # threshold to each element before overlap, so a transparent pixel does
        # not tint an opaque element underneath it.
        tile.putalpha(tile.getchannel('A').point(lambda a: 255 if a >= 128 else 0))
        canvas.alpha_composite(tile, (e['x'], e['y']))
    return canvas


def keyed(im):
    """Mode 8 uses exactly 127 as a transparent key, with binary alpha."""
    gray = im.convert('L').point(lambda v: 128 if v == 127 else v)
    mask = im.getchannel('A').point(lambda a: 255 if a < 128 else 0)
    gray.paste(127, mask=mask)
    return gray


def has_overlay(c):
    return any(e['visible'] and e['screen']=='main' and e['layer'] == 'front' for e in c['graphics']['elements'])


def overlay_hook(start, draw, main_return, replay_pointer):
    # Two BL sites: main is identified by its exact return PC; list window is r5.
    # Neither continuation consumes flags. Preserve caller-saved registers and SP,
    # replay displaced LDR r0 / MOV r1. Callee-saved registers are untouched.
    # Replay into saved slots before calling the renderer. Guard the full 0x27xx
    # list family; all unassigned IDs map to a one-pixel transparent resource.
    # Main has a separate ID, so a list ending in ED cannot show the home overlay.
    words = [0xe92d500f, 0xe24dd008, 0xe59fc04c, 0xe15e000c,
             0x059f0048, 0x058d0008, 0x13a01000, 0x158d100c,
             0x03a02e2a, 0x11d522b8, 0x11a03422, 0x12422c24, 0x13530027,
             branch(start+52, start+84, condition=1), 0xe3822cb0,
             0xe3a00000, 0xe3a01000, 0xe3a03008, 0xe58d3000, 0xe3a03000,
             branch(start+80, draw, link=True), 0xe28dd008, 0xe8bd900f,
             main_return, replay_pointer]
    need(len(words)*4 == HOOK_SIZE, 'Неверный размер адаптера графики')
    return struct.pack('<25I', *words)


def patch_overlay(data, original, variant, c):
    if not has_overlay(c):
        return
    import firmware as fw
    shift = 0 if variant == 'SYSTEM' else -28
    list_shift = 0 if variant == 'SYSTEM' else -12
    start = 0x600503bc+shift
    main = 0x6004ffb4+shift
    lists = 0x6002a094+list_shift
    for site, expected in ((main, 0xe59f0088), (lists, 0xe3a01000)):
        off = site-fw.BIAS
        need(struct.unpack_from('<I', data, off)[0] == expected, 'Не совпал вызов графики')
        struct.pack_into('<I', data, off, branch(site, start, link=True))
    ptr = struct.unpack_from('<I', original, 0x60050044+shift-fw.BIAS)[0]
    payload = overlay_hook(start, 0x6007882c+shift, main+4, ptr)
    data[start-fw.BIAS:start-fw.BIAS+len(payload)] = payload


def patch_graphics_bitmap(base, c):
    import firmware as fw
    import native_screens as native
    g = c['graphics']
    plan=native.compilation_plan(c)
    if not g['elements'] and not g['replacements'] and not plan:
        return base
    new = {}
    assets = {a['id']: a for a in g['assets']}
    for r in g['replacements']:
        rid = r['resource_id']
        original_image = resource_image(base, rid)
        new[rid-0xb000] = keyed(asset_image(assets[r['asset_id']])[0].resize(original_image.size, Image.Resampling.LANCZOS))
    if any(e['visible'] and e['screen']=='main' and e['layer'] == 'back' for e in g['elements']):
        bg = new.get(0x1f8)
        if bg is not None:
            alpha = bg.point(lambda v: 0 if v == 127 else 255)
            bg = bg.convert('RGBA');bg.putalpha(alpha)
        else:
            bg = resource_image(base, 0xb1f8)
        bg.alpha_composite(render_layer(c, 'main', 'back', base))
        new[0x1f8] = keyed(bg)
    overlay = has_overlay(c)
    if overlay:
        for screen, index in SCREENS.items():
            im = keyed(render_layer(c, screen, 'front', base))
            new[index] = im if im.getextrema() != (127, 127) else Image.new('L', (1, 1), 127)
    count = 1024 if overlay else 672
    if plan:
        last=max(max(p['base']+p['states']*p['multiplier'],p['mask']+p['states']*p['multiplier'] if p['mask'] else 0,
                     p['checked']+native.definitions()[sid]['checked_count']*2 if p['checked'] else 0,
                     p['foreground']+p['states']*p['multiplier'] if p['foreground'] else 0) for sid,p in plan.items())
        count=max(count,((last+255)//256)*256)
    padding = ((max(0, 0x800+count*8-0x1d00)+0x7ff)//0x800)*0x800
    data_start = 0x1d00+padding
    data = bytearray(base[:0x1d00])
    data.extend(bytes(padding))
    data.extend(memoryview(base)[0x1d00:-8])
    for i in range(672):
        size, offset = struct.unpack_from('<II', base, 0x800+i*8)
        struct.pack_into('<II', data, 0x800+i*8, size, offset+padding)
    template = base[fw.bitmap_record(base, 0x252)[0]:][:14]
    stored={}
    def append(im):
        pixels=im.tobytes();key=(im.size,hashlib.sha256(pixels).digest())
        if key in stored:return stored[key]
        record = struct.pack('<4H', im.width, im.height, 8, 4)+template[8:14]+pixels
        offset = len(data)
        data.extend(record)
        stored[key]=(len(record),offset)
        return stored[key]
    if count>672:
        blank = append(Image.new('L', (1, 1), 127))
        for i in range(672, count):
            struct.pack_into('<II', data, 0x800+i*8, *blank)
    for index, im in new.items():
        record = append(im)
        struct.pack_into('<II', data, 0x800+index*8, *record)
    for index,im in native.bitmap_records(c,base):
        record=append(im)
        struct.pack_into('<II',data,0x800+index*8,*record)
    data.extend(base[-8:])
    struct.pack_into('<I', data, 0x14, len(data)-8)
    struct.pack_into('<I', data, 0x34, data_start)
    struct.pack_into('<H', data, 0x3e, count)
    struct.pack_into('<I', data, 0x44, len(data)-8-data_start)
    for i in range(count):
        off, size = fw.bitmap_record(data, i)
        if i < 672 and i not in new:
            old, n = fw.bitmap_record(base, i)
            need(data[off:off+size] == base[old:old+n], f'Изменился посторонний ресурс B{i:03X}')
    return bytes(data)
