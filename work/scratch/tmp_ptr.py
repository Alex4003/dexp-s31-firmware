import struct
for name,p in [("SYSTEM", r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM\BASE.RKW")]:
    d=open(p,"rb").read()
    for val in (0x60011D34,0x60049184,0x60011ED8,0x60049B58,0x60011B68):
        pat=struct.pack("<I",val)
        idx=[]
        i=d.find(pat)
        while i!=-1 and len(idx)<10:
            idx.append(i); i=d.find(pat,i+1)
        print(hex(val), [hex(x) for x in idx])
