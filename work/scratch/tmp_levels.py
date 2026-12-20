import struct
from collections import Counter
p=r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\RESOURCE\BID\BMP0.BIN"
d=open(p,"rb").read()
for rid in (0xB1EC,0xB1EB,0xB1DB,0xB1F8):
    size,addr=struct.unpack_from("<II",d,0x800+(rid-0xB000)*8)
    w,h,bpp,fmt=struct.unpack_from("<HHHH",d,addr)
    px=d[addr+14:addr+14+w*h]
    c=Counter(px)
    print(hex(rid), w,h,"unique",len(c), "top", c.most_common(8), "min/max",min(px),max(px))
