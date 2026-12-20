"""Run compiled catalogue and native GUI/BookInfo helpers on ARM926.

Filesystem, OS allocation/timers, GUI drawing and final book engine launch are
fixtures. Catalogue/parser/cache/sort/menu dispatcher and BookInfo construction
execute their actual ARM instructions. No physical device is simulated.
"""
import json,struct,unittest,html
from test_picker import H,HERE,fw,WIN,match,REGS,STOP
from native_patch import literal
from unicorn import UC_HOOK_CODE

class CatalogH(H):
    def __init__(self,v):
        super().__init__(v);self.u.mem_map(0x76300000,0x3d00000)
        self.directory_persistence_allowed=True;self.timers={};self.next_timer=100;self.launched=[];self.parse_calls=[];self.launch_ok=True;self.timer_fail=False;self.free_blocks=[];self.peak=0
        for n in ('timer_set','timer_kill','app_launch','seek'):self.callbacks[self.api[n]]=n
        self.callbacks[self.api['book_info']]='book_info_fixture';self.callbacks[self.api['book_parse']]='book_parse_fixture'
        # Native pointer validator and native Unicode/BookInfo helpers are real.
        raw=fw.resource_file(v+'/BASE.RKW');validator=match(raw,v,0x601014b4,16)
        self.wr(literal(raw,validator+8),0x7a000000);self.wr(literal(raw,validator+0x18),0x71000000)
        # Native APIs live in 0x60000000..0x60ffffff; the relocated C module
        # lives in the fixture heap at 0x76000000. Two ranges avoid both a
        # Python callback for each C instruction and hundreds of range checks.
        self.u.hook_del(self.code_hook)
        self.u.hook_add(UC_HOOK_CODE,self.hook,begin=0x60000000,end=0x60ffffff)
        self.u.hook_add(UC_HOOK_CODE,self.hook,begin=STOP,end=STOP)
    def alloc(self,n):
        size=(n+15)&~15
        for i,(p,k) in enumerate(getattr(self,'free_blocks',[])):
            if k>=size:
                self.free_blocks.pop(i)
                if k>size:self.free_blocks.append((p+size,k-size))
                self.live[p]=n;self.u.mem_write(p,bytes(size));self.peak=max(self.peak,sum(self.live.values()));return p
        p=super().alloc(n)
        if hasattr(self,'peak'):self.peak=max(self.peak,sum(self.live.values()))
        return p
    def hook(self,u,pc,size,user):
        n=self.callbacks.get(pc)
        if not n:return super().hook(u,pc,size,user)
        a=[self.r(i) for i in range(4)]
        if n=='free':
            if a[0]:
                k=self.live.pop(a[0]);self.free_blocks.append((a[0],(k+15)&~15));self.free_blocks.sort();merged=[]
                for p,k in self.free_blocks:
                    if merged and merged[-1][0]+merged[-1][1]==p:merged[-1]=(merged[-1][0],merged[-1][1]+k)
                    else:merged.append((p,k))
                self.free_blocks=merged
            self.ret(0);return
        if n=='timer_set':
            if self.timer_fail:self.ret(0);return
            self.next_timer+=1;self.timers[self.next_timer]=a[0];self.ret(self.next_timer);return
        if n=='timer_kill':self.timers.pop(a[0],None);self.ret(1);return
        if n=='seek':
            path,pos,mode=self.handles[a[0]];off=a[1]-(1<<32 if a[1]>>31 else 0);self.handles[a[0]][1]=off+(len(self.fs[path]) if a[2]==2 else pos if a[2]==1 else 0);self.ret(0);return
        if n=='book_info_fixture':self.ret(1);return
        if n=='book_parse_fixture':self.parse_calls.append(a[0]);self.ret(1);return
        if n=='app_launch':
            b=a[3];self.launched.append({'app':a[0],'flags':a[2],'book':b,'name':self.text(self.rd(b+0x10)),'dir':self.text(self.rd(b+0x14)),'id':self.rd(b)})
            self.ret(int(self.launch_ok));return
        if n=='stock_fixture':self.stock_parent=a[0];self.ret(77);return
        super().hook(u,pc,size,user)
    def start(self):
        self.put_module();self.call(self.m['module_loader']);return self.call(self.m['catalog']['entry'],WIN)
    def choose(self,w,i):
        self.wr(self.rd(w+24)+self.m['catalog'].get('cursor_offset',0x24),i);self.call('key',w,0x102,0);return self.created[-1][0]
    def lines(self,w):
        self.draws.clear();self.call('paint',w);return [d['text'] for d in self.draws]
    def tick(self,t=None):
        t=t or next(iter(self.timers));w=self.timers.get(t,self.created[-1][0]);self.call(0x6007ebb0+(0 if self.v=='SYSTEM' else -28),w,1025,0,t)
    def scan(self,root):
        w=self.choose(root,4)
        for _ in range(20000):
            if not self.timers:break
            self.tick()
        else:raise AssertionError('scan did not finish')
        assert not self.dirs and not self.handles
        return w
    def finish_scan(self,root):
        w=self.scan(root);assert 'Каталог обновлён' in self.lines(w),self.lines(w);self.call('key',w,6,0)
    def add(self,path,raw):
        self.fs[path]=raw;parts=path.split('\\');directory=parts[0]+'\\'
        for name in parts[1:-1]:
            self.directories.setdefault(directory,[])
            if (name,True) not in self.directories[directory]:self.directories[directory].append((name,True))
            directory+=name+'\\'
        self.directories.setdefault(directory,[]).append((parts[-1],False))
    def root_model(self):return self.rd(self.rd(self.m['module_cache'])+self.m['module']['exports']['cat_model'])
    def model(self):
        p=self.root_model();return {'ptr':p,'books':self.rd(p),'pool':self.rd(p+4),'count':self.rd(p+12),'used':self.rd(p+20),'gen':self.rd(p+28),'slot':self.rd(p+32),'drive':self.rd(p+36)} if p else None
    def records(self):
        m=self.model();out=[]
        for i in range(m['count']):
            r=struct.unpack('<8I',self.u.mem_read(m['books']+32*i,32));out.append({'path':self.text(m['pool']+r[0]),'title':self.text(m['pool']+r[1]),'authors':[self.text(m['pool']+self.rd(m['pool']+r[2]+j*4)) for j in range(r[3])],'genres':[self.text(m['pool']+self.rd(m['pool']+r[4]+j*4)) for j in range(r[5])],'flags':r[6]})
        return out
    def cleanup(self):
        for w in list(self.loaded_windows)[::-1]:self.call('key',w,6,0)
        for launch in self.launched:
            if launch['book'] in self.live:self.call(self.api['book_free'],launch['book'])
        assert not self.dirs and not self.handles and not self.timers
        assert set(self.live)=={self.rd(self.m['module_cache'])},self.live

