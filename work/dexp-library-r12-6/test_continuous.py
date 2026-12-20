"""Run native file and stock library key paths on ARM926, including file row construction."""
import json,unittest
from base_harness import VM,WIN,CTX,BIAS,HERE,fw
from native_patch import target
MODEL=0x71010000
NODES=0x71020000

class ListVM(VM):
    def __init__(self,v,legacy=False):
        super().__init__(v)
        self.nav=self.m['catalog']['continuous']
        raw=((HERE.parent/'dexp-library-r12-3' if legacy else HERE)/(v+'.rkw')).read_bytes()
        if legacy:self.u.mem_write(BIAS,raw)
        self.wr(WIN+0x34,MODEL)
        self.callbacks.pop(self.api['normalize'])
        # Run real file page reload up to the directory I/O, native refill and row selection.
        self.callbacks[target(raw,self.nav['load']+0x34)]='directory'
        self.callbacks[target(raw,self.nav['draw']-0x7c)]='scrollbar'
        self.callbacks[self.nav['volume']]='volume'
        self.callbacks[self.nav['send']]='send'
        self.callbacks[target(raw,self.nav['files']+0x60cc)]='open_file'
        for fn,off in zip(self.nav['shelves'],(0x1a8,0x340)):
            self.callbacks[target(raw,fn+off)]='key_delay'
            self.callbacks[target(raw,fn+off+0x14)]='command'
        self.depth=3
        self.pos=MODEL+0x2380+2*self.depth
        self.volume_ok=True
    def setup(self,n,size):
        self.wr(MODEL+0x237a,self.depth,2);self.wr(MODEL+0x2378,n,2)
        self.wr(MODEL+0x2380,77,2);self.wr(self.pos,0,2);self.wr(MODEL+0x2598,0,2);self.wr(MODEL+0x259a,size,2)
        self.wr(CTX+0x2c,n);self.wr(CTX+0x34,size);self.wr(CTX+0x24,0,2);self.wr(CTX+0x28,1,2)
        self.pages=[];self.rows=[];self.lines=[]
    def hook(self,u,pc,size,user):
        kind=self.callbacks.get(pc)
        if kind=='open_file':
            self.selected=(self.rd(self.pos,2),self.rd(MODEL+0x2598,2));self.ret(1);return
        if kind=='key_delay':self.ret(1);return
        if kind=='command':
            self.command=(self.r(1),self.rd(CTX+0x26,2));self.ret(1);return
        if kind=='volume':self.ret(int(self.volume_ok));return
        if kind=='scrollbar':self.ret(1);return
        if kind=='directory':
            first,count=self.r(2),self.r(3);self.pages.append(first);self.lines=[]
            self.wr(MODEL,NODES)
            for i in range(count):
                p=NODES+i*0x400;self.wr(p+4,p+0x400);self.wr(p+8,3,2);self.wr(p+12,first+i)
            self.ret(1);return
        if kind=='send':
            if self.r(1)==0x4010:
                ptr=self.rd(self.r(3)+4);self.lines.append(self.rd(ptr) if ptr else None)
            if self.r(1)==0x4013:self.rows.append(self.r(2))
            self.ret(1);return
        super().hook(u,pc,size,user)
    def files(self,key):
        self.call(self.nav['files'],WIN,key,0)
        return self.rd(self.pos,2),self.rd(MODEL+0x2598,2)
    def shelf(self,fn,key):
        self.call(fn,WIN,key,0)
        return self.rd(CTX+0x24,2),self.rd(CTX+0x28,2)

