import re, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
LINE = re.compile(r'^(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+(\S+)(?:\s+(.*?))?\s*$')
ins = []
for ln in open('base-full.txt', encoding='utf-8', errors='replace'):
    m = LINE.match(ln.strip())
    if m:
        ins.append((int(m.group(1), 16), m.group(3), (m.group(4) or '').strip()))

# find BL targets and their counts
from collections import Counter, defaultdict
calls = defaultdict(list)
for a, mn, ops in ins:
    if mn.startswith('bl') and mn != 'blx':
        m = re.match(r'(0x[0-9a-f]+)', ops)
        if m:
            calls[int(m.group(1), 16)].append(a)

lo, hi = 0x600E0000, 0x60110000
target = 0x6009d1c4  # likely fopen (used with L"path")
print("calls to fopen-like 0x6009d1c4 near bookshelf:", [hex(x) for x in calls.get(target, []) if lo <= x < hi])
# also list all call targets from bookshelf region, sorted by frequency
cnt = Counter()
for a, mn, ops in ins:
    if lo <= a < hi and mn.startswith('bl'):
        m = re.match(r'(0x[0-9a-f]+)', ops)
        if m:
            cnt[int(m.group(1), 16)] += 1
for t, c in cnt.most_common(60):
    print(hex(t), c)
