"""Reader-only modal layout. Native item lists, keys and actions stay intact."""
import struct
from PIL import Image,ImageDraw
from native_patch import Asm,need,u32,target
from options_firmware import branch

BIAS=0x6000be54
PANEL_BASE=0xb540
FRAME=0xb54b
INPUT_PANEL=0xb54c
NOTICE_PANEL=0xb54d
WIDTH=640
ROW=56


def centered_label(sid_width,utf_width,sid_draw,utf_draw):
    # r0=window, r1=text, r2=left, r3=y; stack: angle, kind, font, color, width.
    # Measure with the same native font machinery used by the final renderer.
    a=Asm();a.push(0x43f0);a.sub(13,13,28)
    a.mr(4,0);a.mr(5,1);a.mr(6,2);a.mr(7,3)
    a.load(8,13,56);a.load(9,13,60);a.load(1,13,64)
    a.cmp(9,0);a.b('utf_width',cond=1)
    a.mr(0,4);a.mr(2,5);a.call(sid_width);a.b('measured')
    a.mark('utf_width');a.mr(0,5);a.call(utf_width)
    a.mark('measured');a.load(3,13,72);a.cr(0,3);a.mr(0,3,cond=8)
    a.cmp(0,1);a.mov(0,1,cond=3)
    a.e(0xe0431000,0xe08610a1)  # x = left + (available - measured)/2
    a.mr(3,0);a.mr(2,7);a.mr(0,4)
    a.store(5,13);a.load(12,13,64);a.store(12,13,4)
    a.load(12,13,68);a.store(12,13,8);a.store(8,13,12)
    a.cmp(9,0);a.b('utf_draw',cond=1);a.call(sid_draw);a.b('done')
    a.mark('utf_draw');a.call(utf_draw)
    a.mark('done');a.add(13,13,28);a.pop(0x83f0);return a


def label_args(a,angle,kind,font,color,width):
    a.store(angle,13)
    a.mov(12,kind);a.store(12,13,4)
    a.mov(12,font);a.store(12,13,8)
    a.l(12,color);a.store(12,13,12)
    a.l(12,width);a.store(12,13,16)


def property_menu(angle_get,format_get,clear,bitmap,getitem,label,black,white):
    a=Asm();a.push(0x4ff0);a.sub(13,13,28);a.mr(4,0);a.load(5,4,0x18)
    a.call(angle_get);a.mr(6,0);a.call(format_get);a.l(12,0xffffffff);a.cr(0,12);a.mov(6,0,cond=0)
    a.load(9,5,0x2c);a.cmp(9,10);a.mov(9,10,cond=8)
    a.mov(1,56);a.e(0xe0020199);a.add(2,2,90)  # panel height, rows + gutters
    a.mov(7,59);a.mov(8,1024)
    a.cmp(6,90);a.b('landscape',cond=0);a.l(12,270);a.cr(6,12);a.b('geometry',cond=1)
    a.mark('landscape');a.mov(7,192);a.l(8,758)
    a.mark('geometry');a.e(0xe0488002,0xe1a080a8)
    a.sh(7,4,0x20);a.sh(8,4,0x22);a.l(1,WIDTH);a.sh(1,4,0x24);a.sh(2,4,0x26)
    a.mov(1,72);a.sh(1,5,2);a.mov(1,ROW);a.sh(1,5,0x1a);a.store(9,5,0x34)
    # Retain the native visible page where possible, and clamp to the new size.
    a.half(10,5,0x24);a.store(10,13,24);a.half(1,5,0x28)
    a.add(10,10,1);a.e(0xe05aa001);a.mov(10,0,cond=4)
    a.load(2,5,0x2c);a.e(0xe0422009);a.cr(10,2);a.mr(10,2,cond=8)
    a.load(12,13,24);a.cr(10,12);a.mr(10,12,cond=8)
    a.e(0xe08a1009);a.cr(12,1);a.b('page_ready',cond=3)
    a.e(0xe04ca009);a.add(10,10,1)
    a.mark('page_ready')
    a.store(10,13,20);a.load(1,13,24);a.e(0xe041100a);a.add(1,1,1);a.sh(1,5,0x28)
    a.mr(0,4);a.mov(1,4);a.call(clear)
    a.mr(0,7);a.mr(1,8);a.l(2,PANEL_BASE);a.e(0xe0822009);a.mr(3,6);a.call(bitmap)
    label_args(a,6,0,22,white,600)
    a.mr(0,4);a.half(1,4,0x2c);a.add(2,7,20);a.add(3,8,16);a.call(label)
    a.mov(11,0)
    a.mark('row');a.cr(11,9);a.b('done',cond=2)
    a.load(1,13,24);a.cr(10,1);a.b('no_frame',cond=1)
    a.add(0,7,20);a.mov(1,ROW);a.e(0xe001019b);a.e(0xe0811008);a.add(1,1,75)
    a.l(2,FRAME);a.mr(3,6);a.call(bitmap)
    a.mark('no_frame');a.load(0,5,0x1c);a.mr(1,10);a.call(getitem)
    a.cmp(0,0);a.b('next',cond=0);a.load(1,0,4)
    label_args(a,6,0,22,black,580)
    a.load(12,4,0x1c);a.e(0xe31c0601);a.mov(12,1,cond=1);a.store(12,13,4,cond=1)
    a.mr(0,4);a.add(2,7,30);a.mov(3,ROW);a.e(0xe003039b);a.e(0xe0833008);a.add(3,3,89);a.call(label)
    a.mark('next');a.add(10,10,1);a.add(11,11,1);a.b('row')
    a.mark('done');a.mov(0,0);a.sh(0,4,0x2a);a.e(0xe5c50044)
    a.mov(0,1);a.add(13,13,28);a.pop(0x8ff0);return a


