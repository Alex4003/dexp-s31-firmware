"""Unused alternative for active hardware key scans. Excluded from R12.5.

The caller owns the CRC. No RTC, GPIO timing, IRQ or idle scheduler edits.
"""
import struct

BIAS = 0x6000BE54
TARGETS = {
    # periodic dispatcher, slot 0, scan wrapper, GPIO scanner, key-event delta
    "SYSTEM":   (0x602B44F8, 0x6041E6C0, 0x60069444, 0x6008FC38,   0),
    "SYSTEM00": (0x602B473C, 0x6041EB00, 0x60069428, 0x6008FCE0, -28),
}


def word(data, va):
    return struct.unpack_from("<I", data, va - BIAS)[0]


def branch_target(data, va):
    code = word(data, va)
    if code >> 24 != 0xEB:
        raise ValueError(f"Expected ARM BL at {va:#x}")
    return va + 8 + (((code & 0xFFFFFF) ^ 0x800000) - 0x800000) * 4


def apply(data: bytearray, v: str) -> dict:
    dispatcher, table, wrapper, scanner, delta = TARGETS[v]
    # Only the key slot is changed. The low half is the initial counter.
    # The high half is the reload interval copied at expiry by the OS.
    if (word(data, dispatcher + 4) != 0xE59F40CC
            or word(data, dispatcher + 12 + 0xCC) != table
            or word(data, table) != wrapper
            or branch_target(data, wrapper + 4) != scanner
            or branch_target(data, scanner + 0x11C) != 0x6007C474 + delta
            or branch_target(data, scanner + 0x390) != 0x6007C554 + delta):
        raise ValueError(f"Unexpected {v} hardware key bindings")

    edits = [(table + 4, 0x0009000A, 0x0006000A)]
    # Counting includes the detecting scan. (11-1)*45 == (16-1)*30.
    # Subsequent reloads 7,6,5,4,3,3,... become 11,9,7,6,5,4,5,4,...
    # Error from the first detected edge is 0 or +15 ms with no drift.
    # Repeat 5, used by the power-off handler, stays at 1440 ms.
    for pc, before, after in (
        (0x6007C4B8, 0xE3A0200B, 0xE3A02010),  # initial count
        (0x6007C5B0, 0xE350000B, 0xE3500010),  # initial state
        (0x6007C5B8, 0xE3A00007, 0xE3A0000B),  # first reload
        (0x6007C5C8, 0xE2400001, 0xE3500007),  # cmp r0,#7
        (0x6007C5CC, 0xE1A00800, 0x82400002),  # subhi r0,r0,#2
        (0x6007C5D0, 0xE1A00820, 0x92400001),  # subls r0,r0,#1
        (0x6007C5D8, 0xE3500003, 0xE3500004),  # minimum 4
        (0x6007C5E0, 0xE3A00003, 0xE3A00005),  # after 4, reload 5
    ):
        edits.append((pc + delta, before, after))
    for va, before, _ in edits:
        if word(data, va) != before:
            raise ValueError(f"Unexpected {v} key scan word at {va:#x}")
    for va, _, after in edits:
        struct.pack_into("<I", data, va - BIAS, after)
    return {
        "variant": v, "dispatcher": dispatcher, "table": table,
        "scan_wrapper": wrapper, "gpio_scanner": scanner,
        "first_scan_ticks": 10, "reload_ticks": [9, 6],
        "first_repeat_ms": 450, "fifth_repeat_ms": 1440,
        "other_repeat_offset_ms": [0, 15],
        "gpio_settling_delays_ms": [2, 2],
        "edits": [dict(address=va, before=before, after=after)
                  for va, before, after in edits],
    }
