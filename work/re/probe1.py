import struct,sys,os
sys.path.insert(0, r"work\re\lib")
import capstone
p=r"FW_L31&amp;amp;S31_xcd_v21.06.02\SYSTEM\BASE.RKW"
d=open(p,'rb').read()
print("size",len(d), hex(len(d)))
print("head", d[:16])
print("head hex", d[:64].hex())
print("BIAS test: off 0xBE54 word:", d[0xBE54:0xBE54+16].hex())
md=capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
for va in (0x60000000,0x6000BE54,0x60090584,0x60021f5c):
    off=va-0x6000BE54
    print("== VA",hex(va),"off",hex(off))
    for i in md.disasm(d[off:off+48], va):
        print("  %08x  %-8s %s %s"%(i.address,i.bytes.hex(),i.mnemonic,i.op_str))
