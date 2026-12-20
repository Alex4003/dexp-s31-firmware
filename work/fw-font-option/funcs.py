"""Helpers: function prologue search, caller listing, ADR/literal xrefs."""
from __future__ import annotations
import bisect, struct, sys
from pathlib import Path
import fwdis, fwq, xref

BIAS = fwq.BIAS


def prologues(mod: str = 'SYSTEM') -> list[int]:
    b = fwq.img(mod)
    out = []
    for off in range(0, min(len(b), xref.TEXT_END) - 3, 4):
        w = struct.unpack_from('<I', b, off)[0]
        if (w & 0xffff0000) == 0xe92d0000 and ((w >> 14) & 1):
            out.append(off + BIAS)
        elif w == 0xe52de004:
            out.append(off + BIAS)
    return out


def func_of(va: int, pr: list[int] | None = None) -> int:
    pr = pr or prologues()
    i = bisect.bisect_right(pr, va)
    return pr[i - 1] if i else -1


def show_callers(target: int, mod: str = 'SYSTEM'):
    bl = xref.callers_of(mod, target)
    br = xref.branch_callers_of(mod, target)
    lit = xref.lit_users(mod, target)
    print(f'target {target:#x}')
    print('  BL   :', [hex(x) for x in bl])
    print('  B    :', [hex(x) for x in br])
    print('  lit  :', [(hex(a), hex(p)) for a, p in lit])
    pr = prologues(mod)
    for x in set(bl) | set(br) | {a for a, _ in lit}:
        print(f'   ref from {x:#x} inside {func_of(x, pr):#x}')


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'func':
        print(hex(func_of(int(sys.argv[2], 16))))
    elif cmd == 'xref':
        show_callers(int(sys.argv[2], 16), sys.argv[3] if len(sys.argv) > 3 else 'SYSTEM')
    elif cmd == 'pro':
        pr = prologues()
        lo, hi = int(sys.argv[2], 16), int(sys.argv[3], 16)
        print([hex(x) for x in pr if lo <= x < hi])
