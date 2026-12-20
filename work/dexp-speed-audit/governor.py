"""Replay DEXP GOV, sleep, GUI key translation and dispatch in Unicorn.

No device or firmware output. Only governor.json is written. The extra code
lives in a synthetic address range used exclusively in the emulator.
"""
import json
import struct
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0,str(WORK/'dexp-sleep-audit-r12-4'))
from pmu import Power, fw, literal, target, NODE
from native_patch import Asm, u32
from options_firmware import branch

RELEASES = {
    'R11': ('dexp-render-r11','render-controls-r11-20261208'),
    'R11.1': ('dexp-render-r11-1','render-controls-r11-1-20261208'),
    'R12.4': ('dexp-library-r12-4','library-catalog-r12-4-20261214'),
    'R12.5': ('dexp-library-r12-5','sleep-keys-r12-5-20261215')
}
GROUP = 0x71005000
SCRATCH = 0x60ef0000
DISPLAY = 1 << 37
DOWN = 8      # native scan code, no synthesized GUI key identifiers
OK = 2
POWER = 11


def modules(v):
    stock = (fw.SOURCE/'firmware'/v/'BASE.RKW').read_bytes()
    yield 'factory',stock
    for name,(folder,build) in RELEASES.items():
        raw=(WORK/folder/(v+'.rkw')).read_bytes()
        manifest=WORK/'menu-editor'/'builds'/build/'sleep-verification.json'
        assert fw.digest(raw)==json.loads(manifest.read_text('utf8'))['files'][v]['after']
        yield name,raw


class Trace(Power):
    def __init__(self,raw,prototype=False):
        self.events=[]
        self.dsp=None
        self.keyalloc=None
        self.dispatch=None
        self.probe=prototype
        self.locks=0
        super().__init__(raw)
        assert self.m['crc']
        self.state=self.m['state']
        self.d=self.stop_pmu-0x6005f650
        self.gui=0x600800f8+self.d
        self.dsp=target(raw,0x6005f640+self.d)
        self.keyalloc=target(raw,0x6007c6ec+self.d)
        self.keyheap=0x71009000
        self.dispatch=target(raw,0x6007fbc0+self.d)
        self.lock=target(raw,0x6005f7ec+self.d)
        self.unlock=target(raw,0x6005f80c+self.d)
        self.keycall=0x60080718 if self.s else 0x60080584
        self.route=target(raw,self.keycall)
        self.stubs.add(target(raw,0x6007fb98+self.d)) # normal group, no special flags
        self.call(0x6007c6d8+self.d)
        self.wr(literal(raw,self.route+8)+4,GROUP)
        self.wr(GROUP,0)
        self.wr(GROUP+4,0)
        self.wr(GROUP+8,0x71008000)
        self.wr(literal(raw,0x6007fbd8+self.d)+4,0)
        self.wr(literal(raw,0x600802a8+self.d),0,2)
        self.wr(literal(raw,0x60011ba4),1)
        self.wr(literal(raw,0x60011bb4),0)
        self.wr(literal(raw,0x60011bb4)+4,0,2)
        assert self.route==0x6007fb7c+self.d
        assert target(raw,0x60080224+self.d)==0x6007c644+self.d
        assert literal(raw,0x600803a0+self.d)==self.state+0x24
        assert literal(raw,self.set_arm+20)==450
        assert literal(raw,self.dsp+0x30)==550
        if prototype:
            self.install_experiment()

    def install_experiment(self):
        # Conditional one-shot ARM request. No new PMU owner, no PLL writes
        # in the helper. Capture R0 and LR before running the native setter.
        a=Asm()
        a.push(0x4010)
        a.mr(4,0)
        a.half(1,13,8)                    # original GUI event phase
        a.cmp(1,1)
        a.b('pass',cond=1)
        a.sub(1,4,0x28)
        a.cmp(1,3)
        a.b('pass',cond=9)               # power keys 0x28..0x2b
        a.l(1,self.freq)
        a.load(1,1)
        a.cmp(1,24)
        a.b('pass',cond=1)
        a.call(self.lock)
        a.l(1,self.state)
        for off in (0x18,0x1c,0x20,0x24):
            a.load(2,1,off)
            a.cmp(2,0)
            a.b('leave',cond=1)
        a.l(1,self.mask)
        for off,value in [(0,0),(4,0x20),(8,24)]:
            a.load(2,1,off)
            a.cmp(2,value)
            a.b('leave',cond=1)
        a.l(0,450)
        a.call(self.set_arm)
        a.mark('leave')
        a.call(self.unlock)
        a.mark('pass')
        a.mr(0,4)
        a.pop(0x4010)
        a.b(self.route)
        self.u.mem_write(SCRATCH,a.build(SCRATCH))
        self.wr(self.keycall,branch(self.keycall,SCRATCH,link=True))

    def hook(self,u,pc,size,user):
        if pc==self.keyalloc:
            p=self.keyheap
            self.keyheap+=(self.r(0)+7)&~7
            self.ret(p)
            return
        if pc==self.dispatch:
            assert self.r(1)==0x66 and self.r(0)==GROUP and self.locks==0
            self.events.append([self.r(2),self.rd(self.freq)])
            self.ret(1)
            return
        if pc==self.dsp:
            # At the DSP setter boundary. Peripheral response, PLL, delays
            # and the actual DSP power state are outside this model.
            self.ops.append(['DSP_request',self.r(0)])
            self.ret()
            return
        if pc==getattr(self,'lock',None):
            self.locks+=1
        if pc==getattr(self,'unlock',None):
            self.locks-=1
        super().hook(u,pc,size,user)

    def start(self,window=False):
        self.reset(window=window,battery=628,off=3600)
        self.wr(self.state+0x28,NODE)
        self.wr(self.mask,0,8)
        self.wr(self.freq-16,0)
        self.wr(self.freq,450)
        self.wr(self.freq+12,2)
        self.wr(self.m['tick'],0)
        self.call(0x6004895c+self.s)
        self.call(self.start_pmu,37)
        self.call(0x60049714+self.s)
        self.events.clear()
        self.ops=[]
        assert self.rd(self.freq)==450 and self.rd(self.mask,8)==DISPLAY

    def stop_return(self):
        self.wr(self.m['tick'],self.rd(self.m['tick'])+1000)
        self.ops=[]
        self.call(self.m['backlight'])
        assert ['SCU_STOP_requested',24] in self.ops
        assert self.rd(self.freq)==24 and self.rd(self.mask,8)==DISPLAY
        assert self.rd(self.node,1)==1 and self.locks==0
        return self.ops.copy()

    def gui_input(self,key,phase):
        self.call(self.gui,0xca,(phase<<16)|key)
        assert self.locks==0

    def pair(self,key):
        self.gui_input(key,1)
        self.gui_input(key,0)

    def scenario(self):
        self.start()
        self.pair(DOWN)
        assert self.events==[[32,450],[34,450]],self.events
        before=self.events.copy()
        self.events.clear()
        sleep=self.stop_return()
        self.ops=[]
        self.pair(DOWN)
        first=self.events.copy()
        self.pair(OK)
        second=self.events[2:]
        expected=450 if self.probe else 24
        assert first==[[32,expected],[34,expected]],first
        assert second==[[256,expected],[258,expected]],second
        assert self.rd(self.mask,8)==DISPLAY
        assert self.ops.count(['switch_ARM',450])==int(self.probe)
        key_ops=self.ops.copy()
        rtc=self.writes.copy()
        after=self.stop_return()
        return dict(before_pause=before,return_from_idle=sleep,
                    key_actions=key_ops,first_down=first,second_ok=second,
                    next_idle=after,rtc=rtc)

    def controls(self):
        controls=[]
        for reason in ('power','wallpaper','low_power','shutdown','other_owner','already_fast','release_only'):
            self.start(window=(reason=='wallpaper'))
            if reason!='already_fast':
                self.stop_return()
            if reason=='low_power':self.wr(self.state+0x20,1)
            if reason=='shutdown':self.wr(self.state+0x1c,1)
            if reason=='other_owner':self.wr(self.mask,DISPLAY|1<<6,8)
            self.ops=[]
            before=self.rd(self.mask,8)
            if reason=='power':self.gui_input(POWER,1)
            elif reason=='release_only':self.gui_input(DOWN,0)
            else:self.pair(DOWN)
            assert not any(e[0]=='switch_ARM' for e in self.ops), (reason,self.ops)
            assert self.rd(self.mask,8)==before
            if reason=='wallpaper':assert not self.events
            controls.append(reason)
        self.start()
        self.stop_return()
        self.ops=[]
        self.call(self.start_pmu,32)
        assert self.rd(self.freq)==450
        self.call(self.stop_pmu,32)
        assert self.rd(self.mask,8)==DISPLAY
        search=self.ops.copy()
        self.stop_return()
        return dict(no_boost=controls,search_request=search)


