import base
D=base.load()
for va in (0x602E01B4,0x602E020C,0x602E0264,0x602E02BC,0x602E019C,0x6041E6F0,0x600492E4,0x600489B4):
    off=base.to_off(va)
    print(hex(va), repr(D[off:off+90]))
