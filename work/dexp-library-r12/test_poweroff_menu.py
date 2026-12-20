"""Poweroff picker routing, separate records, cancellation and root geometry."""
import json,sys,unittest
from test_picker import H,WIN,CTX,HERE,fw

class MenuVM(H):
    def hook(self,u,pc,size,user):
        # Decoder itself is executed by test_picker and test_poweroff. Here a
        # validated fixture isolates the new menu/record routing and errors.
        if pc==self.api['decode']:self.ret(self.alloc(16));return
        super().hook(u,pc,size,user)
    def off_choice(self):
        self.put_module();self.call(self.m['module_loader']);self.call(self.export('open_wallpapers'),WIN);group=self.created[-1][0];self.event(group,0x21);self.event(group,0x102);return self.created[-1][0]
    def event(self,w,k):self.call(0x6007ebb0+(0 if self.v=='SYSTEM' else -28),w,1023,k,0)

class MenuTests(unittest.TestCase):
    def test_select_from_card_records_poweroff_only(self):
        for v in fw.VARIANTS:
            h=MenuVM(v);h.native_files();h.directories['E:\\']=[('Ночь.bmp',False)];h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET']=b'S0'
            w=h.off_choice();h.event(w,0x21);h.event(w,0x102);drive=h.created[-1][0];h.press(drive,0x21);h.press(drive,0x102);folder=h.created[-1][0];h.press(folder,0x102)
            self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\POWEROFF.SET'],b'S1');self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\POWEROFF.PTH'][8:].decode('utf-16le').rstrip('\0'),'E:\\Ночь.bmp')
            self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET'],b'S0');self.assertNotIn('D:\\.DEXP-CONFIG\\SLEEP.PTH',h.fs)
            h.draws.clear();h.call(h.export('paint_choice'),w);self.assertEqual(h.draws[4]['text'],'E:\\Ночь.bmp')
            h.event(w,0x16);h.event(w,0x102);self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\POWEROFF.SET'],b'S0');self.assertEqual(len(h.loaded_windows),1)
    def test_cancel_leaves_settings_and_frees_choice(self):
        for v in fw.VARIANTS:
            h=MenuVM(v);w=h.off_choice();owned=h.rd(w+0x18);h.event(w,6)
            self.assertNotIn('D:\\.DEXP-CONFIG\\POWEROFF.SET',h.fs);self.assertNotIn(owned,h.live);self.assertEqual(len(h.loaded_windows),1)
    def test_both_extra_options_fit_and_wrap(self):
        for v in fw.VARIANTS:
            h=MenuVM(v);last=h.m['count'];h.wr(CTX+0x24,last,2);h.call('paint',WIN)
            self.assertEqual(h.draws[-1]['text'],'Кастомизация')
            self.assertLess(h.draws[-1]['y']+54,1024);h.call('key',WIN,0x21,0);self.assertEqual(h.rd(CTX+0x24,2),0)
            h.call('key',WIN,0x16,0);self.assertEqual(h.rd(CTX+0x24,2),last)

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(MenuTests))
    if result.wasSuccessful():(HERE/'poweroff-menu-verification.json').write_text(json.dumps({'methods':result.testsRun,'decoder_fixture_only':True,'native_event_dispatcher':True,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS}},indent=2),encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
