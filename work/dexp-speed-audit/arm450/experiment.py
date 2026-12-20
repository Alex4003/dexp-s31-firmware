"""R12.5 ARM926. Execute a new helper only in temporary Unicorn RAM."""
from pathlib import Path
from collections import Counter
import sys
import hashlib

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'freq'))
from ab import Device, MainMenu, Book, CTX, NX, PREV, OBJ, NB, SCU, inputs, fw, target, literal
from governor import Asm, branch, SCRATCH, DOWN, OK, POWER, DISPLAY, u32
from epd import scenario

POLICIES={'A_release':(False,False),'B_stock_dsp':(True,False),'C_key450':(True,True)}
MASK=DISPLAY | 2


class Profile:
    measuring=False
    early=False
    intervention=None
    bulk={}

    def __init__(self,src,*args,variant,policy,mem=2):
        self.retry=policy=='D_retry_once'
        restored,self.early=POLICIES['C_key450' if self.retry else policy]
        super().__init__(src,*args,variant=variant,restore=restored,mem=mem)
        assert self.keycall in (0x60080584,0x60080718)
        assert u32(src,self.keycall-4)==0xe59d0004
        assert self.rd(self.keycall)==branch(self.keycall,self.route,link=True)
        self.meta.update(keycall=hex(self.keycall),route=hex(self.route),early=self.early)
        if self.early:
            self.install()
        self.allocators=(self.keyalloc,self.malloc)
        # Execute all eight clock-change notification routines. Peripheral
        # registers remain synthetic, initialized to zero.
        self.u.mem_map(0x18012000,4096)
        self.stubs.difference_update(target(src,p+self.d) for p in (
            0x6005f00c,0x6005f014,0x6005f01c,0x6005f048,
            0x6005f050,0x6005f058,0x6005f060,0x6005f068))

    def install(self):
        # The existing GUI call receives a translated key in r0. [sp] holds
        # its phase. Preserve the argument and tail-call the original route.
        a=Asm()
        a.push(0x4010)
        a.mr(4,0)
        a.half(1,13,8)
        a.cmp(1,1)
        a.b('pass',cond=1)
        a.sub(1,4,0x28)
        a.cmp(1,3)
        a.b('pass',cond=9)  # unsigned, power events 0x28..0x2b
        a.l(1,self.freq)
        a.load(1,1)
        a.cmp(1,24)
        a.b('pass',cond=1)
        a.call(self.lock)
        a.l(1,self.freq-16)
        a.load(2,1)
        a.e(0xE312000F)  # tst r2,#15, reject a special PMU mode
        a.b('leave',cond=1)
        a.l(1,self.state)
        for i in [0x18,0x1c,0x20,0x24]:
            a.load(2,1,i)
            a.cmp(2,0)
            a.b('leave',cond=1)
        # A nonzero setting here makes BackLightSet skip releasing #37.
        assert literal(self.raw,0x60049370+self.s)==self.m['settings_ptr']
        a.l(1,self.m['settings_ptr'])
        a.load(1,1)
        a.cmp(1,0)
        a.b('leave',cond=0)
        a.half(2,1,0x3e)
        a.cmp(2,0)
        a.b('leave',cond=1)
        # Use the firmware's linked-list lookup for the idle node.
        a.l(0,self.m['backlight'])
        a.call(0x600487b4+self.s)
        a.cmp(0,0)
        a.b('leave',cond=0)
        a.byte(1,0)
        a.cmp(1,1)
        a.b('leave',cond=1)
        a.load(1,0,4)
        a.cmp(1,1000)
        a.b('leave',cond=1)
        a.l(1,self.mask)
        # Real PMU init retains bit 1. Recheck ARM under PMU lock.
        for off,expected in [(0,2),(4,0x20),(8,24)]:
            a.load(2,1,off)
            a.cmp(2,expected)
            a.b('leave',cond=1)
        a.l(0,450)
        a.call(self.set_arm)
        if self.retry:
            a.l(1,SCRATCH+0x800)
            a.mov(2,1)
            a.store(2,1)
        a.mark('leave')
        a.call(self.unlock)
        a.mark('pass')
        a.mr(0,4)
        a.pop(0x4010)
        a.b(self.route)
        blob=a.build(SCRATCH)
        assert self.u.mem_read(SCRATCH,len(blob))==bytes(len(blob))
        self.u.mem_write(SCRATCH,blob)
        self.wr(self.keycall,branch(self.keycall,SCRATCH,link=True))
        self.meta.update(helper_bytes=len(blob),helper_sha256=hashlib.sha256(blob).hexdigest())
        self.helper_end=SCRATCH+len(blob)
        if self.retry:
            self.retry_once()

    def retry_once(self):
        # Separate transient-mode experiment. Defer one idle attempt before
        # BackLightSet sets its suspended bit. A retry after that point would
        # leave the bit set and skip releasing #37 on the next cycle.
        tag=SCRATCH+0x800
        check=0x60049370+self.s
        reset_exit=0x60049364+self.s
        assert target(self.raw,reset_exit+8)==0x60048984+self.s
        assert self.rd(reset_exit)==0xe8bd41f0
        assert self.rd(tag)==0 and self.helper_end<SCRATCH+0x400
        a=Asm()
        a.push(6)
        a.l(1,tag)
        a.load(2,1)
        a.mov(0,0)
        a.store(0,1)
        a.cmp(2,1)
        a.b('normal',cond=1)
        a.l(1,self.state)
        for i in [0x18,0x1c,0x20,0x24]:
            a.load(2,1,i)
            a.cmp(2,0)
            a.b('normal',cond=1)
        a.l(1,self.m['settings_ptr'])
        a.load(1,1)
        a.half(2,1,0x3e)
        a.cmp(2,0)
        a.b('normal',cond=0)
        a.l(1,self.mask)
        for off,value in [(0,2),(4,0x20)]:
            a.load(2,1,off)
            a.cmp(2,value)
            a.b('normal',cond=1)
        a.l(2,450)
        a.load(1,1,8)
        a.cr(1,2)
        a.b('normal',cond=1)
        a.pop(6)
        a.b(reset_exit)
        a.mark('normal')
        a.pop(6)
        a.l(0,self.m['settings_ptr'])
        a.b(check+4)
        self.u.mem_write(SCRATCH+0x400,a.build(SCRATCH+0x400))
        self.wr(check,branch(check,SCRATCH+0x400,link=False))

    def hook(self,u,pc,size,user):
        if self.measuring:
            # Fetch the cache only when it may have changed, after either
            # native STR. Record the boundaries of PLL waits independently.
            if self.freq_dirty:
                self.arm=self.rd(self.freq)
                self.freq_dirty=False
            self.hits[self.arm]+=1
            if pc in self.bulk:
                op=self.bulk[pc]
                n=self.r(2 if op=='copy' else 1)
                if n==NB:
                    self.ops.append([op,self.arm,n])
            if pc in (0x6005f0f0+self.d,0x6005f114+self.d):
                self.freq_dirty=True
            if pc in (self.delay-12,self.delay+20):
                self.spins['raw' if pc==self.delay-12 else 'scaled']+=1
            if pc in (self.delay-16,self.delay):
                self.waits.append(['raw' if pc<self.delay else 'scaled',self.r(0),self.arm])
                return  # run the native spin loops, including the final branch
            if pc==self.keycall:
                self.keys.append([self.r(0),self.rd(self.r(13),2),self.arm])
            if pc==self.route:
                assert self.locks==0
                self.routes.append([self.r(0),self.arm])
            if pc==self.set_arm and self.early and SCRATCH<=self.r(14)<self.helper_end:
                assert self.rd(self.mask,8)==MASK and self.arm==24
                assert self.r(0)==450 and self.locks==1
                self.boosts+=1
            if pc==self.apply_arm:
                self.switches.append([self.arm,self.r(0),self.rd(self.freq+4)])
            if pc==0x6015e25c+(0x244 if self.s else 0):
                self.at_signal=dict(self.hits)
        super().hook(u,pc,size,user)

    def begin(self):
        self.clear()
        self.hits=Counter()
        self.spins=Counter()
        self.keys,self.routes,self.switches=[],[],[]
        self.boosts=0
        self.arm=self.rd(self.freq)
        self.freq_dirty=False
        self.at_signal=None
        self.measuring=True

    def finish(self):
        self.measuring=False
        assert self.arm==self.rd(self.freq) and self.locks==0
        assert [x[0] for x in self.keys]==[x[0] for x in self.routes]
        return dict(hits=dict(self.hits),spins=dict(self.spins),keys=self.keys,
                    routed=self.routes,boosts=self.boosts,switches=self.switches,
                    trace=self.ops.copy(),waits=self.waits.copy(),state=self.snap(),
                    pll0=hex(self.rd(SCU)),at_signal=self.at_signal)

    def trace_key(self,key,phase=None):
        self.begin()
        if phase is None:
            self.pair(key)
        else:
            self.gui_input(key,phase)
        return self.finish()

    def stop_return(self):
        # Integration point for epd.scenario: after real STOP, before the
        # next test frame, deliver an actual GUI down/release pair.
        resume=super().stop_return()
        if self.intervention is not None:
            key=self.intervention
            self.intervention=None
            self.keyalloc,self.malloc=self.allocators
            self.inserted=self.trace_key(key)
            self.keyalloc=self.malloc=None
            self.begin()
        return resume

    def with_frame(self,key,mode,irq=True):
        self.start()
        self.intervention=key
        data=scenario(self,mode=mode,irq=irq,repeat=True)
        frame=self.finish()
        frame['activations']=data['repeat']['activations']
        frame['timer_calls']=data['repeat']['timer_calls']
        frame['panel_delays']=data['repeat']['panel_delay_args']
        signal=next(e for e in data['repeat']['events'] if e['step']=='signal')
        frame['command']=signal
        assert not data['repeat']['loader_alloc_bytes']
        assert signal['ARM']==450 and signal['DSP']==(400 if self.restored else 550)
        assert frame['timer_calls']==(12 if irq else 82)
        assert frame['state']['dsp']==(24 if self.restored else 550)
        assert self.rd(self.mask,8)==MASK and self.rd(self.freq)==450
        assert len(frame['switches'])+len(self.inserted['switches'])==1
        assert self.inserted['boosts']==int(self.early)
        assert frame['at_signal'] and self.inserted['state']['mask']==hex(MASK)
        following=None
        if isinstance(self,MainMenu):
            following=self.trace_key(DOWN)
            assert following['routed']==[[32,450],[34,450]]
            assert not following['switches'] and not following['boosts']
            assert self.rd(CTX+0x24,2)==2
        pause=self.step(self.stop_return)
        assert pause['wfi'][0]['mask']=='0x2'
        return dict(key=self.inserted,frame=frame,following=following,after=pause)


