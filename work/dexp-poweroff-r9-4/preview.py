"""Layout preview from emitted paint calls and the actual R6.1 font/rasters.

Pillow is a layout preview, not a physical E-Ink / native FreeType simulation.
"""
from io import BytesIO
import json,struct
from PIL import Image,ImageDraw,ImageFont
from native_sleep import HERE,BASE_DIR,fw,ROOT,CHOICE
from test_picker import H as VM,WIN,CTX
from graphics_firmware import resource_image

def main():
    m=json.loads((BASE_DIR/'manifest.json').read_text());image=(BASE_DIR/m['image_filename']).read_bytes();vol=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=vol.files()
    def read(path):return vol.read(entries[path][1],entries[path][2])
    bmp=read('RESOURCE/BID/BMP0.BIN');fontdata=read('FONT/UIFONT.TTF')
    strings=read('RESOURCE/SID/STRINGID.BIN');rus=struct.unpack_from('<I',strings,0x28+9*32+8)[0]
    def text(sid):
        n,o=struct.unpack_from('<II',strings,rus+(sid-0xa000)*8);return strings[o:o+n].decode('utf-16le').rstrip('\0')
    for wid,filename in ((ROOT,'preview-options.png'),(CHOICE,'preview-sleep-choice.png')):
        h=VM('SYSTEM');
        if wid==CHOICE:
            h.choice();h.wr(CTX+0x40,h.m['paths']);path='D:\\Screens\\Лес.bmp';h.fs['D:\\SLEEP.PTH']=struct.pack('<IHH',0x31504c53,len(path),0)+(path+'\0').encode('utf-16le');h.fs['D:\\SLEEP.SET']=b'S1'
        h.wr(WIN+0x28,wid,2);h.wr(CTX+0x24,h.m['count']+1 if wid==ROOT else 1,2);h.call('paint',WIN)
        im=Image.new('RGBA',(758,1024),'white')
        for x,y,rid,angle in h.bitmaps:im.alpha_composite(resource_image(bmp,rid),(x,y))
        d=ImageDraw.Draw(im)
        for rect,value in h.fills:
            if rect is not None:
                x,y,width,height=rect;d.rectangle((x,y,x+width-1,y+height-1),fill=(value,value,value,255))
        for line in h.draws:
            font=ImageFont.truetype(BytesIO(fontdata),line['font'])
            s=text(line['text']) if isinstance(line['text'],int) else line['text'];box=d.textbbox((0,0),s,font=font)
            d.text((line['x'],line['y']-box[1]),s,font=font,fill='white' if line['color'][1] else 'black')
        im.convert('RGB').save(HERE/filename)
        print(filename)
    h=VM('SYSTEM');h.put_module();h.wr(CTX+0x24,h.m['count']+1,2);h.call('key',WIN,0x102,0);w=h.created[-1][0]
    path='D:\\Screens\\Выключение.bmp';h.fs['D:\\POWEROFF.PTH']=struct.pack('<IHH',0x31504c53,len(path),0)+(path+'\0').encode('utf-16le');h.fs['D:\\POWEROFF.SET']=b'S1'
    h.draws.clear();h.fills.clear();h.bitmaps.clear();h.call(h.export('paint_choice'),w)
    im=Image.new('RGBA',(758,1024),'white')
    for x,y,rid,angle in h.bitmaps:im.alpha_composite(resource_image(bmp,rid),(x,y))
    d=ImageDraw.Draw(im)
    for rect,value in h.fills:
        if rect is not None:
            x,y,width,height=rect;d.rectangle((x,y,x+width-1,y+height-1),fill=(value,value,value,255))
    for line in h.draws:
        font=ImageFont.truetype(BytesIO(fontdata),line['font']);s=line['text'];box=d.textbbox((0,0),s,font=font)
        d.text((line['x'],line['y']-box[1]),s,font=font,fill='white' if line['color'][1] else 'black')
    im.convert('RGB').save(HERE/'preview-poweroff-choice.png')
    h=VM('SYSTEM');h.directories['D:\\']=[('Screens',True),('forest.bmp',False),('night.bmp',False)]
    choice,drive=h.picker();h.press(drive,0x102);w=h.created[-1][0];h.draws.clear();h.bitmaps.clear();h.fills.clear();h.lines(w)
    im=Image.new('RGBA',(758,1024),'white')
    for x,y,rid,angle in h.bitmaps:im.alpha_composite(resource_image(bmp,rid),(x,y))
    d=ImageDraw.Draw(im)
    for rect,value in h.fills:
        if rect is not None:
            x,y,width,height=rect;d.rectangle((x,y,x+width-1,y+height-1),fill=(value,value,value,255))
    for line in h.draws:
        font=ImageFont.truetype(BytesIO(fontdata),line['font']);s=line['text'];box=d.textbbox((0,0),s,font=font)
        d.text((line['x'],line['y']-box[1]),s,font=font,fill='white' if line['color'][1] else 'black')
    im.convert('RGB').save(HERE/'preview-file-picker.png')
if __name__=='__main__':main()
