"""Recheck thumbnail consumers against the original local firmware and card files."""
from pathlib import Path
import hashlib
import json
import re
import struct
import subprocess
import xml.etree.ElementTree as ET
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FW = ROOT / 'FW_L31&amp;amp;S31_xcd_v21.06.02' / 'firmware'
OUT = HERE / 'verification-20261203'
OUT.mkdir(exist_ok=True)
BIAS = 0x6000BE54
BASE = FW / 'SYSTEM' / 'BASE.RKW'
data = BASE.read_bytes()
R2 = Path(r'radare2.exe')
RABIN = R2.with_name('rabin2.exe')

def sha(b):
    return hashlib.sha256(b).hexdigest()

def run(args):
    p = subprocess.run(args, capture_output=True, encoding='utf-8', errors='replace')
    return p.returncode, p.stdout, p.stderr

triage = run([str(RABIN), '-I', '-i', str(BASE)])
(OUT / 'imports.txt').write_text(
    'E-imports: BASE.RKW is a KRLD raw ARM firmware image, not PE/ELF.\n'
    'rabin2 without an explicit CPU misidentifies bits=64 and havecode=false;\n'
    'these are parser defaults, not the target architecture. No conventional imports parsed.\n'
    'Equivalent anchors: ARM32 instructions, internal file-open and PNG-reader calls below.\n'
    + repr(triage), encoding='utf-8')

regions = {
    'cache_node': (0x600EF1EC, 0x600EF374),
    'image_getter': (0x600EF448, 0x600EF478),
    'mode_set_get': (0x600EF7B8, 0x600EF82C),
    'text_list': (0x600F01CC, 0x600F08D0),
    'grid_create_paint': (0x600F17F4, 0x600F1D24),
    'grid_key_handler': (0x600F2070, 0x600F2134),
    'menu_grid': (0x600F35C0, 0x600F3690),
    'menu_list': (0x600F38A4, 0x600F38D4),
    'png_reader': (0x60133EF8, 0x60134168),
}
cmds = ['e scr.color=0', 'e asm.lines=false']
for lo, hi in regions.values():
    cmds.append(f'pd {(hi-lo)//4} @ {lo:#x}')
cmds.append('q')
rc, live, err = run([str(R2), '-n', '-a', 'arm', '-b', '32', '-m', hex(BIAS),
                     '-q', '-c', '; '.join(cmds), str(BASE)])
(OUT / 'disassembly.txt').write_text(live + '\nSTDERR:\n' + err, encoding='utf-8')
assert rc == 0, (rc, err)

line_rx = re.compile(r'^\s*(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+(\S+)(?:\s+(.*?))?\s*$')
rows = []
mismatches = []
for line in (HERE / 'base-full.txt').read_text(encoding='utf-8', errors='replace').splitlines():
    m = line_rx.match(line)
    if not m:
        continue
    va, b, op, args = int(m[1], 16), bytes.fromhex(m[2]), m[3], m[4] or ''
    rows.append((va, op, args))
    if any(lo <= va < hi for lo, hi in regions.values()) and data[va-BIAS:va-BIAS+4] != b:
        mismatches.append(hex(va))
assert not mismatches, mismatches

targets = {0x60133EF8, 0x600EF448, 0x600EF7B8}
calls = []
for off in range(0, len(data)-3, 4):
    word = struct.unpack_from('<I', data, off)[0]
    if word & 0x0F000000 != 0x0B000000 or word >> 28 == 15:
        continue
    imm = word & 0xFFFFFF
    if imm & 0x800000:
        imm -= 0x1000000
    va = off + BIAS
    target = (va + 8 + (imm << 2)) & 0xFFFFFFFF
    if target in targets:
        calls.append({'callsite': hex(va), 'target': hex(target)})

card = ROOT / 'с карты памяти'
files = []
for p in sorted(card.rglob('*')):
    if not p.is_file():
        continue
    b = p.read_bytes()
    item = {'path': str(p.relative_to(card)), 'size': len(b), 'sha256': sha(b)}
    if p.suffix == '.png':
        with Image.open(p) as im:
            item.update(width=im.width, height=im.height, mode=im.mode)
    elif p.suffix in ('.info', '.annot', '.xml'):
        el = ET.fromstring(b)
        item['xml_root'] = el.tag
        if p.suffix == '.info':
            item['book'] = {e.tag.split('}')[-1]: e.text for e in el[0]}
    files.append(item)

sid = (FW / 'RESOURCE' / 'SID' / 'STRINGID.BIN').read_bytes()
header = 0x28 + 9 * 32
index = struct.unpack_from('<I', sid, header+8)[0]
labels = {}
for n in range(856):
    size, offset = struct.unpack_from('<II', sid, index+n*8)
    label = sid[offset:offset+size].decode('utf-16le').rstrip('\0')
    if n+0xa000 in (0xA294, 0xA115) or any(t in label.lower() for t in ['эскиз', 'облож', 'полк', 'миниат', 'список']):
        labels[hex(n+0xa000)] = label

evidence = {
    'base': {'path': str(BASE.relative_to(ROOT)), 'size': len(data), 'sha256': sha(data),
             'magic': data[:4].hex(), 'load_bias': hex(BIAS)},
    'listing_ranges_verified_against_binary': {k: [hex(a), hex(b)] for k, (a,b) in regions.items()},
    'listing_mismatches': mismatches,
    'direct_ARM_BL_calls': calls,
    'ru_labels': labels,
    'menu_label_entries': {hex(va): hex(struct.unpack_from('<I', data, va-BIAS)[0])
                           for va in (0x60366054, 0x60366060, 0x60366090, 0x6036609C)},
    'card_files': files,
    'notes': ['Direct BL search does not exclude other indirect or external consumers.',
              'No physical device or runtime screenshot used.'],
}
(OUT / 'evidence.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'base_sha256': sha(data), 'verified_regions': len(regions),
    'listing_mismatches': mismatches, 'calls': calls, 'ru_labels': labels,
    'pngs': [f for f in files if 'width' in f]}, ensure_ascii=False, indent=2))
