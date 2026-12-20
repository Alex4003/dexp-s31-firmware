import base,struct
d=base.load()
for va in (0x60030E3E,0x00030E3E,0x30E3E,0x6002583C,0x0002583C):
    hits=base.find_words(d,va)
    print(hex(va),len(hits),[hex(base.to_va(h)) for h in hits[:8]])
print("--- around string 0x3CC2C file offset, disasm attempt at 0x3CB00")
print(base.show(d, base.to_va(0x3CB00), 20))
print("--- bytes at 0x3CC00")
print(d[0x3CC00:0x3CC60].hex())
