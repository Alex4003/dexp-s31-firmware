import base
D=base.load()
_=base._md
targets={0x600516FC:'pool516fc',0x6007B2B8:'pool7b2b8'}
for i in base.iter_insns(D):
    if i.mnemonic=='ldr' and '[pc,' in i.op_str:
        try: imm=int(i.op_str.split('#')[1].rstrip(']'),0)
        except: continue
        t=i.address+8+imm
        if t in targets:
            print(targets[t], 'used at', hex(i.address), i.op_str)
