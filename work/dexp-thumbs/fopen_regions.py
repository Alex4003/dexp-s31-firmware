import re, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
LINE = re.compile(r'^(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+(\S+)(?:\s+(.*?))?\s*$')
ins = []
for ln in open('base-full.txt', encoding='utf-8', errors='replace'):
    m = LINE.match(ln.strip())
    if m:
        ins.append((int(m.group(1), 16), m.group(3), (m.group(4) or '').strip()))

fopen = 0x6009d1c4
regions = [(0x600C0000, 0x600D0000, 'piclib/image'), (0x602D0000, 0x60300000, 'ebook-ui'), (0x60330000, 0x60360000, 'files')]
for lo, hi, name in regions:
    print('== fopen callers in', name)
    for a, mn, ops in ins:
        if lo <= a < hi and mn.startswith('bl'):
            m = re.match(r'(0x[0-9a-f]+)', ops)
            if m and int(m.group(1), 16) == fopen:
                print('0x%08x' % a)
