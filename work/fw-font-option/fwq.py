"""Read-only queries over the two BASE.RKW images."""
from __future__ import annotations
import struct, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FW = ROOT / 'FW_L31&amp;amp;S31_xcd_v21.06.02/firmware'
BIAS = 0x6000BE54
MODS = {'SYSTEM': FW / 'SYSTEM/BASE.RKW', 'SYSTEM00': FW / 'SYSTEM00/BASE.RKW'}


def img(mod: str) -> bytes:
    return MODS[mod].read_bytes()


def va2off(va: int) -> int:
    return va - BIAS


def words(b: bytes, va: int, count: int) -> list[int]:
    return list(struct.unpack_from(f'<{count}I', b, va2off(va)))


def dw(b: bytes, va: int) -> int:
    return struct.unpack_from('<I', b, va2off(va))[0]


def hexdump(b: bytes, va: int, n: int) -> str:
    o = va2off(va)
    out = []
    for i in range(0, n, 16):
        chunk = b[o + i:o + i + 16]
        hx = ' '.join(f'{c:02x}' for c in chunk)
        asc = ''.join(chr(c) if 32 <= c < 127 else '.' for c in chunk)
        out.append(f'{va+i:08x}  {hx:<47}  {asc}')
    return '\n'.join(out)


def find_dwords(b: bytes, value: int) -> list[int]:
    """VA of every 4-byte aligned dword equal to value."""
    pat = struct.pack('<I', value)
    res, i = [], b.find(pat)
    while i != -1:
        res.append(i + BIAS)
        i = b.find(pat, i + 1)
    return res


def find_unaligned(b: bytes, value: int) -> list[int]:
    pat = struct.pack('<I', value)
    res, i = [], b.find(pat)
    while i != -1:
        res.append(i + BIAS)
        i = b.find(pat, i + 1)
    return res


# ---- string resource (SID) reader -------------------------------------
_sid_cache: dict[str, bytes] = {}


def sidbin(mod: str = 'SYSTEM') -> bytes:
    if mod not in _sid_cache:
        p = FW / mod / 'RESOURCE/SID/STRINGID.BIN'
        if not p.exists():
            p = FW / 'RESOURCE/SID/STRINGID.BIN'
        _sid_cache[mod] = p.read_bytes()
    return _sid_cache[mod]


def sid_text(sid: int, mod: str = 'SYSTEM') -> str | None:
    raw = sidbin(mod)
    # resource header: 0x28 + index*32 + 8 -> data offset of the SID table
    si = struct.unpack_from('<I', raw, 0x28 + 9 * 32 + 8)[0]
    if not 0xa000 <= sid < 0xa400:
        return None
    n, o = struct.unpack_from('<II', raw, si + (sid - 0xa000) * 8)
    if n == 0 or n > 4096:
        return None
    try:
        return raw[o:o + n].decode('utf-16le').rstrip('\0')
    except UnicodeDecodeError:
        return None


if __name__ == '__main__':
    cmd = sys.argv[1]
    mod = sys.argv[2]
    b = img(mod)
    if cmd == 'dump':
        print(hexdump(b, int(sys.argv[3], 16), int(sys.argv[4], 16)))
    elif cmd == 'words':
        print([hex(x) for x in words(b, int(sys.argv[3], 16), int(sys.argv[4]))])
    elif cmd == 'find':
        v = int(sys.argv[3], 16)
        print('aligned:', [hex(x) for x in find_dwords(b, v)])
        print('any    :', [hex(x) for x in find_unaligned(b, v)])
    elif cmd == 'sid':
        for a in sys.argv[3:]:
            print(a, '->', sid_text(int(a, 16), mod))
