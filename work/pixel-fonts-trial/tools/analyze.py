"""Analyze candidate fonts: coverage, size, license, variable axes."""
import os
import sys

from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw")

CYR = set(range(0x0410, 0x0450)) | {0x0401, 0x0451}
PUNCT = "«»„“”–—-…№‚‘’"
LATIN = set(range(0x21, 0x7F))


def info(path):
    f = TTFont(path, lazy=True)
    cmap = f.getBestCmap()
    glyphs = f["maxp"].numGlyphs if "maxp" in f else 0
    name = f["name"]
    fam = name.getDebugName(1) or "?"
    sub = name.getDebugName(2) or ""
    lic = name.getDebugName(13) or ""
    licurl = name.getDebugName(14) or ""
    axes = []
    if "fvar" in f:
        axes = [(a.axisTag, a.minValue, a.defaultValue, a.maxValue) for a in f["fvar"].axes]
    cyr_ok = len(CYR & set(cmap))
    cyr_missing = sorted(CYR - set(cmap))
    missing_ch = [ch for ch in PUNCT if ord(ch) not in cmap]
    latin_ok = len(LATIN & set(cmap))
    upem = f["head"].unitsPerEm
    f.close()
    return dict(file=os.path.basename(path), size=os.path.getsize(path), family=fam, sub=sub,
                glyphs=glyphs, cyr=f"{cyr_ok}/{len(CYR)}", cyr_missing=cyr_missing,
                latin=f"{latin_ok}/{len(LATIN)}", punct_missing="".join(missing_ch),
                axes=axes, lic=lic[:70] + ("…" if len(lic) > 70 else ""), licurl=licurl[:60], upem=upem)


def main():
    files = sys.argv[1:] or [os.path.join(RAW, n) for n in sorted(os.listdir(RAW)) if n.lower().endswith((".ttf", ".otf"))]
    rows = []
    for p in files:
        try:
            rows.append(info(p))
        except Exception as exc:  # noqa: BLE001
            print("ERR", p, exc)
    for r in rows:
        print(f"{r['file']:<34} {r['size']/1024:>7.1f}K  glyphs={r['glyphs']:<5} "
              f"cyr={r['cyr']:<6} lat={r['latin']:<6} upem={r['upem']:<5} {r['family']} {r['sub']}")
        extra = []
        if r["cyr_missing"]:
            extra.append("cyr_missing=" + "".join(chr(c) for c in r["cyr_missing"]))
        if r["punct_missing"]:
            extra.append("punct_missing=" + r["punct_missing"])
        if r["axes"]:
            extra.append("axes=" + ",".join(f"{a[0]}[{a[1]}..{a[3]}]" for a in r["axes"]))
        extra.append("lic=" + (r["lic"] or "-"))
        extra.append("url=" + (r["licurl"] or "-"))
        print(" " * 36 + " | ".join(extra))


if __name__ == "__main__":
    main()
