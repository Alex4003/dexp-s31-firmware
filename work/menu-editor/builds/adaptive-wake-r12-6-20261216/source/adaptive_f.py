"""R12.6. Static ARM926 version of the tested F policy, assembled at its final addresses.
The two coordinate-only callbacks return the normal handled status on the button model.
No new interrupt, polling loop, timer, frequency table, owner or sleep bypass.
"""
import struct
from native_sleep import Asm, BIAS, need, u32, target, literal, fw, branch
from sleep_retry import _check_reserve

SELECT = 0x6001FE4C
KEY = 0x600213A8
TAG_KEY = 0x600214C0
TAG = 0x600214D4
IDLE = 0x600214D8
RANGES = ((SELECT-8,0x6001FF4C), (KEY-8,0x60021690))


def check_spans(data, v, allocations):
    stock = (fw.SOURCE/'firmware'/v/'BASE.RKW').read_bytes()
    need(fw.digest(stock) == fw.VARIANTS[v][2], 'stock module')
    delta = 0x248 if v=='SYSTEM00' else 0
    for i, (start, end) in enumerate(RANGES):
        span = slice(start-BIAS,end-BIAS)
        need(data[span] == stock[span], 'coordinate callback already used')
        need(u32(data,start) >> 16 == u32(data,end) >> 16 == 0xe92d, 'handler boundaries')
        need(u32(data,start-4) >> 24 == 0xea, 'fallthrough into callback')
        table = 0x60356b50 + delta + 128*i
        need(struct.unpack_from('<3I',data,table-BIAS) == (1002,1002,start), 'coordinate entry')
        need(data.count(struct.pack('<I',start)) == 1, 'handler aliases')
        need(all(p['address']+p['size'] <= start or p['address'] >= end
                 for p in allocations), 'overlap with earlier release')
        _check_reserve(data,start+4,end)
    # Check ARM ADR (immediate add/sub to PC) and direct branches to the
    # callbacks in addition to the aligned literal and branch scan above.
    for i in range(0x41ac,len(data)-8,4):
        word=struct.unpack_from('<I',data,i)[0]
        if word & 0x0fef0000 in (0x028f0000,0x024f0000):
            rot=((word>>8)&15)*2
            offset=((word&255)*0x100000001 >> rot)&0xffffffff
            dst=BIAS+i+8+(offset if word&0x800000 else -offset)
        elif word & 0x0e000000 == 0x0a000000:
            dst=BIAS+i+8+4*((word&0x7fffff)-(word&0x800000))
        else:
            continue
        for start,end in RANGES:
            if start<=dst<end:
                need(start<=i+BIAS<end, 'external reference into coordinate callback')


