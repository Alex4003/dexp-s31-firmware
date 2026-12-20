"""Pillow layout previews from executed ARM draw calls and R9.4 resources."""
from io import BytesIO
import json,struct
from PIL import Image,ImageDraw,ImageFont
from native_sleep import HERE,BASE_DIR,fw,ROOT,CHOICE
from test_picker import H as VM,WIN,CTX
from graphics_firmware import resource_image

def main():
    m=json.loads((BASE_DIR/'manifest.json').read_text());image=(BASE_DIR/m['image_filename']).read_bytes();vol=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=vol.files()
    def read(path):return vol.read(entries[path][1],entries[path][2])
    bmp=read('RESOURCE/BID/BMP0.BIN');fontdata=read('FONT/UIFONT.TTF');strings=read('RESOURCE/SID/STRINGID.BIN');rus=struct.unpack_from('<I',strings,0x28+9*32+8)[0]
    def text(sid):
        n,o=struct.unpack_from('<II',strings,rus+(sid-0xa000)*8);return strings[o:o+n].decode('utf-16le').rstrip('\0')
    def render(h,w,filename):
        h.draws.clear();h.fills.clear();h.bitmaps.clear()
        if hasattr(h,'sample_draws'):h.sample_draws.clear()
        h.call('paint',w)
        im=Image.new('RGBA',(758,1024),'white')
        for x,y,rid,angle in h.bitmaps:im.alpha_composite(resource_image(bmp,rid),(x,y))
        d=ImageDraw.Draw(im)
        for rect,value in h.fills:
            if rect is not None:
                x,y,width,height=rect;d.rectangle((x,y,x+width-1,y+height-1),fill=(value,value,value,255))
        for args,pixels in getattr(h,'sample_draws',[]):im.paste(Image.frombytes('L',(650,64),pixels).convert('RGBA'),(args[1],args[2]))
        for line in h.draws:
            font=ImageFont.truetype(BytesIO(fontdata),line['font']);s=text(line['text']) if isinstance(line['text'],int) else line['text'];box=d.textbbox((0,0),s,font=font)
            d.text((line['x'],line['y']-box[1]),s,font=font,fill='white' if line['color'][1] else 'black')
        im.convert('RGB').save(HERE/filename);print(filename)
    h=VM('SYSTEM');h.wr(CTX+0x24,h.m['count'],2);render(h,WIN,'preview-options.png');h.put_module();h.call('key',WIN,0x102,0);custom=h.created[-1][0];render(h,custom,'preview-customization.png');h.call('key',custom,0x102,0);wall=h.created[-1][0];render(h,wall,'preview-wallpapers.png')
    lit=VM('SYSTEM00');lit.wr(CTX+0x24,lit.m['count'],2);render(lit,WIN,'preview-options-light.png')
    for i,filename in ((0,'preview-sleep-choice.png'),(1,'preview-poweroff-choice.png')):
        h.wr(h.rd(wall+0x18)+0x24,i,2);h.call('key',wall,0x102,0);w=h.created[-1][0];path='D:\\Screens\\Лес.bmp';kind='POWEROFF' if i else 'SLEEP'
        h.fs['D:\\'+kind+'.PTH']=struct.pack('<IHH',0x31504c53,len(path),0)+(path+'\0').encode('utf-16le');h.fs['D:\\'+kind+'.SET']=b'S1';h.wr(h.rd(w+0x18)+0x24,1,2);render(h,w,filename)
    h.call(h.export('open_fonts'),WIN);fonts=h.created[-1][0];render(h,fonts,'preview-fonts.png');h.call('key',fonts,0x102,0);ui=h.created[-1][0];h.wr(h.rd(ui+0x18)+0x24,1,2);render(h,ui,'preview-ui-font.png')
    h.directories['D:\\']=[('Fonts',True),('Menu.ttf',False),('Serif.ttf',False)];h.call('key',ui,0x102,0);drive=h.created[-1][0];h.press(drive,0x102);render(h,h.created[-1][0],'preview-ttf-picker.png')
    h=VM('SYSTEM');h.directories['D:\\']=[('Screens',True),('forest.bmp',False),('night.bmp',False)];choice,drive=h.picker();h.press(drive,0x102);render(h,h.created[-1][0],'preview-file-picker.png')
    __import__('sys').path.insert(0,str(HERE))
    from test_reading import Reader
    r=Reader('SYSTEM');root=r.reading_menu();render(r,root,'preview-reading-slots.png');r.call('key',root,0x102,0);slot=r.created[-1][0];render(r,slot,'preview-reading-faces.png');r.call('key',slot,0x102,0);face=r.created[-1][0];render(r,face,'preview-reading-regular.png')
    r.select_file(font=__import__('pathlib').Path('C:/Windows/Fonts/times.ttf').read_bytes());w=r.face_menu(face=1);render(r,w,'preview-reading-bold.png')
    from test_paratype import FONTS,REG,MED,BOLD
    r=Reader('SYSTEM');r.select_file(path='D:\\'+REG,font=FONTS[REG]);r.select_file(face=1,path='D:\\'+MED,font=FONTS[MED]);r.select_file(face=2,path='D:\\'+BOLD,font=FONTS[BOLD]);r.fail_alloc=None
    w=r.face_menu(face=1);render(r,w,'preview-paratype-medium.png')
    root=r.reading_menu();r.call('key',root,0x102,0);slot=r.created[-1][0];r.wr(r.rd(slot+0x18)+0x24,4,2);r.call('key',slot,0x102,0);render(r,r.created[-1][0],'preview-paratype-samples.png')
    from test_battery import Battery
    for angle in (0,90):
        b=Battery('SYSTEM');b.create(angle=angle);b.paint_low();b.canvas().save(HERE/('preview-low-battery-'+str(angle)+'.png'))
    from test_r10 import Style,Lighting
    c=Style('SYSTEM');group,w,folder=c.select_css(4,path='D:\\Styles-FB2.css');render(c,group,'preview-css-formats.png');render(c,w,'preview-css-choice.png')
    b=Lighting('SYSTEM00');render(b,WIN,'preview-brightness.png')
    h=VM('SYSTEM');h.put_module();h.call(h.m['module_loader']);output=h.alloc(100);entry=h.m['module']['bridges']['list_pages']+h.rd(h.m['module_cache']);h.call(entry,output,WIN,1,10)
    # Header-only projection: stock title bar, real emitted counter draw calls.
    im=Image.new('RGBA',(758,64),'white');im.alpha_composite(resource_image(bmp,0xb1bf),(0,0));d=ImageDraw.Draw(im);font=ImageFont.truetype(BytesIO(fontdata),26);d.text((24,3),'Книги',font=font,fill='white')
    for line in h.draws:
        font=ImageFont.truetype(BytesIO(fontdata),line['font']);box=d.textbbox((0,0),line['text'],font=font);d.text((line['x'],line['y']-box[1]),line['text'],font=font,fill='white')
    im.convert('RGB').save(HERE/'preview-list-header.png')
if __name__=='__main__':main()