def status_title(draw,white):
    a=Asm();a.mov(12,22);a.store(12,13,4);a.l(12,white);a.store(12,13,8)
    a.half(1,0,0x20,signed=True);a.add(1,1,13)
    a.half(2,0,0x22,signed=True);a.add(2,2,8)
    a.half(3,0,0x24);a.l(12,374);a.e(0xe043300c);a.b(draw);return a


def notice_painter(bitmap,clear,label,title,black,white):
    a=Asm();a.push(0x43f0);a.sub(13,13,20);a.mr(4,0);a.load(5,4,0x18);a.load(6,4,0x34)
    a.mov(7,59);a.l(8,412)
    a.cmp(6,90);a.b('landscape',cond=0);a.l(12,270);a.cr(6,12);a.b('geometry',cond=1)
    a.mark('landscape');a.mov(7,192);a.l(8,279)
    a.mark('geometry');a.sh(7,4,0x20);a.sh(8,4,0x22);a.l(0,WIDTH);a.sh(0,4,0x24);a.mov(0,200);a.sh(0,4,0x26)
    a.mr(0,4);a.mov(1,4);a.call(clear)
    a.mr(0,7);a.mr(1,8);a.l(2,NOTICE_PANEL);a.mr(3,6);a.call(bitmap)
    label_args(a,6,1,22,white,600)
    a.mr(0,4);a.l(1,title);a.add(2,7,20);a.add(3,8,16);a.call(label)
    label_args(a,6,0,24,black,600)
    a.mr(0,4);a.half(1,5,6);a.add(2,7,20);a.add(3,8,110);a.call(label)
    a.mov(0,0);a.sh(0,4,0x2a);a.mov(0,1);a.add(13,13,20);a.pop(0x83f0);return a


def goto_painter(bitmap,label,black,white):
    # Only the small input panel is replaced. Keyboard state and key painting
    # keep their own native bounds and callbacks.
    a=Asm();a.push(0x41f0);a.sub(13,13,24);a.mr(4,0);a.mr(5,1);a.half(6,5,0x84)
    a.mov(7,59);a.mov(8,200)
    a.cmp(6,90);a.b('landscape',cond=0);a.l(12,270);a.cr(6,12);a.b('geometry',cond=1)
    a.mark('landscape');a.mov(7,192);a.mov(8,40)
    a.mark('geometry');a.mr(0,7);a.mr(1,8);a.l(2,INPUT_PANEL);a.mr(3,6);a.call(bitmap)
    label_args(a,6,0,22,white,600)
    a.mr(0,4);a.l(1,0xa2a4);a.add(2,7,20);a.add(3,8,16);a.call(label)
    a.add(0,7,20);a.add(1,8,130);a.l(2,0xb531);a.mr(3,6);a.call(bitmap)
    label_args(a,6,1,32,black,592)
    a.mr(0,4);a.mr(1,5);a.add(2,7,24);a.add(3,8,132);a.call(label)
    a.mov(0,1);a.add(13,13,24);a.pop(0x81f0);return a


