"""Rearm the existing sleep callback after temporary STOP vetoes.

The caller supplies a BASE.RKW with sleep v2 already applied, then seals CRCs.
No new periodic tasks, timer nodes or writable state are allocated.
"""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "menu-editor"))
import firmware as fw
from native_patch import Asm, literal, need, target, u32
from options_firmware import branch

V2 = {
    0x60048DF4: "8700000a",
    0x60048E00: "880000ea",
    0x60049014: "290000ea",
    0x60049018: ("241090e5000051e3f8ffff0a73ffffea0080a0e1241090e5"
                 "000051e387ffff1a381090e5040051e184ffff0a71ffffea"),
}
TAILS = {"light": 0x600493D0, "audio": 0x6004952C,
         "USB": 0x60049544, "frequency": 0x60049574}
HELPER = 0x60049048


def _check_reserve(data, start, end):
    """Reject incoming ARM branches, literal loads and aligned pointers."""
    for off in range(0, len(data) - 8, 4):
        addr = off + fw.BIAS
        if start <= addr < end:
            continue
        word = struct.unpack_from("<I", data, off)[0]
        if start <= word < end:
            raise ValueError(f"Pointer into sleep retry reserve at {addr:#x}")
        if word & 0x0E000000 == 0x0A000000:
            dest = addr + 8 + 4 * ((word & 0x7FFFFF) - (word & 0x800000))
        elif word & 0x0F7F0000 == 0x051F0000:
            dest = addr + 8 + (word & 4095) * (1 if word & 0x800000 else -1)
        else:
            continue
        if start <= dest < end:
            raise ValueError(f"Incoming reference to sleep retry reserve at {addr:#x}")


def apply(data: bytearray, v: str) -> dict:
    """Change only the four no-op log tails and the unreachable v2 log block."""
    need(v in fw.VARIANTS, "Unknown BASE.RKW variant")
    shift = {"SYSTEM": 0, "SYSTEM00": -16}[v]
    stock = (fw.SOURCE / "firmware" / v / "BASE.RKW").read_bytes()
    need(len(data) == len(stock), "Unexpected BASE.RKW size")
    for addr, code in V2.items():
        expected = bytes.fromhex(code)
        off = addr + shift - fw.BIAS
        need(data[off:off+len(expected)] == expected, f"Missing sleep v2 at {addr+shift:#x}")
    start = HELPER + shift
    enable = 0x60048910 + shift
    callback = 0x600492E4 + shift
    state_ptr = 0x60048A6C + shift
    callback_ptr = 0x60048AE0 + shift
    need(literal(data, 0x6004930C + shift) == u32(data, state_ptr), "Wrong idle state")
    need(literal(data, 0x60048930 + shift) == u32(data, callback_ptr) == callback,
         "Wrong BackLightSet literal")
    # All four exits have already restored the original LR and callee registers.
    # Check the window again at the exit. A low-power warning or shutdown
    # takes precedence, even if a different check caused the earlier return.
    a = Asm()
    a.e(0xE51FC000 | (start + 8 - state_ptr))            # ldr ip, [pc, #-offset]
    a.load(1, 12, 0x24)
    a.cmp(1, 0)
    a.e(0x012FFF1E)                                     # bxeq lr
    a.load(1, 12, 0x20)
    a.load(2, 12, 0x1C)
    a.e(0xE1911002, 0x112FFF1E)                         # orrs r1,r1,r2 / bxne lr
    a.e(0xE51F0000 | (start + a.size() + 8 - callback_ptr))
    a.b(enable)                                         # sets last=now for this node
    body = a.build(start)
    end = start + len(body)
    need(end <= 0x600490C0 + shift, "Retry helper exceeds the v2 bypass")
    # Also validate the native guards, the single-callback enabler and the
    # complete original diagnostic area before committing any changes.
    for lo, hi in [(0x60048910, 0x6004895C), (HELPER, 0x600490C0),
                   (0x600492E4, 0x600493D4), (0x60049518, 0x6004960C)]:
        part = slice(lo + shift - fw.BIAS, hi + shift - fw.BIAS)
        need(data[part] == stock[part], f"Unexpected ARM code at {lo+shift:#x}")
    _check_reserve(data, start, end)
    stub = target(data, 0x6004955C + shift)  # low-power veto remains unmodified
    need(u32(data, stub) == 0xE12FFF1E, "Expected bx lr diagnostic stub")
    changes = [(start, body, "Window-gated retry of the native BackLightSet timer")]
    for reason, site in TAILS.items():
        addr = site + shift
        need(u32(data, addr - 8) == 0xE8BD41F0 and target(data, addr) == stub,
             f"Unexpected {reason} tail")
        changes.append((addr, struct.pack("<I", branch(addr, start)), reason))
    items = []
    for addr, after, reason in changes:
        off = addr - fw.BIAS
        items.append(dict(addr=hex(addr), file_offset=hex(off), reason=reason,
                          before=data[off:off+len(after)].hex(), bytes=after.hex()))
    for item in items:
        off = int(item["file_offset"], 16)
        after = bytes.fromhex(item["bytes"])
        data[off:off+len(after)] = after
    return dict(variant=v, items=items, helper=hex(start), enable=hex(enable),
                callback=hex(callback), native_period_ticks=1000,
                code_bytes=sum(len(raw) for _, raw, _ in changes))
