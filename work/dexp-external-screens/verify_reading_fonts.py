"""Read-only reading-font slot/descriptor/path analysis for the original firmware."""
from pathlib import Path
import hashlib
import json
import re
import struct
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FW = ROOT / 'FW_L31&amp;amp;S31_xcd_v21.06.02' / 'firmware'
BIAS = 0x6000BE54
R2 = r'radare2.exe'
EXPECTED = {
    'SYSTEM': ('951ab3cd255ca6054f6ca1c87ce61cbe9c8372837848030c6f86ff351d7c2a0d', 0x6036512C, 0x600E4DD4, 0x60158A58),
    'SYSTEM00': ('8f9b6092372fd234766241c5cbcdc4ee95b6bc4286ff8fde5f53ca965df05a8a', 0x6036552C, 0x600E4E7C, 0x60158C9C),
}
REGIONS = {
    'SYSTEM': {
        'slot_descriptor_builder': (0x600E4DD4, 0x600E4E0C),
        'saved_slot_apply': (0x600E4F28, 0x600E4F5C),
        'slot_change_request': (0x600E5114, 0x600E5180),
        'reading_font_menu_select': (0x600EC6D4, 0x600EC7A8),
        'reading_font_menu_create': (0x600EC7A8, 0x600EC88C),
        'descriptor_clone_set_dispatch': (0x60157388, 0x6015740C),
        'descriptor_getters_create': (0x601589E0, 0x60158B1C),
        'descriptor_clone_free': (0x60158B1C, 0x60158BF4),
        'font_backend_set_1': (0x6015B9CC, 0x6015BB5C),
        'font_manager_init': (0x601CA1AC, 0x601CA21C),
        'family_from_face': (0x601C9ED0, 0x601C9F5C),
        'font_backend_set_2': (0x60204638, 0x602047A0),
        'font_backend_init_2': (0x60207440, 0x6020759C),
        'font_registration': (0x602C9A50, 0x602C9D54),
        'font_family_query': (0x602C9E70, 0x602C9F24),
        'font_path_join': (0x602C9FE0, 0x602CA068),
        'font_manager_set_base': (0x602CA0B8, 0x602CA0E4),
        'font_manager_constructor': (0x602CA5F0, 0x602CA620),
    },
    'SYSTEM00': {
        'slot_descriptor_builder': (0x600E4E7C, 0x600E4EB4),
        'descriptor_create': (0x60158C9C, 0x60158D60),
    },
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def word(data, va):
    return struct.unpack_from('<I', data, va-BIAS)[0]


def bl_target(data, va):
    w = word(data, va)
    assert w & 0x0F000000 == 0x0B000000, (hex(va), hex(w))
    imm = w & 0xFFFFFF
    if imm & 0x800000:
        imm -= 0x1000000
    return (va+8+imm*4) & 0xFFFFFFFF


result = {'analysis_type': 'static, no patch/build/device changes', 'modules': {}}
listings = []
sid = (FW / 'RESOURCE/SID/STRINGID.BIN').read_bytes()
sid_index = struct.unpack_from('<I', sid, 0x28+9*32+8)[0]

for variant, (digest, table, builder, create) in EXPECTED.items():
    data = (FW / variant / 'BASE.RKW').read_bytes()
    assert sha(data) == digest
    groups = []
    for i in range(8):
        names = []
        for j in range(4):
            off = table-BIAS+i*128+j*32
            names.append(data[off:off+32].split(b'\0')[0].decode('ascii'))
        groups.append({'slot': i, 'regular': names[0], 'bold': names[1], 'italic': names[2], 'bold_italic': names[3]})
    assert groups[0] == {'slot': 0, 'regular': 'arial.ttf', 'bold': 'arialbd.ttf', 'italic': 'ariali.ttf', 'bold_italic': 'arialbi.ttf'}
    assert bl_target(data, builder+0x30) == create
    copy = HERE / f'base-{variant.lower()}.rkw'
    copy.write_bytes(data)
    regions = REGIONS[variant]
    cmds = ['e scr.color=0', 'e asm.lines=false']
    cmds.extend(f'pd {(hi-lo)//4} @ {lo:#x}' for lo, hi in regions.values())
    cmds.append('q')
    p = subprocess.run([R2, '-n', '-a', 'arm', '-b', '32', '-m', hex(BIAS), '-q', '-c', '; '.join(cmds), copy.name],
                       cwd=HERE, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    assert p.returncode == 0, p.stderr
    checked = 0
    for m in re.finditer(r'^\s*(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+', p.stdout, re.M):
        va = int(m[1], 16)
        assert data[va-BIAS:va-BIAS+4] == bytes.fromhex(m[2]), hex(va)
        checked += 1
    assert checked >= sum((hi-lo)//4 for lo, hi in regions.values())
    result['modules'][variant] = {'sha256': digest, 'reading_table_va': hex(table), 'groups': groups,
        'descriptor_builder': hex(builder), 'descriptor_create': hex(create),
        'table_sha256': sha(data[table-BIAS:table-BIAS+1024]), 'fresh_words_checked': checked,
        'regions': {k: [hex(a), hex(b)] for k, (a, b) in regions.items()}}
    if variant == 'SYSTEM':
        labels = []
        for i in range(8):
            string_id = word(data, 0x60365748+i*12+4)
            size, off = struct.unpack_from('<II', sid, sid_index+(string_id-0xA000)*8)
            labels.append({'row': i, 'sid': hex(string_id), 'label_ru': sid[off:off+size].decode('utf-16le').rstrip('\0')})
        result['reading_menu_rows'] = labels
        vtable = 0x6034A270
        result['font_manager_vtable'] = {'va': hex(vtable), 'register_font': hex(word(data, vtable+8)),
            'set_base': hex(word(data, vtable+0xC)), 'family_from_file': hex(word(data, vtable+0x34))}
        sites = [0x600E4E04, 0x600E4F40, 0x600E5144, 0x600EC728, 0x601573B4,
                 0x602C9AF8, 0x602C9E98, 0x60204754, 0x6020478C]
        result['checked_call_targets'] = {hex(a): hex(bl_target(data, a)) for a in sites}
    listings.append(f'===== {variant} =====\n'+p.stdout+'\nSTDERR:\n'+p.stderr)
    assert sha((FW / variant / 'BASE.RKW').read_bytes()) == digest

result['limits'] = [
    'Existing descriptor routing and string assembly were traced; external TTF loading is not tested on hardware.',
    'Eight table groups exist, but group 7 is empty and menu row 7 is Exit; it is not an implemented new font slot.',
    'Proposed alias labels/configuration/path overrides/cache generation are a design, not implemented firmware.',
    'APPDATA/ebook.BIN font selection and PDF embedded fonts are outside the traced callflow.',
    'A parsed font descriptor is not proof that every referenced TTF is compatible or opens successfully.',
]
(HERE / 'reading-fonts-disassembly.txt').write_text('\n'.join(listings), encoding='utf-8')
(HERE / 'reading-fonts-evidence.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'module_tables': {k: {'table': v['reading_table_va'], 'builder': v['descriptor_builder'],
                    'constructor': v['descriptor_create'], 'checked': v['fresh_words_checked']} for k, v in result['modules'].items()},
                  'vtable': result['font_manager_vtable'], 'calls': result['checked_call_targets'], 'source_hashes_unchanged': True}, indent=2))