def usb_painter(bitmap,clear,label,black,caption_y,clean_rid=None):
    # The native USB trident extends to y=579 and was covered by the popup.
    # Restore the complete native full-screen asset before placing the caption.
    a=Asm();a.push(0x4070);a.sub(13,13,24);a.mr(4,0)
    a.mov(0,0);a.sh(0,4,0x20);a.sh(0,4,0x22)
    a.l(0,758);a.sh(0,4,0x24);a.mov(0,1024);a.sh(0,4,0x26)
    a.mr(0,4);a.mov(1,4);a.call(clear)
    a.mov(0,0);a.mov(1,0);a.l(2,clean_rid or 0xb220);a.mov(3,0);a.call(bitmap)
    if not clean_rid:
        a.mov(6,0);label_args(a,6,0,32,black,718)
        a.mr(0,4);a.l(1,0xa135);a.mov(2,20);a.l(3,caption_y);a.call(label)
    a.mov(0,0);a.sh(0,4,0x2a);a.mov(0,1);a.add(13,13,24);a.pop(0x8070);return a


def usb_caption_y(c):
    import graphics_firmware as gfx
    from PIL import ImageChops
    assets={a['id']:a for a in c.get('graphics',{}).get('assets',[])}
    for r in c.get('graphics',{}).get('replacements',[]):
        if r['resource_id']==0xb220:
            im=gfx.asset_image(assets[r['asset_id']])[0].convert('L')
            box=ImageChops.invert(im).getbbox()
            if box:return min(970,box[3]+32)
    return 609


def patch(data,original,variant,mp,pool,replace,black,white,c=None):
    core=0 if variant=='SYSTEM' else -28
    early=mp[0x600ea0ac]-0x600ea0ac;late=mp[0x6010ade8]-0x6010ade8
    bitmap=0x6010aaa8+late;clear=0x6007fd88+core
    api={'bitmap':bitmap,'clear':clear,'sid_width':0x60078d38+core,'utf_width':0x60077f88+core,
         'sid_draw':0x6010ad10+late,'utf_draw':0x6010ac20+late,
         'angle_get':target(original,0x600ea5f4+early),'format_get':target(original,0x600ea5fc+early),
         'getitem':target(original,0x600ea7a0+early),'fill':0x60076cb4+core}
    label=pool.asm(centered_label(api['sid_width'],api['utf_width'],api['sid_draw'],api['utf_draw']),'center reader label')
    title=pool.put('Закладка\0'.encode('utf-16le'),'bookmark notice title')
    meta={'api':api,'label':label,'entry_edits':[],'status_titles':[]}
    def entry(canon,a,name,expected):
        addr=mp.get(canon,canon+early);before=u32(original,addr)
        need(before==expected,'Не совпал вход '+name+' '+variant)
        shim=pool.asm(a,name);after=branch(addr,shim)
        need(u32(data,addr)==before,'Пересечение входа '+name)
        struct.pack_into('<I',data,addr-BIAS,after)
        info={'entry':addr,'address':shim,'before':before,'after':after}
        meta['entry_edits'].append(info);return info
    meta['properties']=entry(0x600ea5b4,property_menu(api['angle_get'],api['format_get'],clear,bitmap,api['getitem'],label,black,white),'reader property menus',0xe92d4df0)
    meta['goto']=entry(0x600e97b0,goto_painter(bitmap,label,black,white),'reader goto input',0xe92d4df3)
    caption_y=usb_caption_y(c or {})
    meta['usb']=entry(0x6004d3b8,usb_painter(bitmap,clear,label,black,caption_y,0xb561 if (c or {}).get('usb_transfer_text') else None),'USB list updating caption',0xe92d403e)
    meta['usb']['caption_y']=caption_y
    notice=pool.asm(notice_painter(bitmap,clear,label,title,black,white),'reader bookmark notice')
    meta['notice']={'address':notice,'title':title}
    from minimal_theme import function_end
    title_calls=[canon+early for canon in (0x600ea1d8,0x600ea228,0x600ea29c,0x600ea2ec)]
    for call in range(mp[0x6010e4a4],function_end(original,mp[0x6010e4a4]),4):
        if u32(original,call)&0x0f000000==0x0b000000 and target(original,call)==api['utf_draw']:title_calls.append(call)
    title_shim=pool.asm(status_title(api['utf_draw'],white),'reader aligned title')
    for call in title_calls:
        draw=target(original,call)
        need(draw==api['utf_draw'],'Не совпал текст заголовка читалки')
        replace(call,title_shim)
        meta['status_titles'].append({'call':call,'address':title_shim,'target':draw})
    return meta


def resource_images(c,base):
    result={}
    def panel(rid,height):
        im=Image.new('L',(WIDTH,height),255);ImageDraw.Draw(im).rectangle((0,0,WIDTH-1,53),fill=0);result[rid]=im
    for n in range(11):panel(PANEL_BASE+n,90+ROW*n)
    panel(INPUT_PANEL,220);panel(NOTICE_PANEL,200)
    im=Image.new('L',(600,50),255);ImageDraw.Draw(im).rectangle((0,0,599,49),outline=0,width=3);result[FRAME]=im
    return result
