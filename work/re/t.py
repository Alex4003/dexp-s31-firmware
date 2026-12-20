import base, capstone
md=capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
md.skipdata=True
n=0
for i in md.disasm(base.load(), 0x60000000):
    n+=1
print("instrs",n)
