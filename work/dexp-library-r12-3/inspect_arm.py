import sys,struct
sys.path.insert(0,'../re/lib')
from capstone import *
b=0x6000be54
d=open('SYSTEM.rkw','rb').read()
def dis(a,n):
 for i in Cs(CS_ARCH_ARM,CS_MODE_ARM).disasm(d[a-b:a-b+4*n],a):
  t='';o=i.op_str
  if '[pc, #' in o:
   try:t=hex(struct.unpack_from('<I',d,i.address+8-b+int(o.split('#')[1].split(']')[0],0))[0])
   except: pass
  print(hex(i.address),i.mnemonic,o,t)
if len(sys.argv)>1: dis(int(sys.argv[1],16),int(sys.argv[2]))
else:
 for x in [0x8230001,0x600f2e48]:print([hex(i+b) for i in range(0,len(d)-3,4) if struct.unpack_from('<I',d,i)[0]==x])
 dis(0x600f2e48,45)