class ListTests(unittest.TestCase):
    def test_old_wrap(self):
        for v in fw.VARIANTS:
            h=ListVM(v,True);h.setup(19,8)
            for _ in range(8):h.files(34)
            self.assertEqual(h.files(32),(0,0))
            for fn in h.nav['shelves']:
                h.setup(19,8)
                for _ in range(8):h.shelf(fn,34)
                self.assertEqual(h.shelf(fn,32),(0,1))
    def test_directory_crossings(self):
        for v in fw.VARIANTS:
            h=ListVM(v)
            for n,size in [(0,8),(1,8),(6,8),(8,8),(16,8),(17,8),(19,8),(27,10),(32,12)]:
                h.setup(n,size);pos=0
                for direction,key in [(1,34),(-1,22)]:
                    for _ in range(n+2):
                        old=pos;pos=max(0,min(n-1,pos+direction))
                        before=len(h.pages)
                        self.assertEqual(h.files(key),(pos,pos%size))
                        self.assertEqual(h.files(32),(pos,pos%size))
                        crossed=old//size!=pos//size
                        self.assertEqual(len(h.pages),before+int(crossed))
                        if crossed:
                            start=pos//size*size
                            self.assertEqual(h.pages[-1],start)
                            self.assertEqual(h.rows[-1],pos%size+1)
                            self.assertEqual(h.lines[:min(size,n-start)],list(range(start,min(n,start+size))))
                            self.assertEqual(h.lines[pos%size],pos)
                            self.assertEqual(h.rd(CTX+0x44,1),1)
                        self.assertEqual(h.rd(MODEL+0x2380,2),77)
    def test_stock_lists(self):
        for v in fw.VARIANTS:
            h=ListVM(v)
            for fn in h.nav['shelves']:
                for n,size in [(0,8),(1,8),(6,8),(8,8),(16,8),(17,8),(19,8),(27,10),(32,12)]:
                    h.setup(n,size);pos=0
                    for direction,key in [(1,34),(-1,22)]:
                        for _ in range(n+2):
                            old=pos;pos=max(0,min(n-1,pos+direction))
                            h.invalidated.clear();self.assertEqual(h.shelf(fn,key),(pos,pos%size+1))
                            self.assertEqual(h.shelf(fn,32),(pos,pos%size+1))
                            self.assertEqual(h.invalidated,[WIN] if old!=pos else [])
                            if old!=pos:self.assertEqual(h.rd(MODEL+0x80,1),1)
    def test_native_pages_and_volume_guard(self):
        for v in fw.VARIANTS:
            h=ListVM(v);h.setup(19,8)
            self.assertEqual(h.files(10),(8,0));self.assertEqual(h.files(18),(0,0))
            h.volume_ok=False;self.assertEqual(h.files(34),(0,0))
            for fn in h.nav['shelves']:
                h.setup(19,8);self.assertEqual(h.shelf(fn,10),(8,1));self.assertEqual(h.shelf(fn,18),(0,1))


    def test_confirm_after_crossing(self):
        for v in fw.VARIANTS:
            h=ListVM(v);h.setup(21,8)
            for _ in range(16):h.files(34)
            h.files(0x102);self.assertEqual(h.selected,(16,0))
            h.files(22);h.files(0x102);self.assertEqual(h.selected,(15,7))
            for fn in h.nav['shelves']:
                h.setup(21,8)
                for _ in range(16):h.shelf(fn,34)
                h.shelf(fn,0x102);self.assertEqual(h.command,(0x141,16))
                h.shelf(fn,22);h.shelf(fn,0x102);self.assertEqual(h.command,(0x141,15))

    def test_large_indices(self):
        for v in fw.VARIANTS:
            h=ListVM(v);n=65535;size=8
            for pos in (32767,32768,65527,65528,65533,65534):
                for key,step in [(34,1),(22,-1)]:
                    new=min(n-1,pos+step)
                    h.setup(n,size);h.wr(h.pos,pos,2);h.wr(MODEL+0x2598,pos%size,2)
                    self.assertEqual(h.files(key),(new,new%size))
                    for fn in h.nav['shelves']:
                        h.setup(n,size);h.wr(CTX+0x24,pos,2);h.wr(CTX+0x28,pos%size+1,2)
                        self.assertEqual(h.shelf(fn,key),(new,new%size+1))

    def test_only_list_edits_module_constants_and_crc_changed_in_native_code(self):
        import continuous
        for v in fw.VARIANTS:
            old=(HERE.parent/'dexp-library-r12-3'/(v+'.rkw')).read_bytes()
            published=json.loads((HERE.parent/'menu-editor/builds/library-catalog-r12-3-20261214/manifest.json').read_text('utf8'))
            self.assertEqual(fw.digest(old),published['files'][v+'/BASE.RKW']['sha256'])
            new=(HERE/(v+'.rkw')).read_bytes()
            self.assertEqual(len(old),len(new))
            expected=bytearray(old);raw=fw.resource_file(v+'/BASE.RKW')
            def edit(at,word):expected[at-BIAS:at-BIAS+4]=word.to_bytes(4,'little')
            continuous.apply(expected,raw,v,edit)
            m=json.loads((HERE/(v+'.json')).read_text())
            loader=next(x for x in m['allocations'] if x['name']=='screens explicit load fragment 0')
            start=loader['address']-BIAS+240
            mod=m['module']
            for off,field in [(0,'size'),(4,'size'),(12,'size'),(20,'fnv'),(24,'relocation_offset')]:
                edit(BIAS+start+off,mod[field])
            # Project R12.3 through the published R12.4 changes, then replay
            # the checked R12.5 overlay. This keeps the full-file regression.
            prior=(HERE.parent/'dexp-library-r12-4'/(v+'.rkw')).read_bytes()
            self.assertTrue(expected[:-8]==prior[:-8])
            expected=bytearray(prior)
            last=json.loads((HERE.parent/'menu-editor/builds/sleep-keys-r12-5-20261215'/(v+'.json')).read_text())
            self.assertEqual(fw.digest(prior),last['base_sha256'])
            for item in last['release_edits']:
                off=int(item['file_offset'],16)
                end=off+len(item['bytes'])//2
                self.assertEqual(expected[off:end].hex(),item['before'])
                expected[off:end]=bytes.fromhex(item['bytes'])
            self.assertEqual(fw.digest(expected),m['base_sha256'])
            self.assertEqual(fw.digest(expected),last['output_sha256'])
            for item in m['release_edits']:
                off=int(item['file_offset'],16)
                end=off+len(item['bytes'])//2
                self.assertEqual(expected[off:end].hex(),item['before'])
                expected[off:end]=bytes.fromhex(item['bytes'])
            self.assertTrue(expected==new)
            self.assertTrue(fw.check_crc(new))
if __name__=='__main__':
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ListTests))
    report=dict(methods=r.testsRun,passed=r.wasSuccessful(),files={v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS},fixtures=['directory contents','volume presence','messages','scrollbar','invalidate'],hardware_tested=False)
    (HERE/'continuous-verification.json').write_text(json.dumps(report,indent=2))
    raise SystemExit(not r.wasSuccessful())

