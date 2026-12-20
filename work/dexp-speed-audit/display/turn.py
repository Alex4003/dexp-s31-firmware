"""Replay a native key through BookReader with a successful decoder fixture.

Run python -B work/dexp-speed-audit/display/turn.py. No device I/O.
Uses the common sleep/PMU harness. Only the emulator is changed.
"""
import json
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from governor import Trace, GROUP, DISPLAY, literal, target, modules, fw

WIN=0x71005200
OBJ=0x71006000
HANDLE=0x71007000
READER=HANDLE+0x100
VTABLE=0x71007200
DECODER=0x71007400
NX=10
PREV=12
NB=758*1024


class BookTrace(Trace):
    def __init__(self,src,probe):
        self.capture={}
        self.watch={}
        super().__init__(src,probe)
        # Retain native group stack, lookup, translation and nested handlers.
        self.dispatch=None
        b=0xa8 if self.s else 0
        self.b=b
        self.wr(GROUP+0x10,GROUP+0x18)
        self.wr(GROUP+0x18,WIN)
        msg=0x6036554c+(0x400 if b else 0)
        assert self.rd(msg+4)==msg+16
        assert self.rd(msg+36)==0x3ff and self.rd(msg+44)==0x600e7fb0+b
        self.wr(WIN+0x14,msg)
        self.wr(WIN+0x1c,0x41)
        self.wr(literal(src,0x600e7b60+b)+12,OBJ)
        self.wr(OBJ+0x14,HANDLE)
        self.wr(HANDLE+0x40,2,1)              # active descriptor
        self.wr(HANDLE+0x48,1,1)              # no link list
        self.wr(OBJ+0x3c,READER)
        self.wr(READER,HANDLE)
        self.wr(READER+0x10,VTABLE)
        self.wr(VTABLE+0x28,DECODER)
        self.wr(VTABLE+0x2c,DECODER)
        # Validate geometry, number of buffers and format in native init.
        assert literal(src,0x600e6d3c+b)==758
        assert self.rd(0x600e6d48+b)==0xe3a02b01
        for pc in (0x600e6d5c,0x600e6d70,0x600e6d8c):
            assert self.rd(pc+b)==0xe3a03003
        for i,offset in enumerate((0x2c,0x24,0x28)):
            buf=0x71010000+0x200*i
            self.wr(OBJ+offset,buf)
            self.wr(buf,758)
            self.wr(buf+4,1024)
            self.wr(buf+8,0x62000000+i*NB)
            self.wr(buf+12,3,1)
            self.wr(buf+16,2,1)
        self.copy=target(src,0x600e5708+b)
        self.capture={
            target(src,0x6007f7d8+self.d):'group_valid',
            target(src,0x600e5900+b):'send',
            self.copy:'copy',
            target(src,0x600e4c60+b):'fill',
            DECODER:'decoder'
        }
        self.watch={self.route:'key',0x600e7fb0+b:'book',0x600e5838+b:'page_next',
                    0x600e5920+b:'page_prev'}

    def hook(self,u,pc,size,user):
        if pc in self.watch:
            event=self.watch[pc]
            self.ops.append([event,self.rd(self.freq),hex(self.rd(self.mask,8))])
        if pc in self.capture:
            n=self.capture[pc]
            if n in ('copy','fill'):
                self.ops.append([n,self.rd(self.freq),self.r(2 if n=='copy' else 1),
                                 hex(self.r(0)),hex(self.r(1)) if n=='copy' else self.r(2)])
            elif n=='decoder':
                self.ops.append([n,self.rd(self.freq),hex(self.rd(self.mask,8))])
            elif n=='send':
                self.ops.append([n,self.rd(self.freq),hex(self.r(1))])
            self.ret(int(n in ('decoder','group_valid')))
            return
        super().hook(u,pc,size,user)

    def measure(self,key):
        self.start()
        self.stop_return()
        # Ready current, previous and next buffers. No decoder contention.
        for off in (0x24,0x28,0x2c):
            self.wr(self.rd(OBJ+off)+16,2,1)
        self.ops=[]
        self.pair(key)
        trace=self.ops.copy()
        events=[x[0] for x in trace]
        assert events.count('book')==2
        assert [x[1] for x in trace if x[0]=='key']==[450 if self.probe else 24]*2
        assert ['PMUStartAPP',43] in trace and ['PMUStopAPP',43] in trace
        assert trace.count(['switch_ARM',450])==1
        assert events.index('PMUStartAPP')<events.index('decoder')<events.index('PMUStopAPP')<events.index('copy')
        assert [x[1] for x in trace if x[0]=='decoder']==[450]
        assert [x[:3] for x in trace if x[0] in ('copy','fill')]==[
            ['copy',450,NB],['copy',450,NB],['fill',450,NB]]
        assert self.rd(self.freq)==450 and self.rd(self.mask,8)==DISPLAY
        return trace


def main():
    report={'scope':'No hardware or time measurements. Synthetic foreground book, angle 0, '
            'ready page buffers, successful decoder callback, group validity and message queue '
            'intercepted. Native code executed through key dispatch, page turn commands, '
            'PMU and copy/fill calls. Large memory transfers are counted at their ABI boundary. '
            'The optional prototype is applied only in memory. Frequencies are software values.',
            'files':{},'traces':{}}
    for v in fw.VARIANTS:
        for rev,raw in modules(v):
            if rev not in ('R12.4','R12.5'):
                continue
            for probe in (False,True):
                model='prototype' if probe else 'released'
                vm=BookTrace(raw,probe)
                data={'next':vm.measure(NX),'previous':vm.measure(PREV)}
                if model in report['traces']:
                    assert report['traces'][model]==data
                report['traces'][model]=data
                report['files'][rev+'/'+v]={'input_sha256':fw.digest(raw),'gui':hex(vm.gui),
                   'key_site':hex(vm.keycall),'book_key':hex(0x600e7fb0+vm.b),
                   'page_next':hex(0x600e5838+vm.b),'page_previous':hex(0x600e5920+vm.b),
                   'copy':hex(vm.copy)}
                print(rev,v,model,'passed')
    (HERE/'turn.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')


if __name__=='__main__':
    main()
