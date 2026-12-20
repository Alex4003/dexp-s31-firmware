"""Read released modules and replay PMU, DSP and STOP in Unicorn. Never export firmware."""
from pathlib import Path
from copy import deepcopy
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent/'display')]
from governor import Trace, WORK, RELEASES, DISPLAY, fw, literal, target, u32, NODE
from menu import Menu, CTX, DOWN
from turn import BookTrace, NX, PREV, OBJ, NB
from collections import Counter
from test_sleep import decimal, battery_minutes
from unicorn import UC_HOOK_MEM_READ
from unicorn.arm_const import UC_ARM_REG_PC

SCU = 0x18018000
PIN = '7018d3147573bb0a4c76d4c8f558a9f208dd46028fe5466c86e310b1043feb2c'


def inputs():
    base = json.loads((WORK/'BASELINE.json').read_text('utf8'))
    images = {}
    mods = {}
    for rev, expect in [('R11.1',base['sha256']), ('R12.4',base['development_base']['sha256']), ('R12.5',PIN)]:
        folder, build = RELEASES[rev]
        root = WORK/'menu-editor'/'builds'/build
        meta = json.loads((root/'manifest.json').read_text('utf8'))
        img = root/meta['image_filename']
        binary = img.read_bytes()
        assert fw.digest(binary) == meta['output_sha256'] == expect
        images[img] = expect
        if rev != 'R11.1':
            fs = fw.Fat16(memoryview(binary)[fw.VOLUME:-32])
            files = fs.files()
            for v in fw.VARIANTS:
                for name, ext in [('BASE.RKW','.rkw'), ('SLEEP.BIN','-SLEEP.BIN')]:
                    blob = fs.read(*files[v+'/'+name][1:])
                    assert blob == (WORK/folder/(v+ext)).read_bytes()
                    if ext == '.rkw':
                        mods[rev,v] = blob
            del fs
        del binary
    return images, mods


