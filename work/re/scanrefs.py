"""Scan BASE.RKW: pc-relative string refs + literal-pool string refs + bl targets."""
import base, struct, json, collections

D = base.load()


def cstr(va, limit=140):
    off = base.to_off(va)
    if off < 0 or off >= len(D):
        return None
    end = D.find(b'\x00', off, off + limit)
    if end < 0:
        return None
    raw = D[off:end]
    if len(raw) < 5:
        return None
    printable = sum(1 for b in raw if 32 <= b < 127 or b in (9, 10, 13))
    if printable / len(raw) < 0.95:
        return None
    return raw.decode('latin-1')


def main():
    addr_refs = collections.defaultdict(list)      # string va -> [code va]
    lit_refs = collections.defaultdict(list)       # string va -> [(code va, lit va)]
    bl_targets = collections.Counter()
    bl_callers = collections.defaultdict(list)
    for i in base.iter_insns(D):
        m, o = i.mnemonic, i.op_str
        if m in ('add', 'sub') and ', pc,' in o:
            try:
                imm = int(o.split('#')[1], 0)
            except Exception:
                continue
            t = i.address + 8 + (imm if m == 'add' else -imm)
            if cstr(t):
                addr_refs[t].append(i.address)
        elif m == 'ldr' and '[pc,' in o:
            try:
                imm = int(o.split('#')[1].rstrip(']'), 0)
            except Exception:
                continue
            lit = i.address + 8 + imm
            off = base.to_off(lit)
            if 0 <= off <= len(D) - 4:
                v = struct.unpack_from('<I', D, off)[0]
                if cstr(v):
                    lit_refs[v].append((i.address, lit))
        elif m == 'bl':
            try:
                t = int(o.lstrip('#'), 16)
            except Exception:
                return
            bl_targets[t] += 1
            bl_callers[t].append(i.address)
    out = {}
    for k in set(addr_refs) | set(lit_refs):
        out['%08x' % k] = {
            'string': cstr(k),
            'adr': ['%08x' % a for a in addr_refs.get(k, [])],
            'lit': [['%08x' % a, '%08x' % l] for a, l in lit_refs.get(k, [])],
        }
    json.dump(out, open('strrefs.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    json.dump({('%08x' % k): v for k, v in bl_targets.items()},
              open('calls.json', 'w'), indent=0)
    json.dump({('%08x' % k): ['%08x' % x for x in v] for k, v in bl_callers.items()},
              open('callers.json', 'w'), indent=0)
    print('string targets', len(out), 'unique bl targets', len(bl_targets))


if __name__ == '__main__':
    main()
