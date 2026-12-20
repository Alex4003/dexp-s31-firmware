"""Find code references to strings/data in ARM firmware modules.

Usage: python xref.py <module> <va> [<va> ...]
Prints, for each value, every literal-pool reference (LDR rX,[pc,#imm]) and the
enclosing ARM function start candidate.
"""
import struct, sys, subprocess, os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "FW_L31&amp;amp;S31_xcd_v21.06.02" / "firmware"
MODULES = {
    "base":   (os.path.join(ROOT, r"SYSTEM\BASE.RKW"), 0x6000BE54),
    "base00": (os.path.join(ROOT, r"SYSTEM00\BASE.RKW"), 0x6000BE54),
    "ebook":  (os.path.join(ROOT, r"APPDATA\ebook.BIN"), 0x63B00000),
    "djvu":   (os.path.join(ROOT, r"APPDATA\djvulib.BIN"), 0x63000000),
}
R2 = r"radare2.exe"


def load(mod):
    path, bias = MODULES[mod]
    return open(path, 'rb').read(), bias, path


def ldr_target(w, insn_off):
    """Return literal file offset if w is LDR rX,[pc,#+/-imm]."""
    if (w & 0x0F7F0000) != 0x051F0000:
        return None
    imm = w & 0xFFF
    return insn_off + 8 + (imm if w & 0x800000 else -imm)


def find_refs(data, val):
    """Return instruction file offsets that load literal word == val."""
    out = []
    needle = struct.pack('<I', val)
    start = 0
    while True:
        i = data.find(needle, start)
        if i < 0:
            break
        if i % 4 == 0:
            for back in range(4, 0x1000, 4):
                j = i - back
                if j < 0:
                    break
                w = struct.unpack_from('<I', data, j)[0]
                t = ldr_target(w, j)
                if t == i:
                    out.append((j, i))
                    break
        start = i + 1
    return out


def func_start(data, off, back=0x1200):
    for j in range(off, max(0, off - back), -4):
        w = struct.unpack_from('<I', data, j)[0]
        if (w & 0xFFFF0000) == 0xE92D0000:  # push {..., lr}
            return j
        if w == 0xE1A0B00D:                 # mov fp, sp (some prologues)
            return j
    return off - 0x80


def strings_near(data, va, bias, span=0x400):
    """Printable strings that live within `span` bytes of the VA."""
    off = va - bias
    out = []
    lo = max(0, off - span)
    chunk = data[lo:off + span]
    start = None
    for i, b in enumerate(chunk):
        if 0x20 <= b < 0x7f:
            if start is None:
                start = i
        else:
            if start is not None and i - start >= 4:
                out.append((lo + start + bias, chunk[start:i].decode('latin1')))
            start = None
    return out


def disasm(mod, addresses):
    data, bias, path = load(mod)
    cmds = ["e scr.color=0", "e asm.lines=false", "e asm.bytes=true"]
    for a in addresses:
        cmds.append("pd 28 @ 0x%x" % a)
    cmd = "; ".join(cmds) + "; q"
    r = subprocess.run([R2, '-n', '-a', 'arm', '-b', '32', '-m', hex(bias), '-q', '-c', cmd, path],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    return r.stdout


if __name__ == '__main__':
    mod = sys.argv[1]
    data, bias, path = load(mod)
    targets = [int(x, 16) for x in sys.argv[2:]]
    for va in targets:
        refs = find_refs(data, va)
        print("=== VA 0x%08x  refs=%d" % (va, len(refs)))
        print("    near strings:", [s for _, s in strings_near(data, va, bias)])
        for insn, lit in refs:
            fn = func_start(data, insn)
            print("    insn 0x%08x  fn?0x%08x  lit_off=0x%x" % (insn + bias, fn + bias, lit))
