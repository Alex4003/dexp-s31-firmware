"""R12.5 experiment. All helpers and their state are ephemeral Unicorn memory."""
from pathlib import Path
import sys
import hashlib

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'arm450'))
from experiment import (Keys,MenuRun,BookRun,MASK,DOWN,OK,NX,PREV,POWER,OBJ,NB,CTX,SCU,
                        Asm,branch,SCRATCH,literal,target,scenario,inputs,fw)
from arm450.run import controls,cycles

# Comparison with the two earlier policies. E changes the DSP request on #41.
# F also retains this request between neighboring refreshes, until idle.
RELEASE='A_release'
OLD='C_key450'
EDGE='E_frame550'
BURST='F_burst550'
POLICIES=(RELEASE,OLD,EDGE,BURST)
TAG=SCRATCH+0x1000
TAG_KEY=SCRATCH+0x1100
SELECT=SCRATCH+0x1200
IDLE=SCRATCH+0x1400


class Adaptive:
    hot=False
    def __init__(self,src,variant,policy,mem=2):
        self.policy=policy
        self.dynamic=policy in (EDGE,BURST)
        self.hold=policy==BURST
        super().__init__(src,variant=variant,policy=OLD if self.dynamic else policy,mem=mem)
        if self.dynamic:
            self.install_policy()

    def emit(self,a,pc):
        code=a.build(pc)
        assert len(code)<512 and self.u.mem_read(pc,len(code))==bytes(len(code))
        self.u.mem_write(pc,code)
        return len(code)

    def install_policy(self):
        # Reuse the guarded GUI phase-1 helper, changing one internal BL to
        # remember that we, rather than an unrelated owner, raised the clock.
        assert not self.rd(TAG)
        hits=[pc for pc in range(SCRATCH,self.helper_end,4)
              if self.rd(pc)==branch(pc,self.set_arm,link=True)]
        assert len(hits)==1
        a=Asm()
        a.l(1,TAG)
        a.mov(2,1)
        a.store(2,1)
        a.b(self.set_arm)
        self.emit(a,TAG_KEY)
        self.wr(hits[0],branch(hits[0],TAG_KEY,link=True))
        self.meta['helper_sha256']=hashlib.sha256(self.u.mem_read(
            SCRATCH,self.helper_end-SCRATCH)).hexdigest()

        # Native PMU sums are in r6. Preserve them for unrelated requests.
        # The stored mask is authoritative. No new owner and no polling task.
        site=0x6005f63c+self.d
        assert self.rd(site)==0xe1a00006 and target(self.raw,site+4)==self.dsp
        a=Asm()
        a.mr(0,6)
        a.l(1,self.mask)
        a.load(2,1)
        a.cmp(2,2)
        a.b('other',cond=1)
        a.load(3,1,4)
        a.l(2,TAG)
        a.cmp(3,0x220)             # 37+41
        a.b('display',cond=0)
        a.l(12,0xa20)              # 37+41+43
        a.cr(3,12)
        a.b('display',cond=0)
        a.cmp(3,0x20)
        a.b('foreground',cond=0)
        a.l(12,0x820)              # 37+43
        a.cr(3,12)
        a.b('foreground',cond=0)
        a.b('other')
        a.mark('display')
        a.cmp(6,400)
        a.b('other',cond=1)
        a.mov(3,2)
        a.store(3,2)
        a.l(0,550)
        a.b('done')
        a.mark('foreground')
        if self.hold:
            a.cmp(6,24)
            a.b('done',cond=1)
            a.load(3,2)
            a.cmp(3,2)
            a.b('done',cond=1)
            a.load(3,1,8)
            a.l(12,450)
            a.cr(3,12)
            a.b('done',cond=1)
            a.load(3,1,12)
            a.l(12,550)
            a.cr(3,12)
            a.mr(0,12,cond=0)
        a.b('done')
        a.mark('other')
        # A foreign owner ends the burst. Keep only the obligation to undo
        # a prior boost while the original #1 and #37 still exist. Never
        # extend a foreign DSP request or invent a boost on cold startup.
        a.l(2,TAG)
        a.load(3,1,4)
        a.e(0xE3130020)             # tst r3,#0x20
        a.b('reset',cond=0)
        a.load(3,1)
        a.e(0xE3130002)             # tst r3,#2
        a.b('reset',cond=0)
        a.load(3,2)
        a.cmp(3,0)
        a.mov(3,1,cond=1)
        a.store(3,2)
        a.b('done')
        a.mark('reset')
        a.mov(3,0)
        a.store(3,2)
        a.mark('done')
        a.b(site+4)
        self.emit(a,SELECT)
        self.wr(site,branch(site,SELECT,link=False))

        # In BLmode, the firmware skips the release of 37. A direct 24 call
        # then has no effect. Permit the native 24 path only for our tagged
        # foreground transition, with no other clock owners. Restore the exact
        # mode history and leave the PMU owner table and sleep checks untouched.
        entry=0x60049370+self.s
        reset_exit=0x60049364+self.s
        assert literal(self.raw,entry)==self.m['settings_ptr']
        assert self.rd(reset_exit)==0xe8bd41f0
        assert target(self.raw,reset_exit+8)==0x60048984+self.s
        a=Asm()
        a.l(0,TAG)
        a.load(0,0)
        a.cmp(0,0)
        a.b('original',cond=0)
        a.push(0x4070)               # r4-r6,lr
        a.call(self.lock)
        a.l(4,TAG)
        a.load(0,4)
        a.cmp(0,0)
        a.b('leave',cond=0)
        a.l(1,self.state)
        for offset in (0x18,0x1c,0x20):
            a.load(0,1,offset)
            a.cmp(0,0)
            a.b('leave',cond=1)
        a.l(5,self.freq-16)
        a.load(6,5)
        a.load(0,5,8)
        a.cmp(0,2)
        a.b('foreign',cond=1)
        a.load(0,5,12)
        a.cmp(0,0x20)
        a.b('sole',cond=0)
        # Reuse the existing timer if the screen or reader still owns the
        # clock. No artificial clock drop or manual STOP on a busy display.
        for value in (0x220,0x820,0xa20):
            a.l(2,value)
            a.cr(0,2)
            a.b('defer',cond=0)
        a.mark('foreign')
        a.l(1,self.m['settings_ptr'])
        a.load(1,1)
        a.half(0,1,0x3e)
        a.cmp(0,0)
        a.b('defer',cond=1)
        a.b('leave')
        a.mark('sole')
        a.e(0xE316000F)             # tst r6,#15
        a.b('leave',cond=1)
        a.l(1,self.m['settings_ptr'])
        a.load(1,1)
        a.half(0,1,0x3e)
        a.cmp(0,0)
        a.b('leave',cond=0)          # normal 37 release handles this
        a.load(0,5,16)
        a.l(1,450)
        a.cr(0,1)
        a.b('leave',cond=1)
        a.load(0,5,20)
        a.cmp(0,24)
        a.b('lower',cond=0)
        a.l(1,550)
        a.cr(0,1)
        a.b('leave',cond=1)
        a.load(0,4)
        a.cmp(0,2)
        a.b('leave',cond=1)
        a.mark('lower')
        a.add(0,6,1)                # low nibble was checked zero
        a.store(0,5)
        a.mov(0,24)
        a.call(self.set_arm)
        a.store(6,5)                # preserve all history bits
        a.load(0,5,20)
        a.cmp(0,24)
        a.b('clear',cond=0)
        a.mov(0,24)
        a.call(self.dsp)
        a.mark('clear')
        a.mov(0,0)
        a.store(0,4)
        a.mark('leave')
        a.call(self.unlock)
        a.pop(0x4070)
        a.mark('original')
        a.l(0,self.m['settings_ptr'])
        a.b(entry+4)
        a.mark('defer')
        a.call(self.unlock)
        a.pop(0x4070)
        a.b(reset_exit)
        length=self.emit(a,IDLE)
        self.wr(entry,branch(entry,IDLE,link=False))
        self.meta.update(dsp_site=hex(site),dsp_branch=hex(self.rd(site)),idle_site=hex(entry),
            idle_branch=hex(self.rd(entry)),policy_sha256=hashlib.sha256(
                self.u.mem_read(TAG_KEY,IDLE+length-TAG_KEY)).hexdigest())
        self.fix_hits=0

    def hook(self,u,pc,size,user):
        if self.dynamic and pc==getattr(self,'set_arm',None) and IDLE<=self.r(14)<IDLE+512:
            assert self.rd(self.mask,8)==MASK and self.locks==1
            assert self.rd(TAG) in (1,2) and self.r(0)==24
            self.fix_hits+=1
        super().hook(u,pc,size,user)

    def stop_return(self):
        if self.hot:
            # EPD's second update is run without STOP in this group only.
            self.boundary=self.snap()
            assert self.rd(self.mask,8)==MASK and self.rd(self.freq)==450
            assert not self.sleeps
            self.keyalloc,self.malloc=self.allocators
            self.inserted=self.trace_key(self.intervention)
            self.keyalloc=self.malloc=None
            self.intervention=None
            self.begin()
            return []
        return super().stop_return()

    def frame(self,key,hot=False,irq=True):
        self.start()
        self.hot=hot
        self.intervention=key
        if key in (NX,PREV):
            for off in (0x24,0x28,0x2c):
                self.wr(self.rd(OBJ+off)+16,2,1)
        d=scenario(self,mode=2 if key==DOWN else 0,irq=irq,repeat=True)
        stats=self.finish()
        self.hot=False
        assert self.intervention is None
        repeat=d['repeat']
        assert len(self.sleeps)==0   # begin() resets the buffer for the measured frame
        signal=next(e for e in repeat['events'] if e['step']=='signal')
        assert signal['ARM']==450 and signal['DSP']==(400 if self.policy==OLD else 550)
        assert signal['command']==('0xa0' if key==DOWN else '0x50')
        assert repeat['timer_calls']==(12 if irq else 82)
        assert not repeat['loader_alloc_bytes']
        assert stats['state']['dsp']==(550 if self.policy in (RELEASE,BURST) else 24)
        assert self.rd(self.mask,8)==MASK
        assert len(stats['switches'])+len(self.inserted['switches'])==int(not hot)
        assert self.inserted['boosts']==int(self.early and not hot)
        assert self.inserted['state']['dsp']==(550 if self.policy==RELEASE or (hot and self.hold) else 24)
        if key==DOWN:
            assert self.rd(CTX+0x24,2)==1
        else:
            assert [x[1] for x in self.inserted['trace'] if x[0]=='decoder']==[450]
            assert [x[:3] for x in self.inserted['trace'] if x[0] in ('copy','fill')]==[
                ['copy',450,NB],['copy',450,NB],['fill',450,NB]]
        after=self.step(self.stop_return)
        assert len(after['wfi'])==1 and after['wfi'][0]['arm']==24
        assert after['end']['dsp']==after['wfi'][0]['dsp']==(550 if self.policy==RELEASE else 24)
        assert after['end']['mask']==hex(MASK) and after['wfi'][0]['mask']=='0x2'
        return dict(first_end=d['events'][-1],prior_stop=repeat['from_stop'],
                    key=self.inserted,frame=stats,signal=signal,polls=repeat['activations'],
                    panel_delays=repeat['panel_delay_args'],ticks=repeat['timer_calls'],after=after)


class Menu(Adaptive,MenuRun):
    pass


class Book(Adaptive,BookRun):
    pass


class Reader(Adaptive,Keys):
    pass
