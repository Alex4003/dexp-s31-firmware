import base
D=base.load()
md=base._md
pos=base.to_off(0x60030c00)
addr=0x60030c00
for k in range(40):
    got=None
    for i in md.disasm(D[pos:pos+4], addr):
        got=i
    print(hex(addr), 'None' if got is None else got.mnemonic+' '+got.op_str)
    addr+=4; pos+=4
