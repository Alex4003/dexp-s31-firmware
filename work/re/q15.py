import base,struct
D=base.load()
def dump(va,n=48):
    off=base.to_off(va); return D[off:off+n]
print("0x6033F0EE ctx -32:",dump(0x6033F0EE-32))
print("0x6033F0EE ctx   :",dump(0x6033F0EE))
print("0x6033F192 ctx   :",dump(0x6033F192-32))
print("0x60356D94 ctx   :",dump(0x60356D94-16))
