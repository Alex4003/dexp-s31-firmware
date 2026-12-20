"""Text rendering sites for Options lists and dialogs."""
import struct

ROW_SIDS = (0xa256, 0xa2d2, 0xa2d6, 0xa2d4, 0xa321, 0xa346, 0xa2d3)
TEXT_SIDS = {}
for prefix, window, rows in (
    ('options', 0x2781, ROW_SIDS),
    ('power', 0x2796, (0xa2dd, 0xa2de)),
    ('clock', 0x2799, (0xa1df, 0xa1e0)),
):
    TEXT_SIDS[f'{prefix}_title_0'] = window << 16 | 0xa031
    for index, sid in enumerate(rows):
        TEXT_SIDS[f'{prefix}_row_{index}'] = window << 16 | sid
for prefix, window, title, choices in (
    ('shutdown', 0x278b, 0xa2dd, (0xa1a6, 0xa325, 0xa326, 0xa327, 0xa328)),
    ('economy', 0x2793, 0xa2de, (0xa0ce, 0xa341, 0xa342, 0xa343, 0xa344, 0xa345)),
):
    TEXT_SIDS[f'{prefix}_dialog_title'] = window << 16 | title
    for index, sid in enumerate(choices):
        TEXT_SIDS[f'{prefix}_choice_{index}'] = window << 16 | sid
TEXT_FIELDS = frozenset(('x', 'y', 'width', 'font_size', 'spacing', 'visible'))
TEXT_SIDS.update(refresh_dialog_title=0x2612a256, language_dialog_title=0x2797a2d4)
BIAS = 0x6000BE54

# Key, coordinate axis, label, stock value, lower/upper limits, checked patch sites.
GEOMETRY = (
    ('lists_icon_offset', 'y', 'Значки · смещение Y', 0, -32, 32,
     ((0x60029eb8, 0xe2800009),)),
    ('lists_marker_offset', 'y', 'Кружки выбора · смещение Y', 0, -32, 32,
     ((0x60029f44, 0xe2800010), (0x60029f98, 0xe2800010))),
    ('lists_divider_offset', 'y', 'Тонкие линии · смещение Y', 0, -32, 32,
     ((0x6002a038, 0xe2400005),)),
    ('lists_focus_offset', 'y', 'Полоса выделения · смещение Y', 0, -32, 32,
     ((0x60029f0c, 0xe240000c),)),
    ('lists_counter', 'x', 'Счётчик страниц · X', 361, 0, 658,
     ((0x6002a36c, 361),)),
    ('lists_counter', 'y', 'Счётчик страниц · Y', 994, 0, 994,
     ((0x6002a368, 994),)),
    ('shutdown_window', 'x', 'Автовыключение · X окна', 219, 0, 438,
     ((0x60025640, 0xe3a030db),)),
    ('economy_window', 'x', 'Экономичный режим · X окна', 219, 0, 438,
     ((0x60025728, 0xe3a030db),)),
)


def geometry_fields():
    return [{'key': key, 'axis': axis, 'label': label, 'default': default,
             'min': low, 'max': high}
            for key, axis, label, default, low, high, _ in GEOMETRY]


def geometry_edits(layout, arm_immediate):
    edits, applied = [], {}
    for key, axis, label, default, low, high, sites in GEOMETRY:
        value = layout.get(key, {}).get(axis, default)
        if not low <= value <= high:
            raise ValueError(f'{label} — допустимо от {low} до {high}')
        if value == default:
            continue
        applied.setdefault(key, []).append(axis)
        for address, before in sites:
            if key == 'lists_counter':
                after = value
            elif key.endswith('_window'):
                after = 0xe3a03000 | arm_immediate(value)
            else:
                add = before >> 21 & 15 == 4
                displacement = (before & 255) * (1 if add else -1) + value
                opcode = 0xe2800000 if displacement >= 0 else 0xe2400000
                after = opcode | abs(displacement)
            edits.append((address, before, after))
    return edits, applied


