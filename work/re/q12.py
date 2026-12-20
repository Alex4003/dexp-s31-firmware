import base,struct
D=base.load(); G=0x6035CAC6
regs={}
for i in base.iter_insns(D):
    o=i.op_str
    if i.mnemonic=='ldr' and '[pc,' in o:
        try: imm=int(o.split('#')[1].rstrip(']'),0)
        except: continue
        t=i.address+8+imm; off=base.to_off(t)
        if 0<=off<=len(D)-4 and struct.unpack_from('<I',D,off)[0]==G:
            regs[o.split(',')[0].strip()]=i.address
    elif i.mnemonic in ('str','strh','strb'):
        p=[x.strip() for x in o.split(',')]
        if len(p)>=2:
            dst=p[1].strip('[')
            if dst in regs and 0<=i.address-regs[dst]<0x300:
                print('%08x  %-28s (base @ %08x)'%(i.address,o,regs[dst]))
