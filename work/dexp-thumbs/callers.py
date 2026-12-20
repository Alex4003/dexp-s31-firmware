import re, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
LIST = {'base': 'base-full.txt', 'ebook': 'ebook-full.txt'}
LINE = re.compile(r'^(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+(\S+)(?:\s+(.*?))?\s*$')

def load(name):
    ins = []
    for ln in open(os.path.join(HERE, LIST[name]), encoding='utf-8', errors='replace'):
        m = LINE.match(ln.strip())
        if m:
            ins.append((int(m.group(1), 16), m.group(3), (m.group(4) or '').strip(), ln.strip()))
    return ins

def callers(ins, targets):
    tset = {int(t, 16) for t in targets}
    out = []
    for a, mn, ops, ln in ins:
        if mn in ('bl', 'blx') or mn.startswith('bl'):
            m = re.match(r'(0x[0-9a-f]+)', ops)
            if m and int(m.group(1), 16) in tset:
                out.append((a, int(m.group(1), 16)))
    return out

if __name__ == '__main__':
    mod = sys.argv[1]
    ins = load(mod)
    for a, t in callers(ins, sys.argv[2:]):
        print("0x%08x -> 0x%08x" % (a, t))
