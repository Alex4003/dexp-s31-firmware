import struct
for name,p,bias in [
 ("SYSTEM", r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM\BASE.RKW", 0x6000BE54),
 ("SYSTEM00", r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM00\BASE.RKW", 0x6000BE54),
]:
    d=open(p,"rb").read()
    print("==",name,len(d))
    hits={}
    for i in range(0,len(d)-4,4):
        v=struct.unpack_from("<I",d,i)[0]
        if 0xB1C0 <= v <= 0xB2A0:
            hits.setdefault(v,[]).append(i)
    for v in sorted(hits):
        offs=hits[v]
        print(hex(v), len(offs), [hex(o) for o in offs[:6]], "VA", [hex(o+bias) for o in offs[:6]])
