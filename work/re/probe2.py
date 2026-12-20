import base
d=base.load()
print("size",hex(len(d)))
print("head",d[:48].hex())
for va in (0x60000000,0x60090584,0x60021f5c):
    print("== VA",hex(va))
    print(base.show(d,va,8))
