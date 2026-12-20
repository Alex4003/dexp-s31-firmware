import struct
p=r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM\BASE.RKW"
d=open(p,"rb").read(); bias=0x6000BE54
hits=[]
for i in range(0,len(d)-4,4):
    v=struct.unpack_from("<I",d,i)[0]
    if 0x6035a7c0<=v<0x6035a980:
        hits.append((i,v))
for i,v in hits[:60]:
    print(hex(bias+i), hex(v), "file", hex(i))
print("count",len(hits))
