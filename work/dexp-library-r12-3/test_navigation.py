"""Catalogue navigation through actual ARM event dispatcher and key API.

No cursor assignments are used for navigation assertions. OS allocation,
filesystem, drawing and final book engine launch use CatalogH fixtures.
The original R12 is executed separately to reproduce the owner's failure.
"""
from contextlib import contextmanager
import json,struct,unittest
import base_harness,test_picker
from test_catalog import CatalogH,HERE,fw,fb2

R12=HERE.parent/'dexp-library-r12'
REPRO={}

@contextmanager
def original_r12(folder=R12):
    old_base,old_picker=base_harness.HERE,test_picker.HERE
    base_harness.HERE=test_picker.HERE=folder
    try:yield
    finally:base_harness.HERE=old_base;test_picker.HERE=old_picker

class NavH(CatalogH):
    def __init__(self,v):
        super().__init__(v)
        # Execute the firmware's actual pass-through instead of a key fixture.
        self.callbacks.pop(self.api['normalize'])
        assert self.rd(self.api['normalize'])==0xe12fff1e
    def cursor(self,w):return self.rd(self.rd(w+24)+self.m['catalog'].get('cursor_offset',0x24))
    def press(self,w,key):
        n=len(self.created);self.call('key',w,key,0)
        return self.created[-1][0] if len(self.created)>n else w
    def check_frame(self,w):
        self.fills.clear();self.lines(w);y=112+(self.cursor(w)%8)*96-14
        assert ((32,y,680,68),0) in self.fills,(self.cursor(w),self.fills)


class MediaH(NavH):
    def hook(self,u,pc,size,user):
        kind=self.callbacks.get(pc)
        if kind=='notify':
            self.notification=(self.r(0),self.r(1));self.ret(71);return
        if kind in ('utf_label','sid_label'):
            self.label=(kind,[self.rd(self.r(13)+4*i) for i in range(5)])
            self.ret(72);return
        super().hook(u,pc,size,user)
    def media(self):
        c=self.m['catalog'];self.callbacks[c['progress']]='notify'
        self.notification=None
        assert self.call(c['media'],1000,1,steps=100000000)==71
        assert self.notification==(1000,1)
    def menu(self,row):
        from base_harness import STACK
        c=self.m['catalog'];self.callbacks[c['utf']]='utf_label';self.callbacks[c['sid']]='sid_label'
        stub=0x71180000
        # save r4,lr, install row in r4 and forward the stacked draw args
        self.u.mem_write(stub,struct.pack('<6I',0xe92d4010,0xe1a04000,0xe24dd010,0xe12fff31,0xe28dd010,0xe8bd8010))
        self.u.mem_write(STACK-24,struct.pack('<4I',0xa30f,37,0x71001000,0))
        assert self.call(stub,row,c['label'])==72
        return self.label

