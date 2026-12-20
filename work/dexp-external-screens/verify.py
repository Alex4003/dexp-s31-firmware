"""Read-only recheck of DEXP sleep/shutdown screens. Run from any directory."""
from pathlib import Path
import hashlib
import json
import re
import struct
import subprocess
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FW = ROOT / 'FW_L31&amp;amp;S31_xcd_v21.06.02' / 'firmware'
BIAS = 0x6000BE54
R2 = Path(r'radare2.exe')
RABIN = R2.with_name('rabin2.exe')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(argv):
    p = subprocess.run(argv, cwd=HERE, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
    return {'returncode': p.returncode, 'stdout': p.stdout, 'stderr': p.stderr}


def u32(data, va):
    return struct.unpack_from('<I', data, va - BIAS)[0]


def target(data, va):
    word = u32(data, va)
    assert word & 0x0F000000 == 0x0B000000, (hex(va), hex(word))
    imm = word & 0xFFFFFF
    if imm & 0x800000:
        imm -= 0x1000000
    return (va + 8 + imm * 4) & 0xFFFFFFFF


REGIONS = {
    'SYSTEM': {
        'shutdown_lifecycle': (0x60011CD8, 0x60012014),
        'sleep_create': (0x60049184, 0x600492E4),
        'sleep_destroy_paint': (0x60049AA8, 0x60049C08),
        'resource_load': (0x600755B0, 0x60075880),
        'draw_gray_buffer': (0x60077BE0, 0x60077C6C),
        'draw_resource': (0x600783B4, 0x60078470),
        'file_wrappers': (0x6009D17C, 0x6009D1FC),
        'resource_file_read': (0x600A692C, 0x600A69E4),
        'png_reader': (0x60133EF8, 0x60134168),
    },
    'SYSTEM00': {
        'shutdown_lifecycle': (0x60011CD8, 0x60012014),
        'sleep_create': (0x60049174, 0x600492D4),
        'sleep_destroy_paint': (0x60049A98, 0x60049BF8),
        'resource_load': (0x60075594, 0x60075864),
        'draw_gray_buffer': (0x60077BC4, 0x60077C50),
        'draw_resource': (0x60078398, 0x60078454),
    },
}
EXPECTED = {
    'SYSTEM': '951ab3cd255ca6054f6ca1c87ce61cbe9c8372837848030c6f86ff351d7c2a0d',
    'SYSTEM00': '8f9b6092372fd234766241c5cbcdc4ee95b6bc4286ff8fde5f53ca965df05a8a',
}
evidence = {'analysis_type': 'static, local, no flashing', 'modules': {}, 'resources': {}}
listings = []
imports = []
line_rx = re.compile(r'^\s*(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+', re.M)

for variant, regions in REGIONS.items():
    path = FW / variant / 'BASE.RKW'
    data = path.read_bytes()
    assert sha(data) == EXPECTED[variant], f'Unexpected original {variant}'
    copy = HERE / f'base-{variant.lower()}.rkw'
    copy.write_bytes(data)
    imports.append({'variant': variant, 'rabin2': run([str(RABIN), '-I', '-i', copy.name])})
    cmds = ['e scr.color=0', 'e asm.lines=false']
    for lo, hi in regions.values():
        cmds.append(f'pd {(hi-lo)//4} @ {lo:#x}')
    cmds.append('q')
    result = run([str(R2), '-n', '-a', 'arm', '-b', '32', '-m', hex(BIAS), '-q', '-c', '; '.join(cmds), copy.name])
    assert result['returncode'] == 0, result
    mismatches = []
    instructions = 0
    for m in line_rx.finditer(result['stdout']):
        va = int(m[1], 16)
        if data[va-BIAS:va-BIAS+4] != bytes.fromhex(m[2]):
            mismatches.append(hex(va))
        instructions += 1
    assert instructions >= sum((hi-lo)//4 for lo, hi in regions.values()), instructions
    assert not mismatches, mismatches
    listings.append(f'===== {variant} =====\n' + result['stdout'] + '\nSTDERR:\n' + result['stderr'])
    ptr = 0x602E019C if variant == 'SYSTEM' else 0x602E03E0
    draws = [0x60011F48, 0x60011FA4, 0x60011FC4, 0x60011FE4]
    draws += [0x60049BD4, 0x60049BF4] if variant == 'SYSTEM' else [0x60049BC4, 0x60049BE4]
    evidence['modules'][variant] = {
        'path': str(path.relative_to(ROOT)), 'size': len(data), 'sha256': sha(data),
        'signature': data[:4].decode('ascii'), 'bias': hex(BIAS),
        'regions': {k: [hex(a), hex(b)] for k, (a, b) in regions.items()},
        'fresh_disassembly_instructions_checked': instructions, 'byte_mismatches': mismatches,
        'shutdown_background_rid': hex(u32(data, 0x60011E50)),
        'shutdown_first_frame_rid': hex(u32(data, 0x60011E60)),
        'sleep_config_va': hex(ptr), 'sleep_config': [hex(u32(data, ptr+i*4)) for i in range(6)],
        'resource_draw_calls': {hex(a): hex(target(data, a)) for a in draws},
    }
    assert path.read_bytes() == data, 'Source changed during analysis'

bitmap = (FW / 'RESOURCE/BID/BMP0.BIN').read_bytes()
assert sha(bitmap) == 'cecf7ebb7fe1c0fa707cd93c39b1da1eb4d98da050c3991b0d82c6d9b3ced29c'
for rid in [0xB1DB, 0xB1EB, 0xB1EC, 0xB1D7, 0xB1D8]:
    size, offset = struct.unpack_from('<II', bitmap, 0x800+(rid-0xB000)*8)
    header = struct.unpack_from('<7H', bitmap, offset)
    w, h, depth, kind = header[:4]
    assert depth == 8 and kind == 4 and size == 14+w*h, (hex(rid), header, size)
    raw = bitmap[offset:offset+size]
    preview = HERE / f'original-{rid:04x}.png'
    Image.frombytes('L', (w, h), raw[14:]).save(preview)
    evidence['resources'][hex(rid)] = {
        'offset': hex(offset), 'size': size, 'width': w, 'height': h, 'bits_per_pixel': depth,
        'storage_type': kind, 'header_hex': raw[:14].hex(), 'record_sha256': sha(raw),
        'preview': preview.name, 'preview_sha256': sha(preview.read_bytes()),
    }
evidence['bitmap'] = {'path': 'firmware/RESOURCE/BID/BMP0.BIN', 'sha256': sha(bitmap), 'size': len(bitmap)}
evidence['limits'] = [
    'No patch or flashable image produced.',
    'Filesystem availability of the user volume at the proposed hook needs a hardware test.',
    'BMP filenames and folder are a proposed interface, not existing firmware support.',
    'Internal/user volume letter and available RAM were not verified on hardware.',
    'PNG code exists, but arbitrary PNG modes and full-screen reuse are not validated.',
]
(HERE / 'disassembly.txt').write_text('\n'.join(listings), encoding='utf-8')
(HERE / 'imports-raw.json').write_text(json.dumps(imports, ensure_ascii=False, indent=2), encoding='utf-8')
(HERE / 'evidence.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'modules': evidence['modules'], 'resources': evidence['resources'],
                  'tool_version': run([str(R2), '-v'])['stdout'].strip()}, ensure_ascii=False, indent=2))
