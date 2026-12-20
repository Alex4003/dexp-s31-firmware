"""Find code that stores to fields of the idle state struct at 0x60358C04."""
import base, struct

D = base.load()
BASE_GLOBAL = 0x60358C04


def main():
    regs = {}
    hits = {}
    for i in base.iter_insns(D):
        o = i.op_str
        if i.mnemonic == 'ldr' and '[pc,' in o:
            try:
                imm = int(o.split('#')[1].rstrip(']'), 0)
            except Exception:
                continue
            t = i.address + 8 + imm
            off = base.to_off(t)
            if 0 <= off <= len(D) - 4 and struct.unpack_from('<I', D, off)[0] == BASE_GLOBAL:
                regs[o.split(',')[0].strip()] = i.address
        elif i.mnemonic in ('str', 'strh', 'strb'):
            parts = [p.strip() for p in o.split(',')]
            if len(parts) < 3:
                continue
            dst = parts[1]
            offs = parts[2].rstrip(']')
            for reg, at in regs.items():
                if dst == '[%s' % reg and 0 <= i.address - at < 0x600:
                    hits.setdefault(offs, []).append((i.address, at, o))
    for k in sorted(hits, key=lambda x: x):
        print('offset', k)
        for a, at, o in hits[k]:
            print('   %08x (base @ %08x)  %s' % (a, at, o))


if __name__ == '__main__':
    main()

