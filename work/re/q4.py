import base,struct
d=base.load()
for va in range(0x602c8500,0x602c8540,4):
    h=base.find_words(d,va)
    if h: print(hex(va),[hex(base.to_va(x)) for x in h])
print('---')
import listing
for va in (0x602b424c,0x602b4118,0x602b4128,0x602e04b8,0x6035d6a8):
    print(hex(va),'->',repr(base.load()[base.to_off(va):base.to_off(va)+32]))
