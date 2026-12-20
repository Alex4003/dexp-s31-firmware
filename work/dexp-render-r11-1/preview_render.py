"""Layout projections of actual ARM draw calls with the shipped UI font/bitmaps."""
from io import BytesIO
from PIL import Image,ImageDraw,ImageFont
from test_render import RenderH
from native_sleep import HERE,BASE_DIR,fw
from test_picker import WIN
from graphics_firmware import resource_image
import json

def main():
    m=json.loads((BASE_DIR/'manifest.json').read_text(encoding='utf-8'));image=(BASE_DIR/m['image_filename']).read_bytes()
    v=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=v.files()
    def read(path):return v.read(entries[path][1],entries[path][2])
    bmp=read('RESOURCE/BID/BMP0.BIN');fontdata=read('FONT/UIFONT.TTF')
    def paint(h,w,name):
        h.draws.clear();h.fills.clear();h.bitmaps.clear();h.call('paint',w)
        im=Image.new('RGBA',(758,1024),'white')
        for x,y,rid,angle in h.bitmaps:im.alpha_composite(resource_image(bmp,rid),(x,y))
        d=ImageDraw.Draw(im)
        for rect,value in h.fills:
            if rect:
                x,y,width,height=rect;d.rectangle((x,y,x+width-1,y+height-1),fill=(value,value,value,255))
        for line in h.draws:
            font=ImageFont.truetype(BytesIO(fontdata),line['font']);s=line['text'];box=d.textbbox((0,0),s,font=font)
            assert box[2]-box[0]<=710,(s,box)
            d.text((line['x'],line['y']-box[1]),s,font=font,fill='white' if line['color'][1] else 'black')
        im.convert('RGB').save(HERE/name);print(name,flush=True)
    h=RenderH('SYSTEM');h.ready();h.call(h.export('open_customization'),WIN);paint(h,h.created[-1][0],'preview-customization.png')
    for domain,label in [(0,'ui'),(1,'reader')]:
        w=h.open(domain);paint(h,w,'preview-render-'+label+'.png')
        h.call('key',w,0x102,0);paint(h,h.created[-1][0],'preview-render-'+label+'-aa.png')
        w=h.open(domain);h.wr(h.rd(w+24)+0x24,1,2);h.call('key',w,0x102,0);paint(h,h.created[-1][0],'preview-render-'+label+'-saturation.png')
if __name__=='__main__':main()
