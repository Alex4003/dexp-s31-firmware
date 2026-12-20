"""List field offsets accessed through the shared menu-state global 0x60356CB0."""
from __future__ import annotations
import struct
import fwq, xref

BIAS = fwq.BIAS


def main(mod='SYSTEM', base=0x60356CB0):
    b = fwq.img(mod)
    users = sorted(a for a, _ in xref.lit_users(mod, base))
    offs = {}
    for va in users:
        w = struct.unpack_from('<I', b, va - BIAS)[0]
        r = (w >> 12) & 0xF
        for k in range(1, 6):
            w2 = struct.unpack_from('<I', b, va + 4 * k - BIAS)[0]
            op = (w2 >> 25) & 7
            rn = (w2 >> 16) & 0xF
            rd = (w2 >> 12) & 0xF
            if op in (2, 3) and rn == r and rd != 15:   # ldr/str/ldrb/strb imm
                off = w2 & 0xFFF
                store = not ((w2 >> 20) & 1)
                offs.setdefault(off, set()).add('W' if store else 'R')
    for k in sorted(offs):
        print(f'  +0x{k:02x}: {"".join(sorted(offs[k]))}')


if __name__ == '__main__':
    main()
