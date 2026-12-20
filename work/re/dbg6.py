import base
D=base.load()
addrs=[]
for i in base.iter_insns(D):
    addrs.append(i.address)
print("count",len(addrs),"first",[hex(a) for a in addrs[:5]],"last",hex(addrs[-1]))
inreg=[a for a in addrs if 0x60030000<=a<0x60032000]
print("in region",len(inreg), hex(min(inreg)) if inreg else None, hex(max(inreg)) if inreg else None)
print("sorted?",addrs==sorted(addrs))
import bisect
print("c44 present", 0x60030c44 in set(inreg))
print("neighbors", [hex(a) for a in inreg[:5]], [hex(a) for a in inreg[-5:]])
