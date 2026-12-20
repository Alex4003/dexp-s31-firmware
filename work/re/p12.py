import base
d=base.load()
print(d[base.to_off(0x60030ec4):base.to_off(0x60030ec4)+64].hex())
