"""Analyse ARM listing produced by radare2 (pd) and resolve ADR/literal refs.

Query helpers:
  python refs.py <module> str <substring>     -> instructions referencing strings containing substring
  python refs.py <module> fn <va>             -> disassembly of function containing va
"""
import re, struct, sys, os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "FW_L31&amp;amp;S31_xcd_v21.06.02" / "firmware"
MOD = {
    "base": (os.path.join(ROOT, r"SYSTEM\BASE.RKW"), 0x6000BE54, r"base-full.txt"),
    "ebook": (os.path.join(ROOT, r"APPDATA\ebook.BIN"), 0x63B00000, r"ebook-full.txt"),
}
HERE = os.path.dirname(os.path.abspath(__file__))
LINE = re.compile(r'^(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+(\S+)(?:\s+(.*?))?\s*$')


def read_strings(path, bias):
    d = open(path, 'rb').read()
    out = {}
    for m in re.finditer(rb'[\x20-\x7e]{4,}', d):
        out.setdefault(m.start() + bias, m.group().decode('latin1'))
    return d, out


def load_listing(name):
    lines = open(os.path.join(HERE, name), encoding='utf-8', errors='replace').read().splitlines()
    ins = []
    for ln in lines:
        m = LINE.match(ln.strip())
        if not m:
            continue
        a = int(m.group(1), 16); w = m.group(2); mn = m.group(3); ops = (m.group(4) or '').strip()
        ins.append((a, w, mn, ops, ln))
    return ins


def adr_target(a, ops):
    """target of 'add rX, pc, imm' style ADR."""
    m = re.search(r'pc,\s*(0x[0-9a-f]+|\d+)', ops)
    if not m:
        return None
    v = int(m.group(1), 16)
    return a + 8 + v


def literal_value(data, bias, ops):
    m = re.search(r'\[(0x[0-9a-f]{8})\]', ops)
    if not m:
        return None
    va = int(m.group(1), 16)
    off = va - bias
    if 0 <= off <= len(data) - 4:
        return struct.unpack_from('<I', data, off)[0]
    return None


def main():
    mod = sys.argv[1]
    path, bias, listing = MOD[mod]
    data, strings = read_strings(path, bias)
    ins = load_listing(listing)
    by_addr = {a: i for i, (a, *_) in enumerate(ins)}
    mode = sys.argv[2]

    def str_at(va):
        if va in strings:
            return strings[va]
        # inside a string (offset up to 40 bytes)
        for k in range(1, 41):
            if va - k in strings:
                return strings[va - k]
        return None

    if mode == 'str':
        needle = sys.argv[3].lower()
        hits = []
        for a, w, mn, ops, ln in ins:
            t = None
            if mn.startswith('add') and 'pc,' in ops:
                t = adr_target(a, ops)
            elif mn == 'ldr':
                v = literal_value(data, bias, ops)
                if v and v in strings:
                    t = v
            if t:
                s = str_at(t)
                if s and needle in s.lower():
                    hits.append((a, t, s, ln))
        print("hits:", len(hits))
        for a, t, s, ln in hits:
            print("0x%08x -> 0x%08x  %r" % (a, t, s[:90]))
    elif mode == 'range':
        lo = int(sys.argv[3], 16); hi = int(sys.argv[4], 16)
        for a, w, mn, ops, ln in ins:
            if not lo <= a < hi:
                continue
            t = None
            if mn.startswith('add') and 'pc,' in ops:
                t = adr_target(a, ops)
            elif mn == 'ldr':
                v = literal_value(data, bias, ops)
                if v and (v in strings or (v - 0x6000BE54) < len(data)):
                    t = v
            if t is not None and t in strings:
                print("0x%08x  0x%08x  %r" % (a, t, strings[t][:110]))
    elif mode == 'raw':
        lo = int(sys.argv[3], 16); hi = int(sys.argv[4], 16)
        for a, w, mn, ops, ln in ins:
            if lo <= a < hi:
                note = ''
                if mn.startswith('add') and 'pc,' in ops:
                    t = adr_target(a, ops)
                    if t in strings:
                        note = '   ; %r' % strings[t][:70]
                elif mn == 'ldr':
                    v = literal_value(data, bias, ops)
                    if v and v in strings:
                        note = '   ; %r' % strings[v][:70]
                print(ln.strip() + note)
    elif mode == 'fn':
        va = int(sys.argv[3], 16)
        i = by_addr.get(va)
        if i is None:
            # nearest
            cand = [j for j, (a, *_) in enumerate(ins) if a <= va]
            i = cand[-1]
        start = i
        while start > 0 and not (ins[start][2] == 'push' and 'lr' in ins[start][3]):
            start -= 1
        end = i
        while end + 1 < len(ins) and not (ins[end][2] == 'pop' and ('pc' in ins[end][3])):
            end += 1
        print("# function 0x%08x .. 0x%08x" % (ins[start][0], ins[end][0]))
        for k in range(start, min(end + 1, start + 400)):
            a, w, mn, ops, ln = ins[k]
            note = ''
            if mn.startswith('add') and 'pc,' in ops:
                t = adr_target(a, ops)
                s = str_at(t) if t else None
                if s:
                    note = '   ; 0x%08x %r' % (t, s[:70])
            elif mn == 'ldr':
                v = literal_value(data, bias, ops)
                if v and v in strings:
                    note = '   ; %r' % strings[v][:70]
            print(ln.strip() + note)


if __name__ == '__main__':
    main()
