"""Native list arrows. All new code fits inside retired page-wrap bodies."""
import struct
from native_patch import Asm,need,u32,target
from customization_firmware import match
from options_firmware import branch

def apply(data,raw,v,edit):
    def locate(pc):return match(raw,v,pc,32)
    df=locate(0x60047be0)-0x60047be0
    for pc in (0x60047cd8,0x60047e3c,0x60041f74,0x60041258,0x60046d60):
        need(locate(pc)==pc+df,'file layout')
    load=target(raw,0x60047efc+df);draw=target(raw,0x60047f10+df);div=target(raw,0x60047c94+df)
    need(load==0x60046d60+df and draw==0x60041258+df,'file page callbacks')
    def put(at,word):
        need(u32(data,at)==u32(raw,at),'overlap at '+hex(at))
        edit(at,word)
    def code(at,end,a):
        buf=a.build(at);need(at+len(buf)<=end,'size at '+hex(at))
        for i in range(0,len(buf),4):put(at+i,struct.unpack_from('<I',buf,i)[0])
    def jump(at,to,cond=14):
        put(at,branch(at,to,condition=cond))
    # File browser. The per-depth absolute index is zero based, as is row.
    # In-page moves retain the 0x4027 path. Crossings refill directory data
    # and rebuild the visible row objects just as a native page turn does.
    a=Asm();a.half(3,0,0x7a);a.e(0xe0802083);a.half(3,2,0x80)
    a.cmp(3,0);a.b(0x60047bf8+df,cond=0)
    a.half(0,4,0x9a);a.cmp(0,0);a.b(0x60047bf8+df,cond=0)
    a.sub(3,3,1);a.sh(3,2,0x80);a.sub(0,0,1);a.sh(0,4,0x98)
    a.mr(0,5);a.pop(0x4070);a.b(0x60047c80+df)
    code(0x60047c38+df,0x60047cbc+df,a)
    # Down still runs the original volume check. Stop at the actual end.
    for pc in (0x60047d7c,0x60047dd4):
        need(u32(raw,pc+df)>>28==10,'down bound')
        jump(pc+df,0x60047d58+df,10)
    a=Asm();a.add(12,12,1);a.sh(12,3,0x80);a.sh(6,0,0x98);a.mr(1,4);a.mr(0,7);a.pop(0x40f8);a.b(0x60047c80+df)
    code(0x60047e00+df,0x60047e20+df,a)
    # Refresh the page using native callbacks. Keep Left/Right intact.
    a=Asm();a.push(0x4010);a.mr(4,0);a.load(2,0,0x18);a.mov(3,1);a.e(0xe5c23044)
    a.mr(0,1);a.call(load);a.mr(0,4);a.mov(1,0);a.mov(2,0);a.pop(0x4010);a.b(draw)
    code(0x60047c80+df,0x60047cbc+df,a)
    # BookShelf history and library share one list callback. A second list
    # handles filtered books. Keep pixel/grid navigation and dialogs intact.
    result=dict(files=0x60041f74+df,load=load,draw=draw,volume=target(raw,0x60047d40+df),send=target(raw,0x60047ccc+df),shelves=[])
    for entry,up,down,quit,model,win in [(0x600f1068,0x600f11c0,0x600f128c,0x600f1504,6,5),(0x600f4e00,0x600f4f54,0x600f4fb4,0x600f51a0,5,10)]:
        delta=locate(entry)-entry
        up+=delta;down+=delta;quit+=delta
        need(u32(raw,up)==0xe1d402b8 and u32(raw,down)==0xe594102c,'stock row binding')
        invalidate=target(raw,down+0xb0)
        a=Asm();a.mov(3,0);a.sub(3,3,1);a.b(down+4)
        code(up,up+0x24,a)
        a=Asm();a.mov(3,1);a.load(1,4,0x34);a.cmp(1,0);a.b(quit,cond=0)
        a.half(0,4,0x24);a.e(0xe0800003);a.load(2,4,0x2c);a.cr(0,2);a.b(quit,cond=2)
        a.cmp(0,0x10000);a.b(quit,cond=2)
        a.sh(0,4,0x24);a.call(div)
        a.add(1,1,1);a.sh(1,4,0x28)
        a.mov(2,1);a.e(0xe5c42044);a.e(0xe5c02080|(model<<16))
        a.mov(1,1);a.mr(0,win);a.call(invalidate);a.b(quit)
        code(down,down+0xb8,a)
        result['shelves'].append(entry+delta)
    return result
