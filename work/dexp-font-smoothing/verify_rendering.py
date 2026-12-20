"""Probe native font context isolation and grayscale output in the shipped ARM code."""
import json,struct
from inspect_smoothing import HERE,ROOT,fw,dis,target,literal,word
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm_const import *

STOP=0x73000000;STACK=0x72010000
FB=0x71000000;DESC=0x71010000;COVER=0x71011000;META=0x71012000;CTX=0x71020000
MANAGER=0x71030000;VTABLE=0x71031000;ARRAY=0x71032000
REGS=[UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R4,
      UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,UC_ARM_REG_R9,
      UC_ARM_REG_R10,UC_ARM_REG_R11,UC_ARM_REG_R12,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC]


class VM:
    def __init__(self,raw):
        self.raw=raw;self.u=Uc(UC_ARCH_ARM,UC_MODE_ARM);self.u.ctl_set_cpu_model(UC_CPU_ARM_926)
        for a,n in [(0x60000000,0x1000000),(0x71000000,0x100000),(0x72000000,0x20000),(STOP,4096)]:self.u.mem_map(a,n)
        self.u.mem_write(fw.BIAS,raw);self.calls=0;self.fixtures={};self.events=[]
        self.u.hook_add(UC_HOOK_CODE,self.hook)
    def wr(self,a,v):self.u.mem_write(a,struct.pack('<I',v))
    def rd(self,a):return struct.unpack('<I',self.u.mem_read(a,4))[0]
    def hook(self,u,pc,size,user):
        if pc==STOP:u.emu_stop();return
        if pc not in self.fixtures:return
        kind,value=self.fixtures[pc]
        self.events.append((kind,self.u.reg_read(REGS[0]),self.u.reg_read(REGS[1])))
        self.u.reg_write(REGS[0],value)
        self.u.reg_write(REGS[15],self.u.reg_read(REGS[14]))
    def call(self,pc,*args,stack=()):
        self.calls+=1
        for n in range(13):self.u.reg_write(REGS[n],0xdddd0000+n)
        for n,v in enumerate(args):self.u.reg_write(REGS[n],v)
        self.u.reg_write(REGS[13],STACK);self.u.reg_write(REGS[14],STOP);self.u.reg_write(UC_ARM_REG_CPSR,0x13)
        for n,v in enumerate(stack):self.wr(STACK+n*4,v)
        self.u.emu_start(pc,STOP+4,count=100000)
        assert self.u.reg_read(REGS[15])==STOP,(hex(pc),hex(self.u.reg_read(REGS[15])))
        assert self.u.reg_read(REGS[13])==STACK
        for n in range(4,12):assert self.u.reg_read(REGS[n])==0xdddd0000+n,(hex(pc),n)
        return self.u.reg_read(REGS[0])
    def pixels(self,entry,tag,tone=0):
        self.u.mem_write(FB,b'\xff'*256);self.u.mem_write(COVER,bytes(range(256)))
        self.u.mem_write(DESC,struct.pack('<6I',1,256,256,4,256,COVER))
        self.u.mem_write(META,bytes((255,0,tag,tone,255,255,8,0)))
        self.call(entry,FB,FB+256,DESC,META,stack=(256,))
        return list(self.u.mem_read(FB,256))


