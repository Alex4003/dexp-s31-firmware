import struct
p=r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM00\BASE.RKW"
d=open(p,"rb").read()
bias=0x6000BE54
for va in (0x602e03e0,0x602e03f0,0x602e03f4):
    off=va-bias
    print(hex(va), hex(off), [hex(struct.unpack_from("<I",d,off+i)[0]) for i in (0,4,8,0xc,0x10,0x14)])
# find literal 0x602e03e0
i=d.find(struct.pack("<I",0x602e03e0))
print("lit 0x602e03e0 at", hex(i) if i>=0 else -1)
