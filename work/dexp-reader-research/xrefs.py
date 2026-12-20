import struct
p=r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM\BASE.RKW"
d=open(p,"rb").read()
base=0x60000000
for name,off in [(b"C:\\APPDATA\\ebook.bin",0x1FEE2C),(b"C:\\APPDATA\\djvulib.bin",0x1FE53C),(b"C:\\APPDATA\\officevw.elf",0x104174),(b"C:\\APPDATA\\pdftable",None)]:
    if off is None: continue
    hit=d.find(name,off-16,off+64)
    print("string",name,"found at",hex(hit) if hit>=0 else None,"expected",hex(off))
    va=base+off
    pat=struct.pack("<I",va)
    pos=0; refs=[]
    while True:
        i=d.find(pat,pos)
        if i<0: break
        refs.append(i); pos=i+1
    print(" VA",hex(va),"literal refs:",[hex(r) for r in refs][:10])
    for r in refs[:4]:
        lo=max(0,r-48); hi=min(len(d),r+48)
        words=[struct.unpack_from("<I",d,x)[0] for x in range(lo&~3,hi,4)]
        print("  around",hex(r),":", " ".join(f"{w:08X}" for w in words))
