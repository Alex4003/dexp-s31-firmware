import base
D=base.load()
for i in base.iter_insns(D):
    if 0x60030c40<=i.address<=0x60030c48:
        print(i.address, i.mnemonic, repr(i.op_str), ', pc,' in i.op_str)
