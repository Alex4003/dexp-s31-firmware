import re, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
LINE = re.compile(r'^(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+(\S+)(?:\s+(.*?))?\s*$')
ins = []
for ln in open('ebook-full.txt', encoding='utf-8', errors='replace'):
    m = LINE.match(ln.strip())
    if m:
        ins.append((int(m.group(1), 16), m.group(3), (m.group(4) or '').strip()))

lo, hi = 0x63CA0000, 0x63CC0000
from collections import Counter
tgt = Counter()
for a, mn, ops in ins:
    if mn.startswith('bl') and not lo <= a < hi:
        m = re.match(r'(0x[0-9a-f]+)', ops)
        if m and lo <= int(m.group(1), 16) < hi:
            tgt[int(m.group(1), 16)] += 1
for t, c in tgt.most_common(30):
    print(hex(t), c)
