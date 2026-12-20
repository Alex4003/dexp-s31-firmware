"""Device-feedback repairs, restricted to minimal-theme paint paths."""
import re,struct
from PIL import Image,ImageDraw
from native_patch import Asm,need,u32,target
from options_firmware import branch

BIAS=0x6000be54
BATTERY_BASE=0xb500
WAIT_BASE=0xb520

def white_text(draw,white,role='clock'):
    a=Asm();a.mov(12,22);a.store(12,13,4);a.l(12,white);a.store(12,13,8)
    a.half(1,0,0x20,signed=True);a.half(12,0,0x24);a.e(0xe081100c)
    a.sub(1,1,328 if role=='pages' else 168)
    a.half(2,0,0x22,signed=True);a.add(2,2,8);a.mov(3,160 if role=='pages' else 124)
    a.b(draw);return a

def menu_text(draw,black):
    # R5 is the zero-based item index; R6 is this grid's native list state.
    a=Asm();a.half(12,6,0x24);a.cr(5,12);a.mov(12,18);a.mov(12,20,cond=0)
    a.store(12,13,4);a.l(12,black);a.store(12,13,8);a.b(draw);return a

def waiting(entry,first,clear,bitmap,notice=None):
    a=Asm();a.push(0x41f0);a.mr(4,0);a.load(5,4,0x18);a.half(5,5,6)
    a.l(12,0xa2df);a.cr(5,12);a.b('loading',cond=0)
    for sid in (0xa2a5,0xa2a0):a.l(12,sid);a.cr(5,12);a.b('search',cond=0)
    if notice:
        a.load(12,4,0x18);a.half(12,12)
        for rid in (0xb1aa,0xb1ab,0xb1b6):a.l(5,rid);a.cr(12,5);a.b('notice',cond=0)
    # Preserve all unrelated notification windows and their original prologue.
    a.pop(0x41f0);a.e(first);a.b(entry+4)
    if notice:a.mark('notice');a.pop(0x41f0);a.b(notice)
    a.mark('loading');a.l(7,WAIT_BASE);a.b('paint')
    a.mark('search');a.l(7,WAIT_BASE+1)
    a.mark('paint');a.load(6,4,0x34)
    a.l(1,758);a.mov(2,1024)
    a.cmp(6,90);a.b('landscape',cond=0);a.l(12,270);a.cr(6,12);a.b('geometry',cond=1)
    a.mark('landscape');a.mov(1,1024);a.l(2,758);a.add(7,7,2)
    a.mark('geometry');a.mov(0,0);a.sh(0,4,0x20);a.sh(0,4,0x22)
    a.sh(1,4,0x24);a.sh(2,4,0x26)
    a.mr(0,4);a.mov(1,2);a.call(clear)
    a.mov(0,0);a.mov(1,0);a.mr(2,7);a.mr(3,6);a.call(bitmap)
    a.mov(0,0);a.sh(0,4,0x2a);a.mov(0,1);a.pop(0x81f0);return a

