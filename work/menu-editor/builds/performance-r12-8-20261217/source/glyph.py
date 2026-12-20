"""R12.8 in-place LVGrayDrawBuf glyph compositor for the two R12.7 RKWs."""
import hashlib
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'menu-editor'))
from native_patch import Asm, BIAS, need, target, u32

ENTRIES = {'SYSTEM':0x6020bf24, 'SYSTEM00':0x6020c168}
VTABLES = {'SYSTEM':0x60348fb8, 'SYSTEM00':0x60349200}
FUNCTION_SHA256 = '9178b9e77f92c16f0ddecabfabddfc6356d47a3ea2fb8b70d2aacf601806a621'
SOURCE_SHA256 = {
    'SYSTEM':'949f2f063ebc5cfebc74c78ecb73a0274ea86adfe634d7c663e07037a95b4ede',
    'SYSTEM00':'8191ca2359d8a36637fcf8806913239e9b1fe181d49bd0f58cee76d55e2790d8',
}


def _setup(entry,convert):
    a = Asm()
    # All three native branches calculate base + y*stride. Keep the native
    # bit offset and arithmetic shifts for their two packed destinations.
    a.load(4,7,12)
    a.store(4,13,8)
    a.load(14,7,0x20)
    a.e(0xe02ae294)                  # mla sl,r4,r2,lr
    a.load(14,7,0x2c)
    a.mov(6,0)
    a.cmp(14,1)
    a.e(0x02016007,0x01a011c1)       # andeq r6,r1,#7 / asreq r1,r1,#3
    a.cmp(14,2)
    a.e(0x02016003,0x01a01141)       # andeq r6,r1,#3 / asreq r1,r1,#2
    a.e(0xe08aa001)                  # add sl,sl,r1
    a.store(6,13,12)
    a.mr(4,10)
    a.load(1,13,16)
    a.e(0xe0200c91,0xe080b003)       # mla r0,r1,ip,r0 / add fp,r0,r3
    a.load(0,7)
    a.load(1,0,0x18)
    a.mr(0,7)
    a.e(0xe12fff31)                  # blx r1 (native text color getter)
    a.load(1,7,0x2c)
    a.call(convert)
    a.store(0,13,4)
    a.b(entry+0x2cc)
    need(a.size()==0x68,'Unexpected glyph setup length')

    # This row loop reuses only the bytes saved above. Keep the original
    # left-to-right byte accesses, including for unaligned, clipped glyphs.
    # r6 = end of this run, r4 = dst - src - 1 for postincremented r5.
    a.e(0xe0856008,0xe0444005)
    a.sub(4,4,1)
    a.mark('black')
    a.e(0xe4d50001)                  # ldrb r0,[r5],#1
    a.cmp(0,1)
    a.b('step',cond=9)               # native no-write for alpha 0/1
    a.e(0xe7d41005,0xe2600c01)       # ldrb r1,[r4,r5] / rsb r0,r0,#256
    a.e(0xe0020091,0xe1a02422)       # mul r2,r1,r0 / lsr r2,r2,#8
    a.e(0xe7c42005)                  # strb r2,[r4,r5]
    a.mark('step')
    a.cr(5,6)
    a.b('black',cond=1)
    a.b(entry+0x2b0)
    return a.build(entry+0x9c)


def _dispatch(entry,blend):
    a = Asm()
    # Entry after the unchanged 1/2 bpp dispatch. Empty-width rows must
    # never reach either pixel loop. Test the converted color, not RGB.
    a.e(0xe1b06008)                  # movs r6,r8
    a.b(entry+0x2b0,cond=13)
    a.cmp(0,8)
    a.load(1,13,4,cond=0)
    a.cmp(1,0,cond=0)
    a.b(entry+0x104,cond=0)
    # Native threshold: preserve the upper 'bpp' bits of 255.
    a.e(0xe2600008)
    a.mov(1,255)
    a.e(0xe1a01031,0xe1a01011)       # lsr r1,r1,r0 / lsl r1,r1,r0
    a.store(1,13)
    a.mark('pixel')
    a.e(0xe4d50001)
    a.cmp(0,0)
    a.b('next',cond=0)
    a.load(1,13)
    a.cr(0,1)
    a.load(0,13,4,cond=10)
    a.e(0xa5c40000)                  # strbge r0,[r4]
    a.e(0xb2602c01)                  # rsblt r2,r0,#256
    a.load(3,7,0x2c,cond=11)
    a.load(1,13,4,cond=11)
    a.mr(0,4,cond=11)
    a.b(blend,cond=11,link=True)     # existing scalar blend for other shades
    a.mark('next')
    a.add(4,4,1)
    a.e(0xe2566001)
    a.b('pixel',cond=1)
    return a.build(entry+0x248)


def patch(raw: bytes,v: str):
    """Return a new unsealed module and disjoint edits. Caller seals both CRCs."""
    entry = ENTRIES[v]
    base = entry-BIAS
    need(hashlib.sha256(raw).hexdigest()==SOURCE_SHA256[v],'Expected pristine R12.7 '+v)
    need(u32(raw,VTABLES[v]+0x50)==entry,'LVGrayDrawBuf virtual slot')
    need(hashlib.sha256(raw[base:base+0x2dc]).hexdigest()==FUNCTION_SHA256,
         'Unexpected LVGrayDrawBuf body')
    convert,blend = target(raw,entry+0x130),target(raw,entry+0x29c)
    need(convert==entry-0x1128 and blend==entry-0xfc0,'Gray helper mismatch')
    result = bytearray(raw)
    edits = []
    for lo,hi,code,reason in (
        (0x9c,0x13c,_setup(entry,convert),'Shared row address and black 8 bpp glyph loop'),
        (0x248,0x2b0,_dispatch(entry,blend),'Select black loop or native gray blend'),
    ):
        need(len(code)==hi-lo,'Glyph code must exactly fit its original span')
        off = base+lo
        edits.append(dict(addr=hex(entry+lo),file_offset=hex(off),
                          before=raw[off:base+hi].hex(),bytes=code.hex(),reason=reason))
        result[off:base+hi] = code
    return bytes(result),edits