class Native:
    """Override only the previous harness's DSP and STOP boundaries, no ARM boost."""
    def __init__(self, src, *args, variant, restore, mem=2):
        self.live = False
        super().__init__(src, *args)
        assert not self.probe
        self.live = True
        self.restored = restore
        self.raw = src
        factory = (fw.SOURCE/'firmware'/variant/'BASE.RKW').read_bytes()
        assert fw.digest(factory) == fw.VARIANTS[variant][2]
        site = 0x6005f63c+self.d
        assert self.rd(site) == 0xe59f00b0 and literal(src,site) == 550
        assert u32(factory,site) == 0xe1a00006  # mov r0,r6
        if restore:
            self.wr(site, u32(factory,site))
        a,b = self.set_arm, 0x6005f818+self.d
        assert self.u.mem_read(a,b-a) == (factory if restore else src)[a-fw.BIAS:b-fw.BIAS]
        changed = [p for p in range(a,b,4) if u32(src,p)!=u32(factory,p)]
        assert changed == [site]
        table=literal(src,0x6005f56c+self.d)-fw.BIAS
        assert src[table:table+44*6]==factory[table:table+44*6]
        rows=[struct.unpack_from('<HHH',src,table+i*6) for i in [1,2,37,41,43]]
        assert rows==[(1,24,24),(2,450,0),(37,24,0),(41,450,376),(43,450,0)]
        self.meta = dict(site=hex(site), instruction=hex(self.rd(site)), factory=fw.digest(factory),
                         pmu_rows=rows)
        j = 0x6001003c+u32(src,0x6001003c)
        start,dest,n,copy = struct.unpack_from('<4I',src,j-fw.BIAS)
        assert (dest,n,copy) == (0,0x820,0x60010044)
        for page in [0,0x80130000,0x100aa000,0x18008000,0x18009000,0x100b0000]:
            self.u.mem_map(page,4096)
        self.u.mem_write(0,bytes(src[start-fw.BIAS:start-fw.BIAS+n]))
        assert self.rd(0x780) == 0xee072f90
        self.wr(0x18019000,0x3c0|(mem<<11))
        self.wr(0x100b010c,0x20440000)
        self.wr(0x100b007c,0x0f0f0000)
        self.wr(0x100b0010,0x100)
        self.stubs.update([target(src,self.stop+4), target(src,self.stop+0x150), 0x818])
        self.delay = target(src,0x60055850+self.d)
        assert self.delay == 0x6009ae34 + (0xa8 if self.s else 0)
        self.waits, self.sleeps, self.transitions = [], [], []
        self.u.hook_add(UC_HOOK_MEM_READ,self.status,begin=SCU+0x10,end=SCU+0x10)
        self.u.hook_add(UC_HOOK_MEM_READ,self.status,begin=0x100b000c,end=0x100b000c)

    def status(self,u,access,addr,size,val,data):
        old = self.rd(addr)
        if addr == SCU+0x10:
            self.wr(addr,(old & ~0xa0) | ((old & 5)<<5))
        else:
            self.wr(addr,(old & ~256) | ((self.rd(0x100b0024)>>16) & 256))

    def snap(self):
        return dict(arm=self.rd(self.freq), dsp=self.rd(self.freq+4), mask=hex(self.rd(self.mask,8)),
                    pll1=hex(self.rd(SCU+4)), ctrl=hex(self.rd(SCU+12)),
                    power=hex(self.rd(SCU+16)), reset=hex(self.rd(SCU+40)),
                    gates=[hex(self.rd(SCU+i)) for i in [28,32,36]])

    def hook(self,u,pc,size,user):
        if self.live:
            if pc == self.dsp:
                self.ops.append(['DSP_request',self.r(0)])
                self.transitions.append([self.rd(self.freq+4),self.r(0),self.rd(self.freq)])
                return  # let Unicorn execute the setter
            if pc == self.stop:
                self.ops.append(['SCU_STOP_requested',self.rd(self.freq)])
                return
            if pc == 0x780:
                self.sleeps.append(self.snap())
                u.reg_write(UC_ARM_REG_PC,pc+4)
                return
            if pc in (self.delay-16, self.delay, self.delay+32, self.delay+96):
                kind = 'raw' if pc<self.delay else 'scaled' if pc==self.delay else 'x1000'
                self.waits.append([kind,self.r(0),self.rd(self.freq)])
                self.ret()
                return
        super().hook(u,pc,size,user)

    def start(self,window=False,battery=628,off=3600,keep1=True):
        self.clear()
        self.deliver_rtc=False
        self.reset(window=window,battery=battery,off=off)
        self.wr(self.state+0x28,NODE)
        self.wr(self.freq+12,2)
        self.wr(self.m['tick'],0)
        self.call(0x6004895c+self.s)
        self.wr(SCU+4,0)
        self.wr(SCU+16,0)
        self.wr(SCU+40,0)
        self.call(0x6005627c+self.d)
        self.boot = self.snap()
        self.call(self.start_pmu,37)
        self.call(self.stop_pmu,2)
        self.with1 = self.snap()
        self.active_mask = DISPLAY + 2*keep1
        if not keep1:
            self.call(self.stop_pmu,1)
        self.call(0x60049714+self.s)
        self.cold = self.snap()
        assert self.rd(self.freq)==450 and self.rd(self.mask,8)==DISPLAY+2*keep1, self.cold
        assert self.rd(self.freq+4)==(24*keep1 if self.restored else 550)
        self.events.clear()
        self.clear()

    def clear(self):
        self.ops, self.waits, self.transitions, self.sleeps = [], [], [], []

    def stop_return(self):
        self.wr(self.m['tick'],self.rd(self.m['tick'])+1000)
        self.ops=[]
        n = len(self.sleeps)
        self.call(self.m['backlight'])
        assert ['SCU_STOP_requested',24] in self.ops and len(self.sleeps)==n+1
        assert self.rd(self.freq)==24 and self.rd(self.mask,8)==self.active_mask
        assert self.rd(self.node,1)==1 and self.locks==0
        return self.ops.copy()

    def step(self,fn,*args):
        self.clear()
        fn(*args)
        assert self.locks == 0
        return deepcopy(dict(end=self.snap(), transitions=self.transitions, waits=self.waits,
                             wfi=self.sleeps, ops=self.ops))


