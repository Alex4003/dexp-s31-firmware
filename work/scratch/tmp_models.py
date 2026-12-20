import re
for name,p in [("SYSTEM", r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM\BASE.RKW"),
               ("SYSTEM00", r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM00\BASE.RKW")]:
    d=open(p,"rb").read()
    print("==",name)
    for pat in [b"Symbol", b"Moon", b"L31", b"S31", b"L3.1", b"S3.1", b"DEXP", b"BOOX", b"ONYX", b"Digma", b"Prestigio"]:
        idx=[m.start() for m in re.finditer(re.escape(pat), d)]
        print(pat.decode(), len(idx), [hex(i) for i in idx[:5]])
