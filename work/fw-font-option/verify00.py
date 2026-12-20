"""Verify SYSTEM00 (and SYSTEM) addresses for the font-dialog findings."""
from __future__ import annotations
import re, struct, sys
import fwq

BIAS = fwq.BIAS


def occ(b: bytes, value: int) -> list[int]:
    pat = struct.pack('<I', value)
    out, i = [], b.find(pat)
    while i != -1:
        out.append(i + BIAS)
        i = b.find(pat, i + 1)
    return out


def sids_at(b: bytes, base: int, n: int):
    return [(hex(base + 12 * i), hex(struct.unpack_from('<I', b, base - BIAS + 12 * i + 4)[0]),
             fwq.sid_text(struct.unpack_from('<I', b, base - BIAS + 12 * i + 4)[0]))
            for i in range(n)]


for mod in ('SYSTEM', 'SYSTEM00'):
    b = fwq.img(mod)
    print('=' * 20, mod)
    i = b.find(b'SystemConfig')
    print(' SystemConfig object base:', hex(i - 4 + BIAS), ' field+0x64:', hex(i - 4 + BIAS + 0x64))
    for name, v in (('boot "mov r0,3"', 0xe3a00003),):
        pass
    # locate boot force: byte pattern mov r0,3 ; ldr r1,[r1] ; str r0,[r1,#0x64] ; bl
    pat = struct.pack('<IIII', 0xe3a00003, 0xe5911000, 0xe5810064, 0)
    for m in re.finditer(re.escape(pat[:12]), b):
        va = m.start() + BIAS
        if va < 0x6008f000 and 0x6008e000 < va:
            print(' boot force site:', hex(va), hex(va + 8), hex(va + 12))
    for sid in (0xa297, 0xa2a8, 0xa256):
        print(' SID', hex(sid), 'at', [hex(x) for x in occ(b, sid)][:6])
