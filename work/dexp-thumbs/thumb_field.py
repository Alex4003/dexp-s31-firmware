import re, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
LINE = re.compile(r'^(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+(\S+)(?:\s+(.*?))?\s*$')
rows = []
for ln in open('base-full.txt', encoding='utf-8', errors='replace'):
    m = LINE.match(ln.strip())
    if m:
        rows.append((int(m.group(1), 16), m.group(3), (m.group(4) or '').strip(), ln.strip()))

lo, hi = 0x600EF000, 0x60100000
for i, (a, mn, ops, ln) in enumerate(rows):
    if lo <= a < hi and mn == 'ldr' and re.search(r'\[r\d+, 0x1c\]', ops):
        print('---- context @0x%08x' % a)
        for j in range(max(0, i - 6), min(len(rows), i + 7)):
            print(rows[j][3][:150])
