"""Bounded ARM interpreter for emitted adapters; native calls are explicit stubs."""
import struct

MASK=0xffffffff
class Arm:
    def __init__(self):
        self.r=[0]*16;self.memory={};self.segments=[];self.stubs={};self.n=self.z=self.c=self.v=False
    def map(self,addr,raw):self.segments.append((addr,bytes(raw)))
    def read(self,addr,n=4):
        raw=[]
        for i in range(n):
            a=(addr+i)&MASK
            if a in self.memory:raw.append(self.memory[a]);continue
            for start,data in self.segments:
                if start<=a<start+len(data):raw.append(data[a-start]);break
            else:raw.append(0)
        return int.from_bytes(bytes(raw),'little')
    def write(self,addr,value,n=4):
        for i in range(n):self.memory[(addr+i)&MASK]=(value>>(8*i))&255
    def string(self,addr):
        out=bytearray()
        for i in range(512):
            ch=self.read(addr+i,1)
            if not ch:return bytes(out)
            out.append(ch)
        raise AssertionError('Unterminated string')
    def condition(self,c):
        return [self.z,not self.z,self.c,not self.c,self.n,not self.n,self.v,not self.v,
                self.c and not self.z,not self.c or self.z,self.n==self.v,self.n!=self.v,
                not self.z and self.n==self.v,self.z or self.n!=self.v,True,False][c]
    def flags_sub(self,a,b):
        r=(a-b)&MASK;self.n=bool(r&0x80000000);self.z=r==0;self.c=a>=b
        self.v=bool((a^b)&(a^r)&0x80000000)
    def operand(self,w):
        if w&(1<<25):
            value=w&255;rot=((w>>8)&15)*2;return ((value>>rot)|(value<<(32-rot)))&MASK
        value=self.r[w&15];shift=(w>>7)&31;kind=(w>>5)&3
        if w&16:shift=self.r[(w>>8)&15]&255
        if not shift:return value
        if kind==0:return (value<<shift)&MASK
        if kind==1:return value>>shift
        if kind==2:return ((value-(1<<32) if value&0x80000000 else value)>>shift)&MASK
        return ((value>>shift)|(value<<(32-shift)))&MASK
    def run(self,entry,stops,max_steps=20000):
        self.r[15]=entry
        for _ in range(max_steps):
            pc=self.r[15]
            if pc in stops:return pc
            if pc in self.stubs:
                self.stubs[pc](self);self.r[15]=self.r[14];continue
            w=self.read(pc);self.r[15]=(pc+8)&MASK;next_pc=(pc+4)&MASK
            if not self.condition(w>>28):self.r[15]=next_pc;continue
            op=w&0x0fffffff
            if op&0x0ffffff0 in (0x012fff10,0x012fff30):
                next_pc=self.r[op&15]
                if op&0x20:self.r[14]=pc+4
            elif op>>25==5:
                d=op&0xffffff;d=d-(1<<24) if d&0x800000 else d
                if op&(1<<24):self.r[14]=pc+4
                next_pc=(pc+8+d*4)&MASK
            elif op>>25==4:
                rn=(op>>16)&15;regs=[r for r in range(16) if op&(1<<r)];base=self.r[rn]
                up=bool(op&0x800000);pre=bool(op&0x1000000);load=bool(op&0x100000)
                addr=base+(4 if pre else 0) if up else base-4*len(regs)+(0 if pre else 4)
                for r in regs:
                    if load:
                        value=self.read(addr)
                        if r==15:next_pc=value
                        else:self.r[r]=value
                    else:self.write(addr,self.r[r])
                    addr+=4
                if op&0x200000:self.r[rn]=(base+(4*len(regs) if up else -4*len(regs)))&MASK
            elif op&0x0fc000f0==0x00000090:
                rd=(op>>16)&15;value=self.r[op&15]*self.r[(op>>8)&15]
                if op&0x200000:value+=self.r[(op>>12)&15]
                self.r[rd]=value&MASK
            elif op&0x0e000090==0x90 and op&0x60:
                rn=(op>>16)&15;rd=(op>>12)&15
                offset=(((op>>8)&15)<<4)|(op&15) if op&0x400000 else self.r[op&15]
                base=self.r[rn];delta=offset if op&0x800000 else -offset
                addr=base+delta if op&0x1000000 else base
                if not op&0x100000 and op&0x60 in (0x40,0x60):
                    # ARMv5 LDRD/STRD share this encoding group with halfwords.
                    if op&0x60==0x40:
                        self.r[rd]=self.read(addr);self.r[rd+1]=self.read(addr+4)
                    else:
                        self.write(addr,self.r[rd]);self.write(addr+4,self.r[rd+1])
                elif op&0x100000:
                    size=1 if (op>>5)&3==2 else 2;value=self.read(addr,size)
                    if op&0x40 and value&(1<<(size*8-1)):value|=MASK^((1<<(size*8))-1)
                    self.r[rd]=value
                else:self.write(addr,self.r[rd],2)
                if op&0x200000 or not op&0x1000000:self.r[rn]=(base+delta)&MASK
            elif op>>26==1:
                rn=(op>>16)&15;rd=(op>>12)&15;base=self.r[rn]
                offset=self.operand(w&~(1<<25)) if op&0x2000000 else op&4095
                delta=offset if op&0x800000 else -offset;addr=(base+delta if op&0x1000000 else base)&MASK
                n=1 if op&0x400000 else 4
                if op&0x100000:
                    value=self.read(addr,n)
                    if rd==15:next_pc=value
                    else:self.r[rd]=value
                else:self.write(addr,self.r[rd],n)
                if op&0x200000 or not op&0x1000000:self.r[rn]=(base+delta)&MASK
            elif op>>26==0:
                rn=(op>>16)&15;rd=(op>>12)&15;a=self.r[rn];b=self.operand(w);code=(op>>21)&15
                if code in (10,2):value=(a-b)&MASK
                elif code==3:value=(b-a)&MASK
                elif code==4:value=(a+b)&MASK
                elif code==0:value=a&b
                elif code==1:value=a^b
                elif code==12:value=a|b
                elif code==13:value=b
                elif code==14:value=a&~b
                elif code==15:value=~b&MASK
                elif code==8:value=a&b
                else:raise AssertionError(('ARM opcode',hex(pc),hex(w)))
                if code==10 or op&0x100000:
                    if code in (10,2):self.flags_sub(a,b)
                    elif code==3:self.flags_sub(b,a)
                    else:self.n=bool(value&0x80000000);self.z=value==0
                if code not in (8,10):
                    if rd==15:next_pc=value&MASK
                    else:self.r[rd]=value&MASK
            else:raise AssertionError(('ARM instruction',hex(pc),hex(w)))
            self.r[15]=next_pc
        raise AssertionError(('ARM step limit',hex(self.r[15])))
