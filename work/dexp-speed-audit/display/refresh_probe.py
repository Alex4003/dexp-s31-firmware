"""Replay stock refresh selection and the two paint policies on R12.4/5.

Run from the DEXP tree with python -B work/dexp-speed-audit/display/refresh_probe.py.
No hardware access. A simulated paint event is not a time measurement.
"""
import json
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
WORK=HERE.parents[1]
sys.path.insert(0,str(WORK/'dexp-sleep-timers-v2'))
from inspect_firmware import fw, literal, target
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R4,
    UC_ARM_REG_LR,UC_ARM_REG_PC,UC_ARM_REG_SP,UC_CPU_ARM_926)

WIN=0x71000000
OBJ=0x71001000
BUF=0x71002000
PIXELS=0x71003000
DISPLAY=0x71103000
STACK=0x712ff000
N=30

class Bench:
    def __init__(self,src,v):
        alt=v=='SYSTEM00'
        self.b=0xa8 if alt else 0
        self.m=0x244 if alt else 0
        self.choice=0x6002af14+(-12 if alt else 0)
        self.select=literal(src,self.choice+0x10)+4
        self.mode=literal(src,0x6010aa5c+self.m)+0x48
        self.book=literal(src,0x600e7b60+self.b)
        self.ml=literal(src,0x6010e4c4+self.m)
        self.setter=target(src,0x600e7bdc+self.b)
        assert self.setter==target(src,0x6010e52c+self.m)
        assert target(src,self.choice+0xac)==0x6010aa68+self.m
        self.copy=target(src,0x600e7cb8+self.b)
        self.drawing=target(src,0x600e7c9c+self.b)
        self.external={self.drawing,self.copy,target(src,0x600e7c98+self.b),
                       target(src,0x600e7b84+self.b)}
        self.u=u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
        u.ctl_set_cpu_model(UC_CPU_ARM_926)
        u.mem_map(0x60000000,0x1000000)
        u.mem_map(WIN,0x300000)
        u.mem_write(fw.BIAS,src)
        self.wr(self.book+12,OBJ)
        self.wr(self.ml+4,OBJ)
        self.wr(OBJ+12,758)
        self.wr(OBJ+16,1024)
        self.wr(OBJ+0x24,BUF)
        self.wr(BUF+8,PIXELS)
        self.wr(BUF+0x10,2)
        for pc in self.external|{self.setter}:
            u.hook_add(UC_HOOK_CODE,self.trace,begin=pc,end=pc)

    def trace(self,u,pc,size,user):
        if pc==self.setter:
            assert u.reg_read(UC_ARM_REG_R0)==WIN
            self.modes.append(u.reg_read(UC_ARM_REG_R1))
            return
        if pc==self.copy:
            assert u.reg_read(UC_ARM_REG_R0)==DISPLAY
            assert u.reg_read(UC_ARM_REG_R1)==PIXELS
            self.blits.append(u.reg_read(UC_ARM_REG_R0+2))
        u.reg_write(UC_ARM_REG_R0,DISPLAY if pc==self.drawing else 0)
        u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))

    def wr(self,a,x):
        self.u.mem_write(a,x.to_bytes(4,'little'))

    def rd(self,a):
        return int.from_bytes(self.u.mem_read(a,4),'little')

    def run(self,pc,end,r0):
        self.u.reg_write(UC_ARM_REG_SP,STACK)
        self.u.reg_write(UC_ARM_REG_R0,r0)
        self.u.reg_write(UC_ARM_REG_R1,0x102)
        self.u.emu_start(pc,end,count=10000)
        assert self.u.reg_read(UC_ARM_REG_PC)==end

    def policy(self,index,book):
        self.modes=[]
        self.blits=[]
        self.wr(self.select,index)
        self.wr(self.mode,0xffff)
        self.run(self.choice,self.choice+0x124,WIN)
        assert self.rd(self.mode)==(0,8,7)[index]
        self.wr(OBJ+(0x74 if book else 0x260),0)
        for _ in range(N):
            self.wr(WIN+0x28,0x80000000)
            self.wr(WIN+0x1c,0)
            if book:
                self.run(0x600e68c8+self.b,0x600e68d4+self.b,OBJ)
                self.run(0x600e7b58+self.b,0x600e7d08+self.b,WIN)
            else:
                self.run(0x60110150+self.m,0x6011015c+self.m,OBJ)
                self.run(0x6010e4a4+self.m,0x6010e5dc+self.m,WIN)
            assert self.rd(WIN+0x1c)=={0:0,2:0x1000,9:0x3000}[self.modes[-1]]
        assert len(self.modes)==N
        if book:
            assert self.modes==[0 if n%(1,3,5)[index]==0 else 2 for n in range(1,N+1)]
            assert self.blits==[758*1024]*N
        else:
            assert set(self.modes)<={0,9}
        return dict(setting_code=self.rd(self.mode),requests=self.modes,
                    mode0_at=[n for n,k in enumerate(self.modes,1) if k==0],
                    mode0_count=self.modes.count(0),frame_copy_bytes_requested=sum(self.blits) if book else None)

def main():
    out=dict(steps=N,inputs='Synthetic window and successful page event then paint, counter starting at zero. '
             'BookReader uses a 758 x 1024 type 2 buffer and no forced redraw. '
             'Native menu selection, increments, window mode writes and ML divide. '
             'Display pointers, debug and blit are intercepted. No decoding, DSP, waveform, timing or physical E Ink.',
             files={})
    for rev,sub in [('R12.4','library-catalog-r12-4-20261214'),('R12.5','sleep-keys-r12-5-20261215')]:
        manifest=json.loads((WORK/'menu-editor'/'builds'/sub/'manifest.json').read_text('utf8'))
        for v in fw.VARIANTS:
            src=(WORK/('dexp-library-r'+rev[1:].replace('.','-'))/(v+'.rkw')).read_bytes()
            sha=fw.digest(src)
            assert sha==manifest['files'][v+'/BASE.RKW']['sha256']
            b=Bench(src,v)
            res={name:{str(label):b.policy(i,book) for i,label in enumerate((1,3,5))}
                for name,book in [('BookReader',True),('ML',False)]}
            print(rev,v,[[r['mode0_count'] for r in results.values()] for results in res.values()])
            if 'policies' in out:
                assert res==out['policies']
            out['policies']=res
            out['files'][rev+'/'+v]=dict(sha256=sha,choose=hex(b.choice),
               paint_book=hex(0x600e7b58+b.b),paint_ml=hex(0x6010e4a4+b.m),
               window_mode=hex(b.setter),book_copy=hex(b.copy))
    (HERE/'refresh.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8')

if __name__=='__main__':
    main()
