d=open(r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM\BASE.RKW","rb").read()
for off in (0x16900,0x3c818,0x41070,0x912a0):
    print(hex(off), repr(d[off:off+64]))
print("struct at file 0x2d4348:")
import struct
b=d[0x2d4348:0x2d4348+0x60]
for i in range(0,len(b),4):
    print(hex(0x602e019c+i), hex(struct.unpack_from("<I",b,i)[0]))
