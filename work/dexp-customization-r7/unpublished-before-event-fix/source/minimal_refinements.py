"""Third device-feedback iteration: actual button keyboard and input painter."""
import re,struct
from PIL import Image,ImageDraw
from native_patch import Asm,need,u32,target

BIAS=0x6000be54
INPUT_LINE=0xb531
HEADER_EDGE=0xb532

def matched(original,canonical,addr,length=24):
    raw=canonical[addr-BIAS:addr-BIAS+length]
    hits=[m.start()+BIAS for m in re.finditer(re.escape(raw),original)]
    need(len(hits)==1,'Неоднозначная функция клавиатуры '+hex(addr))
    return hits[0]

def input_x(a,angle,dst):
    a.mov(dst,79);a.cmp(angle,90);a.mov(dst,212,cond=0)
    a.sub(12,angle,256);a.cmp(12,14);a.mov(dst,212,cond=0)

def input_line(draw):
    a=Asm();a.load(12,13,4);input_x(a,12,0)
    a.l(2,INPUT_LINE);a.b(draw);return a

def input_text(draw,black):
    a=Asm();a.load(12,13,20);input_x(a,12,1);a.add(1,1,4)
    a.add(2,2,2);a.l(3,592);a.mov(12,32);a.store(12,13,8)
    a.l(12,black);a.store(12,13,12);a.b(draw);return a

def enter_focus(draw):
    # The Russian layouts omit Enter's highlight in the native painter.
    # R4 holds the keyboard state and R11 the Enter item index at these sites.
    a=Asm();a.push(0x41f0);a.sub(13,13,8)
    a.mr(8,4);a.mr(7,11);a.mr(5,0);a.mr(6,1)
    for off in (0,4):a.load(12,13,32+off);a.store(12,13,off)
    a.call(draw);a.load(12,8,0x60);a.cr(12,7);a.b('done',cond=1)
    a.sub(0,5,2);a.sub(1,6,2);a.l(2,0xb0ff);a.mov(3,0);a.call(draw)
    a.mark('done');a.mov(0,1);a.add(13,13,8);a.pop(0x81f0);return a

def header_edge(draw):
    a=Asm();a.push(0x4010);a.sub(13,13,8);a.mr(4,5)
    a.half(0,4,0x20,signed=True);a.half(1,4,0x22,signed=True);a.add(1,1,58)
    a.l(2,HEADER_EDGE);a.mov(3,8);a.store(3,13);a.mov(3,0);a.call(draw)
    a.mov(0,1);a.add(13,13,8);a.pop(0x8010);return a

def patch(data,original,variant,mp,pool,replace,black,white):
    import firmware as fw
    canon=fw.resource_file('SYSTEM/BASE.RKW')
    key=matched(original,canon,0x60134670);delta=key-0x60134670
    meta={'keyboard_helper':key,'keyboard_delta':delta,'edits':[],'enter':[]}
    # This is the button keyboard's input painter, distinct from the bitmap
    # keyboards at B28B..B296. Remove its panel, magnifier, caption and focus art.
    for addr in (0x60139690,0x601396c0,0x601396e4,0x60139714,0x6013976c,0x6013979c,0x601397c0):
        va=addr+delta;before=u32(original,va)
        expected=0x60134910+delta if addr==0x601396e4 else key
        need(target(original,va)==expected and u32(data,va)==before,'Не совпала отрисовка поля поиска')
        struct.pack_into('<I',data,va-BIAS,0xe3a00001)
        meta['edits'].append({'address':va,'before':before,'after':0xe3a00001})
    va=0x6013973c+delta;shim=pool.asm(input_line(key),'plain search input line');replace(va,shim)
    meta['input_line']={'address':shim,'target':key}
    va=0x601397fc+delta;draw=target(original,va);shim=pool.asm(input_text(draw,black),'search input font 32');replace(va,shim)
    meta['input_text']={'address':shim,'target':draw,'font_size':32,'black':black}
    shim=pool.asm(enter_focus(key),'Russian keyboard Enter focus')
    for addr in (0x6013622c,0x60137054):
        va=addr+delta;need(target(original,va)==key,'Не совпала клавиша Enter');replace(va,shim);meta['enter'].append(va)
    meta['enter_adapter']=shim
    core=0 if variant=='SYSTEM' else -28
    va=0x6004315c+mp[0x600429b0]-0x600429b0
    shim=pool.asm(header_edge(0x6007882c+core),'file header flat bottom edge');replace(va,shim)
    meta['header']={'address':shim,'target':0x6007882c+core,'call':va}
    return meta

def resource_images(c,base):
    import graphics_firmware as gfx
    result={}
    for rid in (0xb110,0xb111,0xb112):
        size=gfx.resource_image(base,rid).size;im=Image.new('L',size,255);d=ImageDraw.Draw(im)
        d.rectangle((0,0,size[0]-1,size[1]-1),outline=0,width=1)
        s=min(size);radius=max(7,s//6);cx=size[0]//2-4;cy=size[1]//2-4
        d.ellipse((cx-radius,cy-radius,cx+radius,cy+radius),outline=0,width=3)
        d.line((cx+radius-1,cy+radius-1,cx+radius+9,cy+radius+9),fill=0,width=4)
        result[rid]=im
    # Transparent interiors preserve the magnifier beneath the focus overlay.
    for rid in (0xb0fd,0xb0ff,0xb100):
        size=gfx.resource_image(base,rid).size;im=Image.new('L',size,127)
        ImageDraw.Draw(im).rectangle((0,0,size[0]-1,size[1]-1),outline=0,width=1 if rid==0xb100 else 3);result[rid]=im
    im=Image.new('L',(600,46),255);ImageDraw.Draw(im).line((0,44,599,44),fill=0,width=1);result[INPUT_LINE]=im
    result[HEADER_EDGE]=Image.new('L',(758,2),0)
    return result
