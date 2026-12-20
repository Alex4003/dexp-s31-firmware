import struct,re,sys
d=open('SYSTEM.rkw','rb').read();b=0x6000be54
for z in sys.argv[1:]:
 a=int(z,16)
 for m in re.finditer(re.escape(struct.pack('<I',a)),d):
  i=m.start();print(z,hex(i+b),' '.join(hex(x) for x in struct.unpack_from('<11I',d,i-20)))
 for i in range(0,len(d)-3,4):
  w=struct.unpack_from('<I',d,i)[0]
  if w&0xe000000==0xa000000 and ((a-i-b-8)>>2)&0xffffff==w&0xffffff:print('branch',hex(b+i))