def fb2(title='Книга',authors=('Лем',),genres=('sf',),encoding='utf-8',extra=''):
    author=''.join('<author><last-name>'+html.escape(a)+'</last-name></author>' for a in authors)
    genre=''.join('<genre>'+html.escape(g)+'</genre>' for g in genres)
    s=f'<?xml version="1.0" encoding="{encoding}"?><FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0"><description><title-info>{genre}{author}<book-title>{html.escape(title)}</book-title>{extra}</title-info><document-info><author><last-name>Не автор книги</last-name></author></document-info></description><body><p>Текст</p></body></FictionBook>'
    return s.encode(encoding)

class CatalogTests(unittest.TestCase):
    def test_01_menu_groups_and_native_book_open(self):
        for v in fw.VARIANTS:
            h=CatalogH(v);h.add('D:\\Книги\\Солярис.fb2',fb2('Солярис',('Лем','Соавтор'),('sf','sf_space')));h.add('E:\\Лемур.fb2',fb2('Лемур',('Лемур',),('novel_new',)))
            h.add('D:\\Книги\\Без автора.txt',b'text');r=h.start();self.assertIn('Обновить каталог',h.lines(r));h.finish_scan(r);self.assertEqual(h.model()['count'],3)
            w=h.choose(r,1);lines=h.lines(w)
            for label in ('Лем','Лемур','Соавтор','Без автора'):self.assertIn(label,lines)
            ctx=h.rd(w+24);rows=h.rd(ctx+0x9c);labels=[]
            for i in range(h.rd(ctx+0x90)):
                off=h.rd(rows+i*20);labels.append(h.text(h.model()['pool']+off) if off else 'Без автора')
            books=h.choose(w,labels.index('Лем'));self.assertIn('Солярис',h.lines(books));h.choose(books,0)
            self.assertEqual(h.launched[-1]['name'],'Солярис.fb2');self.assertEqual(h.launched[-1]['dir'],'D:\\Книги\\');self.assertEqual(h.launched[-1]['app'],0x081a0001);self.assertNotEqual(h.launched[-1]['id'],0)
            h.call('key',books,6,0);h.call('key',w,6,0);g=h.choose(r,2)
            for label in ('Фантастика','Космическая фантастика','novel_new','Без жанра'):self.assertIn(label,h.lines(g))
            h.cleanup()
    def test_02_folders_back_and_pages(self):
        for v in fw.VARIANTS:
            h=CatalogH(v)
            for i in range(13):h.add(f'D:\\Книги\\Автор\\{i:02}.fb2',fb2(f'Название {i:02}'))
            h.add('E:\\Другая.pdf',b'%PDF');r=h.start();h.finish_scan(r);f=h.choose(r,3);self.assertIn('Память',h.lines(f));self.assertIn('Карта',h.lines(f))
            d=h.choose(f,0);self.assertIn('Книги',h.lines(d));b=h.choose(d,0);a=h.choose(b,0);self.assertIn('Название 00',h.lines(a));h.call('key',a,0x32,0);self.assertIn('Название 08',h.lines(a));self.assertNotIn('Название 00',h.lines(a));h.call('key',a,6,0);self.assertIn('Автор',h.lines(b));h.cleanup()
    def test_03_metadata_encodings_entities_namespace_and_source_author(self):
        for v in fw.VARIANTS:
            h=CatalogH(v)
            for i,enc in enumerate(('utf-8','windows-1251','utf-16','utf-16-be')):
                raw=fb2('Ёж & <мир>',('  ЛЕМ  ','лем','Лемур'),('sf','sf'),encoding=enc)
                if enc=='utf-16-be':raw=b'\xfe\xff'+raw
                h.add(f'D:\\{i}.fb2',raw)
            text='<f:FictionBook><f:description><f:title-info><f:author><f:first-name>Иван</f:first-name><f:middle-name>Иванович</f:middle-name><f:last-name>Иванов</f:last-name></f:author><f:book-title>Тест &#x401; &#128512;</f:book-title></f:title-info></f:description></f:FictionBook>'
            h.add('D:\\namespace.fb2',text.encode());r=h.start();h.finish_scan(r);records=h.records()
            for record in records[:4]:self.assertEqual(record['title'],'Ёж & <мир>');self.assertEqual(record['authors'],['ЛЕМ','Лемур']);self.assertEqual(record['genres'],['Фантастика']);self.assertEqual(record['flags'],0)
            self.assertEqual(records[4]['title'],'Тест Ё 😀');self.assertEqual(records[4]['authors'],['Иван Иванович Иванов']);h.cleanup()
    def test_04_native_info_path_and_card_fallback(self):
        for v in fw.VARIANTS:
            h=CatalogH(v);h.add('E:\\Книги\\Example.epub',b'zip');h.put_module();h.call(h.m['module_loader'])
            p=h.alloc(100);h.u.mem_write(p,('E:\\Книги\\Example.epub\0').encode('utf-16le'));b=h.call(h.export('cat_book'),p);info=h.call(h.api['book_info_path'],b);path=h.text(info);self.assertTrue(path.endswith('.info'));self.assertIn('BookInformations',path)
            h.fs[path]='<bookStorage><book><title>Карточка EPUB</title><author>Автор EPUB</author></book></bookStorage>'.encode();h.call(h.api['free'],info);h.call(h.api['book_free'],b);h.call(h.api['free'],p)
            r=h.start();h.finish_scan(r);self.assertEqual(h.records()[0]['title'],'Карточка EPUB');self.assertEqual(h.records()[0]['authors'],['Автор EPUB']);w=h.choose(r,0);h.choose(w,0);self.assertEqual(h.launched[-1]['app'],0x08290001);h.cleanup()
    def test_05_cancel_destroy_queued_timer_and_no_paint_io(self):
        for v in fw.VARIANTS:
            h=CatalogH(v)
            for i in range(30):h.add(f'D:\\Folder\\{i}.fb2',fb2())
            r=h.start();w=h.choose(r,4);t=next(iter(h.timers));h.tick();self.assertTrue(h.dirs);opens=len(h.opens);h.lines(w);self.assertEqual(opens,len(h.opens));h.call('key',w,6,0);self.assertFalse(h.dirs);self.assertFalse(h.timers);self.assertIsNone(h.model());h.call(h.export('catalog_tick'),w,0,t);self.assertIsNone(h.model());h.cleanup()
    def test_06_cache_cold_boot_two_generations_corruption_and_failure(self):
        for v in fw.VARIANTS:
            h=CatalogH(v);h.add('D:\\one.fb2',fb2('Первая'));r=h.start();h.finish_scan(r);self.assertEqual(h.model()['gen'],1)
            original=dict(h.fs);h.add('D:\\two.fb2',fb2('Вторая'));h.finish_scan(r);self.assertEqual(h.model()['count'],2);self.assertEqual(h.model()['gen'],2)
            cold=CatalogH(v);cold.fs.update(h.fs);root=cold.start();self.assertEqual(cold.model()['count'],2);self.assertEqual(cold.model()['gen'],2);self.assertEqual(len([x for x in cold.opens if x[0].endswith('.fb2')]),0);cold.cleanup()
            latest='D:\\.DEXP-LIBRARY\\CAT1.BIN';bad=bytearray(h.fs[latest]);bad[-4]^=1
            cold=CatalogH(v);cold.fs.update(h.fs);cold.fs[latest]=bytes(bad);cold.start();self.assertEqual(cold.model()['count'],1);self.assertEqual(cold.model()['gen'],1);cold.cleanup()
            active=h.fs[latest];h.short_write=True;w=h.scan(r);self.assertIn('Не удалось обновить каталог',h.lines(w));self.assertEqual(h.model()['count'],2);self.assertEqual(h.model()['gen'],2);self.assertEqual(h.fs[latest],active);h.cleanup()
    def test_07_missing_file_launch_failure_create_timer_and_alloc_failure(self):
        for v in fw.VARIANTS:
            for failure in ('missing','launch','timer','alloc','create'):
                h=CatalogH(v);h.add('D:\\book.fb2',fb2());r=h.start();h.finish_scan(r)
                if failure in ('missing','launch'):
                    if failure=='missing':h.fs.pop('D:\\book.fb2')
                    else:h.launch_ok=False
                    w=h.choose(r,0);before=set(h.live);h.choose(w,0);self.assertIn('Не удалось открыть. Обновите каталог',h.lines(w));self.assertEqual(set(h.live),before)
                else:
                    if failure=='timer':h.timer_fail=True
                    elif failure=='alloc':h.fail_alloc=48 # CatModel
                    else:h.fail_create=True
                    w=h.choose(r,4);self.assertFalse(h.timers);self.assertEqual(h.model()['count'],1)
                h.cleanup()
    def test_08_skip_service_folders_long_paths_and_malformed_metadata(self):
        for v in fw.VARIANTS:
            h=CatalogH(v);h.add('D:\\Digital Editions\\BookInformations\\wrong.fb2',fb2());h.add('D:\\Digital Editions\\good.fb2',fb2('Правильная'));h.add('D:\\.hidden\\bad.fb2',fb2());h.add('D:\\'+'x'*238+'.fb2',fb2());h.add('D:\\broken.fb2',b'<FictionBook><description><title-info><book-title>')
            r=h.start();h.finish_scan(r);self.assertEqual(h.model()['count'],2);records=h.records();self.assertEqual(records[0]['title'],'Правильная');self.assertEqual(records[1]['title'],'broken.fb2');self.assertEqual(records[1]['flags'],1);h.cleanup()
    def test_09_empty_library_persists(self):
        for v in fw.VARIANTS:
            h=CatalogH(v);h.directories['D:\\']=[];r=h.start();h.finish_scan(r);self.assertEqual(h.model()['count'],0);w=h.choose(r,0);self.assertIn('Нет книг в этом разделе',h.lines(w))
            cold=CatalogH(v);cold.fs.update(h.fs);cold.start();self.assertEqual(cold.model()['count'],0);cold.cleanup();h.cleanup()
    def test_10_focus_loss_stops_scan_before_queued_timer(self):
        for v in fw.VARIANTS:
            h=CatalogH(v)
            for i in range(10):h.add(f'D:\\{i}.fb2',fb2())
            r=h.start();w=h.choose(r,4);t=next(iter(h.timers));h.tick();self.assertTrue(h.dirs)
            h.call(0x6007ebb0+(0 if v=='SYSTEM' else -28),w,1021,0,0)
            self.assertFalse(h.timers);self.assertFalse(h.dirs);self.assertIn('Обновление отменено',h.lines(w));before=len(h.opens);h.call(h.export('catalog_tick'),w,0,t);self.assertEqual(before,len(h.opens));h.cleanup()
    def test_11_stock_handoff_and_missing_module_native_fallback(self):
        for v in fw.VARIANTS:
            h=CatalogH(v);h.callbacks[h.api['catalog_original']]='stock_fixture';self.assertEqual(h.call(h.m['catalog']['entry'],WIN),77);self.assertEqual(h.stock_parent,WIN)
            r=h.start();h.choose(r,5);self.assertIn(r,h.destroyed);self.assertEqual(h.stock_parent,WIN);self.assertIsNone(h.model());h.cleanup()

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(CatalogTests);result=unittest.TextTestRunner(verbosity=2).run(suite)
    report={'passed':result.wasSuccessful(),'methods':result.testsRun,'cpu':'ARM926EJ-S','hardware_tested':False,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS},'modules':{v:fw.digest((HERE/(v+'-SLEEP.BIN')).read_bytes()) for v in fw.VARIANTS},'fixtures':['filesystem backend','OS allocator and timer scheduler','drawing','book metadata loader and book engine launch'],'native_code_executed':['GUI event dispatcher','BookInfo constructor/setters/id/destructor','BookInformations path builder','catalogue parser/scanner/sort/cache/menu']}
    (HERE/'catalog-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');raise SystemExit(not result.wasSuccessful())
