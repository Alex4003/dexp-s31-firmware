import re, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
LINE = re.compile(r'^(0x[0-9a-f]{8})\s+([0-9a-f]{8})\s+(\S+)(?:\s+(.*?))?\s*$')
ins = []
for ln in open('base-full.txt', encoding='utf-8', errors='replace'):
    m = LINE.match(ln.strip())
    if m:
        ins.append((int(m.group(1), 16), m.group(3), (m.group(4) or '').strip(), ln.strip()))

targets = {0x601006c0: 'Thumbnails\\', 0x601006d8: '.png', 0x601006e4: 'BookInformations\\',
           0x60100690: 'Annotations\\', 0x601006ac: '.annot', 0x60100708: '.info'}
for a, mn, ops, ln in ins:
    if mn.startswith('add') and 'pc,' in ops:
        m = re.search(r'pc,\s*(0x[0-9a-f]+)', ops)
        if m:
            t = a + 8 + int(m.group(1), 16)
            if t in targets:
                print('0x%08x -> 0x%08x %r' % (a, t, targets[t]))
