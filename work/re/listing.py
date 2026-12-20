"""Annotated ARM listing for BASE.RKW with string resolution."""
import base, struct, json

D = base.load()
FUNCS = {}


def cstr(va, limit=140):
    off = base.to_off(va)
    if off < 0 or off >= len(D):
        return None
    end = D.find(b'\x00', off, off + limit)
    if end < 0:
        return None
    raw = D[off:end]
    if len(raw) < 4:
        return None
    printable = sum(1 for b in raw if 32 <= b < 127 or b in (9, 10, 13))
    if len(raw) == 0 or printable / len(raw) < 0.9:
        return None
    return raw.decode('latin-1')


def word(va):
    off = base.to_off(va)
    if 0 <= off <= len(D) - 4:
        return struct.unpack_from('<I', D, off)[0]
    return None


def lst(va, count=60, base_va=None):
    out = []
    for i in base.dis(D, va, count):
        note = ''
        if i.mnemonic == 'ldr' and '[pc,' in i.op_str:
            try:
                imm = int(i.op_str.split('#')[1].rstrip(']'), 0)
                t = i.address + 8 + imm
                v = word(t)
                note = '  ; lit=%08x' % (v if v is not None else 0)
                s = cstr(v) if v else None
                if s:
                    note += ' "%s"' % s[:64]
                else:
                    s2 = cstr(t)
                    if s2:
                        note += ' (inl "%s")' % s2[:40]
            except Exception:
                pass
        elif i.mnemonic in ('add', 'sub') and ', pc,' in i.op_str:
            try:
                imm = int(i.op_str.split('#')[1], 0)
                t = i.address + 8 + (imm if i.mnemonic == 'add' else -imm)
                s = cstr(t)
                note = '  ; -> %08x' % t + (' "%s"' % s[:64] if s else '')
            except Exception:
                pass
        elif i.mnemonic == 'bl':
            t = int(i.op_str.lstrip('#'), 16)
            s = FUNCS.get(t)
            note = '  ; ' + (s if s else '')
        out.append('%08x  %-8s %s %s%s' % (i.address, i.bytes.hex(), i.mnemonic, i.op_str, note))
    return '\n'.join(out)


def dump(va, count, path):
    txt = lst(va, count)
    open(path, 'w', encoding='utf-8').write(txt)
    return path


def func_start(va):
    """Nearest preceding push {..., lr} from which linear decoding reaches va."""
    for back in range(0, 0x1000, 4):
        cand = va - back
        w = word(cand)
        if w is None:
            break
        if (w & 0xFFFF0000) == 0xE92D0000 and (w & 0x4000):
            ok = False
            n = 0
            for i in base.dis(D, cand, 1200):
                n += 1
                if i.address == va:
                    ok = True
                    break
            if ok:
                return cand
    return None


def func(va, limit=500):
    """Dump the function that contains va, from its prologue."""
    start = func_start(va) or va
    out = []
    for i in base.dis(D, start, limit):
        note = ''
        if i.mnemonic == 'ldr' and '[pc,' in i.op_str:
            try:
                imm = int(i.op_str.split('#')[1].rstrip(']'), 0)
                t = i.address + 8 + imm
                v = word(t)
                note = '  ; lit=%08x' % (v if v is not None else 0)
                s = cstr(v) if v else None
                if s and len(s) > 6:
                    note += ' "%s"' % s[:70]
            except Exception:
                pass
        elif i.mnemonic in ('add', 'sub') and ', pc,' in i.op_str:
            try:
                imm = int(i.op_str.split('#')[1], 0)
                t = i.address + 8 + (imm if i.mnemonic == 'add' else -imm)
                s = cstr(t)
                if s:
                    note = '  ; "%s"' % s[:70]
            except Exception:
                pass
        out.append('%08x  %-8s %s %s%s' % (i.address, i.bytes.hex(), i.mnemonic, i.op_str, note))
        if i.mnemonic == 'pop' and 'pc' in i.op_str:
            break
        if i.mnemonic == 'bx' and 'lr' in i.op_str:
            break
    return '\n'.join(out)


def funcs(vas):
    return '\n\n'.join('# ---- %08x ----\n%s' % (v, func(v)) for v in vas)
