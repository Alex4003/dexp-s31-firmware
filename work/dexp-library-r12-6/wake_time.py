"""Extend R12.5 diagnostics using the RTC reading already made on resume."""
import struct
from native_sleep import Asm, BIAS, need, u32, literal, target, branch, fw
from wake_power import PAINT, COUNT, STYLE, STATS, RESUME, BX_LR

STAMP = 0x600223E0
FORMAT_AT = 0x60022468
FORMAT = b'S%u F%u P%X A%u T%u C%u W%02u:%02u\0'
TIME = STATS + 12        # hour, minute (u8 each), pending (u16)
PENDING = TIME + 2
R125 = {
    'SYSTEM': ('afcf68faf0a36e8fd1f2fa0523857b07247f499c374e54b5c0bc7050ab60fa18',
               '36bd37a9254c70979726b8aa5c34d1492f14f3ea1b935cb3c9af0f5253eaa479'),
    'SYSTEM00': ('10a077d4b8e4524a8ede06c4704e2d68de173fc448d1aff6cf8466f25dcda7a9',
                 'ab0b478e859ccbe9c8c21a65a77c7d15a0c47ef273381e1e73f7147431051fc4'),
}


def apply(data, v):
    s = {'SYSTEM': 0, 'SYSTEM00': -16}[v]
    check = 0x60048840 + s
    hook = check + 0x18
    # Pin the complete R12.5 panel, including previously checked reserves.
    # 0x60022408 must remain untouched, including in SYSTEM00.
    need((fw.digest(data[PAINT-BIAS:RESUME-BIAS]),
          fw.digest(data[check-BIAS:check+0x2c-BIAS])) == R125[v], 'R12.5 panel / RTC path')
    need(target(data,0x600495b8+s) == COUNT and
         target(data,0x600495e4+s) == check, 'SCU return / deadline check')
    settings = literal(data,hook)
    adc = literal(data,0x60048de8+s)
    fmt_call = target(data,0x60022390)
    draw_call = target(data,0x600223c8)
    items = []

    def put(addr, blob, what):
        off = addr-BIAS
        items.append(dict(addr=hex(addr), file_offset=hex(off), reason=what,
                          before=data[off:off+len(blob)].hex(),bytes=blob.hex()))
        data[off:off+len(blob)] = blob

    # The R12.5 COUNT guard already excludes both no-wallpaper and skipped
    # SCU calls. Use ADR instead of a literal to free one instruction.
    # The low half of the address is a nonzero token, consumed exactly once.
    a = Asm()
    a.add(1,15,STATS-(COUNT+12+8))
    a.half(2,1)
    a.add(2,2,1)
    a.sh(2,1,0)
    a.sh(1,1,PENDING-STATS)
    a.e(BX_LR)
    need(STATS & 0xffff and a.size()==24, 'COUNT tail')
    put(COUNT+12,a.build(COUNT+12),'Mark the RTC sample after a counted SCU return')
    put(TIME,bytes(4),'Volatile HH, MM, pending marker reset at boot')

    # The stock deadline checker has already read RTC into its local frame.
    # It saves LR on entry. r1-r3 are scratch and r0 must be restored to
    # the original settings-pointer address. A packed store clears pending.
    a = Asm()
    a.l(0,settings)
    a.add(1,15,STATS-(STAMP+12))
    a.half(2,1,PENDING-STATS)
    a.cmp(2,0)
    a.e(0x15dd2010,0x15dd3014)   # ldrbne r2,[sp,#16] and r3,[sp,#20]
    a.e(0x11822403)              # orrne r2,r2,r3,lsl #8
    a.store(2,1,TIME-STATS,cond=1)
    a.e(BX_LR)
    need(STAMP+a.size()==COUNT-4, 'RTC sample helper')
    put(STAMP,a.build(STAMP),'Copy stock resume RTC HH:MM only after a counted return')
    put(hook,struct.pack('<I',branch(hook,STAMP,link=True)),'Observe native resume clock')

    # Preserve the original stack buffer, output coordinates and style.
    # The native painter saves r5-r8 and sl. The stock continuation defines
    # r6-r8 and sl before using them. Restore its local r5 just as in R12.5.
    a = Asm()
    def address(reg, addr):
        a.add(reg,15,addr-(PAINT+4*len(a.words)+8))
    a.e(u32(data,PAINT))
    address(1,STATS)
    a.half(2,1)
    a.half(3,1,2)
    a.load(0,1,8)
    a.half(5,1,4)
    a.half(7,1,6)
    a.l(8,adc)
    a.half(8,8)
    a.byte(10,1,TIME-STATS)
    a.byte(12,1,TIME-STATS+1)
    a.e(0xe88d15a1)              # stm sp,{r0,r5,r7,r8,sl,ip} = P,A,T,C,H,M
    a.mr(0,6)
    address(1,FORMAT_AT)
    a.call(fmt_call)
    a.mov(7,14)
    a.cmp(0,512//14)             # native sprintf returns ASCII character count
    a.mov(7,10,cond=8)           # reserve width for long counters and PMU masks
    address(8,STYLE)
    a.mov(10,0)
    a.e(0xe88d05c0)              # stm sp,{r6,r7,r8,sl}
    a.mr(0,4)
    a.half(1,4,0x20)
    a.add(1,1,24)
    a.half(2,4,0x22)
    a.add(2,2,128)
    a.mov(3,512)
    a.call(draw_call)
    a.e(u32(data,0x60022408))
    a.b(RESUME)
    need(PAINT+a.size()<=STAMP and FORMAT_AT+len(FORMAT)<=STYLE, 'extended panel')
    put(PAINT,a.build(PAINT),'Information panel including cached ADC now and last return clock')
    put(FORMAT_AT,FORMAT,'ASCII diagnostics format')
    return dict(items=items,stats=hex(STATS),time=hex(TIME),pending=hex(PENDING),
                cache=hex(adc),rtc_hook=hex(hook),format=FORMAT[:-1].decode('ascii'))
