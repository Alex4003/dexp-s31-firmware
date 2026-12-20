"""Read-only audit of the supplied DEXP firmware; writes evidence and PNG exports only.

Run from any directory. This script never writes firmware or an update image.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'FW_L31&amp;amp;S31_xcd_v21.06.02' / 'firmware'
OUT = Path(__file__).resolve().parent
CODE_OFFSET = 0x41AC
CODE_VA = 0x60010000
BIAS = CODE_VA - CODE_OFFSET
VARIANTS = {
    'SYSTEM': (0x34D7AC, 0x43B0C, '951ab3cd255ca6054f6ca1c87ce61cbe9c8372837848030c6f86ff351d7c2a0d'),
    'SYSTEM00': (0x34DA00, 0x43AF0, '8f9b6092372fd234766241c5cbcdc4ee95b6bc4286ff8fde5f53ca965df05a8a'),
}
SID_IDS = (0xA23D, 0xA30F, 0xA316, 0xA312, 0xA314, 0xA02B, 0xA1DC, 0xA031)
ACTIONS = (0, 1, 10, 3, 2, 13, 14, 5)
KEEP = (0, 1, 2, 3, 7)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def u32(data: bytes, offset: int) -> int:
    return struct.unpack_from('<I', data, offset)[0]


def crc_table() -> list[int]:
    table = []
    for n in range(256):
        value = n << 24
        for _ in range(8):
            value = ((value << 1) ^ (0x04C10DB7 if value & 0x80000000 else 0)) & 0xFFFFFFFF
        table.append(value)
    return table


CRC_TABLE = crc_table()


def crc_rkw(data: bytes) -> int:
    value = 0
    for byte in data:
        value = ((value << 8) & 0xFFFFFFFF) ^ CRC_TABLE[(value >> 24) ^ byte]
    return value


def checksums(data: bytes) -> dict:
    regions = {'header': (0, 0x7C, 0x7C),
               'body': (CODE_OFFSET, len(data) - 8, len(data) - 8),
               'whole_file': (0, len(data) - 4, len(data) - 4)}
    return {name: {'computed': hex(crc_rkw(data[start:end])),
                   'stored': hex(u32(data, field)),
                   'field_offset': hex(field)}
            for name, (start, end, field) in regions.items()}


def main() -> None:
    strings = (SOURCE / 'RESOURCE/SID/STRINGID.BIN').read_bytes()
    require(hashlib.sha256(strings).hexdigest() == '89db4457148cd7c3634159914c32def18458cd8b1b0be1ec513d5ef590ddab91', 'Unexpected strings file')
    language_offset = 0x28 + 9 * 32
    string_index = u32(strings, language_offset + 8)
    require(string_index == 0x3CAB8, 'Unexpected Russian index')
    labels = {}
    for sid in SID_IDS:
        size, offset = struct.unpack_from('<II', strings, string_index + (sid - 0xA000) * 8)
        labels[sid] = {'text': strings[offset:offset + size].decode('utf-16le').rstrip('\0'),
                       'string_offset': hex(offset), 'string_size': size}

    result = {'source': str(SOURCE), 'code_mapping_bias': hex(BIAS),
              'strings_sha256': hashlib.sha256(strings).hexdigest(), 'variants': {}}
    plan = {'status': 'PLAN ONLY: graphics and input handling must be synchronized before building firmware',
            'requested_menu': [labels[SID_IDS[i]]['text'] for i in KEEP],
            'string_changes_required': False, 'variants': {}}

    for directory, (table, count, expected_hash) in VARIANTS.items():
        data = (SOURCE / directory / 'BASE.RKW').read_bytes()
        require(hashlib.sha256(data).hexdigest() == expected_hash, f'{directory}: unexpected source')
        require(data[:4] == b'KRDL' and u32(data, 4) == 128, 'Unexpected RKW header')
        require(u32(data, 0x1C) == CODE_VA, 'Unexpected entry point')
        require(u32(data, 0x10) - u32(data, 0x0C) == len(data) - CODE_OFFSET - 8, 'Unexpected payload extent')
        rows = []
        for i in range(8):
            bid, x, y, sid, action = struct.unpack_from('<IHHII', data, table + i * 16)
            require((sid, action) == (SID_IDS[i], ACTIONS[i]), 'Unexpected menu record')
            rows.append({'slot': i + 1, 'offset': hex(table + i * 16), 'bitmap_id': hex(bid),
                         'x': x, 'y': y, 'string_id': hex(sid), 'action': action, **labels[sid]})
        # The constructor's literal pool is at a constant displacement from count.
        state_literal = u32(data, count + 0x2A8)
        table_literal = u32(data, count + 0x2E0)
        require(table_literal == table + BIAS, 'Table pointer does not match file mapping')
        require(state_literal + 0x1C == table_literal, 'Constructor state/table mismatch')
        require(data[count:count + 8] == bytes.fromhex('0820a0e30120c0e5'), 'Unexpected count instruction')
        crc = checksums(data)
        require(all(v['stored'] == v['computed'] for v in crc.values()), 'Original CRC mismatch')
        selection_y = list(struct.unpack_from('<8h', data, table + 128))
        result['variants'][directory] = {'sha256': expected_hash, 'size': len(data),
            'table_file_offset': hex(table), 'table_virtual_address': hex(table_literal),
            'count_instruction_file_offset': hex(count), 'count_instruction_va': hex(count + BIAS),
            'selection_y': selection_y, 'rows': rows, 'checksums': crc}
        # Calculate an exact code/data proposal IN MEMORY. Do not publish a partial .RKW.
        candidate = bytearray(data)
        for new_index, old_index in enumerate(KEEP):
            record = bytearray(data[table + old_index * 16:table + (old_index + 1) * 16])
            struct.pack_into('<H', record, 6, rows[new_index]['y'])
            candidate[table + new_index * 16:table + (new_index + 1) * 16] = record
        candidate[count:count + 4] = bytes.fromhex('0520a0e3')
        struct.pack_into('<I', candidate, len(candidate) - 8, crc_rkw(candidate[CODE_OFFSET:-8]))
        struct.pack_into('<I', candidate, len(candidate) - 4, crc_rkw(candidate[:-4]))
        require(all(v['stored'] == v['computed'] for v in checksums(candidate).values()), 'Candidate CRC mismatch')
        changes = [{'offset': hex(i), 'before': f'{old:02x}', 'after': f'{new:02x}'}
                   for i, (old, new) in enumerate(zip(data, candidate)) if old != new]
        plan['variants'][directory] = {'source_sha256': expected_hash,
            'candidate_sha256': hashlib.sha256(candidate).hexdigest(),
            'changes': changes, 'result_actions': [ACTIONS[i] for i in KEEP]}
        old_path = ROOT / 'work/dexp-s31-ui/patched' / directory / 'BASE.RKW'
        if old_path.exists():
            result['variants'][directory]['previous_patch_checksums'] = checksums(old_path.read_bytes())

    bitmaps = (SOURCE / 'RESOURCE/BID/BMP0.BIN').read_bytes()
    require(hashlib.sha256(bitmaps).hexdigest() == 'cecf7ebb7fe1c0fa707cd93c39b1da1eb4d98da050c3991b0d82c6d9b3ced29c', 'Unexpected bitmap file')
    index = u32(bitmaps, 0x30)
    count = struct.unpack_from('<H', bitmaps, 0x3E)[0]
    require((index, count) == (0x800, 672), 'Unexpected bitmap directory')
    assets = []
    previous_end = 0
    export_ids = {0xB1C8, 0xB1ED, 0xB1F8, 0xB1FD, 0xB1F2, 0xB1F4, 0xB204, 0xB1FE, 0xB203, 0xB202}
    for i in range(count):
        size, offset = struct.unpack_from('<II', bitmaps, index + i * 8)
        width, height, bpp, fmt = struct.unpack_from('<4H', bitmaps, offset)
        require((bpp, fmt) == (8, 4) and size == 14 + width * height, f'Invalid image {i}')
        require(previous_end <= offset and offset + size <= len(bitmaps), 'Invalid image extent')
        previous_end = offset + size
        bid = 0xB000 + i
        if bid in export_ids:
            Image.frombytes('L', (width, height), bitmaps[offset + 14:offset + size]).save(OUT / f'{bid:04X}.png')
            assets.append({'id': hex(bid), 'index': i, 'record_offset': hex(index + i * 8),
                           'data_offset': hex(offset), 'size': size, 'width': width, 'height': height})
    result['graphics'] = {'sha256': hashlib.sha256(bitmaps).hexdigest(), 'verified_images': count,
                          'index_offset': hex(index), 'exported': assets}
    (OUT / 'audit.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT / 'menu-change-plan.json').write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Verified two originals, all three RKW CRC fields, eight labels and 672 images.')
    print('Wrote audit.json, menu-change-plan.json and resource PNGs; firmware was not changed.')


if __name__ == '__main__':
    main()
