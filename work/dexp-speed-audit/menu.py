"""Replay a regular Down key with a warm main menu. No firmware writes."""
import json
from collections import Counter
from governor import Trace, GROUP, DISPLAY, DOWN, WORK, HERE, RELEASES, modules, fw, literal, target

WINDOW, CTX, MODULE = 0x71005200,0x71006000,0x60d00000

class Menu(Trace):
    def __init__(self,src,rev,v,probe):
        self.watch={}
        self.invalidate=None
        self.valid=None
        self.counting=False
        super().__init__(src,probe)
        base=WORK/RELEASES[rev][0]
        meta=json.loads((base/(v+'.json')).read_text('utf8'))
        blob=(base/(v+'-SLEEP.BIN')).read_bytes()
        assert fw.digest(blob)==meta['module']['sha256']
        self.u.mem_write(MODULE,blob)
        for off in meta['module']['relocations']:
            self.wr(MODULE+off,self.rd(MODULE+off)+MODULE)
        self.wr(MODULE+meta['module']['exports']['ui_seen'],1,1)
        self.wr(meta['module_cache'],MODULE)
        self.dispatch=None
        self.wr(GROUP+0x10,GROUP+0x18)
        self.wr(GROUP+0x18,WINDOW)
        table=literal(src,0x6004f918+self.d)
        item=self.rd(table+4)+4*16
        assert self.rd(item+4)==0x3ff
        self.key=self.rd(item+12)
        assert self.key==0x60050434+self.d
        self.wr(WINDOW+0x14,table)
        self.wr(WINDOW+0x18,CTX)
        self.wr(WINDOW+0x1c,0x20000003)
        self.wr(WINDOW+0x24,758,2)
        self.wr(WINDOW+0x26,1024,2)
        self.wr(WINDOW+0x28,0x2001,2)
        self.wr(CTX+0x2c,5)
        self.wr(CTX+0x34,8)
        self.wr(CTX+0x28,1,2)
        self.valid=target(src,0x6007f7d8+self.d)
        self.invalidate=target(src,0x60050648+self.d)
        self.watch={self.key:'main',self.route:'route',self.invalidate:'invalidate'}

    def hook(self,u,pc,size,user):
        if self.counting:
            self.samples[str(self.rd(self.freq))]+=1
        if pc in self.watch:
            self.ops.append([self.watch[pc],self.rd(self.freq),self.rd(CTX+0x24,2)])
        if pc==self.valid or pc==self.invalidate:
            self.ret(1)
            return
        super().hook(u,pc,size,user)

    def simulate(self):
        self.start()
        self.stop_return()
        self.ops=[]
        runs=[]
        for i in range(2):
            self.samples=Counter()
            self.counting=True
            self.pair(DOWN)
            self.counting=False
            freq=450 if self.probe else 24
            assert self.rd(CTX+0x24,2)==i+1,self.ops
            assert [x[1] for x in self.ops if x[0]=='main']==[freq,freq],self.ops
            assert [x[1:] for x in self.ops if x[0]=='invalidate']==[[freq,i+1]],self.ops
            assert self.rd(self.mask,8)==DISPLAY
            runs.append(dict(trace=self.ops.copy(),positions_by_cached_arm=dict(self.samples)))
            self.ops=[]
        assert self.rd(self.node,1)==1
        sleep=self.stop_return()
        return dict(actions=runs,return_to_sleep=sleep)

if __name__=='__main__':
    results={}
    for v in fw.VARIANTS:
        for rev,src in modules(v):
            if rev not in ('R12.4','R12.5'):continue
            checks={}
            for probe in (False,True):
                vm=Menu(src,rev,v,probe)
                rec=vm.simulate()
                print(rev,v,probe,[r['positions_by_cached_arm'] for r in rec['actions']],flush=True)
                checks['prototype' if probe else 'released']=rec
            results[rev+'/'+v]=dict(sha256=fw.digest(src),**checks)
    (HERE/'menu.json').write_text(json.dumps(dict(
        scope='Warm GUI and native menu, two key pairs. Stop at invalidation, do not draw. Count instruction hooks by cached ARM value, including conditional positions and stub entry points. Not times, cycles or hardware measurements. Clock transitions and unmodelled external calls make timings unknowable here.',
        runs=results),indent=2)+'\n',encoding='utf8')