class MenuRun(Profile,MainMenu):
    def __init__(self,src,**kwargs):
        super().__init__(src,'R12.5',kwargs['variant'],False,**kwargs)

    def sequence(self):
        self.start()
        self.stop_return()
        first=self.trace_key(DOWN)
        again=self.trace_key(DOWN)
        pause=self.step(self.stop_return)
        third=self.trace_key(DOWN)
        last=self.step(self.stop_return)
        speed=450 if self.early else 24
        assert self.rd(CTX+0x24,2)==3
        for i,item in enumerate((first,again,third),1):
            assert [x[1:] for x in item['trace'] if x[0]=='invalidate']==[[speed,i]]
            assert item['routed']==[[32,speed],[34,speed]]
            assert item['boosts']==int(self.early and i!=2)
            assert item['state']['mask']==hex(MASK)
            assert len(item['switches'])==item['boosts']
        assert pause['wfi']==last['wfi']
        return dict(first=first,second=again,after_idle=third,sleep=last)


class BookRun(Profile,Book):
    def __init__(self,src,**kwargs):
        super().__init__(src,False,**kwargs)
        # EPD's memory helpers serve both the loader and BookReader in this
        # integrated run. Map actual page storage so they can perform the copies.
        self.u.mem_map(0x62000000,0x240000)
        self.bulk={a:n for a,n in self.capture.items() if n in ('copy','fill')}
        for pc in self.bulk:
            del self.capture[pc]

    def pages(self,key):
        for off in (0x24,0x28,0x2c):
            self.wr(self.rd(OBJ+off)+16,2,1)
        data=self.with_frame(key,mode=0)
        rec=data['key']
        assert [x[1] for x in rec['routed']]==[450 if self.early else 24]*2
        assert [x[1] for x in rec['trace'] if x[0]=='decoder']==[450]
        assert [x[:3] for x in rec['trace'] if x[0] in ('copy','fill')]==[
            ['copy',450,NB],['copy',450,NB],['fill',450,NB]]
        assert len(rec['switches'])==1 and not data['frame']['switches']
        return data


