import base,struct
D=base.load(); G=0x60359CA0
regs={}
for i in base.iter_insns(D):
    o=i.op_str
    if i.mnemonic=='ldr' and '[pc,' in o:
        try: imm=int(o.split('#')[1].rstrip(']'),0)
        except: continue
        t=i.address+8+imm; off=base.to_off(t)
        if 0<=off<=len(D)-4 and struct.unpack_from('<I',D,off)[0]==G:
            regs[o.split(',')[0].strip()]=i.address
    elif i.mnemonic in ('str','strh'):
        p=[x.strip() for x in o.split(',')]
        if len(p)>=3 and p[1].strip('[') in regs and i.address-regs[p[1].strip('[')]<0x400:
            print('%08x  %s   (base loaded %08x)'%(i.address,o,regs[p[1].strip('[')]))
