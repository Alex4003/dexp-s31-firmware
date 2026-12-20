"""R10: actual emitted ARM, CSS transactions, native counter adapters/keys.
C++ string construction, stock CSS resolver and hardware endpoints are fixtures.
"""
import sys,json,struct,unittest
from pathlib import Path
from test_backend import Backend
from test_picker import H,WIN,CTX,HERE,fw,match
from test_reading import Reader
from native_patch import target,literal,Asm
FORMATS=(3,2,7,4,1,5,11,10)
BODY=b'/* user */\np { text-align: left; text-indent: 0em; }\n'

class Style(Backend):
    def __init__(self,v):
        super().__init__(v);self.callbacks[self.api['original_css']]='stock_css';self.stock_calls=[]
    def hook(self,u,pc,size,user):
        if self.callbacks.get(pc)=='stock_css':
            a=[self.r(i) for i in range(3)];self.stock_calls.append((self.path(a[1]),a[2]));self.ctor_at(a[0],'STOCK '+str(a[2]));self.ret(a[0]);return
        super().hook(u,pc,size,user)
    def select_css(self,slot=0,path='D:\\Style.css',body=BODY):
        self.ready();self.fs[path]=body;self.directories[path[:3]]=[(path[3:],False)]
        group=self.open_styles();self.wr(self.rd(group+24)+0x24,slot,2);self.call('key',group,0x102,0);choice=self.created[-1][0]
        self.wr(self.rd(choice+24)+0x24,1,2);self.call('key',choice,0x102,0);drive=self.created[-1][0]
        if path[0]=='E':self.press(drive,0x21)
        self.press(drive,0x102);folder=self.created[-1][0];self.press(folder,0x102);return group,choice,folder
    def open_styles(self):
        self.call(self.export('open_customization'),WIN);group=self.created[-1][0];self.wr(self.rd(group+24)+0x24,2,2);self.call('key',group,0x102,0);return self.created[-1][0]
    def obj_path(self,s):
        p=self.alloc(len(s)+1);self.u.mem_write(p,s.encode()+b'\0');return p
    def stylesheet(self,format):
        dest=self.alloc(4);self.call(self.m['reading']['entries']['css'],dest,self.obj_path('C:\\FONT'),format);text=self.obj_text(dest);self.call(self.dtor,dest);return text

class Lighting(H):
    def __init__(self,v):
        super().__init__(v);self.put_module();self.call(self.m['module_loader']);self.hardware=[];raw=fw.resource_file(v+'/BASE.RKW')
        self.callbacks[self.api['original_light']]='native_light_other'
        for canon,name in ((0x60061598,'gpio'),(0x60061594,'gpio'),(0x6009ade0,'brightness'),(0x6009adc0,'gpio')):self.callbacks[match(raw,v,canon,16)]=name
        creator=match(raw,v,0x600254ac,16);prototype=literal(raw,creator+0x4c);table=self.rd(prototype+4);key=next(self.rd(table+i*16+12) for i in range(8) if self.rd(table+i*16+4)==1023);self.native_key=key;self.prefptr=literal(raw,key+0x14);self.prefs=self.alloc(256);self.wr(self.prefptr,self.prefs);self.wr(WIN+0x28,0x2785,2)
        self.wr(WIN+0x14,prototype);self.wr(self.api['light_on'],1);self.wr(self.api['options_state']+2,2,2)
    def hook(self,u,pc,size,user):
        name=self.callbacks.get(pc)
        if name in ('gpio','brightness'):self.hardware.append((name,self.r(0),self.r(1)));self.ret(0);return
        if name=='native_light_other':self.ret(73);return
        super().hook(u,pc,size,user)

