"""Raw-byte xref scanner for the KRDL ARM modules (no disassembler needed).

Text region was measured empirically: file offset 0 .. 0x2e0000 contains the
ARM code (dense 0xE92D**** prologues); above that live data/resources.
"""
from __future__ import annotations
import struct, sys
from pathlib import Path
import fwq

BIAS = 0x6000BE54
TEXT_END = 0x2e0000  # exclusive file offset


def scan(mod: str):
    b = fwq.img(mod)
    n = min(len(b), TEXT_END)
    calls: dict[int, list[int]] = {}
    branches: dict[int, list[int]] = {}
    lits: dict[int, list[tuple[int, int]]] = {}   # pool_va -> [(insn_va, value)]
    for off in range(0, n - 3, 4):
        w = struct.unpack_from('<I', b, off)[0]
        va = off + BIAS
        if w >> 24 == 0xeb:
            d = w & 0xffffff
            if d & 0x800000:
                d -= 1 << 24
            tgt = va + 8 + 4 * d
            calls.setdefault(tgt, []).append(va)
        elif w >> 24 == 0xea:
            d = w & 0xffffff
            if d & 0x800000:
                d -= 1 << 24
            branches.setdefault(va + 8 + 4 * d, []).append(va)
        elif (w & 0x0f7f0000) == 0x051f0000:
            imm = w & 4095
            if not w & 0x800000:
                imm = -imm
            pool = va + 8 + imm
            poff = pool - BIAS
            if 0 <= poff <= len(b) - 4:
                val = struct.unpack_from('<I', b, poff)[0]
                lits.setdefault(pool, []).append((va, val))
    return calls, lits, branches


_cache: dict[str, tuple] = {}


def get(mod: str):
    if mod not in _cache:
        _cache[mod] = scan(mod)
    return _cache[mod]


def callers_of(mod: str, target: int) -> list[int]:
    return sorted(get(mod)[0].get(target, []))


def branch_callers_of(mod: str, target: int) -> list[int]:
    return sorted(get(mod)[2].get(target, []))


def callers_into(mod: str, lo: int, hi: int) -> list[tuple[int, int]]:
    calls = get(mod)[0]
    out = []
    for tgt, srcs in calls.items():
        if lo <= tgt < hi:
            out += [(s, tgt) for s in srcs]
    return sorted(out)


def lit_users(mod: str, value: int) -> list[tuple[int, int]]:
    """(instruction_va, pool_va) for every pc-relative load of a pool word == value."""
    out = []
    for pool, users in get(mod)[1].items():
        for insn, val in users:
            if val == value:
                out.append((insn, pool))
    return sorted(out)


def pool_word(mod: str, pool_va: int) -> int:
    b = fwq.img(mod)
    return struct.unpack_from('<I', b, pool_va - BIAS)[0]


if __name__ == '__main__':
    mod = sys.argv[2]
    cmd = sys.argv[1]
    if cmd == 'callers':
        print([hex(x) for x in callers_of(mod, int(sys.argv[3], 16))])
    elif cmd == 'into':
        r = callers_into(mod, int(sys.argv[3], 16), int(sys.argv[4], 16))
        print([(hex(a), hex(b)) for a, b in r])
    elif cmd == 'lit':
        r = lit_users(mod, int(sys.argv[3], 16))
        print([(hex(a), hex(b)) for a, b in r])
