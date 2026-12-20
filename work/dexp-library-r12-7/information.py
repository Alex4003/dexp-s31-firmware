"""Local changes to the Information dialog on the two R12.6 modules."""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.append(str(WORK/'dexp-library-r12-6'))
from native_sleep import Asm, fw, BIAS, literal, target, need, u32

EXPECTED = {
    'SYSTEM':'5f7c35d50706906b6cd73095d35f47bf9a71912be9dfe91410bcc1004d182ae0',
    'SYSTEM00':'b94a166b2764659dec6f1db8f357ccb9a7148cc44c52fa883f727f071608cecc',
}
NOP=0xe1a00000


def patch(raw,v):
    need(fw.digest(raw)==EXPECTED[v] and fw.check_crc(raw),'R12.6 module mismatch')
    alt=v=='SYSTEM00'
    k=-12 if alt else 0
    result=bytearray(raw)
    edits=[]

    def put(addr,blob,why):
        off=addr-BIAS
        src=raw[off:off+len(blob)]
        need(len(src)==len(blob) and result[off:off+len(blob)]==src,'overlapping patch')
        edits.append(dict(addr=hex(addr),file_offset=hex(off),before=src.hex(),bytes=blob.hex(),reason=why))
        result[off:off+len(blob)]=blob

    def word(addr,expected,new,why):
        need(u32(raw,addr)==expected,f'Unexpected instruction {addr:#x}')
        put(addr,struct.pack('<I',new),why)

    # This is the native centred SID call, independent of the localized
    # footer, focus rectangle and key dispatch. Keep its siblings intact.
    need(literal(raw,0x6002290c+k)==0xa2b1,'unexpected centre SID')
    need(target(raw,0x60022964+k)==(0x60079ab4 if alt else 0x60079ad0),'unexpected SID draw')
    word(0x60022964+k,0xeb015c55 if alt else 0xeb015c59,NOP,'Omit additional centred Exit')

    # The existing disk query reports KiB. Preserve all input bits until
    # language dispatch. Move the original >>10 into the two ASCII paths.
    for pc in (0x60024cfc,0x60024eec):
        word(pc+k,0xe1a06526,NOP,'Keep original used KiB until language selection')
    for pc in (0x60024db0,0x60025014):
        word(pc+k,0xe1a00006,0xe1a00526,'Apply original MiB shift in non-Russian path')

    div=target(raw,0x60024d2c+k)
    sprintf=target(raw,0x60024d40+k)
    alloc=target(raw,0x60024d50+k)
    used=0x60024f94+k
    total=0x60024fc0+k
    fmt=0x60024fa8+k
    for addr,original,new in ((used,'(Занято)','Занято '),(total,'(Всего)','Всего ')):
        before=(original+'\0').encode('utf-16le')
        need(raw[addr-BIAS:addr-BIAS+len(before)]==before,'unexpected storage string')
        put(addr,(new+'\0').encode('utf-16le').ljust(len(before),b'\0'),'Russian field prefix')
    need(raw[fmt-BIAS:fmt-BIAS+8]==b'%d.%03d\0','Russian number format')
    put(fmt,b'%d,%02d\0','Decimal GB with two fractional digits')

    # Everything below fits in the superseded Russian string construction
    # blocks. Reuse the stock numeric scratch buffer fp = original sp+0x28.
    scale=0x60024d2c+k
    join=0x60024e20+k
    for card in (False,True):
        a=Asm()
        a.mr(0,6)
        a.l(1,used)
        a.call(scale)
        a.store(0,5,4)
        a.b((0x6002504c if card else 0x60024de8)+k)
        pos=(0x60024f04 if card else 0x60024d14)+k
        need(a.size()==24,'used entry')
        put(pos,a.build(pos),'Format occupied storage from native KiB')
        a=Asm()
        a.load(0,13,0x20)
        a.l(1,total)
        a.call(scale)
        a.b((0x600250f4 if card else 0x60024e90)+k)
        pos=(0x6002506c if card else 0x60024e08)+k
        need(a.size()<=24,'total entry')
        put(pos,a.build(pos),'Format total storage from native KiB')

    # 100 * KiB * 1024 / 10**9 = 8 * KiB / 78125. Divide first
    # to avoid wrapping 32-bit intermediates on high-capacity cards.
    a=Asm()
    a.push(0x4070)               # r4-r6,lr
    a.mr(4,1)                    # localized prefix
    a.l(5,78125)
    a.mr(1,5)
    a.call(div)
    a.mr(6,0)
    a.l(0,39062)
    a.e(0xe0800181)              # r0 += r1 << 3
    a.mr(1,5)
    a.call(div)
    a.e(0xe0800186)              # r0 += r6 << 3
    a.mov(1,100)
    a.call(div)
    a.mr(3,1)
    a.mr(2,0)
    a.l(1,fmt)
    a.mr(0,11)
    a.call(sprintf)
    # UTF16 prefix, up to 7 numeric chars, space, two unit chars, NUL.
    a.mov(0,36)
    a.call(alloc)
    a.cmp(0,0)
    a.e(0x08bd8070)              # return NULL on failed allocation
    a.b(join)
    need(scale+a.size()<=0x60024dac+k,'KiB conversion too large')
    put(scale,a.build(scale),'Round to hundredths of one billion bytes')

    # Read a UTF16 prefix and then widen the ASCII number. All writes,
    # including the terminator, must fit in the requested 36 bytes.
    a=Asm()
    a.mr(1,0)
    a.mark('prefix')
    a.e(0xe0d420b2)              # ldrh r2,[r4],#2
    a.cmp(2,0)
    a.e(0x10c120b2)              # strhne r2,[r1],#2
    a.b('prefix',cond=1)
    a.mr(4,11)
    a.mark('digits')
    a.e(0xe4d42001)              # ldrb r2,[r4],#1
    a.cmp(2,0)
    a.e(0x10c120b2)
    a.b('digits',cond=1)
    a.mov(2,32)
    a.sh(2,1,0)
    a.l(2,ord('Г'))
    a.sh(2,1,2)
    a.sub(2,2,2)
    a.sh(2,1,4)
    a.mov(2,0)
    a.sh(2,1,6)
    a.pop(0x8070)
    need(join+a.size()<=0x60024e90+k,'UTF16 builder too large')
    put(join,a.build(join),'Write native UTF16 labels, quantities and units')

    for i,base in enumerate((0x6002ae3c,0x6002a800,0x6002a840,0x6002a880)):
        for copy in (0,32):
            desc=base+k+copy
            x,y,width,height,size=struct.unpack_from('<hhHHH',raw,desc-BIAS)
            need((x,y,width,height,size)==(123+256*(i%2),532+70*(i//2),246,26,16),'field geometry')
            put(desc+8,struct.pack('<H',14),'Fit longest field within 246 pixels')
    for off,start in ((len(result)-8,0x41ac),(len(result)-4,0)):
        put(BIAS+off,struct.pack('<I',fw.crc(result[start:off])),'RKW CRC')
    need(fw.check_crc(result),'bad RKW CRC')
    return bytes(result),edits