def run():
    result={}
    for label in ('r10','r10-1-v2'):
        folder=HERE/label;raw=(folder/'SYSTEM.rkw').read_bytes();vm=VM(raw)
        glyph=0x60075c04;dispatch=target(raw,0x60079288)
        points={}
        for tag in (0,0xe1,0xe3):
            data=vm.pixels(dispatch,tag);points[hex(tag)]={str(c):data[c] for c in (0,10,64,128,192,254,255)}
            for c in range(256):
                expected=255 if c<=10 else (255-c if tag==0 else (255-c)*(256-c)//256)
                assert data[c]==expected,(label,tag,c,data[c],expected)
            assert data[255]==0
        tone=vm.pixels(dispatch,0xe3,64)
        assert tone[255]==64
        # Two separate native font contexts: update one without changing the other.
        for c,mode in ((CTX,0),(CTX+0x4000,1)):
            vm.u.mem_write(c,bytes(0x3900))
            for off,value in [(0x44,1),(0x48,1),(0x4c,1),(0x54,0),(0x58,mode)]:vm.wr(c+off,value)
            vm.call(0x60084438,c)
        initial=[vm.rd(CTX+0x40),vm.rd(CTX+0x4000+0x40)]
        assert initial==[0x200,0x10200]
        untouched=bytes(vm.u.mem_read(CTX+0x4000,0x3900))
        vm.wr(CTX+0x58,2);vm.call(0x60084438,CTX)
        assert vm.rd(CTX+0x40)==0x30200
        assert bytes(vm.u.mem_read(CTX+0x4000,0x3900))==untouched
        vm.wr(CTX+0x48,0);vm.call(0x60084438,CTX)
        aa_off=vm.rd(CTX+0x40)
        assert aa_off==0x20200
        assert bytes(vm.u.mem_read(CTX+0x4000,0x3900))==untouched
        # CRengine uses the global manager's vtable +0x1c. Exercise that real
        # method with two cached font instances and transport-only callbacks.
        vtable=literal(raw,0x602ca608);setter=word(raw,vtable+0x1c)
        assert setter==0x602c9f50
        vm.u.mem_write(MANAGER,bytes(0x100));vm.u.mem_write(VTABLE,bytes(0x80));vm.wr(MANAGER,VTABLE)
        for off,pc,kind,value in [(0,STOP+0x100,'manager-refresh',0),(0x14,STOP+0x104,'cache-clear',0)]:
            vm.wr(VTABLE+off,pc);vm.fixtures[pc]=(kind,value)
        vm.wr(MANAGER+0x20,ARRAY);vm.wr(MANAGER+0x28,2)
        for i,size in enumerate((16,28)):
            item=MANAGER+0x100+i*0x100;font=MANAGER+0x400+i*0x100;vt=VTABLE+0x100+i*0x100
            vm.wr(ARRAY+i*4,item);vm.wr(item+0x20,font);vm.wr(font,vt)
            vm.wr(vt+0x20,STOP+0x200+i*8);vm.fixtures[STOP+0x200+i*8]=('font-size',size)
            vm.wr(vt+0x44,STOP+0x204+i*8);vm.fixtures[STOP+0x204+i*8]=('font-mode',0)
        policies={}
        for mode in (0,1,2):
            vm.events=[];vm.call(setter,MANAGER,mode)
            assert vm.rd(MANAGER+4)==mode
            per_font=[e[2] for e in vm.events if e[0]=='font-mode']
            assert per_font==({0:[1,1],1:[1,0],2:[0,0]}[mode])
            policies[str(mode)]={'font_sizes':[16,28],'per_font_callback_values':per_font}
        result[label]={'sha256':fw.digest(raw),'ARM_calls':vm.calls,'coverage_values_tested_per_path':256,
                       'actual_gui_dispatch':hex(dispatch),'pixels_gray_0_black_255_white':points,
                       'per_field_tone_64_solid_pixel':tone[255],
                       'separate_font_context_flags':[hex(x) for x in initial],
                       'AA_off_first_context_flags':hex(aa_off),
                       'second_font_context_unchanged':True,'CRengine_manager_setter':hex(setter),
                       'CRengine_manager_policies':policies,'physical_display_tested':False,
                       'fixtures':['CRengine cache-refresh callbacks','font size and font-mode callbacks']}
        snippets=[]
        for addr,n in [(0x60084438,41),(0x60075c04,52),(dispatch,6),(0x600501f0,9),
                       (0x60022be0,11),(0x6024af30,14),(setter,36),(0x602ca074,15),
                       (0x6008456c,22),
                       (0x602ca5f0,12),(0x60083808,6),(0x6008399c,6),(0x60083a64,6)]:
            snippets.append(hex(addr)+'\n'+dis(raw,addr,n))
        (folder/'verified-functions.txt').write_text('\n\n'.join(snippets),encoding='utf-8')
    (HERE/'render-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2));print('OK')


if __name__=='__main__':run()