def branch(source, target, condition=14, link=False):
    displacement = target - source - 8
    if displacement % 4 or not -(1 << 25) <= displacement < (1 << 25):
        raise ValueError('Переход ARM за пределами диапазона')
    return condition << 28 | 0x0a000000 | int(link) << 24 | ((displacement // 4) & 0xffffff)


def text_records(layout):
    records = bytearray()
    applied = {}
    for key, sid in TEXT_SIDS.items():
        properties = layout.get(key, {})
        values = {field: value for field, value in properties.items() if field in TEXT_FIELDS}
        if not values:
            continue
        x, y = values.get('x', -1), values.get('y', -1)
        if not (-1 <= x <= 757 and -1 <= y <= 880) or ('x' in values and x < 0) or ('y' in values and y < 0):
            raise ValueError('Для текста «Опций» в IMG задайте X от 0 до 757 и Y от 0 до 880')
        size = 0 if values.get('visible') is False else values.get('font_size', 255)
        records.extend(struct.pack('<IhhhBB', sid, x, y, values.get('width', -1),
                                   size, values.get('spacing', 255)))
        applied[key] = sorted(values)
    if applied:
        records.extend(bytes(12))
    return records, applied


def text_hook(start, draw, records):
    # SID-draw ABI: r0=window, r1=x, r2=y, r3=width.
    # Caller stack: SID, size, metadata pointer, spacing.
    # Match the window ID and SID together, so other lists use stock arguments.
    words = [
        0xe92d0030, 0xe1d042b8, 0xe1dd50b8, 0xe1854804,
        0,          # adr ip,records
        0xe59c5000, 0xe3550000,
        0,          # beq fallback on terminator
        0xe1550004, 0x128cc00c,
        0,          # bne lookup
        0xe5dc500a, 0xe3550000, 0x08bd0030, 0x012fff1e,
        0xe35500ff, 0x158d500c, # optional font size
        0xe5dc500b, 0xe35500ff, 0x158d5014, # optional spacing
        0xe1dc50f4, 0xe3550000, 0x51a01005, # optional x
        0xe1dc50f6, 0xe3550000, 0x51a02005, # optional y
        0xe1dc50f8, 0xe3550000, 0x51a03005, # optional width
        0xe3a05fbe, 0xe2455002, 0xe0455001, 0xe1530005, 0xc1a03005, # clip at x=758
        0xe8bd0030, 0, # fallback: restore and tail-branch
    ]
    fallback = start + (len(words)-2) * 4
    words[7] = branch(start+7*4, fallback, 0)
    words[10] = branch(start+10*4, start+5*4, 1)
    words[4] = 0xe28fc000 | (len(words)*4 - (4*4+8))
    words[-1] = branch(start+(len(words)-1)*4, draw)
    return struct.pack(f'<{len(words)}I', *words) + records


def patch_options_text(data, original, variant, lower_bound, upper_bound, layout):
    records, applied = text_records(layout)
    if not applied:
        return
    offset = 0 if variant == 'SYSTEM' else -12
    draw = 0x600799fc if variant == 'SYSTEM' else 0x600799e0
    calls = []
    if any(key.startswith(('options_', 'power_', 'clock_')) for key in applied):
        calls.extend((0x60029c48, 0x6002a010))
    if any(key.startswith('shutdown_') for key in applied):
        calls.extend((0x60023f54, 0x60023fbc))
    if any(key.startswith('economy_') for key in applied):
        calls.extend((0x60024164, 0x600241cc))
    if 'refresh_dialog_title' in applied:
        calls.append(0x6002acf0)
    if 'language_dialog_title' in applied:
        calls.append(0x600235ac)
    payload_size = len(text_hook(0x600501e8, draw, records))
    start = upper_bound - payload_size
    if start < lower_bound:
        raise ValueError('Не хватает места для правок текста «Опций». Сократите переименованные подписи главного меню или уменьшите число изменённых надписей «Опций».')
    for site in calls:
        addr = site + offset
        off = addr - BIAS
        expected = struct.pack('<I', branch(addr, draw, link=True))
        if original[off:off+4] != expected or data[off:off+4] != expected:
            raise ValueError('Не совпал вызов отрисовки «Опций»')
        struct.pack_into('<I', data, off, branch(addr, start, link=True))
    data[start-BIAS:upper_bound-BIAS] = text_hook(start, draw, records)
