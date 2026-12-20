import struct
p=r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM\BASE.RKW"
d=open(p,"rb").read()
for val in (0x6035a824,0x60011d34,0x60011b68,0x60011b00):
    pat=struct.pack("<I",val); idx=[]; i=d.find(pat)
    while i!=-1 and len(idx)<12: idx.append(i); i=d.find(pat,i+1)
    print(hex(val), [hex(x) for x in idx])
