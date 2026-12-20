import re, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
LINE = re.compile(r'^(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+(\S+)(?:\s+(.*?))?\s*$')
rows = []
for ln in open('base-full.txt', encoding='utf-8', errors='replace'):
    m = LINE.match(ln.strip())
    if m:
        rows.append((int(m.group(1), 16), m.group(3), (m.group(4) or '').strip(), ln.strip()))

# find calls to node-getters then look for uses of [rX, 8] / [rX, 4]
keys = {0x600ef374, 0x600ef3ac, 0x600ef448}
for i, (a, mn, ops, ln) in enumerate(rows):
    if mn.startswith('bl'):
        m = re.match(r'(0x[0-9a-f]+)', ops)
        if m and int(m.group(1), 16) in keys:
            print('---- call @0x%08x' % a)
            for j in range(i, min(len(rows), i + 16)):
                print(rows[j][3][:140])
