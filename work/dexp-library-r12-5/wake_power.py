"""R12.5. ARM code in the bypassed diagnostics and superseded Information painter."""
import struct
from native_sleep import Asm, BIAS, need, u32, literal, target, branch
from sleep_retry import _check_reserve

PAINT = 0x60022360
RESUME = 0x600224C0
COUNT = 0x6002240C
VETO = 0x60022430
FMT = 0x60022480
STYLE = 0x60022498
STATS = 0x600224A0     # S, F, cached ADC, requested minutes (u16), high PMU word (u32)
FORMAT = b"S%u F%u P%X A%u T%u\0"
INK = bytes((255,0,0xe3,0,255,255,8,0))
BX_LR, BXEQ_LR = 0xe12fff1e, 0x012fff1e


def apply(data, v):
    alt = {'SYSTEM': False, 'SYSTEM00': True}[v]
    s = -16 if alt else 0
    k = -28 if alt else 0
    delta = 0x244 if alt else 0
    wake = 0x60049070 + s
    schedule = 0x60049088 + s
    end = 0x600490c0 + s
    state = literal(data, 0x6004930c + s)
    table = literal(data, 0x602b44fc + delta)
    debug = target(data, 0x6004955c + s)
    need(u32(data,table) == 0x60069444 + k and u32(data,table+4) == 0x0009000a, 'key timer')
    need(target(data,0x60049014+s) == end and u32(data,debug) == BX_LR, 'sleep v2')
    need(all(target(data,a+s) == debug for a in (0x600495b8,0x60049600)), 'log calls')
    need(u32(data,0x60049560+s) == 0xe5981000 and u32(data,end) == 0xe59d0024, 'guards')
    need(u32(data,0x600495ac+s) == 0x1a000000 and u32(data,0x60049604+s) == 0xe585703c, 'resume')
    need(all(u32(data,x)==0xe1a00000 for x in (0x600223dc,0x60022434,0x600224bc)), 'information')
    desc = literal(data,target(data,PAINT-4)+8)
    need(u32(data,desc+8)==0xb458 and not u32(data,desc+12), 'info background')
    fmt_call = target(data,0x60022468)
    need(fmt_call == 0x602a3a68+delta, 'formatter')
    _check_reserve(data,wake,end)
    # A packed data word at 60395c20 on SYSTEM00 decodes as a conditional
    # branch to 60022408. Leave that address and its original word untouched.
    _check_reserve(data,PAINT,COUNT-4)
    _check_reserve(data,COUNT,RESUME)
    items = []

    def put(addr, blob, what):
        off = addr-BIAS
        items.append(dict(addr=hex(addr), file_offset=hex(off), reason=what,
                          before=data[off:off+len(blob)].hex(),bytes=blob.hex()))
        data[off:off+len(blob)] = blob

    def redirect(site, dest, link=True, cond=14):
        put(site+s,struct.pack('<I',branch(site+s,dest,condition=cond,link=link)),f"to {dest:#x}")

    # r7=1. Advance only the current countdown, after all GPIO and holdoffs
    # are restored. Leave wake from the wallpaper under stock key handling.
    a=Asm()
    a.load(0,5,0x24)
    a.cmp(0,0)
    a.l(1,table)
    a.e(0x01c170b4)               # strheq r7,[r1,#4]
    a.b(0x60049604+s)
    need(wake+a.size()<=schedule, 'wake helper size')
    put(wake,a.build(wake),'First scan on the next active tick without wallpaper')
    redirect(0x600495fc,wake,False)

    # Snapshot before the RTC calculation carries the current minute into
    # r4. After the carry the nominal interval could be overstated by 60.
    a=Asm()
    a.l(1,state)
    a.load(1,1,0x24)
    a.cmp(1,0)
    a.b('done',cond=0)
    a.l(1,STATS)
    a.half(2,7)
    a.sh(2,1,4)
    a.e(0xe0640204,0xe0850100)    # r0 = 15*r4, then r5 + (r0 << 2)
    a.sh(0,1,6)
    a.mark('done')
    a.load(0,13,0x24)
    a.e(BX_LR)
    need(schedule+a.size()<=end,'RTC helper size')
    put(schedule,a.build(schedule),'Remember cached ADC and selected RTC interval')
    redirect(0x600490c0,schedule)

    # The first portion of this painter originally measured text and formatted
    # a date for three calls that were removed when B458 was introduced.
    # Reuse its original stack buffer and restore r5 for native storage fields.
    a=Asm()
    a.e(u32(data,0x6002243c))     # r6 = original 204-byte scratch buffer
    a.l(1,STATS)
    a.half(2,1,0)
    a.half(3,1,2)
    a.load(0,1,8)
    a.store(0,13)
    for src,dst in [(4,4),(6,8)]:
        a.half(0,1,src)
        a.store(0,13,dst)
    a.mr(0,6)
    a.l(1,FMT)
    a.call(fmt_call)
    a.store(6,13)
    a.mov(0,14)
    a.store(0,13,4)
    a.l(0,STYLE)
    a.store(0,13,8)
    a.mov(0,0)
    a.store(0,13,12)
    a.mr(0,4)
    # Native ASCII painter accepts absolute coordinates. Use the same
    # origin that the background shim has just applied to the Information window.
    a.half(1,4,0x20)
    a.add(1,1,24)
    a.half(2,4,0x22)
    a.add(2,2,128)
    a.mov(3,512)
    a.call(0x600798f8+k)
    a.e(u32(data,0x60022408))
    a.b(RESUME)
    need(PAINT+a.size()<=COUNT-4, 'info renderer size')
    put(PAINT,a.build(PAINT),'Information panel, one ASCII line at local y=128')

    # Count returns from the native SCU call, not the pre-existing skip path.
    a=Asm()
    a.load(0,5,0x24)
    a.cmp(0,0)
    a.e(BXEQ_LR)
    a.l(1,STATS)
    a.half(2,1,0)
    a.add(2,2,1)
    a.sh(2,1,0)
    a.e(BX_LR)
    need(COUNT+a.size()<=VETO, 'count size')
    put(COUNT,a.build(COUNT),'Windowed SCU returns')
    redirect(0x600495ac,0x600495bc+s,False,1)
    redirect(0x600495b8,COUNT)

    # Keep r1 identical for the unmodified CMP immediately after this call.
    # r8 points to cached MHz. The PMU bitmap occupies the preceding 8 bytes.
    a=Asm()
    a.load(1,8)
    a.cmp(1,24)
    a.e(BXEQ_LR)
    a.load(0,5,0x24)
    a.cmp(0,0)
    a.e(BXEQ_LR)
    a.l(2,STATS)
    a.half(3,2,2)
    a.add(3,3,1)
    a.sh(3,2,2)
    a.e(0xe5183004)              # ldr r3,[r8,#-4]
    a.store(3,2,8)
    a.e(BX_LR)
    need(VETO+a.size()<=FMT and FMT+len(FORMAT)<=STYLE, 'veto size')
    put(VETO,a.build(VETO),'Windowed frequency veto and high PMU word')
    redirect(0x60049560,VETO)
    put(FMT,FORMAT,'ASCII format')
    put(STYLE,INK,'Text style')
    put(STATS,bytes(12),'Volatile counters initialised at boot')
    return dict(items=items,stats=hex(STATS),timer=hex(table),state=hex(state),
                counter_bits=16,scan_reload=9,first_scan=1)
