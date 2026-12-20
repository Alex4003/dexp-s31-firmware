"""Same as fwdis but for the SYSTEM00 listing (r2 pD 0x2e0000 @ 0x6000be54)."""
from __future__ import annotations
import re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LISTING = HERE / 'SYSTEM00-full.txt'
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


def dump(start: int, end: int) -> str:
    d = load()
    out = []
    for va in range(start, end, 4):
        e = d.get(va)
        out.append(f'0x{va:08x}  {e[0]:08x}  {e[1]}' if e else f'0x{va:08x}  --------  <not listed>')
    return '\n'.join(out)


if __name__ == '__main__':
    print(dump(int(sys.argv[1], 16), int(sys.argv[2], 16)))