def apply(data, v, allocations):
    alt={'SYSTEM':False,'SYSTEM00':True}[v]
    raw=bytes(data)
    check_spans(raw,v,allocations)
    s=-16 if alt else 0
    d=-28 if alt else 0
    keycall=0x60080718 if alt else 0x60080584
    route=0x6007fb7c+d
    lock,unlock=(target(raw,a+d) for a in (0x6005f7ec,0x6005f80c))
    set_arm=0x6005eeb0+d
    dsp=0x6005f1d4+d
    freq=0x60359ef8 if alt else 0x60359ca0
    mask=freq-8
    backlight=0x600492e4+s
    state=literal(raw,0x6004930c+s)
    settings_ptr=literal(raw,0x60048c68+s)
    need(u32(raw,keycall-4)==0xe59d0004 and
         u32(raw,keycall)==branch(keycall,route,link=True), 'GUI dispatch')
    need(literal(raw,set_arm+20)==450 and literal(raw,dsp+0x30)==550, 'PLL selectors')
    need(literal(raw,0x6005f63c+d)==550, 'expected old forced DSP setting')
    need((lock,unlock)==((0x600a3b28,0x600a3be0) if alt else (0x600a3a80,0x600a3b38)), 'PMU lock')
    items=[]
    def put(addr,blob,reason):
        off=addr-BIAS
        items.append(dict(addr=hex(addr),file_offset=hex(off),reason=reason,
                          before=raw[off:off+len(blob)].hex(),bytes=blob.hex()))
        data[off:off+len(blob)]=blob

    for start,end in RANGES:
        put(start,struct.pack('<2I',0xe3a00001,0xe12fff1e),'Coordinate-only event 1002 on button reader')
    put(TAG,bytes(4),'Volatile PMU sequence marker')

    # The existing GUI call receives a translated key in r0. [sp] holds
    # its phase. Preserve the argument and tail-call the original route.
    a=Asm()
    a.push(0x4010)
    a.mr(4,0)
    a.half(1,13,8)
    a.cmp(1,1)
    a.b('pass',cond=1)
    a.sub(1,4,0x28)
    a.cmp(1,3)
    a.b('pass',cond=9)  # unsigned, power events 0x28..0x2b
    a.l(1,freq)
    a.load(1,1)
    a.cmp(1,24)
    a.b('pass',cond=1)
    a.call(lock)
    a.l(1,freq-16)
    a.load(2,1)
    a.e(0xE312000F)  # tst r2,#15, reject a special PMU mode
    a.b('leave',cond=1)
    a.l(1,state)
    for i in [0x18,0x1c,0x20,0x24]:
        a.load(2,1,i)
        a.cmp(2,0)
        a.b('leave',cond=1)
    # A nonzero setting here makes BackLightSet skip releasing #37.
    assert literal(raw,0x60049370+s)==settings_ptr
    a.l(1,settings_ptr)
    a.load(1,1)
    a.cmp(1,0)
    a.b('leave',cond=0)
    a.half(2,1,0x3e)
    a.cmp(2,0)
    a.b('leave',cond=1)
    # Use the firmware's linked-list lookup for the idle node.
    a.l(0,backlight)
    a.call(0x600487b4+s)
    a.cmp(0,0)
    a.b('leave',cond=0)
    a.byte(1,0)
    a.cmp(1,1)
    a.b('leave',cond=1)
    a.load(1,0,4)
    a.cmp(1,1000)
    a.b('leave',cond=1)
    a.l(1,mask)
    # Real PMU init retains bit 1. Recheck ARM under PMU lock.
    for off,expected in [(0,2),(4,0x20),(8,24)]:
        a.load(2,1,off)
        a.cmp(2,expected)
        a.b('leave',cond=1)
    a.l(0,450)
    a.call(TAG_KEY)
    a.mark('leave')
    a.call(unlock)
    a.mark('pass')
    a.mr(0,4)
    a.pop(0x4010)
    a.b(route)

    need(a.size()==TAG_KEY-KEY,'key helper size')
    put(KEY,a.build(KEY),'First phase on active display after idle')
    put(keycall,struct.pack('<I',branch(keycall,KEY,link=True)),'GUI key dispatch')

    a=Asm()
    a.l(1,TAG)
    a.mov(2,1)
    a.store(2,1)
    a.b(set_arm)

    need(a.size()==TAG-TAG_KEY,'tag helper size')
    put(TAG_KEY,a.build(TAG_KEY),'Mark only own transition to 450 MHz')

    # Native PMU sums are in r6. Preserve them for unrelated requests.
    # The stored mask is authoritative. No new owner and no polling task.
    site=0x6005f63c+d
    assert u32(raw,site)==0xe59f00b0 and target(raw,site+4)==dsp
    a=Asm()
    a.mr(0,6)
    a.l(1,mask)
    a.load(2,1)
    a.cmp(2,2)
    a.b('other',cond=1)
    a.load(3,1,4)
    a.l(2,TAG)
    a.cmp(3,0x220)             # 37+41
    a.b('display',cond=0)
    a.l(12,0xa20)              # 37+41+43
    a.cr(3,12)
    a.b('display',cond=0)
    a.cmp(3,0x20)
    a.b('foreground',cond=0)
    a.l(12,0x820)              # 37+43
    a.cr(3,12)
    a.b('foreground',cond=0)
    a.b('other')
    a.mark('display')
    a.cmp(6,400)
    a.b('other',cond=1)
    a.mov(3,2)
    a.store(3,2)
    a.l(0,550)
    a.b('done')
    a.mark('foreground')
    a.cmp(6,24)
    a.b('done',cond=1)
    a.load(3,2)
    a.cmp(3,2)
    a.b('done',cond=1)
    a.load(3,1,8)
    a.l(12,450)
    a.cr(3,12)
    a.b('done',cond=1)
    a.load(3,1,12)
    a.l(12,550)
    a.cr(3,12)
    a.mr(0,12,cond=0)
    a.b('done')
    a.mark('other')
    # A foreign owner ends the burst. Keep only the obligation to undo
    # a prior boost while the original #1 and #37 still exist. Never
    # extend a foreign DSP request or invent a boost on cold startup.
    a.l(2,TAG)
    a.load(3,1,4)
    a.e(0xE3130020)             # tst r3,#0x20
    a.b('reset',cond=0)
    a.load(3,1)
    a.e(0xE3130002)             # tst r3,#2
    a.b('reset',cond=0)
    a.load(3,2)
    a.cmp(3,0)
    a.mov(3,1,cond=1)
    a.store(3,2)
    a.b('done')
    a.mark('reset')
    a.mov(3,0)
    a.store(3,2)
    a.mark('done')
    a.b(site+4)

    need(a.size()==244 and SELECT+a.size()<=RANGES[0][1],'DSP helper size')
    put(SELECT,a.build(SELECT),'PMU-selected DSP with a 550 MHz display burst')
    put(site,struct.pack('<I',branch(site,SELECT,link=False)),'Replace old unconditional DSP 550')

    # In BLmode, the firmware skips the release of 37. A direct 24 call
    # then has no effect. Permit the native 24 path only for our tagged
    # foreground transition, with no other clock owners. Restore the exact
    # mode history and leave the PMU owner table and sleep checks untouched.
    entry=0x60049370+s
    reset_exit=0x60049364+s
    assert literal(raw,entry)==settings_ptr
    assert u32(raw,reset_exit)==0xe8bd41f0
    assert target(raw,reset_exit+8)==0x60048984+s
    a=Asm()
    a.l(0,TAG)
    a.load(0,0)
    a.cmp(0,0)
    a.b('original',cond=0)
    a.push(0x4070)               # r4-r6,lr
    a.call(lock)
    a.l(4,TAG)
    a.load(0,4)
    a.cmp(0,0)
    a.b('leave',cond=0)
    a.l(1,state)
    for offset in (0x18,0x1c,0x20):
        a.load(0,1,offset)
        a.cmp(0,0)
        a.b('leave',cond=1)
    a.l(5,freq-16)
    a.load(6,5)
    a.load(0,5,8)
    a.cmp(0,2)
    a.b('foreign',cond=1)
    a.load(0,5,12)
    a.cmp(0,0x20)
    a.b('sole',cond=0)
    # Reuse the existing timer if the screen or reader still owns the
    # clock. No artificial clock drop or manual STOP on a busy display.
    for value in (0x220,0x820,0xa20):
        a.l(2,value)
        a.cr(0,2)
        a.b('defer',cond=0)
    a.mark('foreign')
    a.l(1,settings_ptr)
    a.load(1,1)
    a.half(0,1,0x3e)
    a.cmp(0,0)
    a.b('defer',cond=1)
    a.b('leave')
    a.mark('sole')
    a.e(0xE316000F)             # tst r6,#15
    a.b('leave',cond=1)
    a.l(1,settings_ptr)
    a.load(1,1)
    a.half(0,1,0x3e)
    a.cmp(0,0)
    a.b('leave',cond=0)          # normal 37 release handles this
    a.load(0,5,16)
    a.l(1,450)
    a.cr(0,1)
    a.b('leave',cond=1)
    a.load(0,5,20)
    a.cmp(0,24)
    a.b('lower',cond=0)
    a.l(1,550)
    a.cr(0,1)
    a.b('leave',cond=1)
    a.load(0,4)
    a.cmp(0,2)
    a.b('leave',cond=1)
    a.mark('lower')
    a.add(0,6,1)                # low nibble was checked zero
    a.store(0,5)
    a.mov(0,24)
    a.call(set_arm)
    a.store(6,5)                # preserve all history bits
    a.load(0,5,20)
    a.cmp(0,24)
    a.b('clear',cond=0)
    a.mov(0,24)
    a.call(dsp)
    a.mark('clear')
    a.mov(0,0)
    a.store(0,4)
    a.mark('leave')
    a.call(unlock)
    a.pop(0x4070)
    a.mark('original')
    a.l(0,settings_ptr)
    a.b(entry+4)
    a.mark('defer')
    a.call(unlock)
    a.pop(0x4070)
    a.b(reset_exit)

    need(a.size()==376 and IDLE+a.size()<=RANGES[1][1],'idle helper size')
    put(IDLE,a.build(IDLE),'Release burst at idle, including late BLmode')
    put(entry,struct.pack('<I',branch(entry,IDLE,link=False)),'BackLightSet idle guard')
    return dict(items=items,policy='F_burst550',key=hex(KEY),selector=hex(SELECT),
                tag=hex(TAG),idle=hex(IDLE),ranges=RANGES,active_arm_mhz=450,display_mhz=550,
                idle_mhz=24,unchanged_pmu_table=True)
