"""Balance the native BookSearch worker's PMU request (event 0x8181)."""
from hashlib import sha256
from struct import pack_into, unpack_from


BIAS = 0x6000BE54
# Full, unmodified BookShelf and BookSearch callbacks. These signatures bind
# the shared epilogue, branch destinations, call sites and both stack frames.
_CALLBACKS = {
    'SYSTEM': (
        0, 4272428, 0x600492E4,
        'c915c7c89b4da965164e61e84000b6f845f83fc61c05380687a985f21e2804fd',
        'bc165f89daf10bb880bf6830eaec41fa478415443fc762eb4b7b8f3e8ce2310f',
    ),
    'SYSTEM00': (
        0x244, 4273516, 0x600492D4,
        '27948b5d555295e4c9c296be06bd6f8c50ab0bd97e99be41650f90897df64c6b',
        '9dbbb241c2562a1a2d6945c06da9f868c0158a81de41fe52f5683ede0f2160ea',
    ),
}


def apply(data: bytearray, v: str) -> dict:
    """Edit one ARM instruction in place. The caller finalizes the RKW CRCs."""
    shift, size, backlight, shelf, search = _CALLBACKS[v]
    if len(data) != size:
        raise ValueError(f'{v}: unexpected BASE.RKW size')
    for lo, hi, expected in ((0x600EFFB4, 0x600F015C, shelf),
                             (0x600F51A8, 0x600F5318, search)):
        native = data[lo + shift - BIAS:hi + shift - BIAS]
        if sha256(native).hexdigest() != expected:
            raise ValueError(f'{v}: unexpected search callback at {lo + shift:#x}')
    # These two literal pools lie outside their respective callback bodies.
    for pool in (0x600F08D0, 0x600F54F4):
        if unpack_from('<I', data, pool + shift - BIAS)[0] != backlight:
            raise ValueError(f'{v}: unexpected BackLightSet at {pool + shift:#x}')

    # Both workers push {r4,r5,r6,lr} and have no local stack allocation.
    # Only paths that acquired #32 reach this point, just after free().
    # BookShelf already has the desired tail: enable BackLightSet, release
    # #32, return 1 and pop {r4,r5,r6,pc}. Use B, not BL. The early returns
    # at 0x600F5308 and 0x600F5310 must stay local to BookSearch.
    site = 0x600F5300 + shift
    tail = 0x600F013C + shift
    old, = unpack_from('<I', data, site - BIAS)
    branch = 0xEA000000 | (((tail - site - 8) >> 2) & 0xFFFFFF)
    pack_into('<I', data, site - BIAS, branch)
    return dict(site=site, target=tail, before=old, after=branch,
                event=0x8181, pmu_id=32, changed_bytes_limit=4)
