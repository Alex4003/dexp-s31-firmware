"""Reading font configuration, native descriptors/path copy, menu and rollback."""
import json,struct,sys,unittest
from pathlib import Path
from test_fonts import UI,FONT,STOCK
from test_picker import HERE,fw,WIN,CTX,REGS,match
from native_patch import Asm,target

class Reader(UI):
    def __init__(self,v,preview=False):
        super().__init__(v)
        # Binding tests deliberately exercise the harmless out-of-memory
        # preview path; dedicated Paratype tests enable full pixel generation.
        if not preview:self.fail_alloc=650*64
    def ready(self):self.boot_module();self.call(self.export('ui_ready'))
    def reading_menu(self):
        self.ready();self.call(self.export('open_fonts'),WIN);fonts=self.created[-1][0];self.call('key',fonts,0x21,0);self.call('key',fonts,0x102,0);return self.created[-1][0]
    def face_menu(self,slot=0,face=0):
        root=self.reading_menu()
        for _ in range(slot):self.call('key',root,0x21,0)
        self.call('key',root,0x102,0);w=self.created[-1][0]
        for _ in range(face):self.call('key',w,0x21,0)
        self.call('key',w,0x102,0);return self.created[-1][0]
    def select_file(self,slot=0,face=0,path='D:\\Menu.ttf',font=FONT):
        self.fs[path]=font;drive=path[0];self.directories[drive+':\\']=[(path[3:],False)]
        w=self.face_menu(slot,face);self.wr(self.rd(w+0x18)+0x24,2 if face else 1,2);self.call('key',w,0x102,0);d=self.created[-1][0]
        if drive=='E':self.press(d,0x21)
        self.press(d,0x102);folder=self.created[-1][0];self.press(folder,0x102);return w,folder
    def strings(self,d):return [self.path(self.rd(d+i*4)) for i in range(5)]
    def sources(self,d):return [s.split('|DXR')[0] for s in self.strings(d)]
    def descriptor(self,slot):return self.call(self.m['reading']['entries']['descriptor'],slot)
    def free_descriptor(self,d):self.call(match(fw.resource_file(self.v+'/BASE.RKW'),self.v,0x60158b6c,16),d)
    def obj(self,text):
        s=text.encode('ascii')+b'\0';p=self.alloc(len(s));self.u.mem_write(p,s);head=self.alloc(16);self.wr(head,len(s));self.wr(head+4,len(s)-1);self.wr(head+8,1);self.wr(head+12,p);obj=self.alloc(4);self.wr(obj,head);return obj
    def call_stack(self,entry,args):
        stub=0x71180000;a=Asm();a.push(0x4010);a.sub(13,13,24)
        for i,value in enumerate(args):
            if i<4:a.l(i,value)
            else:a.l(12,value);a.store(12,13,4*(i-4))
        a.l(12,entry);a.e(0xe12fff3c);a.add(13,13,24);a.pop(0x8010);self.u.mem_write(stub,a.build(stub));return self.call(stub)