class Keys(Profile,Device):
    def ready(self,off=0,adc=628):
        # Install the existing sleep GUI and battery fixtures once. Reset the
        # window and run the actual idle dispatcher with a visible page.
        if not self.gui_fixtures:
            self.prepare_sleep(False)
        self.start(off=off,battery=adc)
        self.wr(literal(self.raw,0x6004931c+self.s),0)
        self.wr(literal(self.raw,target(self.raw,0x600497dc+self.s)+0x18)+12,0)
        self.service(1000)
        assert len(self.sleeps)==1 and self.rd(self.freq)==24
        assert self.rd(self.mask,8)==MASK and not self.rd(self.state+0x24)
        self.clear()
        self.blmode=self.rd(self.m['settings_ptr'])+0x3e

    def press(self,code=DOWN):
        self.wr(self.m['tick'],1450)
        down=self.trace_key(code,1)
        self.wr(self.m['tick'],1500)
        up=self.trace_key(code,0)
        assert not up['boosts'] and not up['switches'] and self.rd(self.node+8)==1500
        assert down['state']['mask']==up['state']['mask']==hex(MASK)
        return dict(down=down,up=up)

    def idle_after_key(self,case):
        self.ready()
        if case=='already_on':
            self.wr(self.blmode,1,2)
        key=self.press()
        assert key['down']['boosts']==int(self.early and case!='already_on')
        late=case in ('late','persistent')
        if late:
            self.wr(self.blmode,1,2)
        self.clear()
        states=[]
        for t in (2499,2500,3499,3500,4500):
            self.service(t)
            states.append(dict(since_up=t-1500,ARM=self.rd(self.freq),DSP=self.rd(self.freq+4),
                               timer=self.rd(self.node,1),wfi=len(self.sleeps)))
            if t==2500 and case=='late':
                self.wr(self.blmode,0,2)
        expected=0 if late and self.early else 1
        assert [x['wfi'] for x in states[:3]]==[0,expected,expected], states
        if expected:
            assert states[-1]['wfi']==3 and states[-1]['ARM']==24
        elif self.retry and case=='late':
            assert states[3]['wfi']==1 and states[3]['ARM']==24
        else:
            assert states[-1]['ARM']==450 and states[-1]['timer']==0
            assert not states[-1]['wfi']
        return dict(key=key,states=states,ops=self.ops.copy())

    def wallpaper(self,auto,off=0,adc=628,block=False):
        self.ready(off,adc)
        action=self.press()
        assert action['down']['boosts']==int(self.early)
        self.deliver_rtc=True
        self.alarms=[]
        if auto:
            self.call(0x600489b4+self.s)
            self.service(2500)
        else:
            power=self.trace_key(POWER)
            assert power['boosts']==0
        assert self.rd(self.state+0x24)==0x71006000 and not self.sleeps
        origin=self.rd(self.m['tick'])
        self.clear()
        if block:
            self.call(self.start_pmu,41)
        self.service(origin+999)
        assert not self.sleeps
        self.service(origin+1000)
        if block:
            assert not self.sleeps and self.rd(self.node,1)
            self.call(self.stop_pmu,41)
            self.service(origin+1999)
            assert not self.sleeps
            self.service(origin+2000)
        assert len(self.sleeps)==1 and self.sleeps[0]['arm']==24
        assert self.sleeps[0]['mask']=='0x2' and self.rd(self.mask,8)==MASK
        assert self.alarms==([['min',60]] if off else [['sec',28]] if adc==560 else [['min',300]])
        assert self.rd(self.node,1)==int(not off)
        if off:
            assert self.events[-1][1]==0xce
        return dict(before=action['up']['state'],wake=self.snap(),ops=self.ops.copy(),
                    rtc=self.alarms,wfi=self.sleeps[0],shutdown=bool(off),retry=block)
