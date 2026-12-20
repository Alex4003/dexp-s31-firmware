import struct, os
from PIL import Image, ImageDraw
p = r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\RESOURCE\BID\BMP0.BIN"
data = open(p,"rb").read()
count=672
recs=[]
for i in range(count):
    size, addr = struct.unpack_from("<II", data, 0x800+i*8)
    recs.append((0xB000+i,size,addr))
outdir = "scratch_screens"
os.makedirs(outdir, exist_ok=True)
items=[]
for rid,size,addr in recs:
    w,h,bpp,fmt = struct.unpack_from("<HHHH", data, addr)
    if w>=500 and h>=600:
        px = data[addr+14:addr+14+w*h]
        img = Image.frombytes("L",(w,h),px)
        items.append((rid,w,h,img))
print(len(items))
# contact sheets 5 cols x 6 rows, thumb 180 wide
cols, rows = 6, 5
tw = 190; th = 250
for s in range(0, len(items), cols*rows):
    chunk = items[s:s+cols*rows]
    sheet = Image.new("L",(cols*tw, rows*th), 255)
    d = ImageDraw.Draw(sheet)
    for k,(rid,w,h,img) in enumerate(chunk):
        x=(k%cols)*tw; y=(k//cols)*th
        t = img.copy(); t.thumbnail((150,200))
        sheet.paste(t,(x+20,y+28))
        d.text((x+4,y+4), f"{rid:04X} {w}x{h}", fill=0)
    fn=f"{outdir}/sheet-{s//(cols*rows)}.png"
    sheet.save(fn)
    print(fn)
