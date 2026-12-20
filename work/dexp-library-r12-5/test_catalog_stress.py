"""10,000-book cache and group navigation in compiled ARM code (synthetic data)."""
import json,struct,time,unittest
from test_catalog import CatalogH,HERE,fw

def index(count=10000):
    pool=bytearray(4);records=bytearray();strings={}
    def put(s):
        if s in strings:return strings[s]
        off=len(pool);pool.extend((s+'\0').encode('utf-16le'));pool.extend(bytes((-len(pool))%4));strings[s]=off;return off
    authors=[put(f'Автор {i:03}') for i in range(100)];genres=[put(s) for s in ('Фантастика','Проза','Детектив','Приключения')]
    arrays={}
    def tags(t):
        if t not in arrays:arrays[t]=len(pool);pool.extend(struct.pack('<%dI'%len(t),*t))
        return arrays[t]
    for i in range(count):
        path=put(f'D:\\Books\\Shelf{i%20:02}\\Book{i:05}.fb2');title=put(f'Название {i:05}');a=tags((authors[i%100],));g=tags((genres[i%4],));records.extend(struct.pack('<8I',path,title,a,1,g,1,0,0))
    payload=records+pool;h=2166136261
    for b in payload:h=((h^b)*16777619)&0xffffffff
    return struct.pack('<8I',0x31425443,1,7,count,len(pool),h,32,0)+payload

RESULTS={}
class LargeH(CatalogH):
    def call(self,fn,*args,steps=250000000):return super().call(fn,*args,steps=steps)
class StressTests(unittest.TestCase):
    def test_10000_cached_books_groups_folders_and_last_page(self):
        raw=index()
        for v in fw.VARIANTS:
            h=LargeH(v);h.fs['D:\\.DEXP-LIBRARY\\CAT0.BIN']=raw;h.put_module();h.call(h.m['module_loader']);start=time.monotonic()
            r=h.call(h.m['catalog']['entry'],0x71000000,steps=250000000);self.assertEqual(h.model()['count'],10000)
            w=h.choose(r,0);self.assertIn('Название 00000',h.lines(w));h.wr(h.rd(w+24)+0x80,9999);self.assertIn('Название 09999',h.lines(w));h.call('key',w,6,0)
            a=h.choose(r,1);self.assertEqual(h.rd(h.rd(a+24)+0x90),100);books=h.choose(a,0);self.assertEqual(h.rd(h.rd(books+24)+0x90),100);h.call('key',books,6,0);h.call('key',a,6,0)
            g=h.choose(r,2);self.assertEqual(h.rd(h.rd(g+24)+0x90),4);books=h.choose(g,0);self.assertEqual(h.rd(h.rd(books+24)+0x90),2500);h.call('key',books,6,0);h.call('key',g,6,0)
            f=h.choose(r,3);d=h.choose(f,0);b=h.choose(d,0);self.assertEqual(h.rd(h.rd(b+24)+0x90),20);s=h.choose(b,0);self.assertEqual(h.rd(h.rd(s+24)+0x90),500)
            RESULTS[v]={'books':10000,'authors':100,'genres':4,'shelves':20,'cache_bytes':len(raw),'pool_bytes':h.model()['used'],'peak_fixture_allocated_bytes':h.peak,'emulator_seconds':round(time.monotonic()-start,2)};h.cleanup()

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(StressTests))
    (HERE/'catalog-stress-verification.json').write_text(json.dumps({'passed':result.wasSuccessful(),'methods':result.testsRun,'physical_device_tested':False,'scanning_10000_physical_files_tested':False,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS},'modules':{v:fw.digest((HERE/(v+'-SLEEP.BIN')).read_bytes()) for v in fw.VARIANTS},'results':RESULTS},ensure_ascii=False,indent=2),encoding='utf-8');raise SystemExit(not result.wasSuccessful())
