import re, os, sys
os.chdir(os.path.dirname(os.path.abspath(__file__)))
for name in ['base-full.txt']:
    print('==', name)
    for ln in open(name, encoding='utf-8', errors='replace'):
        s = ln.strip()
        if re.search(r'\b(0x10e|0x186|270|390)\b', s) and re.search(r'\b(mov|cmp|sub|add|mul|str)\b', s):
            if ';' in s and ('"' in s):
                continue
            print(s[:170])
