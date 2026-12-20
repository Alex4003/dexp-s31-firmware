"""One framed context-menu layout for library, files and recent books."""
import struct
from PIL import Image,ImageDraw
from native_patch import Asm,need,u32
from options_firmware import branch
from reader_dialogs import label_args,FRAME

PANEL=0xb550
WIDTH=640
HEIGHT=490
CALLBACKS=(0x60043990,0x60044960,0x600cc0f0,0x600f3b0c,0x60108488,0x60109378)


def painter(bitmap,clear,getitem,label,black,white):
    # r1 marks the book menu that has the two native view choices at 3 and 4.
    a=Asm();a.push(0x4ff0);a.sub(13,13,28);a.mr(4,0);a.load(5,4,0x18);a.store(1,13,20)
    a.mov(6,0);a.mov(7,59);a.l(8,267)
    for r,off in ((7,0x20),(8,0x22)):a.sh(r,4,off)
    a.l(0,WIDTH);a.sh(0,4,0x24);a.l(0,HEIGHT);a.sh(0,4,0x26)
    a.load(9,5,0x2c);a.cmp(9,7);a.mov(9,7,cond=8);a.store(9,5,0x34)
    # Center the complete group below the reduced 42px header.
    a.mov(0,56);a.e(0xe0010099);a.load(0,13,20);a.cmp(0,0);a.add(1,1,56,cond=1)
    a.l(0,448);a.e(0xe0400001,0xe1a000a0);a.add(0,0,42);a.store(0,13,24)
    a.sh(0,5,2);a.mov(0,56);a.sh(0,5,0x1a)
    a.half(0,5,0x24);a.add(0,0,1);a.sh(0,5,0x28)
    a.mr(0,4);a.mov(1,4);a.call(clear)
    a.mr(0,7);a.mr(1,8);a.l(2,PANEL);a.mr(3,6);a.call(bitmap)
    label_args(a,6,0,22,white,600)
    a.mr(0,4);a.half(1,4,0x2c);a.add(2,7,20);a.add(3,8,11);a.call(label)
    a.mov(10,0)
    a.mark('row');a.cr(10,9);a.b('done',cond=2)
    a.mov(0,56);a.e(0xe00b009a);a.load(0,13,24);a.e(0xe08bb000,0xe08bb008)
    a.load(0,13,20);a.cmp(0,0);a.b('positioned',cond=0)
    a.cmp(10,3);a.b('positioned',cond=3);a.add(11,11,40)
    a.cmp(10,5);a.add(11,11,16,cond=2)
    a.cmp(10,3);a.b('positioned',cond=1)
    label_args(a,6,0,18,black,600)
    a.mr(0,4);a.l(1,0xa2f7);a.add(2,7,20);a.sub(3,11,34);a.call(label)
    a.mark('positioned');a.half(0,5,0x24);a.cr(0,10);a.b('no_frame',cond=1)
    a.add(0,7,20);a.add(1,11,3);a.l(2,FRAME);a.mr(3,6);a.call(bitmap)
    a.mark('no_frame');a.load(0,5,0x1c);a.mr(1,10);a.call(getitem)
    a.cmp(0,0);a.b('next',cond=0);a.load(1,0,4)
    label_args(a,6,0,22,black,580)
    a.load(12,4,0x1c);a.e(0xe31c0601);a.mov(12,1,cond=1);a.store(12,13,4,cond=1)
    a.mr(0,4);a.add(2,7,30);a.add(3,11,17);a.call(label)
    a.mark('next');a.add(10,10,1);a.b('row')
    a.mark('done');a.mov(0,0);a.sh(0,4,0x2a);a.e(0xe5c50044)
    a.mov(0,1);a.add(13,13,28);a.pop(0x8ff0);return a


def patch(data,original,mp,pool,reader,black,white):
    from minimal_theme import BIAS
    api=reader['api'];common=pool.asm(painter(api['bitmap'],api['clear'],api['getitem'],reader['label'],black,white),'unified browser context menus')
    edits=[]
    for canon in CALLBACKS:
        addr=mp[canon];before=u32(original,addr);need(before==0xe92d4df0,'Не совпал вход контекстного меню')
        a=Asm();a.mov(1,int(canon==0x600f3b0c));a.b(common)
        shim=pool.asm(a,'context menu entry '+hex(canon));after=branch(addr,shim)
        need(u32(data,addr)==before,'Пересечение меню '+hex(canon))
        struct.pack_into('<I',data,addr-BIAS,after)
        edits.append({'canonical':canon,'entry':addr,'address':shim,'before':before,'after':after,'view_section':canon==0x600f3b0c})
    return {'address':common,'entry_edits':edits,'width':WIDTH,'height':HEIGHT,'header_height':42,'frame_width':600,'view_heading_sid':0xa2f7}


def resource_images(c,base):
    im=Image.new('L',(WIDTH,HEIGHT),255);d=ImageDraw.Draw(im)
    d.rectangle((0,0,WIDTH-1,HEIGHT-1),outline=0,width=2)
    d.rectangle((0,0,WIDTH-1,41),fill=0)
    return {PANEL:im}
