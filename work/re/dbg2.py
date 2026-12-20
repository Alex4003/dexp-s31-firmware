import base, scanrefs
print(repr(base.to_off(0x60030df8)))
print(repr(scanrefs.cstr(0x60030df8)))
D=base.load()
print(D[0x3cc4c:0x3cc90])
