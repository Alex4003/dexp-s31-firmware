import json, base, capstone, struct
d=json.load(open('strrefs.json',encoding='utf-8'))
print('60030df8' in d, len(d))
for k in ('60030df8','60030e3e'):
    print(k, d.get(k))
D=base.load()
md=capstone.Cs(capstone.CS_ARCH_ARM,capstone.CS_MODE_ARM)
off=base.to_off(0x60030c44)
for i in md.disasm(D[off:off+4],0x60030c44):
    print(i.mnemonic, repr(i.op_str), ', pc,' in i.op_str)
print(len(list(base.iter_insns(D))))
