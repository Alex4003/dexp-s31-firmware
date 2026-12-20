import struct
p=r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM\BASE.RKW"
d=open(p,"rb").read()
bias=0x6000BE54
off=0x34e980
b=d[off:off+0x100]
for i in range(0,len(b),4):
    v=struct.unpack_from("<I",b,i)[0]
    print(hex(bias+off+i), hex(v), repr(d[off+i:off+i+16]))
