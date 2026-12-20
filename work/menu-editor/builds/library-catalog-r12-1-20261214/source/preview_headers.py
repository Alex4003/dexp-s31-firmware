"""Project executed ARM header draw calls with the actual R10.1 bitmap/font."""
import json,struct
from io import BytesIO
from PIL import Image,ImageDraw,ImageFont
from native_sleep import HERE,BASE_DIR,fw
from test_picker import H,WIN
from native_patch import Asm
from graphics_firmware import resource_image
from headers import patch

def main():
    m=json.loads((BASE_DIR/'manifest.json').read_text());vol=fw.Fat16(memoryview((BASE_DIR/m['image_filename']).read_bytes())[fw.VOLUME:-32]);e=vol.files()
    def read(p):return vol.read(e[p][1],e[p][2])
    bmp=patch(read('RESOURCE/BID/BMP0.BIN'));font=read('FONT/UIFONT.TTF');sid=read('RESOURCE/SID/STRINGID.BIN');rus=struct.unpack_from('<I',sid,0x28+9*32+8)[0]
    names={}
    for i in range(0x358):n,o=struct.unpack_from('<II',sid,rus+i*8);names[i+0xa000]=sid[o:o+n].decode('utf-16le').rstrip('\0')
    def emit(h,text,x):
        color=h.alloc(8);h.u.mem_write(color,bytes([255])*8);a=Asm();a.push(0x4010);a.sub(13,13,16)
        for offset,value in [(0,text),(4,24),(8,color),(12,0)]:a.l(12,value);a.store(12,13,offset)
        a.l(12,h.m['reading']['entries']['sid']);a.e(0xe12fff3c);a.add(13,13,16);a.pop(0x8010)
        at=h.api['header0_start']+0x40;h.u.mem_write(at,a.build(at));h.call(at,WIN,x,21,200)
    for title,current,total,file in [('Книги',1,6,'books'),('Файлы',1,4,'files'),('История',1,1,'history')]:
        h=H('SYSTEM');h.put_module();h.call(h.m['module_loader']);h.callbacks[h.api['original_sid']]='sid_draw';text=next(s for s,n in names.items() if n==title);emit(h,text,24)
        if file=='files':emit(h,0xa0cf,326)
        h.call(h.export('list_pages'),h.alloc(100),WIN,current,total)
        im=Image.new('RGBA',(758,80),'white');im.alpha_composite(resource_image(bmp,0xb23c),(0,0));d=ImageDraw.Draw(im)
        for line in h.draws:
            s=names[line['text']] if isinstance(line['text'],int) else line['text'];f=ImageFont.truetype(BytesIO(font),line['font']);box=d.textbbox((0,0),s,font=f);d.text((line['x'],line['y']-box[1]),s,font=f,fill='white')
        im.convert('RGB').save(HERE/('preview-header-'+file+'.png'))
    print('Three ARM header previews saved')
if __name__=='__main__':main()