class NavigationTests(unittest.TestCase):
    def test_01_reproduce_r12_stuck_arrows_with_working_ok(self):
        for v in fw.VARIANTS:
            with original_r12():
                h=NavH(v);r=h.start();h.press(r,0x0e);self.assertEqual(h.cursor(r),0)
                h.press(r,0x21);self.assertEqual(h.cursor(r),1)
                h.press(r,0x16);self.assertEqual(h.cursor(r),1)
                h.press(r,0x20);self.assertEqual(h.cursor(r),0)
                w=h.press(r,0x102);self.assertEqual(h.rd(w+0x28,2),0x6a51);self.assertIn('Все книги',h.lines(w))
                REPRO[v]={'rkw_sha256':fw.digest((R12/(v+'.rkw')).read_bytes()),'down_0x0e_at_0':0,'up_0x16_at_1':1,'ok_opens_all_books':True,'native_key_api':'bx lr'};h.cleanup()
    def test_02_all_row_key_families_root_boundaries_and_frame(self):
        for v in fw.VARIANTS:
            h=NavH(v);r=h.start()
            for key in (9,10,14,0x25,0x21,0x22,0x26,0x35,0x36):
                h.press(r,key);self.assertEqual(h.cursor(r),1,hex(key));h.check_frame(r)
                h.press(r,0x16);self.assertEqual(h.cursor(r),0)
            for key in (0x15,0x1d,0x16,0x19,0x1a,0x1e):
                h.press(r,0x0e);self.assertEqual(h.cursor(r),1)
                h.press(r,key);self.assertEqual(h.cursor(r),0,hex(key));h.check_frame(r)
            h.press(r,0x16);self.assertEqual(h.cursor(r),5)
            for _ in range(6):h.press(r,0x0e)
            self.assertEqual(h.cursor(r),5);h.check_frame(r)
            h.press(r,0x1000e);self.assertEqual(h.cursor(r),5);h.press(r,0xffff);self.assertEqual(h.cursor(r),5);h.cleanup()
    def test_03_update_groups_folders_and_book_open_by_arrow_presses(self):
        for v in fw.VARIANTS:
            h=NavH(v)
            for i in range(17):h.add(f'D:\\Книги\\{i:02}.fb2',fb2(f'Книга {i:02}',('Автор',),('sf',)))
            r=h.start()
            for i in range(1,5):h.press(r,0x0e);self.assertEqual(h.cursor(r),i)
            scan=h.press(r,0x102);self.assertEqual(h.rd(scan+0x28,2),0x6a57)
            while h.timers:h.tick()
            self.assertIn('Каталог обновлён',h.lines(scan));h.press(scan,6);self.assertEqual(h.model()['count'],17)
            for _ in range(4):h.press(r,0x16)
            self.assertEqual(h.cursor(r),0);books=h.press(r,0x102)
            for _ in range(9):h.press(books,0x0e)
            self.assertEqual(h.cursor(books),9);h.check_frame(books);self.assertIn('Книга 09',h.lines(books));h.press(books,0x102)
            self.assertEqual(h.launched[-1]['name'],'09.fb2');h.press(books,6)
            for index,window_id,group_id in [(1,0x6a52,0x6a55),(2,0x6a53,0x6a56)]:
                h.press(r,0x0e);self.assertEqual(h.cursor(r),index);groups=h.press(r,0x102);self.assertEqual(h.rd(groups+0x28,2),window_id)
                members=h.press(groups,0x102);self.assertEqual(h.rd(members+0x28,2),group_id);h.press(members,0x0e);self.assertEqual(h.cursor(members),1);h.check_frame(members)
                h.press(members,6);h.press(groups,6);self.assertEqual(h.cursor(r),index)
            h.press(r,0x0e);folders=h.press(r,0x102);drive=h.press(folders,0x102);folder=h.press(drive,0x102)
            self.assertIn('Книга 00',h.lines(folder));h.press(folder,0x0e);self.assertEqual(h.cursor(folder),1);h.check_frame(folder);h.cleanup()
    def test_04_r12_cache_compatibility_both_page_pairs_and_empty_lists(self):
        for v in fw.VARIANTS:
            # Build the fixture cache using the released R12 serializer.
            with original_r12():
                old=NavH(v)
                for i in range(18):old.add(f'D:\\{i:02}.fb2',fb2(f'Книга {i:02}'))
                root=old.start();old.finish_scan(root);saved=dict(old.fs);old.cleanup()
            h=NavH(v);h.fs.update(saved);r=h.start();self.assertEqual(h.model()['count'],18);self.assertEqual(h.model()['gen'],1)
            w=h.press(r,0x102)
            for key,wanted in [(0x31,8),(0x32,16),(0x32,17),(0x11,9),(0x12,1),(0x12,0),(0x11,0)]:
                h.press(w,key);self.assertEqual(h.cursor(w),wanted,hex(key));h.check_frame(w)
            h.cleanup()
            empty=NavH(v);root=empty.start();w=empty.press(root,0x102)
            for key in (0x0e,0x16,0x11,0x12,0x31,0x32):empty.press(w,key);self.assertEqual(empty.cursor(w),0)
            self.assertIn('Нет книг в этом разделе',empty.lines(w));empty.cleanup()


    def test_05_main_dispatch_history_books_history(self):
        for v in fw.VARIANTS:
            h=NavH(v);h.put_module();h.call(h.m['module_loader']);m=h.m['catalog']
            h.callbacks[h.api['catalog_original']]='stock_fixture'
            h.callbacks[h.api['app_launch']]='stock_fixture'
            for action in (0,1,0):
                h.call(m['dispatch'],0,action)
                self.assertEqual(h.stock_parent,0x08230001)
                self.assertEqual(h.rd(m['flags']+2,2),1-action)
                res=h.call(m['entry'],0x71000000)
                if action==0:
                    self.assertEqual(res,77);self.assertEqual(h.stock_parent,0x71000000)
                else:
                    self.assertIn('Библиотека R12.3',h.lines(res));h.press(res,6)
            h.cleanup()

    def test_06_paint_each_press_and_disturb_native_list_fields(self):
        for v in fw.VARIANTS:
            h=NavH(v);r=h.start()
            for key,delta in [(14,1),(22,-1),(49,1),(17,-1),(50,1),(18,-1)]:
                for i in range(1,7):
                    h.wr(h.rd(r+24)+0x24,i%2)
                    h.press(r,key);self.assertEqual(h.cursor(r),i*delta%6);h.check_frame(r)
                    self.assertFalse(any(x.startswith('Код ') for x in h.lines(r)))
            h.cleanup()

    def test_07_header_right_only_when_multipage(self):
        for v in fw.VARIANTS:
            h=NavH(v)
            for i in range(10):h.add(f'D:\\{i:02}.fb2',fb2(f'Книга {i:02}'))
            r=h.start();h.finish_scan(r);w=h.choose(r,0)
            for page in [1,2]:
                lines=h.lines(w)
                d=next(x for x in h.draws if x['text']==f'стр. {page} из 2')
                self.assertEqual((d['x']+d['width'],d['y']),(746,9))
                self.assertFalse(any(x['y']>=900 for x in h.draws))
                h.press(w,0x32)
            h.press(w,6);a=h.choose(r,1)
            self.assertFalse(any(x.startswith('стр. ') for x in h.lines(a)));h.cleanup()


    def test_08_physical_down_sequence_root_and_nested(self):
        for v in fw.VARIANTS:
            h=NavH(v)
            for i in range(11):h.add(f'D:\\p{i}\\x.fb2',fb2(f'Книга {i}',(f'Автор {i}',),(f'Жанр {i}',)))
            r=h.start()
            for i in range(1,7):
                h.press(r,34);h.press(r,32);self.assertEqual(h.cursor(r),i%6)
            h.finish_scan(r)
            for section in range(4):
                w=h.choose(r,section)
                if section==3:w=h.press(w,0x102)
                for i in range(1,11):
                    h.press(w,34);h.press(w,32);self.assertEqual(h.cursor(w),i);h.check_frame(w)
                for i in range(9,-1,-1):h.press(w,22);self.assertEqual(h.cursor(w),i)
                h.press(w,6)
                if section==3:h.press(h.created[-2][0],6)
            h.cleanup()

    def test_09_media_cold_then_live_reload_and_genres(self):
        keys=['adv_geo','antique_east','antique_european','child_sf','det_espionage','dystopian','foreign_children','abc_new',None]
        for v in fw.VARIANTS:
            h=MediaH(v);h.put_module()
            for i,k in enumerate(keys):h.add(f'D:\\{i}.fb2',fb2(str(i),('Автор',),(k,) if k else ()))
            h.media();r=h.start();self.assertEqual(h.model()['count'],9)
            w=h.choose(r,2);lines=h.lines(w)
            expected=['Антиутопия','География и путешествия','Детская фантастика','Древневосточная литература','Зарубежная детская литература','Старинная европейская литература','Шпионский детектив','abc_new']
            self.assertEqual(sorted(g for book in h.records() for g in book['genres']),sorted(expected))
            labels=[x for x in lines if x!='Жанры' and not x.startswith(('стр. ','Книг: '))]
            self.assertEqual(len(labels),8)
            for x,y in zip(labels,expected):
                self.assertTrue(x==y or (x.endswith('...') and y.startswith(x[:-3]) and len(x)>10),(x,y))
            h.press(w,0x32);self.assertIn('Без жанра',h.lines(w))
            h.add('E:\\more.fb2',fb2());h.media()
            self.assertEqual(h.model()['count'],9);h.press(w,6);h.press(r,34);self.assertEqual(h.model()['count'],10)
            self.assertEqual(h.model()['gen'],2);h.cleanup()

    def test_10_media_missing_drive_and_module(self):
        for v in fw.VARIANTS:
            h=MediaH(v);h.media();self.assertFalse(h.created)
            h.put_module();h.media();self.assertFalse(any(x.endswith('.BIN') and 'CAT' in x for x in h.fs))
            h.cleanup()

    def test_11_main_label_preserves_other_rows(self):
        for v in fw.VARIANTS:
            h=MediaH(v)
            for i in (0,1,2,3,4):
                kind,args=h.menu(i)
                if i==1:
                    self.assertEqual(kind,'utf_label');self.assertEqual(h.text(args[0]),'Библиотека')
                    self.assertEqual(args[1:],[0,37,0x71001000,0])
                else:self.assertEqual(kind,'sid_label')

    def test_12_reproduce_34_32_on_r122(self):
        for v in fw.VARIANTS:
            with original_r12(HERE.parent/'dexp-library-r12-2'):
                h=NavH(v);r=h.start();seq=[]
                for k in (34,32,34,32):
                    h.press(r,k);seq.append(h.cursor(r))
                self.assertEqual(seq,[1,0,1,0]);h.cleanup()

    def test_13_media_failed_save_keeps_previous_cache(self):
        for v in fw.VARIANTS:
            h=MediaH(v);h.put_module();h.add('D:\\first.fb2',fb2());h.media()
            h.add('D:\\second.fb2',fb2())
            for drive in 'DE':h.fail_open.add((drive+':\\.DEXP-LIBRARY\\CAT1.BIN','wb'))
            h.media();h.start();self.assertEqual(h.model()['count'],1);self.assertEqual(h.model()['gen'],1);h.cleanup()


    def test_14_entire_fb2_enumeration_and_extra_codes(self):
        src=(HERE/'catalog.c').read_text('utf8')
        keys=json.loads('['+src.split('static const char*keys[]={')[1].split('};')[0]+']')
        names=json.loads('['+src.split('static const U16*names[]={')[1].split('};')[0].replace('u"','"')+']')
        codes=(HERE/'fb2-schema-codes.txt').read_text().splitlines()
        self.assertEqual(len(set(codes)),186);self.assertEqual(len(set(keys)),224)
        self.assertEqual(set(codes)-set(keys),set());self.assertEqual(len(names),len(keys))
        self.assertTrue(all('А'<=name[0]<='я' and len(name)<64 for name in names))
        labels=dict(zip(keys,names))
        for code,title in [('literature_19','Литература XIX века'),('literature_20','Литература XX века'),('military_special','Военное дело'),('popular_business','О бизнесе популярно'),('sci_phys','Физика'),('sci_popular','Научно-популярная литература'),('prose_magic','Магический реализм'),('love_history','Исторический любовный роман'),('religion_esoterics','Эзотерика'),('foreign_prose','Зарубежная проза')]:
            self.assertEqual(labels[code],title)
        for v in fw.VARIANTS:
            h=NavH(v)
            for i,k in enumerate(keys):h.add(f'D:\\{i}.fb2',fb2(k,('Автор',),(k,)))
            r=h.start();h.finish_scan(r)
            self.assertEqual({b['title']:b['genres'][0] for b in h.records()},labels)
            h.cleanup()

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(NavigationTests))
    report={'passed':result.wasSuccessful(),'methods':result.testsRun,'cpu':'ARM926EJ-S','hardware_tested':False,'r12_stuck_cursor_reproduced':len(REPRO)==2,'legacy_reproduction':REPRO,'native_code_executed':['GUI event dispatcher','key pass-through API','compiled catalogue navigation/scanner/cache/parser','BookInfo construction'],'fixtures':['OS allocation/timers','filesystem backend','drawing','book metadata loader and final engine launch'],'new_navigation_uses_cursor_assignment':False,'r12_cache_read_by_r12_3_tested':True,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS},'modules':{v:fw.digest((HERE/(v+'-SLEEP.BIN')).read_bytes()) for v in fw.VARIANTS}}
    (HERE/'navigation-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');raise SystemExit(not result.wasSuccessful())
