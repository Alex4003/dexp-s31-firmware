import base,struct
d=base.load()
for i in range(0,0x80,4):
    print('%04x %08x'%(i,struct.unpack_from('<I',d,i)[0]))
