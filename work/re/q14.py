import base,struct
D=base.load()
for va in (0x6033F0EE,0x6033F192,0x60356D94,0x6033F0EC,0x6033F190):
    hits=base.find_words(d if False else D,va)
    print(hex(va),[hex(base.to_va(h)) for h in hits])
def h(va,n=8):
    off=base.to_off(va); return [struct.unpack_from('<H',D,off+2*i)[0] for i in range(n)]
print('0x60356D94 halfwords:',h(0x60356D94,8))
print('0x60356D94 as words:',[struct.unpack_from('<I',D,base.to_off(0x60356D94)+4*i)[0] for i in range(6)])
print('0x6033F0EE:',h(0x6033F0EE,8))
