import os, struct

FW = r"FW_L31&amp;amp;S31_xcd_v21.06.02\firmware"
FILES = {
    "SYSTEM/BASE.RKW": r"SYSTEM\BASE.RKW",
    "SYSTEM00/BASE.RKW": r"SYSTEM00\BASE.RKW",
    "APPDATA/ebook.BIN": r"APPDATA\ebook.BIN",
    "APPDATA/djvulib.BIN": r"APPDATA\djvulib.BIN",
    "APPDATA/officevw.ELF": r"APPDATA\officevw.ELF",
}
PATTERNS = {
    "SYSTEM/BASE.RKW": [
        b"Rockchip Ebook", b"Rockchip eReader", b"BK6008 ebook reader",
        b"Book decoder BK_PDF", b"crengine.file.txt.preformatted",
        b"CoolReader Cache File v3.02.19", b"WolfEbook1.11",
        b"BookDecoderRelease", b"C:\\APPDATA\\ebook.bin",
        b"C:\\APPDATA\\djvulib.bin", b"C:\\APPDATA\\officevw.elf",
        b"zlib", b"libpng version 1.2.40",
        b"Russian_EnUS_hyphen_(Alan).pdb",
    ],
    "APPDATA/ebook.BIN": [
        b"Adobe Digital Editions (Beta)", b"ACS3 Compatibility",
        b"rmsdk_init()", b"PDFRenderer::paint", b"application/epub+zip",
        b"META-INF/rights.xml", b"libpng version 1.2.44", b"expat_1.95.6",
        b"Adobe Reader Mobile", b"ADE",
    ],
    "APPDATA/djvulib.BIN": [b"DjVuLibre-3.5.25", b"ddjvuapi.cpp"],
    "APPDATA/officevw.ELF": [
        b"www.midrunner.cn", b"slimDocFileReadPeer",
        b"libpng version 1.2.5", b"6b  27-Mar-1998",
    ],
}

for label, pats in PATTERNS.items():
    data = open(os.path.join(FW, FILES[label]), "rb").read()
    print(f"\n## {label}  size={len(data)}  sha256={__import__('hashlib').sha256(data).hexdigest()}")
    for p in pats:
        i = data.find(p)
        if i < 0:
            print(f"  MISSING  {p!r}")
            continue
        j = data.find(b"\x00", i)
        if j < 0 or j - i > 120:
            j = min(len(data), i + 90)
        s = data[i:j].decode("latin-1", "replace")
        print(f"  {i:#08x}  {s}")
