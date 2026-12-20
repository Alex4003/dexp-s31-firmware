"""Minimal TTF inspector (no fontTools): tables, names, cmap coverage.

Usage: python ttfinfo.py FONT.ttf [FONT2.ttf ...]
"""
import struct
import sys
import unicodedata
from pathlib import Path

CYR_UPPER = range(0x0410, 0x0430)      # А-Я
CYR_LOWER = range(0x0430, 0x0450)      # а-я
CYR_EXTRA = [0x0401, 0x0451, 0x2116]   # Ё, ё, №


def read_tags(buf):
    num = struct.unpack_from(">H", buf, 4)[0]
    tables = {}
    for i in range(num):
        off = 12 + i * 16
        tag, checksum, offset, length = struct.unpack_from(">4sIII", buf, off)
        tables[tag.decode("latin-1")] = (offset, length)
    return tables


def parse_name(buf, tables):
    if "name" not in tables:
        return {}
    off, _ = tables["name"]
    fmt, count, string_off = struct.unpack_from(">HHH", buf, off)
    names = {}
    for i in range(count):
        rec = off + 6 + i * 12
        pid, eid, lid, nid, length, soff = struct.unpack_from(">HHHHHH", buf, rec)
        # prefer Windows (3) + English/any (1,0x409)
        if pid == 3 and lid == 0x409:
            start = off + string_off + soff
            raw = buf[start:start + length]
            try:
                txt = raw.decode("utf-16-be")
            except UnicodeDecodeError:
                continue
            names.setdefault(nid, txt)
    return names


def parse_cmap(buf, tables):
    """Return set of BMP codepoints from cmap format 4 (and format 12 if present)."""
    cps = set()
    if "cmap" not in tables:
        return cps
    off, _ = tables["cmap"]
    num = struct.unpack_from(">H", buf, off + 2)[0]
    subs = []
    for i in range(num):
        pid, eid, sub_off = struct.unpack_from(">HHI", buf, off + 4 + i * 8)
        subs.append((pid, eid, off + sub_off))
    best = None
    for pid, eid, soff in subs:
        fmt = struct.unpack_from(">H", buf, soff)[0]
        if fmt in (4, 12) and (pid, eid) in ((3, 1), (3, 10), (0, 3), (0, 4)):
            best = (fmt, soff)
    if best is None:
        return cps
    fmt, soff = best
    if fmt == 4:
        seg_x2 = struct.unpack_from(">H", buf, soff + 6)[0]
        seg = seg_x2 // 2
        ends = struct.unpack_from(f">{seg}H", buf, soff + 14)
        starts = struct.unpack_from(f">{seg}H", buf, soff + 16 + seg_x2)
        for s, e in zip(starts, ends):
            if s == 0xFFFF:
                continue
            for cp in range(s, min(e, 0xFFFF) + 1):
                cps.add(cp)
    else:
        ngroups = struct.unpack_from(">I", buf, soff + 12)[0]
        for i in range(ngroups):
            s, e, _gid = struct.unpack_from(">III", buf, soff + 16 + i * 12)
            for cp in range(s, min(e, 0x10FFFF) + 1):
                cps.add(cp)
    return cps


def report(path):
    buf = Path(path).read_bytes()
    if buf[:4] not in (b"\x00\x01\x00\x00", b"true", b"OTTO"):
        return {"file": path, "error": "not a TTF"}
    tables = read_tags(buf)
    names = parse_name(buf, tables)
    cps = parse_cmap(buf, tables)
    units = struct.unpack_from(">H", buf, tables["head"][0] + 18)[0] if "head" in tables else 0
    upem = struct.unpack_from(">H", buf, tables["head"][0] + 18)[0] if "head" in tables else 0
    cyr_all = set(CYR_UPPER) | set(CYR_LOWER) | set(CYR_EXTRA)
    cyr_ok = sorted(cyr_all & cps)
    latin_ok = [c for c in range(0x21, 0x7F) if c in cps]
    out = {
        "file": Path(path).name,
        "bytes": len(buf),
        "family": names.get(1, "?"),
        "subfamily": names.get(2, "?"),
        "upem": upem,
        "glyphs": "?",
        "cyrillic": len(cyr_ok),
        "cyr_total": len(cyr_all),
        "cyr_missing": [hex(c) for c in sorted(cyr_all - cps)],
        "latin": len(latin_ok),
        "has_yo": 0x0451 in cps,
        "digits": all(c in cps for c in range(0x30, 0x3A)),
        "variable": "fvar" in tables,
        "tables": len(tables),
    }
    if "maxp" in tables:
        out["glyphs"] = struct.unpack_from(">H", buf, tables["maxp"][0] + 4)[0]
    return out


if __name__ == "__main__":
    for p in sys.argv[1:]:
        r = report(p)
        if "error" in r:
            print(f"{r['file']:<34} ERROR {r['error']}")
            continue
        print(
            f"{r['file']:<34} {r['bytes']:>8} B  var={int(r['variable'])}  "
            f"glyphs={r['glyphs']:<5} cyr={r['cyrillic']:>2}/{r['cyr_total']}  "
            f"lat={r['latin']:>2}  yo={int(r['has_yo'])}  upem={r['upem']}  "
            f"{r['family']} {r['subfamily']}"
        )
        if r["cyr_missing"]:
            print(" " * 36 + "missing cyr:", " ".join(r["cyr_missing"]))