class ReadingTests(unittest.TestCase):
    def test_six_slots_native_descriptor_default_and_boot(self):
        for v in fw.VARIANTS:
            h=Reader(v)
            for slot in range(8):
                d=h.descriptor(slot)
                if slot<7:self.assertEqual(h.strings(d)[0],'C:\\FONT');h.free_descriptor(d)
                else:self.assertEqual(h.strings(d)[1:],['']*4);h.free_descriptor(d)
            self.assertFalse(h.opens);h.ready();self.assertEqual(h.init_calls,0)
            for slot in range(6):
                d=h.descriptor(slot);self.assertEqual(h.strings(d)[1],h.path(h.api['reading_table']+slot*128));h.free_descriptor(d)
    def test_regular_ttf_all_styles_independent_and_cold(self):
        for v in fw.VARIANTS:
            h=Reader(v);h.native_files();h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET']=b'S1';h.fs['D:\\.DEXP-CONFIG\\POWEROFF.SET']=b'S1';h.fs['D:\\.DEXP-CONFIG\\UIFONT.SET']=b'S0'
            w,folder=h.select_file(path='E:\\Menu.ttf');self.assertIn(folder,h.destroyed);self.assertEqual(h.init_calls,0)
            cfg=h.fs['D:\\.DEXP-CONFIG\\READ0.CFG'];self.assertEqual(len(cfg),1088);self.assertEqual(struct.unpack_from('<4I',cfg,12),(1,2,2,2));self.assertEqual(cfg[28:124].decode('utf-16le').rstrip('\0'),'Arial')
            d=h.descriptor(0);self.assertEqual(h.sources(d),['C:\\FONT']+['E:\\Menu.ttf']*4);self.assertEqual(len(set(h.strings(d)[1:])),4);h.free_descriptor(d)
            cold=Reader(v);cold.native_files();cold.fs.update(h.fs);cold.ready();d=cold.descriptor(0);self.assertEqual(cold.sources(d)[1:],['E:\\Menu.ttf']*4);cold.free_descriptor(d)
            for p,b in (('D:\\.DEXP-CONFIG\\SLEEP.SET',b'S1'),('D:\\.DEXP-CONFIG\\POWEROFF.SET',b'S1'),('D:\\.DEXP-CONFIG\\UIFONT.SET',b'S0')):self.assertEqual(h.fs[p],b)
    def test_four_files_modes_and_manual_style_family_assignment(self):
        bold=Path('C:/Windows/Fonts/arialbd.ttf').read_bytes();other=Path('C:/Windows/Fonts/cour.ttf').read_bytes()
        for v in fw.VARIANTS:
            h=Reader(v);h.select_file();h.select_file(face=1,path='D:\\Bold.ttf',font=bold);d=h.descriptor(0);self.assertEqual(h.sources(d)[1:],['D:\\Menu.ttf','D:\\Bold.ttf','D:\\Menu.ttf','D:\\Menu.ttf']);h.free_descriptor(d)
            h.select_file(face=2,path='D:\\Italic.ttf',font=Path('C:/Windows/Fonts/ariali.ttf').read_bytes());h.select_file(face=3,path='D:\\BoldItalic.ttf',font=Path('C:/Windows/Fonts/arialbi.ttf').read_bytes());d=h.descriptor(0);self.assertEqual(h.sources(d)[1:],['D:\\Menu.ttf','D:\\Bold.ttf','D:\\Italic.ttf','D:\\BoldItalic.ttf']);h.free_descriptor(d)
            w,folder=h.select_file(face=1,path='D:\\Manual.ttf',font=FONT);self.assertIn(folder,h.destroyed);w,folder=h.select_file(face=2,path='D:\\Courier.ttf',font=other);self.assertIn(folder,h.destroyed)
            # Native stock italic may be requested explicitly; other fields survive.
            w=h.face_menu(face=2);h.wr(h.rd(w+0x18)+0x24,0,2);h.call('key',w,0x102,0);d=h.descriptor(0);self.assertEqual(h.sources(d)[3],'C:\\FONT\\ariali.ttf');h.free_descriptor(d)
    def test_all_slots_paths_reset_and_reread(self):
        for v in fw.VARIANTS:
            h=Reader(v)
            for slot in range(6):
                h.select_file(slot=slot,path='D:\\F'+str(slot)+'.ttf');d=h.descriptor(slot);self.assertEqual(h.sources(d)[1:],[f'D:\\F{slot}.ttf']*4);h.free_descriptor(d)
            root=h.reading_menu();h.wr(h.rd(root+0x18)+0x24,6,2);h.call('key',root,0x102,0);h.draws.clear();h.call('paint',root);self.assertIn('Файлы перечитаны',[x['text'] for x in h.draws])
            h.wr(h.rd(root+0x18)+0x24,7,2);h.call('key',root,0x102,0)
            for slot in range(6):d=h.descriptor(slot);self.assertNotIn('D:\\F',str(h.strings(d)));h.free_descriptor(d)
    def test_missing_bad_font_or_bad_record_keeps_stock(self):
        for v in fw.VARIANTS:
            h=Reader(v);h.select_file();saved=dict(h.fs)
            for content in (None,b'bad'):
                h.fs.update(saved)
                if content is None:h.fs.pop('D:\\Menu.ttf')
                else:h.fs['D:\\Menu.ttf']=content
                d=h.descriptor(0);self.assertEqual(h.strings(d)[1],'arial.ttf');h.free_descriptor(d)
            for corrupt in (b'bad',saved['D:\\.DEXP-CONFIG\\READ0.CFG'][:100],saved['D:\\.DEXP-CONFIG\\READ0.CFG'][:-1]+b'!'):
                cold=Reader(v);cold.fs.update(saved);cold.fs['D:\\.DEXP-CONFIG\\READ0.CFG']=corrupt;cold.ready();d=cold.descriptor(0);self.assertEqual(cold.strings(d)[1],'arial.ttf');cold.free_descriptor(d)
    def test_write_failure_previous_paths_preserved(self):
        for v in fw.VARIANTS:
            for dest in ('NEW','CFG'):
                h=Reader(v);h.select_file();old=h.fs['D:\\.DEXP-CONFIG\\READ0.CFG'];h.fail_open.add(('D:\\.DEXP-CONFIG\\READ0.'+dest,'wb'));w,folder=h.select_file(path='D:\\Next.ttf');self.assertNotIn(folder,h.destroyed);self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\READ0.CFG'],old)
                d=h.descriptor(0);self.assertEqual(h.sources(d)[1],'D:\\Menu.ttf');h.free_descriptor(d)
    def test_absolute_cpp_path_and_both_callers_use_same_helper(self):
        for v in fw.VARIANTS:
            h=Reader(v);h.ready();manager=h.alloc(64)
            for file in ('D:\\Fonts\\Menu.ttf','E:/Fonts/Menu.ttf'):
                obj=h.obj(file);dest=h.alloc(4);head=h.rd(obj);h.call(h.m['reading']['entries']['join'],dest,manager,obj);self.assertEqual(h.rd(dest),head);self.assertEqual(h.rd(head+8),2)
            # Both registration and family-query call the single patched entry.
            original=fw.resource_file(v+'/BASE.RKW');join=h.m['reading']['entries']['join'];calls=[]
            for canon in (0x602c9af8,0x602c9e98):
                entry=match(original,v,canon-8,20)+8;self.assertEqual(target(original,entry),join);calls.append(entry)
            self.assertEqual(len(calls),2)
    def test_native_labels_only_reading_menu_and_repeat_selection(self):
        for v in fw.VARIANTS:
            h=Reader(v);h.select_file(font=Path('C:/Windows/Fonts/times.ttf').read_bytes());d=h.descriptor(0);h.free_descriptor(d);color=h.alloc(8);h.u.mem_write(color,bytes([255,0,0xe3,0,255,255,8,0]));sid=h.rd(h.api['reading_sids'],2)
            for wid,expected_kind in ((0x321a,'utf_draw'),(0x9999,'sid_draw')):
                h.wr(WIN+0x28,wid,2);h.draws.clear();h.call_stack(h.m['reading']['entries']['label'],[WIN,sid,80,112,0,0,22,color,580]);self.assertEqual(h.draws[-1]['kind'],expected_kind)
                if wid==0x321a:self.assertEqual(h.draws[-1]['text'],'Times New Roman')
            # The native equal-slot early exit is removed; all following native
            # branches and state updates remain original.
            self.assertEqual(h.rd(h.m['reading']['same_slot']),0xe1a00000)
    def test_regular_default_and_cancel_free_context(self):
        for v in fw.VARIANTS:
            h=Reader(v);h.select_file();w=h.face_menu();h.wr(h.rd(w+0x18)+0x24,0,2);h.call('key',w,0x102,0);d=h.descriptor(0);self.assertEqual(h.strings(d)[1],'arial.ttf');h.free_descriptor(d)
            w=h.face_menu();owned=h.rd(w+0x18);h.call('key',w,6,0);self.assertNotIn(owned,h.live)

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ReadingTests))
    if result.wasSuccessful():(HERE/'reading-verification.json').write_text(json.dumps({'methods':result.testsRun,'cpu':'ARM926EJ-S','native_descriptor_constructor_and_free':True,'native_cpp_copy':True,'native_file_wrappers':True,'freetype_face_parser_fixture':True,'physical_device_tested':False,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS}},indent=2),encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
