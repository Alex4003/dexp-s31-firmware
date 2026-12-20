"""Read-only evidence extraction from the original ARM firmware."""
import json
from pathlib import Path
import re
import struct
import sys
import subprocess

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'menu-editor'))
import firmware as fw

def disasm(start,end):
    listing=HERE/'system-full-ui-disassembly.txt'
    if not listing.exists():
        result=subprocess.run([r'radare2.exe',
          '-n','-a','arm','-b','32','-m',hex(fw.BIAS),'-q','-c',
          'e scr.color=0;pD 0x120000 @ 0x60010000;q',str(fw.SOURCE/'firmware/SYSTEM/BASE.RKW')],capture_output=True,check=True)
        listing.write_bytes(result.stdout)
    out=[]
    for line in listing.open(encoding='utf-8'):
        m=re.search(r'0x([0-9a-f]{8})\s+[0-9a-f]{8}',line)
        if m and start<=int(m[1],16)<end:out.append(line[m.start():].rstrip())
    return '\n'.join(out)

def main():
    if len(sys.argv)>1 and sys.argv[1]=='summary':
        import native_localization as l10n
        b=(fw.SOURCE/'firmware/SYSTEM/BASE.RKW').read_bytes()
        sidraw=fw.resource_file('RESOURCE/SID/STRINGID.BIN');si=struct.unpack_from('<I',sidraw,0x28+9*32+8)[0]
        def sidtext(v):
            if not 0xa000<=v<0xa358:return '?'
            n,o=struct.unpack_from('<II',sidraw,si+(v-0xa000)*8)
            return sidraw[o:o+n].decode('utf-16le').rstrip('\0')
        events=json.loads((HERE/'ui-map.json').read_text(encoding='utf-8'))['paint_events']
        for fn in sorted({int(x['paint'],16) for x in events}):
            ends=[i for i in range(fn+8,min(fn+10000,0x602b5000),4) if struct.unpack_from('<I',b,i-fw.BIAS)[0]&0xffff0000==0xe92d0000]
            end=min(ends) if ends else fn+512
            literals=set();calls=[]
            for va in range(fn,end,4):
                w=struct.unpack_from('<I',b,va-fw.BIAS)[0]
                if w&0x0f7f0000==0x051f0000:
                    ptr=va+8+((w&4095) if w&0x800000 else -(w&4095))
                    v=struct.unpack_from('<I',b,ptr-fw.BIAS)[0]
                    if 0xa000<=v<0xb300:literals.add(v)
                if w>>24==0xeb:
                    d=w&0xffffff;d=d-(1<<24) if d&0x800000 else d
                    calls.append(hex(va+8+4*d))
            texts={hex(v):sidtext(v) for v in literals if v<0xb000}
            print(hex(fn),hex(end),texts,'RID:',','.join(hex(v) for v in sorted(literals) if v>=0xb000),'calls',','.join(sorted(set(calls))))
        return
    if len(sys.argv)>1 and sys.argv[1]=='atlas':
        from PIL import Image,ImageDraw
        import graphics_firmware as gfx
        bmp=gfx.original_bitmap()
        for page in range(7):
            sheet=Image.new('RGB',(1400,1440),'#ccc');d=ImageDraw.Draw(sheet)
            for i in range(page*96,min(672,(page+1)*96)):
                im=gfx.resource_image(bmp,0xb000+i);im.thumbnail((166,98))
                x=(i%96%8)*175;y=(i%96//8)*120
                d.rectangle((x,y,x+173,y+118),fill='white');sheet.paste(im,(x+(174-im.width)//2,y+20),im)
                d.text((x+4,y+3),f'{0xb000+i:04X} {gfx.resource_image(bmp,0xb000+i).size}',fill='black')
            sheet.save(HERE/f'atlas-{page}.png')
        return
    if len(sys.argv)>1:
        print(disasm(int(sys.argv[1],16),int(sys.argv[2],16)))
        return
    b=(fw.SOURCE/'firmware/SYSTEM/BASE.RKW').read_bytes()
    messages=[]
    for m in re.finditer(rb'[\x20-\x7e]{8,}',b):
        t=m[0].decode('ascii')
        if re.search(r'(?:Win|Touch|Paint|Dialog|ISet|Read|List|Book|Search|History|File)',t) and len(t)<150:
            va=m.start()+fw.BIAS
            refs=[x.start()+fw.BIAS for x in re.finditer(re.escape(struct.pack('<I',va)),b) if x.start()%4==0]
            if va<0x602b5000:messages.append({'address':hex(va),'text':t,'refs':list(map(hex,refs))})
    events=[]
    for m in re.finditer(re.escape(struct.pack('<II',1003,1003)),b):
        fn=struct.unpack_from('<I',b,m.start()+8)[0]
        if 0x60010000<=fn<0x602b5000:
            near=[x for x in messages if 0<int(x['address'],16)-fn<2500]
            events.append({'table':hex(m.start()+fw.BIAS),'paint':hex(fn),'nearby':near[:3]})
    result={'messages':messages,'paint_events':events}
    (HERE/'ui-map.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=1))

if __name__=='__main__':main()
