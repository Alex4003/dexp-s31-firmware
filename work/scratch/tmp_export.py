import struct
from PIL import Image
p = r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\RESOURCE\BID\BMP0.BIN"
d=open(p,"rb").read()
for rid in (0xB1D7,0xB1D8,0xB1DB,0xB1EB,0xB1EC):
    size,addr=struct.unpack_from("<II",d,0x800+(rid-0xB000)*8)
    w,h,bpp,fmt=struct.unpack_from("<HHHH",d,addr)
    img=Image.frombytes("L",(w,h),d[addr+14:addr+14+w*h])
    img.save(f"scratch_screens/res-{rid:04X}.png")
    print(rid, w,h, size)
