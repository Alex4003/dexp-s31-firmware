"""Parse the text disassembly listing(s) and answer xref questions.

Read-only helpers over pre-generated listings:
  work/dexp-minimal/system-full-ui-disassembly.txt  (SYSTEM, 0x60010000..0x6012fffc)
"""
from __future__ import annotations
import re, sys, struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LISTING = ROOT / 'work/dexp-minimal/system-full-ui-disassembly.txt'
LINE = re.compile(r'0x([0-9a-f]{8})\s+([0-9a-f]{8})\s+(.*)$')

_cache: dict | None = None

def load() -> dict:
    global _cache
    if _cache is None:
        d = {}
        with LISTING.open(encoding='utf-8', errors='replace') as f:
            for line in f:
                m = LINE.search(line)
                if m:
                    d[int(m.group(1), 16)] = (int(m.group(2), 16), m.group(3).rstrip())
        _cache = d
    return _cache

def text(va: int) -> str:
    e = load().get(va)
    return e[1] if e else ''

def dump(start: int, end: int) -> str:
    d = load()
    out = []
    for va in range(start, end, 4):
        e = d.get(va)
        out.append(f'0x{va:08x}  {e[0]:08x}  {e[1]}' if e else f'0x{va:08x}  --------  <not listed>')
    return '\n'.join(out)

def bl_target(va: int) -> int | None:
    e = load().get(va)
    if not e:
        return None
    w = e[0]
    if w >> 24 != 0xeb:
        return None
    t = w & 0xffffff
    if t & 0x800000:
        t -= 1 << 24
    return va + 8 + 4 * t

def bl_calls(target: int) -> list[int]:
    d = load()
    res = []
    for va, (w, t) in d.items():
        if w >> 24 == 0xeb:
            x = w & 0xffffff
            if x & 0x800000:
                x -= 1 << 24
            if va + 8 + 4 * x == target:
                res.append(va)
    return sorted(res)

def bl_calls_into(lo: int, hi: int) -> list[tuple[int, int]]:
    d = load()
    res = []
    for va, (w, t) in d.items():
        if w >> 24 == 0xeb:
            x = w & 0xffffff
            if x & 0x800000:
                x -= 1 << 24
            tgt = va + 8 + 4 * x
            if lo <= tgt < hi:
                res.append((va, tgt))
    return sorted(res)

def ldr_literal(va: int):
    """Return (pool_address, loaded_value_or_None) for pc-relative LDR."""
    e = load().get(va)
    if not e:
        return None
    w = e[0]
    if w & 0x0f7f0000 != 0x051f0000:
        return None
    imm = w & 4095
    if not w & 0x800000:
        imm = -imm
    return va + 8 + imm

def literal_users(value: int) -> list[tuple[int, int]]:
    """All (instruction_va, pool_va) whose pool word == value."""
    d = load()
    res = []
    for va, (w, t) in d.items():
        p = ldr_literal(va)
        if p is None or p not in d:
            continue
        if d[p][0] == value:
            res.append((va, p))
    return sorted(res)

if __name__ == '__main__':
    d = load()
    print('instructions:', len(d), 'range:', hex(min(d)), hex(max(d)))
    cmd = sys.argv[1]
    a = int(sys.argv[2], 16)
    b = int(sys.argv[3], 16) if len(sys.argv) > 3 else a + 4
    if cmd == 'dump':
        print(dump(a, b))
    elif cmd == 'calls':
        print([hex(x) for x in bl_calls(a)])
    elif cmd == 'into':
        print([(hex(x), hex(y)) for x, y in bl_calls_into(a, b)])
    elif cmd == 'lit':
        print([(hex(x), hex(y)) for x, y in literal_users(a)])