class Device(Native,Trace):
    deliver_rtc = False
    gui_fixtures = {}
    count_loops = False

    def hook(self,u,pc,size,user):
        if self.count_loops:
            self.hits+=1
            if pc==self.delay+20:
                self.loops['scaled']+=1
            elif pc==self.delay-12:
                self.loops['raw']+=1
            if pc in (self.delay-16,self.delay):
                self.waits.append(['scaled' if pc==self.delay else 'raw',self.r(0),self.rd(self.freq)])
                return
        if pc in self.gui_fixtures:
            self.ret(self.gui_fixtures[pc])
            return
        if self.deliver_rtc and pc==0x780:
            if self.rtc[1]==2:
                minute = decimal(self.rtc[10])*60+decimal(self.rtc[9])
                self.alarms.append(['min',(minute-self.now)%1440])
                self.clock(minute//60,minute%60,0)
            else:
                assert self.rtc[1]==1 and self.rtc[14]==0x82
                self.alarms.append(['sec',self.rtc[15]])
                minute = (self.now+1)%1440
                self.clock(minute//60,minute%60,5)
        super().hook(u,pc,size,user)

    def full_request(self,pc):
        # Count actual calibrated and uncalibrated spin loops in an isolated
        # display request, once ARM is already at 450. No time conversion.
        assert self.rd(self.freq)==450
        self.hits, self.loops = 0, Counter()
        self.count_loops=True
        try:
            result=self.step(self.call,pc,41)
        finally:
            self.count_loops=False
        return dict(**result,hits=self.hits,loops=dict(self.loops))

    def blocked(self,auto):
        self.prepare_sleep(auto)
        self.call(self.start_pmu,41)
        self.service(self.origin+1000)
        assert not self.sleeps and ['frequency_guard',450] in self.ops
        enabled = self.rd(self.node,1)
        self.call(self.stop_pmu,41)
        self.service(self.origin+1999)
        assert not self.sleeps
        self.service(self.origin+2000)
        if not self.sleeps:
            for t in range(3000,7001,1000):
                self.service(self.origin+t)
        return dict(rearmed=enabled, second_attempt=bool(self.sleeps),ops=self.ops,alarms=self.alarms)

    def prepare_sleep(self,auto,adc=628,off=0,keep1=True):
        self.gui_fixtures = {target(self.raw,site+self.s):value for site,value in (
            [(site,0) for site in [0x6004918c,0x60049220,0x60049280,0x600492bc,
                                   0x600492c8,0x600492d0,0x600491f4,0x60049200,
                                   0x60049204,0x600497f4,0x6004988c,0x60049894,
                                   0x60049870,0x6004987c,0x60048778]]+
            [(0x60049224,0x71004000),(0x60049274,0x71006000),(0x6004928c,1),
             (0x60049298,1),(0x600492ac,1),(0x60049c50,4)])}
        self.start(battery=adc,off=off,keep1=keep1)
        self.deliver_rtc = True
        self.alarms = []
        self.wr(literal(self.raw,0x6004931c+self.s),0)
        self.wr(literal(self.raw,target(self.raw,0x600497dc+self.s)+0x18)+12,0)
        self.call(self.start_pmu,41)
        self.call(self.stop_pmu,41)
        self.clear()
        if auto:
            self.call(0x600489b4+self.s)
            self.service(1000)
        else:
            self.pair(11)
        assert self.rd(self.state+0x24)==0x71006000 and not self.sleeps
        self.origin = self.rd(self.m['tick'])

    def service(self,t):
        self.wr(self.m['tick'],t)
        self.call(0x60049914+self.s)

    def sleep_test(self,auto,adc=628,off=0,keep1=True):
        self.prepare_sleep(auto,adc,off,keep1)
        for t in (200,400,600,800,999):
            self.service(self.origin+t)
        assert not self.sleeps
        before = self.snap()
        self.service(self.origin+1000)
        assert len(self.sleeps)==1 and self.sleeps[0]['arm']==24, (self.ops,self.snap())
        expected = ['sec',28] if adc<=560 else ['min',60 if off else battery_minutes(adc)]
        assert self.alarms==[expected], self.alarms
        if off:
            assert self.events[-1][1]==0xce, self.events
        return dict(before=before,wfi=self.sleeps[0],resume=self.snap(),alarm=self.alarms[0],
                    events=self.events,timer=self.rd(self.node,1),ops=self.ops,waits=self.waits)


class MainMenu(Native,Menu):
    def after_pause(self):
        self.start()
        self.stop_return()
        out=[]
        for i in (1,2):
            self.clear()
            self.samples=Counter()
            self.counting=True
            self.pair(DOWN)
            self.counting=False
            assert self.rd(CTX+0x24,2)==i
            assert self.rd(self.mask,8)==self.active_mask
            assert [x[1] for x in self.ops if x[0]=='main']==[24,24]
            assert [x[1:] for x in self.ops if x[0]=='invalidate']==[[24,i]]
            out.append(dict(hits=dict(self.samples),trace=self.ops))
        self.stop_return()
        return out


class Book(Native,BookTrace):
    def after_pause(self,key):
        self.start()
        self.stop_return()
        for off in (0x24,0x28,0x2c):
            self.wr(self.rd(OBJ+off)+16,2,1)
        result = self.step(self.pair,key)
        trace=result['ops']
        assert self.rd(self.freq)==450 and self.rd(self.mask,8)==self.active_mask
        assert [x[1] for x in trace if x[0]=='key']==[24,24]
        assert [x[1] for x in trace if x[0]=='decoder']==[450]
        assert [x[:3] for x in trace if x[0] in ('copy','fill')]==[
            ['copy',450,NB],['copy',450,NB],['fill',450,NB]]
        assert trace.count(['switch_ARM',450])==1
        self.stop_return()
        return result
