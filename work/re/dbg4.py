import base, scanrefs
D=base.load()
n=0
for i in base.iter_insns(D):
    o=i.op_str
    if i.mnemonic in ('add','sub') and ', pc,' in o:
        if i.address==0x60030c44:
            print("hit", o, repr(o.split('#')[1]))
            t=i.address+8+int(o.split('#')[1],0)
            print(hex(t), repr(scanrefs.cstr(t)))
        n+=1
print("adr-like",n)
