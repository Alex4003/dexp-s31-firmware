"""Illustrative layout rendered from actual ARM menu draw calls, not a photo."""
from io import BytesIO
import json,base64,struct
from PIL import Image,ImageDraw,ImageFont
from runtime_harness import Harness,HERE
import sys
sys.path.insert(0,str(HERE.parent/'menu-editor'))
import firmware as fw

def main():
    c=json.loads((HERE.parent/'menu-editor/projects/customization-r7-20261204.json').read_text(encoding='utf-8'))['config'];font=base64.b64decode(c['fonts']['system']['data'])
    sid=fw.resource_file('RESOURCE/SID/STRINGID.BIN');rus=struct.unpack_from('<I',sid,0x28+9*32+8)[0]
    def label(n):
        length,off=struct.unpack_from('<II',sid,rus+(n-0xa000)*8);return sid[off:off+length].decode('utf-16le').rstrip('\0')
    def render(calls,name):
        im=Image.new('L',(758,1024),255);d=ImageDraw.Draw(im)
        for s,x,y,size,color in calls:
            if s.startswith('BMP:'):
                rid=int(s[4:],16)
                if rid==0xb1bf:d.rectangle((0,0,757,36),fill=45)
                elif rid in (0xb54b,0xb560):w,h=(600,50) if rid==0xb54b else (72,52);d.rectangle((x,y,x+w-1,y+h-1),outline=0,width=3)
            else:
                if s.startswith('SID:'):s=label(int(s[4:],16))
                # The device clips long rows; preserve that in the illustration.
                mask=Image.new('L',(738-x,max(size*2,50)),0);ld=ImageDraw.Draw(mask);ld.text((0,0),s,font=ImageFont.truetype(BytesIO(font),size),fill=255,anchor='lt');im.paste(color[1],(x,y,x+mask.width,y+mask.height),mask)
        im.save(HERE/('preview-'+name+'.png'));return im
    images=[];h=Harness();h.stubs[h.api[18]]=lambda:h.ret(round(ImageFont.truetype(BytesIO(font),h.r(1)).getlength(h.cstr(h.r(0),True))))
    w=0x71100000;h.wr(w+0x28,0x2781,2)
    for page in (0,1):
        if page:h.call('options_key',w,0x32,0)
        h.draws.clear();h.call('options_paint',w);images.append(('Опции '+str(page+1),render(h.draws,'options-'+str(page+1))))
    for kind,name in ((1,'fonts'),(2,'screens'),(3,'reading'),(4,'slot'),(7,'label')):
        w=h.menu(kind);images.append((name,render(h.paint(w),name)))
    sheet=Image.new('RGB',(4*379,2*536),'#dddddd');d=ImageDraw.Draw(sheet)
    for i,(name,im) in enumerate(images):
        x=i%4*379;y=i//4*536;d.text((x+8,y+5),name,fill='black',font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',16));sheet.paste(im.resize((379,512)),(x,y+24))
    sheet.save(HERE/'preview-overview.png')
if __name__=='__main__':main()
