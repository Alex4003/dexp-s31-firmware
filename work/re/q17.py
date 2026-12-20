import base, listing
D=base.load()
for va in (0x60009ff0,0x6000a004,0x6000a060,0x60038a4c,0x60038a20):
    print(hex(va), [hex(base.to_va(h)) for h in base.find_words(D,va)][:6])
