"""Acceptance checks executing the compiled ARM code for both variants."""
import unittest,random,struct,json
from pathlib import Path
from runtime_harness import Harness,BASE,STACK,STOP,HERE

META='[meta]\nversion=1\nreading_revision=7\n'
CONFIG=META+'[screens]\nsleep=Screens/forest.bmp\npoweroff=Screens/off.bmp\n[ui]\nfile=Fonts/UI/Menu.ttf\n[reading.0]\nenabled=1\nlabel=Мой шрифт\nregular=Fonts/Reading/My/Regular.ttf\nbold_mode=2\nitalic_mode=0\nbold_italic=Fonts/Reading/My/BoldItalic.ttf\n'
FONT=Path('C:/Windows/Fonts/arial.ttf').read_bytes()

class RuntimeChecks(unittest.TestCase):
    variant='SYSTEM'
    def setUp(self):self.h=Harness(self.variant)
    def test_roundtrip(self):
        h=self.h;p,ok=h.cfg(CONFIG);self.assertEqual(ok,1);out=h.config_bytes(p);q,ok=h.cfg(out);self.assertEqual(ok,1);self.assertEqual(h.config_bytes(q),out);self.assertIn('label=Мой шрифт'.encode(),out);self.assertIn(b'bold_mode=2',out)
        for revision in (1,9,10,99,100,4294967295):
            p,ok=h.cfg('[meta]\nversion=1\nreading_revision='+str(revision));self.assertEqual(ok,1);self.assertIn(('reading_revision='+str(revision)+'\n').encode(),h.config_bytes(p))
    def test_invalid_config(self):
        h=self.h
        bad=['','[meta]\nversion=2',META+'version=1',META+'[reading.0]\nenabled=1',META+'[reading.0]\nregular_mode=2',META+'[ui]\nfile=C:/font.ttf',META+'[screens]\nsleep=Screens/../off.bmp',META+'[ui]\nfile=Fonts/UI/тест.ttf',META+'[screens]\nsleep=Screens/a//b.bmp',META+'[ui]\nfile=Fonts/UI/name. ',META+'[meta]\nreading_revision=4294967296',META+'[reading.1]\nlabel='+('я'*49),META+'[reading.1]\nlabel=x\x00y',META+'[ui]\nfile=Fonts/UI/'+('x'*200)]
        for text in bad:
            with self.subTest(text=text[:80]):self.assertEqual(h.cfg(text)[1],0)
        for b in (b'\xc0\xaf',b'\xe0\x80\xaf',b'\xed\xa0\x80',b'\xf0\x90\x80\x80',b'\xd0'):
            self.assertEqual(h.cfg(META.encode()+b'[reading.0]\nlabel='+b)[1],0)
        self.assertEqual(h.cfg('\ufeff'+META.replace('\n','\r\n'))[1],1)
        self.assertEqual(h.cfg(META+'[reading.6]\nenabled=1\nlabel=Ignored')[1],1)
    def test_fuzz_parser_bounds(self):
        h=self.h;r=random.Random(631)
        for _ in range(150):
            data=bytearray(CONFIG.encode());at=r.randrange(len(data));data[at:at+r.randrange(1,8)]=r.randbytes(r.randrange(1,8));h.cfg(bytes(data))
    def test_save_reload_and_partial_io(self):
        h=self.h;p,ok=h.cfg(CONFIG);self.assertTrue(ok);h.read_chunk=23;h.write_chunk=17
        self.assertEqual(h.call('save',p),1);first=h.fs['D:\\CUSTOMIZATION.INI'];self.assertEqual(h.call('reload'),1);self.assertFalse(h.handles)
        q,ok=h.cfg(META);self.assertTrue(ok);self.assertEqual(h.call('save',q),1);self.assertEqual(h.fs['D:\\CUSTOMIZATION.BAK'],first)
        h.put('D:/customization.ini',b'BROKEN');self.assertEqual(h.call('reload'),1);self.assertEqual(h.config_bytes(h.state()),first)
    def test_failed_write_preserves_previous(self):
        h=self.h;p,_=h.cfg(META);self.assertEqual(h.call('save',p),1);first=h.fs['D:\\CUSTOMIZATION.INI'];q,_=h.cfg(CONFIG)
        h.write_chunk=0;self.assertEqual(h.call('save',q),0);self.assertEqual(h.fs['D:\\CUSTOMIZATION.INI'],first)
        h.write_chunk=111;h.corrupt_write=True;self.assertEqual(h.call('save',q),0);self.assertEqual(h.fs['D:\\CUSTOMIZATION.INI'],first)
        h.corrupt_write=False;h.fail_rename.add(('D:\\CUSTOMIZATION.TMP','D:\\CUSTOMIZATION.INI'));self.assertEqual(h.call('save',q),0);self.assertEqual(h.fs['D:\\CUSTOMIZATION.INI'],first);self.assertFalse(h.handles)
    def test_recovery_backup_survives_failed_repair(self):
        h=self.h;h.put('D:/customization.ini',b'broken');h.put('D:/customization.bak',CONFIG.encode());h.call('reload');p,_=h.cfg(META);h.fail_rename.add(('D:\\CUSTOMIZATION.TMP','D:\\CUSTOMIZATION.INI'));self.assertEqual(h.call('save',p),0);self.assertEqual(h.fs['D:\\CUSTOMIZATION.BAK'],CONFIG.encode());self.assertEqual(h.call('reload'),1)
    def test_primary_read_failure_is_not_corruption(self):
        h=self.h;p,_=h.cfg(META);self.assertEqual(h.call('save',p),1);old=h.fs['D:\\CUSTOMIZATION.INI'];q,_=h.cfg(CONFIG);opens=[0]
        def guarded_open():
            if h.path(h.r(0))=='D:\\CUSTOMIZATION.INI':
                opens[0]+=1
                if opens[0]==2:h.ret(0);return
            h.native(2)
        h.stubs[h.api[2]]=guarded_open;self.assertEqual(h.call('save',q),0);self.assertEqual(h.fs['D:\\CUSTOMIZATION.INI'],old);h.stubs[h.api[2]]=lambda:h.native(2)
        for invalid in (b'',b'?'*9000):h.put('D:/customization.ini',invalid);self.assertEqual(h.call('save',q),1)
    def test_drive_detection(self):
        h=self.h;h.put('E:/customization.ini',CONFIG.encode());self.assertEqual(h.call('reload'),1);s=h.state();self.assertEqual(h.rd(s+5888+20,1),ord('E'))
        dst=h.alloc(200);h.call('absolute',dst,h.string('Screens/off.bmp'));self.assertEqual(h.cstr(dst),'E:\\Screens\\off.bmp')
    def test_native_font_validation_and_ui_fallback(self):
        h=self.h;h.put('D:/Fonts/UI/Menu.ttf',FONT);p=h.string('Fonts/UI/Menu.ttf')
        h.state();h.wr(h.api[32],77);h.wr(h.api[33],88);n=len(h.live);self.assertEqual(h.call('validate_font',p,1),1);self.assertEqual(len(h.live),n);self.assertEqual((h.rd(h.api[32]),h.rd(h.api[33])),(77,88))
        h.native_font_fail.add('D:\\FONTS\\UI\\MENU.TTF');self.assertEqual(h.call('validate_font',p,1),0)
        h.native_font_fail.clear();h.font_context_fail=True;self.assertEqual(h.call('validate_font',p,1),0);self.assertEqual((h.rd(h.api[32]),h.rd(h.api[33])),(77,88));h.font_context_fail=False
        h.put('D:/customization.ini',CONFIG.encode());h.call('reload');ctx=h.alloc(0x3884);stock=h.api[38];h.put(h.cstr(stock),FONT)
        h.native_font_fail.add('D:\\FONTS\\UI\\MENU.TTF');h.calls.clear();self.assertEqual(h.call('ui_load',ctx,stock),0);loads=[h.path(a[1]) for i,a in h.calls if i==24];self.assertEqual(loads[-1],h.cstr(stock).upper())
        h.put('D:/Fonts/UI/Menu.ttf',b'OTTO'+bytes(100));self.assertEqual(h.call('validate_font',p,1),0)
    def test_reading_slots_and_revision(self):
        h=self.h;h.put('D:/customization.ini',CONFIG.encode());h.put('D:/Fonts/Reading/My/Regular.ttf',FONT);h.put('D:/Fonts/Reading/My/BoldItalic.ttf',FONT);h.call('reload')
        self.assertEqual(h.call('font_refresh_needed'),1);h.call('reading_descriptor',0);desc=h.descriptors[-1];self.assertEqual(desc[1],desc[2]);self.assertEqual(desc[3].upper(),'ARIALI.TTF');self.assertTrue(desc[4].endswith('BoldItalic.ttf'));self.assertEqual(h.call('font_refresh_needed'),0)
        for slot in range(1,8):h.call('reading_descriptor',slot);self.assertEqual(h.descriptors[-1],('stock',slot))
        del h.fs['D:\\FONTS\\READING\\MY\\REGULAR.TTF'];h.call('reading_descriptor',0);self.assertEqual(h.descriptors[-1],('stock',0))
    def test_two_branches_and_cursor(self):
        h=self.h
        for kind,names in ((1,['Шрифт интерфейса','Шрифты чтения']),(2,['Экран сна','Экран выключения'])):
            w=h.menu(kind);lines=[x[0] for x in h.paint(w)];self.assertTrue(all(x in lines for x in names));self.assertEqual(sum(x.startswith('BMP:0xb54b') for x in lines),1)
            m=h.windows[w];h.key(w,0x22);self.assertEqual(h.rd(m+4),1);h.key(w,0x102);child=h.last_window;self.assertNotEqual(child,w);h.key(child,6);self.assertEqual(h.rd(m+4),1);h.key(w,6)
        self.assertFalse(h.windows)
    def test_options_nine_ten_rows(self):
        h=self.h;w=0x71100000;h.wr(w+0x28,0x2781,2)
        total=h.api[40]+2;h.call('options_paint',w)
        for _ in range(total-2):h.call('options_key',w,0x22,0)
        h.call('options_key',w,0x102,0);self.assertEqual(h.rd(h.windows[h.last_window]),1)
        h.key(h.last_window,6);h.call('options_key',w,0x22,0);h.draws.clear();h.call('options_paint',w);self.assertTrue(any(x[0]=='Заставки' for x in h.draws));h.call('options_key',w,0x102,0);self.assertEqual(h.rd(h.windows[h.last_window]),2)
    def test_picker_nested_filter_pages_and_cancel(self):
        h=self.h;h.directories['D:\\FONTS\\UI\\']=[('Family',True),('bad.png',False),('шрифт.ttf',False)]+[(f'font{i:02}.ttf',False) for i in range(20)];h.directories['D:\\FONTS\\UI\\FAMILY\\']=[]
        w=h.menu(1);h.key(w,0x102);pick=h.last_window;m=h.windows[pick];lines=[x[0] for x in h.paint(pick)];self.assertIn('[Папка] Family',lines);self.assertNotIn('bad.png',lines);self.assertFalse(any('шрифт.ttf'==x for x in lines))
        h.key(pick,0x22);h.key(pick,0x22);h.key(pick,0x102);self.assertTrue(any(x[0]=='Папка пуста или недоступна' for x in h.paint(pick)));h.key(pick,6);self.assertEqual(h.rd(m+4),2);h.key(pick,0x32);self.assertEqual(h.rd(m+4),10);h.key(pick,6);h.key(w,6);self.assertFalse(h.handles);self.assertFalse(h.dirs)
    def test_native_event_dispatch(self):
        h=self.h;w=h.menu(1);m=h.windows[w];h.wr(w+0x18,0);shift=0 if h.variant=='SYSTEM' else -28
        # Execute vendor event routing and trampoline, not a Python callback.
        h.stubs[0x6006b0a0+shift]=lambda:h.ret(0)
        h.call(0x6007ebb0+shift,w,1,m,0);self.assertEqual(h.rd(w+0x18),m)
        h.call(0x6007ebb0+shift,w,1023,0x22,0);self.assertEqual(h.rd(m+4),1)
        h.draws.clear();h.call(0x6007ebb0+shift,w,1003,0,0);self.assertTrue(any(x[0]=='Шрифты' for x in h.draws))
        h.call(0x6007ebb0+shift,w,2,0,0);self.assertEqual(h.rd(w+0x18),0);self.assertNotIn(m,h.live)
    def test_bootstrap_trusted_payload_and_fallback(self):
        for bad in (False,True,'missing','alloc'):
            with self.subTest(bad=bad):
                h=Harness(self.variant);payload=bytearray((HERE/(self.variant+'-CUSTM.BIN')).read_bytes())
                if bad is True:payload[400]^=1
                if bad!='missing':h.put('Z:/'+self.variant+'/CUSTM.BIN',payload)
                if bad=='alloc':h.fail_alloc_after=0
                for a in ('cache_clean','cache_invalidate'):h.stubs[h.meta[a]]=lambda:h.ret(0)
                h.wr(h.meta['postboot_gate'],1);n=len(h.live);out=h.call(h.meta['bootstrap']);self.assertFalse(h.handles)
                if bad:self.assertEqual(out,0);self.assertEqual(len(h.live),n)
                else:
                    self.assertGreater(out,0);self.assertEqual(h.rd(h.meta['cache']),out);h.calls.clear();self.assertEqual(h.call(h.meta['bootstrap']),out);self.assertFalse(h.calls)
                    # Loaded and relocated code really executes at its heap address.
                    self.assertEqual(h.call(out+h.sym['font_refresh_needed']),1)
    def test_factory_reset_and_ready_once(self):
        h=self.h;h.put('D:/customization.ini',CONFIG.encode());h.call('on_ready');self.assertTrue(any(i==22 for i,_ in h.calls))
        h.calls.clear();h.call('on_ready');self.assertFalse(h.calls)
        h.call('customization_reset');data=h.fs['D:\\CUSTOMIZATION.INI'];self.assertIn(b'file=\n',data);self.assertNotIn(b'forest.bmp',data);self.assertNotIn('Мой шрифт'.encode(),data)
    def test_utf16_paths_join(self):
        h=self.h
        for path,which in (('G:\\Fonts\\Reading\\Other.ttf',31),('ARIAL.TTF',30)):
            text=h.string(path);shared=h.alloc(16);h.wr(shared+12,text);name=h.alloc(4);h.wr(name,shared);dest=h.alloc(4);manager=h.alloc(24);h.calls.clear();h.call('absolute_font_join',dest,manager,name);self.assertEqual(h.calls[-1][0],which)
    def test_native_create_window_argument_forwarding(self):
        h=self.h;entry=h.api[13];word=h.rd(entry+0x4c);off=word&0xffffff;off=off-(1<<24) if off&(1<<23) else off;inner=entry+0x4c+8+off*4;seen=[]
        del h.stubs[entry]
        def capture():seen.append(h.args(14));h.ret(0x71130000)
        h.stubs[inner]=capture;h.call('open_menu',0x71100000,1,0,0)
        a=seen[0];self.assertEqual(a[9],h.heap-((h.live[max(h.live)]+15)&~15));self.assertNotEqual(a[9],0);self.assertEqual(a[10],0);self.assertEqual(h.rd(a[11]+8),0xffffffff);self.assertEqual(a[13],0x400)
    def test_bmp_full_decode_strict_drive_and_cleanup(self):
        h=self.h;h.state();decoder=h.api[28];palette=bytes(v for i in range(256) for v in (i,i,i,0));pixels=b''.join(bytes([y%256])*758+b'\x11\x22' for y in range(1024));expected=b''.join(bytes([y%256])*758 for y in range(1024));path='D:/Screens/'+('long_'*20)+'off.bmp'
        for top in (True,False):
            rows=pixels if top else b''.join(pixels[i*760:(i+1)*760] for i in reversed(range(1024)))
            raw=struct.pack('<2sIHHIIiiHHIIiiII',b'BM',1078+len(rows),0,0,1078,40,758,-1024 if top else 1024,1,8,0,len(rows),0,0,256,0)+palette+rows
            h.put(path,raw);p=h.wide(path.replace('/','\\'));n=len(h.live);out=h.call(decoder,p,steps=15000000);self.assertNotEqual(out,0);self.assertEqual(bytes(h.uc.mem_read(out,758*1024)),expected);self.assertFalse(h.handles);self.assertEqual(len(h.live),n+1);h.call('memset',out,0,1);del h.live[out]
        h.put(path,raw[:-1]);p=h.wide(path);n=len(h.live);self.assertEqual(h.call(decoder,p,steps=15000000),0);self.assertEqual(len(h.live),n);self.assertFalse(h.handles)
        # A valid copy on another volume cannot override the configured root.
        del h.fs[path.replace('/','\\').upper()];h.put(path.replace('D:','E:'),raw);self.assertEqual(h.call(decoder,p),0)
        for where,val in ((0,b'XX'),(28,struct.pack('<H',24)),(30,struct.pack('<I',1))):
            broken=bytearray(raw);broken[where:where+len(val)]=val;h.put(path,broken);self.assertEqual(h.call(decoder,p),0)
    def test_preview_uses_cache_and_releases_it(self):
        h=self.h;frame=h.alloc(758*1024);h.wr(h.api[41],frame);h.wr(h.api[42],758,2);h.wr(h.api[43],1024,2)
        w=h.menu(6);m=h.windows[w];h.wr(m+20,1);h.paint(w);h.calls.clear();h.paint(w);self.assertFalse(any(i in (2,22,24) for i,_ in h.calls));n=len(h.live);h.key(w,6);self.assertEqual(len(h.live),n-2)
    def test_same_index_revision_branch(self):
        h=self.h;h.wr(h.meta['cache'],BASE);g=h.meta['revision_guard'];seen=[]
        def branch_result(n):seen.append(h.args(4));h.ret(n)
        h.stubs[g['equal']]=lambda:branch_result(1);h.stubs[g['changed']]=lambda:branch_result(2)
        from unicorn.arm_const import UC_ARM_REG_CPSR
        for revision_changed in (True,False):
            if not revision_changed:h.call('reading_descriptor',6)
            h.uc.reg_write(UC_ARM_REG_CPSR,0x40000010);self.assertEqual(h.call(g['entry'],11,22,33,44),2 if revision_changed else 1);self.assertEqual(seen[-1],[11,22,33,44])
    def test_boot_paths_do_not_access_missing_ini(self):
        h=self.h;self.assertEqual(h.call(h.meta['bootstrap']),0);self.assertFalse(h.calls)
        for state in (2,3):h.wr(h.meta['postboot_gate'],state);self.assertEqual(h.call(h.meta['bootstrap']),0);self.assertFalse(h.calls)
        h.wr(h.meta['postboot_gate'],0);ctx=h.alloc(0x3884);stock=h.api[38];h.put(h.cstr(stock),FONT)
        hook=next(x for x in h.meta['hooks'] if x['export']=='ui_load');self.assertEqual(h.call(hook['shim'],ctx,stock),0);self.assertEqual([i for i,_ in h.calls],[24]);self.assertEqual(h.rd(h.meta['cache']),0)
        self.assertFalse(h.meta['ui_init_from_paint']);self.assertFalse(any(x['entry'] in (0x6004fab4,0x6004fa98) for x in h.meta['hooks']))
    def test_no_ini_probes_only_two_user_volumes(self):
        h=self.h;h.call('reload');self.assertEqual(h.opens,['D:\\CUSTOMIZATION.INI','D:\\CUSTOMIZATION.BAK','E:\\CUSTOMIZATION.INI','E:\\CUSTOMIZATION.BAK'])
    def test_actual_gray_updates_frame_and_refresh_bounds(self):
        h=self.h;bounds=h.plan['external_screens']['dirty_bounds'];del h.stubs[h.api[37]]
        frame=h.alloc(758*1024);h.wr(h.api[41],frame);h.wr(h.api[42],758,2);h.wr(h.api[43],1024,2)
        for name,value in (('left',758),('right',0),('top',1024),('bottom',0)):h.wr(bounds[name],value,2)
        pixels=h.blob(bytes([10,20,30,40,50,60]));rect=h.blob(struct.pack('<4H',0,0,3,2));h.call(h.api[37],4,5,pixels,rect)
        self.assertEqual(bytes(h.uc.mem_read(frame+5*758+4,3)),bytes([10,20,30]));self.assertEqual(bytes(h.uc.mem_read(frame+6*758+4,3)),bytes([40,50,60]))
        self.assertEqual({k:h.rd(p,2) for k,p in bounds.items()},{'left':0,'top':0,'right':758,'bottom':1024})
    def test_module_failure_disables_repeated_font_probes(self):
        h=self.h;h.wr(h.meta['postboot_gate'],1);self.assertEqual(h.call(h.meta['bootstrap']),0);self.assertEqual(h.rd(h.meta['postboot_gate']),2);h.calls.clear();h.opens.clear();self.assertEqual(h.call(h.meta['bootstrap']),0);self.assertFalse(h.opens)
    def test_no_ini_uses_r6_screen_names(self):
        h=self.h;seen=[];sentinel=h.alloc(4)
        def decoder():seen.append(h.cstr(h.r(0),True));h.ret(sentinel)
        h.stubs[h.api[28]]=decoder
        for name in ('sleep','poweroff'):
            p=h.wide('D:\\Screens\\'+name+'.bmp');self.assertEqual(h.call('load_screen',p),sentinel);self.assertEqual(seen[-1],'D:\\Screens\\'+name+'.bmp')
    def test_first_key_initializes_once_after_stock_startup(self):
        h=self.h;payload=(HERE/(h.variant+'-CUSTM.BIN')).read_bytes();h.put('Z:/'+h.variant+'/CUSTM.BIN',payload)
        for a in ('cache_clean','cache_invalidate'):h.stubs[h.meta[a]]=lambda:h.ret(0)
        hook=next(x for x in h.meta['hooks'] if x['export']=='on_ready');h.stubs[hook['fallback']]=lambda:h.ret(1)
        self.assertEqual(h.call(hook['shim'],0x71100000,0x22,0),1);self.assertGreater(h.rd(h.meta['cache']),0)
        self.assertFalse(any(i in (22,23,24) for i,_ in h.calls));self.assertTrue(all(p.startswith(('D:','E:','Z:')) for p in h.opens))
        h.opens.clear();self.assertEqual(h.call(hook['shim'],0x71100000,0x22,0),1);self.assertFalse(h.opens)
    def test_stable_gray_marks_dirty_without_customization(self):
        h=self.h;meta=json.loads((HERE/'stable'/(h.variant+'.json')).read_text(encoding='utf-8'));h.uc.mem_write(0x6000be54,(HERE/'stable'/(h.variant+'.rkw')).read_bytes());h.stubs={}
        frame=h.alloc(758*1024);h.wr(h.api[41],frame);h.wr(h.api[42],758,2);h.wr(h.api[43],1024,2);bounds=meta['external_screens']['dirty_bounds']
        for name,value in (('left',758),('right',0),('top',1024),('bottom',0)):h.wr(bounds[name],value,2)
        pixels=h.blob(b'\x11\x55\xaa');rect=h.blob(struct.pack('<4H',0,0,3,1));h.call(meta['external_screens']['api']['gray'],10,20,pixels,rect)
        self.assertEqual(bytes(h.uc.mem_read(frame+20*758+10,3)),b'\x11\x55\xaa');self.assertEqual(h.rd(bounds['bottom'],2),1024);self.assertEqual(h.rd(bounds['right'],2),758)

class RuntimeChecks00(RuntimeChecks):variant='SYSTEM00'

if __name__=='__main__':
    import sys,hashlib
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    if result.wasSuccessful():
        evidence={'arm_tests':result.testsRun,'cpu':'ARM926EJ-S','physical_device_tested':False,'native_font_api':'modeled success/failure; actual native event dispatcher and CreateWindow wrapper executed','files':{v:{'base_sha256':hashlib.sha256((HERE/(v+'.rkw')).read_bytes()).hexdigest(),'module_sha256':hashlib.sha256((HERE/(v+'-CUSTM.BIN')).read_bytes()).hexdigest()} for v in ('SYSTEM','SYSTEM00')}}
        (HERE/'runtime-verification.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