def main():
    report={}
    for v in fw.VARIANTS:
        listing=dict(modules(v))
        factory=listing['factory']
        for name,raw in listing.items():
            p=Trace(raw)
            a,b=0x6005eeb0+p.d,0x6005f818+p.d
            changed=[hex(i) for i in range(a,b,4) if u32(raw,i)!=u32(factory,i)]
            assert changed==([] if name=='factory' else [hex(0x6005f63c+p.d)])
            table=literal(raw,0x6005f56c+p.d)
            assert raw[table-fw.BIAS:table-fw.BIAS+264]==factory[table-fw.BIAS:table-fw.BIAS+264]
            row=struct.unpack_from('<HHH',raw,table-fw.BIAS+37*6)
            assert row==(37,24,0)
            data=p.scenario()
            assert [x[1] for x in data['return_from_idle'] if x[0]=='DSP_request']==([0,0] if name=='factory' else [550,550])
            check=p.controls()
            result=dict(sha256=fw.digest(raw),pmu_diff=changed,entry37=row,arm_cap=450,dsp_cap=550,
                        scenario=data,checks=check)
            if name in ('R12.4','R12.5'):
                sim=Trace(raw,True)
                prototype=sim.scenario()
                assert prototype['rtc']==data['rtc']
                assert prototype['return_from_idle']==data['return_from_idle']
                result.update(prototype=prototype,prototype_controls=sim.controls())
            report[name+'/'+v]=result
            print(name,v,data['first_down'],result.get('prototype',{}).get('first_down'),flush=True)
    (HERE/'governor.json').write_text(json.dumps(dict(
        limitations=['Emulated ARM and clock requests. No measurement of current, physical clock or elapsed time.',
                     'Only PMU 37 after resume. USB, audio, frontlight and concurrent activity absent.',
                     'SCU STOP returns immediately, hardware I/O and locks are fixtures. Input starts with GUI message 0xCA.',
                     'The event is intercepted at window group dispatch 0x66. Rendering, device and OS scheduling excluded.'],
        runs=report),indent=2)+'\n',encoding='utf8')

if __name__=='__main__':main()
