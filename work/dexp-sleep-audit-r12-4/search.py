"""Replay the two native book search callbacks and the subsequent sleep attempt."""
import json
import struct
from pmu import HERE, WORK, Power, RELEASES, fw, target, literal, NODE
from inspect_firmware import STOCK


class Search(Power):
    def __init__(self, raw):
        self.fake = {}
        self.sent = []
        super().__init__(raw)
        self.d = 0 if self.s == 0 else 0x244
        self.context = literal(raw,0x600f51b0+self.d)
        assert literal(raw,0x600effbc+self.d)==self.context
        assert literal(raw,0x600f5624+self.d)==0x600f51a8+self.d
        assert literal(raw,0x600f3104+self.d)==0x600effb4+self.d
        self.post = target(raw,0x600f0d58+self.d)
        assert self.post == target(raw,0x600f52f4+self.d)
        self.db = literal(raw,target(raw,0x600f52d4+self.d))
        # GUI operations, releasing temporary allocations and looking up the
        # list to bind after search. The actual filter runs on an empty index.
        self.fake = {target(raw,site+self.d):0 for site in [
            0x600f0d7c,0x600f0d94,0x600f0da0,0x600f52fc,0x600f53d4,
            0x600f542c,0x600f5440,0x600f5464,0x600f2df8,0x600f2e08,
            0x600f2dfc,0x600f53e0,
        ]}

    def hook(self,u,pc,size,user):
        if pc in self.fake:
            self.ret(self.fake[pc])
        elif pc==getattr(self,'post',None):
            self.sent.append(self.r(1))
            self.ret(1)
        else:
            super().hook(u,pc,size,user)

    def run(self,search,balance=False):
        self.reset(window=False,battery=628,off=0)
        self.wr(self.m['state']+0x28,NODE)
        self.wr(self.mask,0,8)
        self.wr(self.freq-16,0)
        self.wr(self.freq,24)
        self.wr(self.freq+12,2)
        self.wr(self.m['tick'],0)
        self.call(0x6004895c+self.s)
        self.call(self.start_pmu,37)
        assert self.rd(self.freq)==24
        self.ops,self.sent = [],[]
        self.alloc = 0x71008000
        edit,window,obj,query,db,vec = [0x71002000+i*0x200 for i in range(6)]
        self.u.mem_write(edit,bytes(0x1000))
        self.wr(self.context+(0x20 if search else 0x1c),obj)
        self.wr(edit+0x10,window)
        self.wr(edit+0x18,query)
        self.wr(window+0x34,obj)
        self.wr(obj,window)
        self.wr(obj+0x2c,vec)
        self.wr(obj+8,window)
        self.wr(window+0x18,edit)
        self.wr(self.db,db)
        self.wr(db,vec)
        self.u.mem_write(query,'test\0'.encode('utf-16le'))
        self.call(0x600f0c88+self.d,edit)
        assert self.sent==[0x8181]
        self.call((0x600f51a8 if search else 0x600effb4)+self.d,self.sent[0])
        assert self.sent==[0x8181,0x8183]
        self.call((0x600f537c if search else 0x600f2d58)+self.d,self.sent[1])
        assert self.rd(obj+0x20)==0
        assert ['switch_ARM',450] in self.ops
        mask = self.rd(self.mask,8)
        assert mask==(1<<37) | ((1<<32) if search else 0)
        assert self.rd(self.node,1)==1
        messages = self.ops
        self.ops = []
        if balance:
            assert search
            # Counterfactual in the VM only. Use the same release as BookShelf.
            self.call(self.stop_pmu,32)
        # Test the next sleep decision after a screen has been created.
        # No unrelated GUI or indexing events are injected between the two.
        self.wr(self.m['state']+0x24,0x71006000)
        self.wr(self.m['tick'],1000)
        self.call(self.m['backlight'])
        stopped = any(op[0]=='SCU_STOP_requested' for op in self.ops)
        assert stopped == (not search or balance)
        return dict(events=[hex(x) for x in self.sent],post_search_mask=hex(mask),
                    handler_ops=messages, sleep_ops=list(self.ops),stop_requested=stopped,
                    callback_enabled_after_attempt=bool(self.rd(self.node,1)))


def main():
    result = {'physical_board_tested':False,
              'fixtures':['Synthetic windows, nonempty query and empty database',
                          'Explicit queue delivery to the registered callbacks',
                          'GUI and list binding, no further cache work or user events',
                          'Sleep window pointer and PMU setup per pmu.py, ARM initially 24 MHz',
                          'One invocation of BackLightSet, STOP intercepted'],
              'counterfactual':'BookSearch_release_in_VM adds one PMUStopAPP(32) before sleep in the emulator only.',
              'modules':{}}
    for version,(source,_) in RELEASES.items():
        for variant in fw.VARIANTS:
            raw = (WORK/source/(variant+'.rkw')).read_bytes()
            vm = Search(raw)
            menu,count,_ = fw.VARIANTS[variant]
            assert struct.unpack_from('<I',raw,count)[0]==0xe3a02005
            assert struct.unpack_from('<II',raw,menu+2*16+8)==(0xa316,10)
            shift = 0 if variant=='SYSTEM' else -28
            dest = target(raw,0x6004f57c+10*4+shift)
            assert literal(raw,dest)==0x8270001
            app = raw.index(b'BookSearch\0')
            assert struct.unpack_from('<I',raw,app+16)[0]==0x8270001
            assert struct.unpack_from('<I',raw,app+28)[0]==0x600f5514+vm.d
            stock = (STOCK/variant/'BASE.RKW').read_bytes()
            for lo,hi in [(0x600effb4,0x600f015c),(0x600f51a8,0x600f5318)]:
                part = slice(lo+vm.d-fw.BIAS,hi+vm.d-fw.BIAS)
                assert raw[part]==stock[part]
            row = {name:vm.run(name=='BookSearch') for name in ['BookShelf','BookSearch']}
            row['BookSearch_release_in_VM'] = vm.run(True,True)
            result['modules'][version+'/'+variant] = row
            print(version,variant,'OK',flush=True)
    (HERE/'search.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    main()