def patch(data,original,variant,mp,pool,replace,black,white,notice=None):
    from minimal_theme import function_end
    early=mp[0x600ea0ac]-0x600ea0ac;late=mp[0x6010ade8]-0x6010ade8
    core=0 if variant=='SYSTEM' else -28
    meta={'white_status':[],'battery_tables':[],'entry_edits':[]}
    # These are pagination formats owned by UI lists. Keep both actual book
    # page formats (native reader and document engine) byte-for-byte intact.
    import firmware as fw
    canonical=fw.resource_file('SYSTEM/BASE.RKW')
    needle=b'%d/%d\0'
    src=[m.start() for m in re.finditer(re.escape(needle),canonical)]
    dst=[m.start() for m in re.finditer(re.escape(needle),original)]
    need(len(src)==len(dst),'Не совпали форматы счётчиков '+variant)
    hidden={0x6002a360,0x6003686c,0x6003ca74,0x60040860,0x600431a0,
            0x600c7f4c,0x600cb4d4,0x600f0c28,0x601031f4,0x60106034,0x6010c3f8}
    meta['list_counter_formats']=[]
    for a,b in zip(src,dst):
        if a+BIAS not in hidden:continue
        need(data[b:b+len(needle)]==needle,'Пересечение формата страниц')
        data[b]=0;meta['list_counter_formats'].append({'canonical':a+BIAS,'address':b+BIAS})
    need(len(meta['list_counter_formats'])==len(hidden),'Найдены не все счётчики списков')
    wrappers={}
    # Only reader page/time painters; the number and timestamp calculations stay native.
    ascii_targets={a+core for a in (0x600798f8,0x6007a058,0x6007a238,0x6007a410)}
    ranges=[(0x600e9204+early,0x600e9780+early),
            (mp[0x6010e4a4],function_end(original,mp[0x6010e4a4]))]
    for start,end in ranges:
        for va in range(start,end,4):
            if u32(original,va)&0x0f000000!=0x0b000000:continue
            draw=target(original,va)
            if draw not in ascii_targets:continue
            role='pages' if 0x600e9204+early<=va<0x600e94d4+early or va>=mp[0x6010e4a4] else 'clock'
            key=(draw,role)
            if key not in wrappers:wrappers[key]=pool.asm(white_text(draw,white,role),'reader white status '+role+' '+hex(draw))
            replace(va,wrappers[key]);meta['white_status'].append({'call':va,'adapter':wrappers[key],'target':draw,'white':white,'font_size':22,'role':role})
    # Separate copies mean the battery on the main menu keeps its original art.
    for canon,source in ((0x600e8fc8,range(0xb209,0xb215,2)),(0x600e8fd4,range(0xb20a,0xb215,2)),
                         (0x600e91f0,range(0xb215,0xb21d,2)),(0x600e91f8,range(0xb216,0xb21d,2)),
                         (0x6010e6c8,range(0xb209,0xb215,2)),(0x6010e6d4,range(0xb20a,0xb215,2))):
        old=list(source);addr=canon+(late if canon>=0x60100000 else early)
        need(list(struct.unpack_from('<%dH'%len(old),original,addr-BIAS))==old,'Не совпала таблица батареи '+variant)
        new=[BATTERY_BASE+(rid-0xb209) for rid in old]
        struct.pack_into('<%dH'%len(new),data,addr-BIAS,*new)
        meta['battery_tables'].append({'address':addr,'before':old,'after':new})
    call=0x6010c4d4+late;draw=target(original,call)
    shim=pool.asm(menu_text(draw,black),'reader menu selected text');replace(call,shim)
    meta['menu']={'call':call,'adapter':shim,'target':draw,'black':black}
    entry=mp[0x6010ade8];first=u32(original,entry)
    need(first==0xe92d4070,'Не совпал обработчик ожидания')
    clear=0x6007fd88+core;bitmap=0x6010aaa8+late
    shim=pool.asm(waiting(entry,first,clear,bitmap,notice),'large loading and search')
    after=branch(entry,shim)
    need(u32(data,entry)==first,'Пересечение входа ожидания')
    struct.pack_into('<I',data,entry-BIAS,after)
    meta['entry_edits'].append({'address':entry,'before':first,'after':after,'adapter':shim})
    meta['waiting']={'entry':entry,'adapter':shim,'fallback':entry+4,'clear':clear,'bitmap':bitmap,'font_size':80}
    return meta

def resource_images(c,base):
    import graphics_firmware as gfx
    result={}
    for i in range(20):
        # Both normal/inverse branches require a white symbol on the black bar.
        source=0xb209+(i//2)*2
        im=gfx.resource_image(base,source).convert('L')
        result[BATTERY_BASE+i]=im.point(lambda p:255 if p<128 else 0)
    captions=[(WAIT_BASE+i,size,caption) for i,(size,caption) in enumerate((((758,1024),'Загрузка'),((758,1024),'Поиск'),
                                     ((1024,758),'Загрузка'),((1024,758),'Поиск')))]
    captions.extend((rid,(758,1024),'Включение') for rid in (0xb1e6,0xb1ed))
    for rid,size,caption in captions:
        im=Image.new('L',size,255);d=ImageDraw.Draw(im);font=gfx.text_font(c,80)
        box=d.textbbox((0,0),caption,font=font)
        x=(im.width-(box[2]-box[0]))//2-box[0];y=(im.height-(box[3]-box[1]))//2-box[1]
        d.text((x,y),caption,font=font,fill=0);result[rid]=im
    if c.get('usb_transfer_text'):
        for rid,size,caption in ((0xb21f,(600,800),'Передача\nфайлов'),(0xb220,(758,1024),'Передача\nфайлов'),(0xb221,(758,1024),'Передача\nфайлов'),(0xb561,(758,1024),'Обновление\nсписка')):
            result[rid]=waiting_image(c,size,caption)
    return result


def waiting_image(c,size,caption):
    import graphics_firmware as gfx
    im=Image.new('L',size,255);d=ImageDraw.Draw(im);lines=caption.split('\n');font_size=80
    while font_size>16:
        font=gfx.text_font(c,font_size)
        if max(d.textlength(s,font=font) for s in lines)<=size[0]-40:break
        font_size-=2
    boxes=[d.textbbox((0,0),s,font=font) for s in lines];gap=font_size//3;heights=[b[3]-b[1] for b in boxes];y=(size[1]-sum(heights)-gap*(len(lines)-1))//2
    for s,b,h in zip(lines,boxes,heights):
        d.text(((size[0]-(b[2]-b[0]))//2-b[0],y-b[1]),s,font=font,fill=0);y+=h+gap
    return im