class R10Tests(unittest.TestCase):
    def test_eight_actual_firmware_css_files_can_be_selected(self):
        directory=HERE.parent.parent/'FW_L31&amp;amp;S31_xcd_v21.06.02/firmware/FONT'
        for v in fw.VARIANTS:
            h=Style(v)
            for slot,name in enumerate(('rtf','txt','chm','epub','fb2','htm','mobi','pdb')):
                content=(directory/(name+'.CSS')).read_bytes();group,w,folder=h.select_css(slot,'D:\\'+name+'.css',content);self.assertIn(folder,h.destroyed);self.assertEqual(h.stylesheet(FORMATS[slot]),content.decode('utf-8-sig'))
    def test_css_format_numbers_match_actual_native_format_names(self):
        for v in fw.VARIANTS:
            h=H(v);entry=match(fw.resource_file(v+'/BASE.RKW'),v,0x60243f00,16)
            for value,name in ((1,'FictionBook (FB2)'),(2,'Plain text (TXT)'),(3,'Rich text (RTF)'),(4,'EPUB'),(5,'HTML'),(7,'CHM')):self.assertEqual(h.text(h.call(entry,value)),name)
    def test_customization_hierarchy_and_root_wrap_both_variants(self):
        for v in fw.VARIANTS:
            h=H(v);h.put_module();h.wr(CTX+0x24,h.m['count'],2);h.call('key',WIN,0x102,0);root=h.created[-1][0]
            self.assertEqual(h.rd(root+0x28,2),0x6a2a);h.draws.clear();h.call('paint',root);self.assertEqual([x['text'] for x in h.draws],['Кастомизация','Обои','Шрифты','CSS','Текст интерфейса','Текст чтения'])
            for i,wid in enumerate((0x6a23,0x6a24,0x6a2b)):
                h.wr(h.rd(root+24)+0x24,i,2);h.call('key',root,0x102,0);w=h.created[-1][0];self.assertEqual(h.rd(w+0x28,2),wid);h.call('key',w,6,0)
            h.wr(h.rd(root+24)+0x24,4,2);h.call('key',root,0x21,0);self.assertEqual(h.rd(h.rd(root+24)+0x24,2),0)
            h.call('key',root,0x16,0);self.assertEqual(h.rd(h.rd(root+24)+0x24,2),4)
            h.call('key',root,6,0);self.assertFalse(h.loaded_windows)
            h.wr(CTX+0x24,h.m['count'],2);h.call('key',WIN,0x21,0);self.assertEqual(h.rd(CTX+0x24,2),0);h.call('key',WIN,0x16,0);self.assertEqual(h.rd(CTX+0x24,2),h.m['count'])
    def test_all_eight_css_bindings_persist_native_files_and_string_copy(self):
        for v in fw.VARIANTS:
            h=Style(v);h.native_files();h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET']=b'S0'
            for slot,fmt in enumerate(FORMATS):
                content=BODY+b'/* '+str(slot).encode()+b' */';path=('D' if slot%2==0 else 'E')+':\\Style'+str(slot)+'.CSS';group,w,folder=h.select_css(slot,path,content)
                self.assertIn(folder,h.destroyed);self.assertEqual(h.stylesheet(fmt),content.decode());self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\CSS'+str(slot)+'.CFG'][8:].split(b'\0\0')[0][:2],path[:1].encode('utf-16le'))
                self.assertEqual(h.fs[path],content)
            self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET'],b'S0');self.assertEqual(h.init_calls,0)
            cold=Style(v);cold.fs.update(h.fs);cold.ready()
            for slot,fmt in enumerate(FORMATS):self.assertIn('/* '+str(slot)+' */',cold.stylesheet(fmt))
    def test_css_missing_corrupt_default_and_no_boot_configuration(self):
        for v in fw.VARIANTS:
            h=Style(v);self.assertEqual(h.stylesheet(1),'STOCK 1');self.assertFalse(h.opens)
            group,w,folder=h.select_css(4);saved=dict(h.fs)
            for content in (None,b'bad',b'p { broken',b'p {x:"unterminated}',b'p {x:"\xff"}'):
                h.fs.update(saved)
                if content is None:h.fs.pop('D:\\Style.css')
                else:h.fs['D:\\Style.css']=content
                self.assertEqual(h.stylesheet(1),'STOCK 1')
            h.fs.update(saved);self.assertEqual(h.stylesheet(0),'STOCK 0');h.wr(h.rd(w+24)+0x24,0,2);h.call('key',w,0x102,0);self.assertEqual(h.stylesheet(1),'STOCK 1')
            for bad in (b'bad',saved['D:\\.DEXP-CONFIG\\CSS4.CFG'][:-1]+b'!'):
                cold=Style(v);cold.fs.update(saved);cold.fs['D:\\.DEXP-CONFIG\\CSS4.CFG']=bad;cold.ready();self.assertEqual(cold.stylesheet(1),'STOCK 1')
    def test_css_bad_selection_and_write_failure_leave_previous_setting(self):
        for v in fw.VARIANTS:
            h=Style(v);h.select_css(4);old=h.fs['D:\\.DEXP-CONFIG\\CSS4.CFG']
            for content in (b'BM\0\0',b'p {',b'p {}\0',bytes(131073),b'\xffp {}'):
                group,w,folder=h.select_css(4,'D:\\Bad.css',content);self.assertNotIn(folder,h.destroyed);self.assertIn('Не удалось применить',h.lines(folder));self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\CSS4.CFG'],old)
            h.fail_open.add(('D:\\.DEXP-CONFIG\\CSS4.CFG','wb'));group,w,folder=h.select_css(4,'D:\\Other.css',b'p { margin: 0; }');self.assertNotIn(folder,h.destroyed);self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\CSS4.CFG'],old);self.assertEqual(h.stylesheet(1),BODY.decode())
    def test_css_utf8_bom_comments_quotes_and_extension_filter(self):
        for v in fw.VARIANTS:
            h=Style(v);content='/* ё */ p { content: "} /*"; }'.encode();h.select_css(1,body=b'\xef\xbb\xbf'+content);self.assertEqual(h.stylesheet(2),content.decode())
            g=h.open_styles();h.call('key',g,0x102,0);w=h.created[-1][0];h.wr(h.rd(w+24)+0x24,1,2);h.directories['D:\\']=[('Styles',True),('yes.CsS',False),('bad.TTF',False),('bad.bmp',False)];h.call('key',w,0x102,0);h.press(h.created[-1][0],0x102);lines=h.lines(h.created[-1][0]);self.assertIn('Выбор CSS',lines);self.assertIn('yes.CsS',lines);self.assertIn('[Styles]',lines);self.assertNotIn('bad.TTF',lines)
    def test_list_counter_adapters_format_hide_single_and_preserve_book(self):
        for v in fw.VARIANTS:
            h=H(v);h.put_module();h.call(h.m['module_loader']);raw=(HERE/(v+'.rkw')).read_bytes();out=h.alloc(100)
            for item in h.m['list_pages']:
                self.assertEqual(h.rd(item['argument']),0xe1a01000|item['window_register'])
                fn=target(raw,item['call'])
                for current,total,expected in ((1,1,None),(0,0,None),(1,10,'стр. 1 из 10'),(10,10,'стр. 10 из 10'),(125,99999,'стр. 125 из 99999'),(123456,999999,'стр. 123456 из 999999')):
                    h.draws.clear();h.call(fn,out,WIN,current,total);self.assertEqual(h.rd(out,1),0)
                    if expected:self.assertEqual(h.draws[-1]['text'],expected);self.assertEqual(h.draws[-1]['color'][1],255);self.assertEqual(h.draws[-1]['y'],(36-h.draws[-1]['font'])//2);self.assertGreater(h.draws[-1]['x'],350)
                    else:self.assertFalse(h.draws)
            # Reader page/time and battery code stay byte-for-byte R9.7.
            oldm=json.loads((HERE.parent/'dexp-paratype-r9-7'/(v+'.json')).read_text());old=(HERE.parent/'dexp-paratype-r9-7'/(v+'.rkw')).read_bytes()
            native=fw.resource_file(v+'/BASE.RKW');start=match(native,v,0x600e9204,16);end=start+(0x600e9780-0x600e9204);self.assertEqual(raw[start-fw.BIAS:end-fw.BIAS],old[start-fw.BIAS:end-fw.BIAS])
    def test_search_pagination_computed_without_footer(self):
        for v in fw.VARIANTS:
            h=H(v);h.put_module();h.call(h.m['module_loader']);h.callbacks[h.api['original_search']]='oldpaint';h.wr(CTX+0x34,10)
            for count,sel,text in ((0,0,None),(1,0,None),(10,9,None),(11,10,'стр. 2 из 2'),(99,80,'стр. 9 из 10')):
                h.wr(CTX+0x2c,count);h.wr(CTX+0x24,sel,2);h.draws.clear();h.call(h.m['reading']['entries']['search'],WIN)
                if text:self.assertEqual(h.draws[-1]['text'],text)
                else:self.assertFalse(h.draws)
    def test_brightness_layout_and_original_hardware_keys(self):
        for v in fw.VARIANTS:
            h=Lighting(v);h.draws.clear();h.call('paint',WIN);self.assertEqual(h.draws[0]['text'],'Яркость');self.assertEqual(len([x for x in h.draws if str(x['text']).startswith('Уровень')]),5);self.assertFalse(h.bitmaps);self.assertTrue(all(x['y']+x['font']<1024 for x in h.draws))
            self.assertEqual(h.rd(WIN+0x20,2),0);self.assertEqual(h.rd(WIN+0x24,2),758)
            for _ in range(7):h.call(h.native_key,WIN,0x22,0);self.assertLess(h.rd(h.api['options_state']+2,2),5)
            self.assertTrue(any(x[0]=='brightness' for x in h.hardware));level=h.rd(h.api['options_state']+2,2);self.assertEqual(h.rd(h.prefs+0x40,2),h.rd(literal(fw.resource_file(v+'/BASE.RKW'),h.native_key+0x10)+level*2,2))
            h.call(h.native_key,WIN,0x102,0);self.assertIn(WIN,h.closed)
            h.wr(WIN+0x28,0x9999,2);self.assertEqual(h.call(h.m['reading']['entries']['light'],WIN),73)
    def test_wallpaper_requirements_and_removed_footer(self):
        for v in fw.VARIANTS:
            h=Reader(v)
            for fn in ('open_sleep_choice','open_poweroff_choice'):
                h.ready();h.call(h.export(fn),WIN);w=h.created[-1][0];h.draws.clear();h.call('paint',w);texts=[x['text'] for x in h.draws];self.assertIn('BMP, 8 бит (256 цветов)',texts);self.assertIn('758 x 1024 пикселя',texts);self.assertIn('Без сжатия (BI_RGB)',texts)
            w=h.face_menu();h.draws.clear();h.call('paint',w);self.assertFalse(any('После открытия' in str(x['text']) for x in h.draws))

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(R10Tests))
    if result.wasSuccessful():(HERE/'r10-verification.json').write_text(json.dumps({'methods':result.testsRun,'cpu':'ARM926EJ-S','css_formats':list(FORMATS),'native_file_wrappers':True,'native_brightness_key_handler':True,'cpp_and_css_default_and_hardware_fixtures':True,'hardware_tested':False,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS}},indent=2),encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
