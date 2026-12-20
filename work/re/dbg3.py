import base
D=base.load()
found=0; total=0; adr=0
for i in base.iter_insns(D):
    total+=1
    if i.address==0x60030c44:
        found+=1
        print("FOUND", i.mnemonic, i.op_str)
    o=i.op_str
    if i.mnemonic in ('add','sub') and ', pc,' in o:
        adr+=1
        imm=int(o.split('#')[1],0)
        t=i.address+8+(imm if i.mnemonic=='add' else -imm)
        if 0x6003c000<=t<0x6003e500:
            print("near", hex(i.address), hex(t), repr(D[base.to_off(t):base.to_off(t)+40]))
print("total",total,"adr",adr,"found",found)
