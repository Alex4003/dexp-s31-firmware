import os
for label,path in [("BASE",r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\SYSTEM\BASE.RKW"),("EBOOK",r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware\APPDATA\ebook.BIN")]:
    d=open(path,"rb").read()
    print("##",label)
    for pat in [b"deflate 1.2.3",b"inflate 1.2.3",b"zlib 1.",b"FreeType",b"freetype",b"OpenSSL",b"TinyXML",b"tinyxml"]:
        i=d.find(pat)
        if i<0:
            print("  MISSING",pat)
        else:
            j=d.find(b"\x00",i); j=j if 0<=j-i<100 else i+80
            print(f"  {i:#08x}  {d[i:j].decode('latin-1','replace')}")
