"""Helpers: load DEXP S3.1 BASE.RKW and disassemble ARM."""
import glob, os, struct, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lib'))
import capstone

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
FW = glob.glob(os.path.join(ROOT, 'FW_L31*'))[0]
BASE_OFF = 0xBE54          # file offset mapped to VA 0x60000000
BASE_VA = 0x60000000


def load(variant='SYSTEM'):
    return open(os.path.join(FW, 'firmware', variant, 'BASE.RKW'), 'rb').read()


def to_va(off):
    return off - BASE_OFF + BASE_VA


def to_off(va):
    return va - BASE_VA + BASE_OFF


_md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
_md.detail = True


def iter_insns(data=None):
    """Yield every 4-byte-aligned ARM instruction, skipping undecodable words."""
    if data is None:
        data = load()
    n = len(data) // 4 * 4
    pos = 0
    CH = 0x10000
    while pos < n:
        end = min(n, pos + CH)
        gen = _md.disasm(data[pos:end], to_va(pos))
        last = -1
        for ins in gen:
            last = ins.address
            yield ins
        pos = (last - BASE_VA + BASE_OFF + 4) if last >= 0 else pos + 4


def dis(data, va, count=40):
    off = to_off(va)
    out = []
    for i in _md.disasm(data[off:off + count * 4], va):
        out.append(i)
    return out


def show(data, va, count=40, mark=None):
    lines = []
    for i in dis(data, va, count):
        lines.append('%08x  %-8s %s %s' % (i.address, i.bytes.hex(), i.mnemonic, i.op_str))
    return '\n'.join(lines)


def find_words(data, value):
    """All file offsets of little-endian word `value`."""
    pat = struct.pack('<I', value)
    res = []
    i = data.find(pat)
    while i >= 0:
        res.append(i)
        i = data.find(pat, i + 1)
    return res


def xrefs(data, target_va):
    """Find code sites referencing target_va via literal pool or ADR/ADD pc."""
    hits = []
    for off in find_words(data, target_va):
        va = to_va(off)
        # LDR rX, [pc, #imm] forms: E59Fxxxx .. E59Fxxxx
        for back in range(4, 4 * 64, 4):
            ins_addr = va - back
            w = struct.unpack_from('<I', data, off - back)[0]
            if (w & 0x0F7F0000) == 0x051F0000 or (w & 0x0F7F0000) == 0x059F0000:
                imm = (w & 0xFFF)
                pc = ins_addr + 8
                if (pc + imm) == va:
                    hits.append((ins_addr, 'ldr'))
        # ADD/SUB rX, pc, #imm : E28Fxxxx / E24Fxxxx
        for back in (0, 4, 8):
            ins_addr = va - back
            w = struct.unpack_from('<I', data, ins_addr - BASE_VA + BASE_OFF)[0]
            if (w & 0x0FFF0000) in (0x028F0000, 0x024F0000):
                op = 1 if (w & 0x0FFF0000) == 0x028F0000 else -1
                imm = w & 0xFF
                rot = ((w >> 8) & 0xF) * 2
                if rot:
                    imm = ((imm >> rot) | (imm << (32 - rot))) & 0xFFFFFFFF
                if ins_addr + 8 + op * imm == va:
                    hits.append((ins_addr, 'adr'))
    return sorted(set(hits))


def calls_to(data, target_va):
    """Find BL instructions whose target is target_va."""
    hits = []
    for off in range(0, len(data) - 4, 4):
        w = struct.unpack_from('<I', data, off)[0]
        if (w >> 24) == 0xEB:
            imm = w & 0xFFFFFF
            if imm & 0x800000:
                imm -= 0x1000000
            va = to_va(off)
            if va + 8 + imm * 4 == target_va:
                hits.append(va)
    return hits
