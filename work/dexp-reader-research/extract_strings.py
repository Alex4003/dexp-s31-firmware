import re, sys, os, hashlib

def strings(data, minlen=4, utf16=False):
    if utf16:
        pat = re.compile(rb'(?:[\x20-\x7e\xa0-\xff][\x00]|[\x00][\x20-\x7e]){%d,}' % minlen)
        out = []
        for m in pat.finditer(data):
            raw = m.group(0)
            try:
                s = raw.decode('utf-16-le', 'replace')
            except Exception:
                continue
            s = ''.join(ch if ch == '\n' or ch == '\t' or ord(ch) >= 32 else '.' for ch in s)
            out.append((m.start(), s))
        return out
    pat = re.compile(rb'[\x20-\x7e\t\n\r]{%d,}' % minlen)
    return [(m.start(), m.group(0).decode('latin-1')) for m in pat.finditer(data)]

def main(path, out):
    data = open(path, 'rb').read()
    with open(out, 'w', encoding='utf-8') as f:
        f.write(f'# file={path}\n# size={len(data)}\n# sha256={hashlib.sha256(data).hexdigest()}\n')
        f.write('\n## ASCII\n')
        for off, s in strings(data):
            f.write(f'{off:08X}\t{s}\n')
        f.write('\n## UTF16LE\n')
        for off, s in strings(data, utf16=True):
            if len(s.strip()) >= 4:
                f.write(f'{off:08X}\t{s}\n')
    print(out, 'ok')

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
