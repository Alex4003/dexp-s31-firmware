import struct
d=open(r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM\BASE.RKW","rb").read(); bias=0x6000BE54
for val in (0x601FE7D4,0x601FE7D5):
    pat=struct.pack("<I",val); j=d.find(pat); print(hex(val), hex(j) if j>=0 else -1, "refVA", hex(j+bias) if j>=0 else "")
