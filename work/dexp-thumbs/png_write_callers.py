import re, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
LINE = re.compile(r'^(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+(\S+)(?:\s+(.*?))?\s*$')
ins = []
for ln in open('base-full.txt', encoding='utf-8', errors='replace'):
    m = LINE.match(ln.strip())
    if m:
        ins.append((int(m.group(1), 16), m.group(3), (m.group(4) or '').strip()))

targets = [0x6024efac, 0x6024f058, 0x6024f03c, 0x602509e8, 0x6024fe30, 0x60250210, 0x60250b7c, 0x602504e0, 0x602511ec]
tset = set(targets)
for a, mn, ops in ins:
    if mn.startswith('bl'):
        m = re.match(r'(0x[0-9a-f]+)', ops)
        if m and int(m.group(1), 16) in tset and not 0x6024e000 <= a < 0x60252000:
            print('0x%08x -> 0x%08x' % (a, int(m.group(1), 16)))
