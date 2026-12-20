"""Find unreferenced zero-filled holes in the data region (candidate free space)."""
from __future__ import annotations
import struct
import fwq, xref

BIAS = fwq.BIAS
LO, HI = 0x60300000, 0x6041E000


def main(mod='SYSTEM'):
    b = fwq.img(mod)
    lo, hi = LO - BIAS, HI - BIAS
    # collect every dword that appears as a literal value in code against 0x603xxxxx
    refs = set()
    for pool, users in xref.get(mod)[1].items():
        for insn, val in users:
            refs.add(val)
    runs = []
    i = lo
    while i < hi:
        if b[i] == 0:
            j = i
            while j < hi and b[j] == 0:
                j += 1
            if j - i >= 0x40:
                runs.append((i + BIAS, j + BIAS))
            i = j
        else:
            i += 1
    print('zero runs >= 0x40:', len(runs))
    for s, e in runs:
        touched = [v for v in refs if s <= v < e]
        touched += [(s + k) for k in range(0, e - s, 4) if struct.unpack_from('<I', b, s - BIAS + k)[0] == 0 and False]
        print(f'  {s:#010x}..{e:#010x} len {e-s:#x} literal_refs_inside={len(touched)}')


if __name__ == '__main__':
    main()
