import base,struct
D=base.load()
def h(va,n=10):
    off=base.to_off(va); return [struct.unpack_from('<H',D,off+2*i)[0] for i in range(n)]
print("sleep table 0x60356D94:",h(0x60356D94,10))
print("around:",h(0x60356D80,20))
for va in range(0x60356000,0x60358000,2):
    off=base.to_off(va)
    if off>=0 and off+2<=len(D):
        v=struct.unpack_from('<H',D,off)[0]
        if v in (0x3840,0xe10,0x708,0x384):
            pass
import re
# find halfword tables containing 14400 followed by 10800/7200/3600
for va in range(0x60340000,0x60360000,2):
    off=base.to_off(va)
    vals=[struct.unpack_from('<H',D,off+2*i)[0] for i in range(5)]
    if vals[0] in (0xe10,0x3840) and vals[1] in (0xe10,0x3840,0x1c20,0x2a30,0x708):
        print(hex(va),vals, [v//60 for v in vals])
