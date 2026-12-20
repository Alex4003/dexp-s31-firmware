#!/usr/bin/env python3
"""Минимальный ARM32-декодер для разбора прошивки DEXP S31.

Не заменяет radare2: декодирует только тот набор инструкций, который нужен
для поиска констант, вызовов и ссылок на строки в сыром ARM-коде BASE.RKW.

Примеры:
  python armdis.py BASE.RKW 0x6000BE54 --find-str "PMUSetARMFreq"
  python armdis.py BASE.RKW 0x6000BE54 --at 0x60123456 --count 80
  python armdis.py BASE.RKW 0x6000BE54 --calls 0x60123456
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

COND = ["eq", "ne", "cs", "cc", "mi", "pl", "vs", "vc",
        "hi", "ls", "ge", "lt", "gt", "le", "", ""]

DP_OPS = {0: "and", 1: "eor", 2: "sub", 3: "rsb", 4: "add", 5: "adc",
          6: "sbc", 7: "rsc", 8: "tst", 9: "teq", 10: "cmp", 11: "cmn",
          12: "orr", 13: "mov", 14: "bic", 15: "mvn"}


def sx(value: int, bits: int) -> int:
    sign = 1 << (bits - 1)
    return (value & (sign - 1)) - (value & sign)


class Image:
    def __init__(self, path: Path, base: int):
        self.data = path.read_bytes()
        self.base = base

    def word(self, addr: int) -> int | None:
        off = addr - self.base
        if 0 <= off <= len(self.data) - 4:
            return struct.unpack_from("<I", self.data, off)[0]
        return None

    def cstr(self, addr: int, limit: int = 96) -> str | None:
        off = addr - self.base
        if not (0 <= off < len(self.data)):
            return None
        end = self.data.find(b"\0", off)
        if end < 0 or end - off > limit:
            return None
        try:
            return self.data[off:end].decode("ascii")
        except UnicodeDecodeError:
            return None

    def find_string(self, text: str) -> int | None:
        idx = self.data.find(text.encode())
        return None if idx < 0 else idx + self.base


def decode(img: Image, addr: int) -> str:
    w = img.word(addr)
    if w is None:
        return "<out of range>"
    cond = (w >> 28) & 0xF
    suffix = "" if cond == 0xE else "." + COND[cond]
    if cond == 0xF:
        if (w & 0x0F000000) == 0x0A000000:  # BLX imm
            off = sx(w & 0xFFFFFF, 24) * 4
            return f"blx 0x{addr + 8 + off:08x}"
        return f".word 0x{w:08x}"

    # B / BL
    if (w & 0x0E000000) == 0x0A000000:
        link = "bl" if (w >> 24) & 1 else "b"
        off = sx(w & 0xFFFFFF, 24) * 4
        target = addr + 8 + off
        s = img.cstr(target)
        return f"{link}{suffix} 0x{target:08x}" + (f"  ; \"{s}\"" if s else "")

    # LDR/STR immediate (word/byte)
    if (w & 0x0C000000) == 0x04000000:
        I = (w >> 25) & 1
        P = (w >> 24) & 1
        U = (w >> 23) & 1
        B = (w >> 22) & 1
        W = (w >> 21) & 1
        L = (w >> 20) & 1
        rn = (w >> 16) & 0xF
        rd = (w >> 12) & 0xF
        imm = w & 0xFFF
        if I:
            return f".word 0x{w:08x}  ; ldr/str reg-offset"
        op = ("ldr" if L else "str") + ("b" if B else "")
        delta = imm if U else -imm
        rn_name = "pc" if rn == 15 else f"r{rn}"
        if P and not W:
            effective = addr + 8 + delta
            note = ""
            val = img.word(effective) if rn == 15 else None
            if val is not None:
                s = img.cstr(val)
                note = f"   ; =0x{val:08x}" + (f" \"{s}\"" if s else "")
            return f"{op}{suffix} r{rd}, [{rn_name}, #{delta}]{note}"
        return f"{op}{suffix} r{rd}, [{rn_name}, #{delta}]!"

    # LDRH/STRH immediate
    if (w & 0x0E000090) == 0x00000090 and ((w >> 5) & 3) in (1, 2):
        P = (w >> 24) & 1
        U = (w >> 23) & 1
        L = (w >> 20) & 1
        rn = (w >> 16) & 0xF
        rd = (w >> 12) & 0xF
        imm = ((w >> 4) & 0xF0) | (w & 0xF)
        delta = imm if U else -imm
        kind = "ldrh" if L else "strh"
        if P:
            return f"{kind}{suffix} r{rd}, [r{rn}, #{delta}]"
        return f"{kind}{suffix} r{rd}, [r{rn}, #{delta}]!"

    # MOVW / MOVT
    if (w & 0x0FB00000) == 0x03000000:
        op = "movt" if (w >> 22) & 1 else "movw"
        rd = (w >> 12) & 0xF
        imm = ((w >> 4) & 0xF000) | (w & 0xFFF)
        return f"{op}{suffix} r{rd}, #0x{imm:x}  ; {imm}"

    # Data processing immediate
    if (w & 0x0C000000) == 0x00000000 and ((w >> 25) & 1):
        opcode = (w >> 21) & 0xF
        S = (w >> 20) & 1
        rn = (w >> 16) & 0xF
        rd = (w >> 12) & 0xF
        rot = (w >> 8) & 0xF
        imm8 = w & 0xFF
        value = (imm8 >> (rot * 2)) | ((imm8 << (32 - rot * 2)) & 0xFFFFFFFF) if rot else imm8
        name = DP_OPS[opcode]
        if name in ("mov", "mvn"):
            s = f"{name}{'s' if S else ''}{suffix} r{rd}, #0x{value:x}  ; {value}"
            return s
        if name in ("cmp", "cmn", "tst", "teq"):
            return f"{name}{suffix} r{rn}, #0x{value:x}  ; {value}"
        return f"{name}{'s' if S else ''}{suffix} r{rd}, r{rn}, #0x{value:x}  ; {value}"

    # Data processing register
    if (w & 0x0C000000) == 0x00000000 and ((w >> 25) & 1) == 0 and ((w >> 4) & 1) == 0:
        opcode = (w >> 21) & 0xF
        S = (w >> 20) & 1
        rn = (w >> 16) & 0xF
        rd = (w >> 12) & 0xF
        rm = w & 0xF
        shift_type = (w >> 5) & 3
        imm5 = (w >> 7) & 0x1F
        shift = ["lsl", "lsr", "asr", "ror"][shift_type]
        name = DP_OPS[opcode]
        if (w & 0xFFF0F0F0) == 0x01A00000 and (w >> 4) & 1 == 0:
            return f"mov{suffix} r{rd}, r{rm}"
        if name in ("cmp", "cmn", "tst", "teq"):
            return f"{name}{suffix} r{rn}, r{rm}"
        if name in ("mov", "mvn"):
            return f"{name}{'s' if S else ''}{suffix} r{rd}, r{rm}"
        return f"{name}{'s' if S else ''}{suffix} r{rd}, r{rn}, r{rm}"

    # LDM / STM / PUSH / POP
    if (w & 0x0E000000) == 0x08000000:
        P = (w >> 24) & 1
        U = (w >> 23) & 1
        S = (w >> 22) & 1
        W = (w >> 21) & 1
        L = (w >> 20) & 1
        rn = (w >> 16) & 0xF
        regs = w & 0xFFFF
        names = ",".join(f"r{i}" for i in range(16) if regs & (1 << i))
        if rn == 13 and P and U and not W:
            return f"{'pop' if L else 'push'}{suffix} {{{names}}}"
        mode = ("ldm" if L else "stm") + ("ib" if U else "da")
        return f"{mode}{suffix} r{rn}{'!' if W else ''}, {{{names}}}"

    # MUL / MLA
    if (w & 0x0FE000F0) == 0x00000090:
        rd = (w >> 16) & 0xF
        rn = (w >> 12) & 0xF
        rs = (w >> 8) & 0xF
        rm = w & 0xF
        return f"mul{suffix} r{rd}, r{rm}, r{rs}" if rn == 0 else f"mla{suffix} r{rd}, r{rm}, r{rs}, r{rn}"

    return f".word 0x{w:08x}"


def pool_refs(img: Image, literal_addr: int, span: int = 0x4000) -> list[int]:
    """Инструкции, читающие этот адрес: LDR pc-relative или ADR (add/sub pc)."""
    hits = []
    for addr in range(literal_addr - span, literal_addr + span, 4):
        if addr < img.base:
            continue
        w = img.word(addr)
        if w is None:
            continue
        # ADR: add/sub rd, pc, #imm
        if (w & 0x0C000000) == 0x00000000 and ((w >> 25) & 1):
            opcode = (w >> 21) & 0xF
            rn = (w >> 16) & 0xF
            if rn == 15 and opcode in (2, 4):
                rot = (w >> 8) & 0xF
                imm8 = w & 0xFF
                value = ((imm8 >> (rot * 2)) | ((imm8 << (32 - rot * 2)) & 0xFFFFFFFF)) if rot else imm8
                base_pc = (addr + 8) & 0xFFFFFFFC
                target = base_pc + value if opcode == 4 else base_pc - value
                if target == literal_addr:
                    hits.append(addr)
                continue
        if (w & 0x0C000000) != 0x04000000:
            continue
        I = (w >> 25) & 1
        P = (w >> 24) & 1
        U = (w >> 23) & 1
        W = (w >> 21) & 1
        rn = (w >> 16) & 0xF
        if I or not P or W or rn != 15:
            continue
        imm = w & 0xFFF
        delta = imm if U else -imm
        if addr + 8 + delta == literal_addr:
            hits.append(addr)
    return hits


def find_function_start(img: Image, addr: int, back: int = 0x600) -> int:
    """Идём назад до push {...lr} / stmfd sp!."""
    best = addr
    for a in range(addr - back, addr, 4):
        w = img.word(a)
        if w is None:
            continue
        if (w & 0xFFFF4000) == 0xE92D4000 and (w & 0x4000):
            best = a
        elif w == 0xE92D4000 or (w & 0x0FFF0000) == 0x092D0000:
            best = a
    return best


def disasm(img: Image, start: int, count: int) -> None:
    for i in range(count):
        addr = start + i * 4
        text = decode(img, addr)
        print(f"{addr:08x}  {img.word(addr):08x}  {text}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("binary", type=Path)
    ap.add_argument("base", type=lambda s: int(s, 0))
    ap.add_argument("--find-str")
    ap.add_argument("--at", type=lambda s: int(s, 0))
    ap.add_argument("--count", type=int, default=60)
    ap.add_argument("--back", type=int, default=0x600)
    args = ap.parse_args()

    img = Image(args.binary, args.base)

    if args.find_str:
        va = img.find_string(args.find_str)
        if va is None:
            print("строка не найдена")
            return 1
        print(f"строка по 0x{va:08x}")
        refs = pool_refs(img, va)
        print(f"ссылок из кода: {len(refs)}")
        for r in refs:
            fn = find_function_start(img, r, args.back)
            print(f"\n--- ссылка 0x{r:08x}, ближайшее начало функции 0x{fn:08x} ---")
            disasm(img, fn, args.count)
        return 0

    if args.at:
        disasm(img, args.at, args.count)
        return 0

    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
