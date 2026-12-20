import os,glob,sys
root=r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware"
marks=[b"xpdf",b"Xpdf",b"PDFDoc",b"crengine",b"CoolReader",b"DjVuLibre",b"RMSDK",b"rmsdk",b"slimDoc",b"midrunner"]
for p in glob.glob(os.path.join(root,"**","*"),recursive=True):
    if not os.path.isfile(p): continue
    if os.path.getsize(p)>60*1024*1024: continue
    try: d=open(p,"rb").read()
    except Exception as e: continue
    hits=[m.decode() for m in marks if m in d]
    if hits: print(os.path.relpath(p,root), os.path.getsize(p), hits)
