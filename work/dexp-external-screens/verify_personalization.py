"""Read-only evidence for options-menu and external UI-font feasibility."""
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
expected = {
    'SYSTEM': ('951ab3cd255ca6054f6ca1c87ce61cbe9c8372837848030c6f86ff351d7c2a0d', 0x6035C46C),
    'SYSTEM00': ('8f9b6092372fd234766241c5cbcdc4ee95b6bc4286ff8fde5f53ca965df05a8a', 0x6035C86C),
}
result = {'analysis_type': 'static, no patch or firmware build', 'modules': {}}
for variant, (digest, table) in expected.items():
    data = (FW / variant / 'BASE.RKW').read_bytes()
    assert hashlib.sha256(data).hexdigest() == digest
    paths = [data[table-BIAS+i*32:table-BIAS+(i+1)*32].split(b'\0')[0].decode('ascii') for i in range(5)]
    assert paths == ['C:\\FONT\\' + name for name in ['Font.ttf', 'arial.ttf', 'times.ttf', 'verdana.ttf', 'Font.ttf']]
    result['modules'][variant] = {'sha256': digest, 'font_table_va': hex(table), 'paths': paths}

data = (FW / 'SYSTEM/BASE.RKW').read_bytes()
regions = {
    'options_activation': (0x60026888, 0x600269D0),
    'font_selection_handler': (0x6002B6CC, 0x6002B830),
    'ui_font_init': (0x600836C8, 0x60083864),
    'startup_font_force': (0x6008EB30, 0x6008EB44),
    'settings_font_force': (0x600272CC, 0x600272E0),
    'options_count': (0x60027020, 0x60027034),
}
cmds = ['e scr.color=0', 'e asm.lines=false']
cmds += [f'pd {(hi-lo)//4} @ {lo:#x}' for lo, hi in regions.values()]
cmds.append('q')
copy = HERE / 'base-system.rkw'
copy.write_bytes(data)
p = subprocess.run([R2, '-n', '-a', 'arm', '-b', '32', '-m', hex(BIAS), '-q', '-c', '; '.join(cmds), copy.name],
                   cwd=HERE, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
assert p.returncode == 0, p.stderr
checked = 0
for m in re.finditer(r'^\s*(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+', p.stdout, re.M):
    va = int(m[1], 16)
    assert data[va-BIAS:va-BIAS+4] == bytes.fromhex(m[2]), hex(va)
    checked += 1
assert checked >= sum((hi-lo)//4 for lo, hi in regions.values())
result['fresh_disassembly_words_checked'] = checked
result['regions'] = {name: [hex(lo), hex(hi)] for name, (lo, hi) in regions.items()}
result['options_entries'] = [list(struct.unpack_from('<3I', data, 0x60356CC8-BIAS+i*12)) for i in range(7)]
result['font_dialog_entries'] = [list(struct.unpack_from('<3I', data, 0x60356EAC-BIAS+i*12)) for i in range(5)]
result['asserted_words'] = {hex(va): hex(struct.unpack_from('<I', data, va-BIAS)[0]) for va in
                          [0x6008EB34, 0x6008EB3C, 0x600272D0, 0x600272D8]}
result['limits'] = ['No arbitrary-directory font scanner implemented or located in this check.',
                   'No generic image-assignment dialog implemented or validated.',
                   'User-volume availability during initial UI-font loading needs hardware verification.',
                   'Reading-engine font registration was not retraced in this check.']
(HERE / 'personalization-disassembly.txt').write_text(p.stdout+'\nSTDERR:\n'+p.stderr, encoding='utf-8')
(HERE / 'personalization-evidence.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(result, ensure_ascii=False, indent=2))
