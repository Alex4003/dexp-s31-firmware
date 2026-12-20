"""Probe the unmodified R11.1 native author index with synthetic metadata.

Native grouping, Unicode comparator and list operations execute on ARM.
Only OS malloc/free, cancellation polling and heap validation are fixtures.
"""
import json,struct,sys,unittest
from inspect_catalog import HERE,ROOT,fw,dis,literal
from customization_firmware import match
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm_const import *
REGS=[UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11,UC_ARM_REG_R12,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC]
STOP=0x73000000;STACK=0x72ff0000
class VM:
    def __init__(self,v):
        self.v=v;self.raw=(HERE/(v+'.rkw')).read_bytes();self.original=fw.resource_file(v+'/BASE.RKW');self.calls=0
        self.u=Uc(UC_ARCH_ARM,UC_MODE_ARM);self.u.ctl_set_cpu_model(UC_CPU_ARM_926)
        for at,size in [(0x60000000,0x1000000),(0x71000000,0x2000000),(STOP,4096),(0x76000000,0x2000000)]:self.u.mem_map(at,size)
        self.u.mem_write(fw.BIAS,self.raw);self.heap=0x76001000;self.live={};self.callbacks={}
        # Native vector helpers validate pointers against the OS heap bounds.
        validator=self.addr(0x601014b4)
        self.wr(literal(self.original,validator+8),0x78000000)
        self.wr(literal(self.original,validator+0x18),0x76000000)
        for canon,name in [(0x6006a9a4,'malloc'),(0x6006b1f4,'free'),(0x60088870,'cancel')]:self.callbacks[self.addr(canon)]=name
        self.u.hook_add(UC_HOOK_CODE,self.hook)
    def addr(self,a):return match(self.original,self.v,a,16)
    def rd(self,p):return int.from_bytes(self.u.mem_read(p,4),'little')
    def wr(self,p,n):self.u.mem_write(p,struct.pack('<I',n&0xffffffff))
    def alloc(self,n):
        p=self.heap;self.heap+=(n+15)&~15;self.live[p]=n;self.u.mem_write(p,bytes(n));return p
    def string(self,s):
        b=(s+'\0').encode('utf-16le');p=self.alloc(len(b));self.u.mem_write(p,b);return p
    def text(self,p):
        b=bytearray()
        for i in range(512):
            pair=bytes(self.u.mem_read(p+i*2,2))
            if pair==b'\0\0':break
            b.extend(pair)
        return b.decode('utf-16le')
    def hook(self,u,pc,size,user):
        if pc==STOP:u.emu_stop();return
        name=self.callbacks.get(pc)
        if not name:return
        a=self.u.reg_read(REGS[0]);result=0
        if name=='malloc':result=self.alloc(a)
        elif name=='free':self.live.pop(a,None)
        self.u.reg_write(REGS[0],result);self.u.reg_write(REGS[15],self.u.reg_read(REGS[14]))
    def call(self,a,*args):
        self.calls+=1
        for i in range(13):self.u.reg_write(REGS[i],0x44440000+i)
        for i,value in enumerate(args):self.u.reg_write(REGS[i],value)
        self.u.reg_write(REGS[13],STACK);self.u.reg_write(REGS[14],STOP);self.u.reg_write(UC_ARM_REG_CPSR,0x13)
        self.u.emu_start(a,STOP,count=10000000)
        assert self.u.reg_read(REGS[15])==STOP,hex(self.u.reg_read(REGS[15]));assert self.u.reg_read(REGS[13])==STACK
        for i in range(4,12):assert self.u.reg_read(REGS[i])==0x44440000+i,('register',i)
        return self.u.reg_read(REGS[0])
    def group(self,authors):
        state=self.alloc(0x21028);self.wr(state,len(authors));records=self.alloc(max(1,len(authors))*0x600);self.wr(state+0x1c020,records)
        for i,author in enumerate(authors):
            self.wr(state+4+i*4,101+i);self.u.mem_write(records+i*0x600+0x400,(author+'\0').encode('utf-16le'))
        rc=self.call(self.addr(0x600f7c30),state)
        count=self.rd(state+0xc00c);flat=[];groups=[]
        for i in range(len(authors)+count):flat.append(self.rd(state+0xc014+i*4))
        members=[]
        for value in flat:
            if value==0xffffffff:groups.append(members);members=[]
            else:members.append(value)
        assert not members,(flat,count)
        return {'result':rc,'group_count':count,'unknown_count':self.rd(state+0xc010),'groups':groups,'flat':flat,'authors':authors}

def main():
    results={}
    cases=[['Толстой','Лем','Толстой',''],['Лем','Лемур'],['Лемур','Лем'],['Лем','лем'],['Лем','Лем '],['',''],['Пушкин; Гоголь','Пушкин']]
    expected=[[[102],[101,103],[104]],[[101],[102]],[[101,102]],[[101],[102]],[[101],[102]],[[101,102]],[[101,102]]]
    for v in fw.VARIANTS:
        vm=VM(v);results[v]={'sha256':fw.digest(vm.raw),'cases':[]}
        for authors,wanted in zip(cases,expected):
            item=vm.group(authors);assert item['result']==1 and item['groups']==wanted
            results[v]['cases'].append(item);print(v,json.dumps(item,ensure_ascii=False),flush=True)
        results[v]['native_cache_count_clamp']=[];start=vm.addr(0x600f67f0)
        for count in (0,4096,4097,10000):
            header=vm.alloc(32);vm.u.mem_write(header+8,count.to_bytes(2,'little'));vm.u.reg_write(REGS[4],header)
            vm.u.reg_write(UC_ARM_REG_CPSR,0x13);vm.u.emu_start(start,start+20,count=10)
            after=int.from_bytes(vm.u.mem_read(header+8,2),'little');assert after==min(count,4096)
            results[v]['native_cache_count_clamp'].append({'before':count,'after':after})
        results[v]['arm_calls']=vm.calls
    (HERE/'native-authors-verification.json').write_text(json.dumps({'passed':True,'native_grouping_cases':14,'native_clamp_cases':8,'cpu':'ARM926EJ-S','physical_device_tested':False,'fixtures':['OS allocator/free and its heap bounds','cancellation polling'],'variants':results},ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':main()
