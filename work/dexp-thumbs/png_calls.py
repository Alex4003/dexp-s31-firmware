import re, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
LINE = re.compile(r'^(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+(\S+)(?:\s+(.*?))?\s*$')
ins = []
for ln in open('base-full.txt', encoding='utf-8', errors='replace'):
    m = LINE.match(ln.strip())
    if m:
        ins.append((int(m.group(1), 16), m.group(3), (m.group(4) or '').strip()))

for lo, hi, label in [(0x6024E000, 0x60252000, 'png-write'), (0x600CFF00, 0x600DA000, 'png-read')]:
    print('== into', label)
    for a, mn, ops in ins:
        if mn.startswith('bl') and not lo <= a < hi:
            m = re.match(r'(0x[0-9a-f]+)', ops)
            if m and lo <= int(m.group(1), 16) < hi:
                print('0x%08x -> 0x%08x' % (a, int(m.group(1), 16)))
