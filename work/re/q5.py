import base, struct
d=base.load()
for va in (0x6035CAC6,0x6035CAC4,0x6035CAC0,0x6035CAC8,0x6035CACC,0x6035CAD0):
    hits=base.find_words(d,va)
    print(hex(va), [hex(base.to_va(h)) for h in hits])
