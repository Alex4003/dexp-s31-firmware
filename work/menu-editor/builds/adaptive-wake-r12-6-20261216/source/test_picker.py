"""ARM926 execution of explicit module load, file browsing, persistence and sleep."""
import json,struct,sys,unittest
from native_sleep import HERE,BASE_DIR,fw,BIAS,ROOT,CHOICE,match,target
import base_harness as base
from base_harness import VM,WIN,CTX,STACK,STOP,REGS
from unicorn.arm_const import *

class Files(dict):
    def __setitem__(self,k,v):return super().__setitem__(k.upper(),v)
    def __getitem__(self,k):return super().__getitem__(k.upper())
    def __contains__(self,k):return super().__contains__(k.upper())
    def pop(self,k,*args):return super().pop(k.upper(),*args)

class H(VM):
    def __init__(self,v):
        super().__init__(v);self.fs=Files();self.directories={};self.dirs={};self.pending=[];self.destroyed=[];self.fail_rename=set();self.fail_create=False;self.fail_alloc=None;self.calls=[];self.loaded_windows={};self.decode_calls=[]
        self.callbacks.pop(self.m['oldload'])
        for n in ('opendir','readdir','closedir','unlink'):self.callbacks[self.api[n]]=n
        original=fw.resource_file(v+'/BASE.RKW');self.callbacks[match(original,v,0x602b49f8,8)]='cache';self.callbacks[match(original,v,0x602b4a80,8)]='cache'
    def path(self,p):
        if self.rd(p+1,1)==0:return self.text(p)
        raw=bytearray()
        for i in range(512):
            v=self.rd(p+i,1)
            if not v:break
            raw.append(v)
        return raw.decode('utf-8')
    def native_files(self):
        # Execute the firmware's actual fopen/mode parser/fread/fwrite/fclose
        # wrappers. Only volume resolution and the filesystem backend are fake.
        original=fw.resource_file(self.v+'/BASE.RKW');self.native_file_wrappers=True
        self.volume=0x71400000;self.vtable=0x71401000;self.wr(self.volume,ord('D'),1);self.wr(self.volume+0x97c,self.vtable)
        for i,name in ((0,'backend_open'),(4,'backend_close'),(12,'backend_read'),(16,'backend_write'),(0x30,'backend_stat')):
            address=0x71410000+i*4;self.wr(self.vtable+i,address);self.callbacks[address]=name
        for name in ('open','close','read','write'):self.callbacks.pop(self.api['original_open'] if name=='open' else self.api[name])
        for canon in (0x601412f8,0x601413e4):self.callbacks[match(original,self.v,canon,16)]='resolve'
    def backend_stat(self,a):
        path=self.path(a[0]);self.stat_calls.append((path,a[1],a[2]));self.u.mem_write(a[1],bytes(576));self.wr(a[1]+0x210,5,1);self.ret(0 if path in self.fs else 0x13)
    def hook(self,u,pc,size,user):
        name=self.callbacks.get(pc)
        if name is None:
            if pc==STOP:u.emu_stop()
            return
        if name:self.calls.append(name)
        a=[self.r(i) for i in range(4)]+[self.rd(self.r(13)+4*i) for i in range(10)] if name else []
        if name=='resolve':self.wr(a[1],a[0]+4);self.ret(self.volume);return
        if name=='backend_stat':self.backend_stat(a);return
        if name=='backend_open':
            path=self.path(a[0]);flags=self.rd(a[1]);mode='wb' if flags&0x20 else 'rb';self.opens.append((path,mode));h=0
            if (path.upper(),mode) not in {(p.upper(),m) for p,m in self.fail_open} and ('w' in mode or path in self.fs):
                h=self.next_handle;self.next_handle+=128
                if 'w' in mode:self.fs[path]=b''
                self.handles[h]=[path,0,mode];self.wr(h+0x38,self.volume)
            self.ret(h);return
        if name in ('backend_read','backend_write','backend_close'):
            self.callbacks[pc]=name.removeprefix('backend_')
            try:super().hook(u,pc,size,user)
            finally:self.callbacks[pc]=name
            return
        if name=='open':
            path,mode=self.path(a[0]),self.mode(a[1]);self.opens.append((path,mode));h=0
            if (path.upper(),mode) not in {(p.upper(),m) for p,m in self.fail_open} and ('w' in mode or path in self.fs):
                h=self.next_handle;self.next_handle+=16
                if 'w' in mode:self.fs[path]=b''
                self.handles[h]=[path,0,mode]
            self.ret(h);return
        if name=='create':
            if self.fail_create:self.ret(0);return
            if a[2]==CHOICE and not a[9]:return super().hook(u,pc,size,user)
            assert a[2] in (CHOICE,0x6a21,0x6a22,0x6a23,0x6a24,0x6a25,0x6a26,0x6a27,0x6a28,0x6a29,0x6a2a,0x6a2b,0x6a2c,0x6a30,0x6a31,0x6a32,*range(0x6a50,0x6a58)) and a[1]==0x20000441 and a[3:9]==[0,0,758,1024,0,0]
            assert a[9] and a[10]==0 and a[12]==0
            self.next_win+=0x100;w=self.next_win
            self.wr(w+0x18,a[9]);self.wr(w+0x10,a[0]);self.wr(w+0x28,a[2],2);self.wr(w+0x14,a[11]);self.wr(w+0x24,758,2);self.wr(w+0x26,1024,2)
            self.loaded_windows[w]=a[9];self.created.append((w,a[9],a));self.ret(w);return
        if name=='close_win':
            self.closed.append(a[0])
            if a[0] in self.loaded_windows:self.pending.append(a[0])
            self.ret(1);return
        if name=='opendir':
            path=self.path(a[0]);h=0
            if path in self.directories:h=self.next_handle;self.next_handle+=16;self.dirs[h]=iter(self.directories[path])
            self.ret(h);return
        if name=='readdir':
            e=next(self.dirs[a[0]],None)
            if e is None:self.ret(1)
            else:
                name,isdir=e;self.u.mem_write(a[1],bytes(576));self.u.mem_write(a[1]+8,(name+'\0').encode('utf-16le'));self.wr(a[1]+0x210,3 if isdir else 5,1);self.ret(0)
            return
        if name=='closedir':self.dirs.pop(a[0]);self.ret(0);return
        if name=='rename':
            src,dst=self.path(a[0]),self.path(a[1]);ok=(src,dst) not in self.fail_rename and src in self.fs and dst not in self.fs
            if ok:self.fs[dst]=self.fs.pop(src)
            self.ret(0 if ok else 1);return
        if name=='unlink':
            p=self.path(a[0]);ok=p in self.fs
            if ok:self.fs.pop(p)
            self.ret(0 if ok else 1);return
        if name=='cache':self.ret(0);return
        if name=='guard_exit':self.ret(0);return
        if name=='malloc' and self.fail_alloc==a[0]:self.ret(0);return
        if name=='fill':
            rect=None if a[0]==0 else tuple(self.rd(a[0]+i*2,2) for i in range(4));self.fills.append((rect,a[1]));self.ret(1);return
        super().hook(u,pc,size,user)
    def call(self,fn,*args,steps=25000000):
        if fn in ('key','paint') and args and self.rd(args[0]+0x14):
            args=(args[0],1023 if fn=='key' else 1003,*(args[1:] if fn=='key' else (0,0)));fn=0x6007ebb0+(0 if self.v=='SYSTEM' else -28)
        result=super().call(fn,*args,steps=steps)
        while self.pending:
            w=self.pending.pop(0);super().call(self.export('catalog_destroy' if 0x6a50<=self.rd(w+0x28,2)<=0x6a57 else 'destroy' if self.rd(w+0x28,2)==0x6a21 else 'reading_destroy' if self.rd(w+0x28,2) in (0x6a26,0x6a27,0x6a28,0x6a29,0x6a2a,0x6a2b,0x6a2c) else 'off_destroy'),w);self.loaded_windows.pop(w);self.destroyed.append(w)
        assert not self.dirs or getattr(self,'directory_persistence_allowed',False),'directory handle leak'
        return result
    def export(self,name):return self.rd(self.m['module_cache'])+self.m['module']['exports'][name]
    def put_module(self,bad=False):
        raw=bytearray((HERE/(self.v+'-SLEEP.BIN')).read_bytes())
        if bad:raw[-50]^=1
        self.fs['C:\\'+self.v+'\\SLEEP.BIN']=bytes(raw)
    def choice(self,module=True):
        if module:self.put_module()
        self.call(self.m['module_loader']);self.call(self.export('open_sleep_choice'),WIN);return self.created[-1][0]
    def picker(self):
        self.put_module();w=self.choice();ctx=self.rd(w+0x18);self.wr(ctx+0x24,1,2);self.call('key',w,0x102,0);assert self.created[-1][2][2]==0x6a21
        return w,self.created[-1][0]
    def press(self,w,key):self.call(self.export('key'),w,key,0)
    def lines(self,w):
        self.draws.clear();self.call(self.export('paint'),w);return [d['text'] for d in self.draws]

def bmp(top=False):
    rows=[bytes([y%256])*758+b'\x11\x22' for y in range(1024)];data=b''.join(rows if top else reversed(rows));pal=bytes(x for y in range(256) for x in (y,y,y,0))
    raw=struct.pack('<2sIHHIIiiHHIIiiII',b'BM',1078+len(data),0,0,1078,40,758,-1024 if top else 1024,1,8,0,len(data),0,0,256,0)+pal+data
    return raw,b''.join(x[:758] for x in rows)

class Tests(unittest.TestCase):
    def test_native_dispatcher_and_directory_failure_guard(self):
        from native_patch import Asm
        for v in fw.VARIANTS:
            h=H(v);choice,w=h.picker();h.callbacks[0x6006b0a0+(0 if v=='SYSTEM' else -28)]='cache'
            h.draws.clear();h.call(0x6007ebb0+(0 if v=='SYSTEM' else -28),w,1003,0,0)
            self.assertIn('Выбор BMP',[x['text'] for x in h.draws])
            h.call(0x6007ebb0+(0 if v=='SYSTEM' else -28),w,1023,0x21,0)
            self.assertEqual(h.rd(h.rd(w+0x18)+536),1)
            guard=h.api['opendir']+0x188;h.callbacks[guard+4]='guard_exit';stub=0x71180000
            a=Asm();a.push(0x4080);a.mr(7,0);a.l(12,guard);a.e(0xe12fff3c);a.pop(0x8080);h.u.mem_write(stub,a.build(stub))
            h.call(stub,0)
            p=h.alloc(8);h.call(stub,p);self.assertEqual(h.rd(p+4),0x1234000a)
    def test_unavailable_card_and_create_failure_cleanup(self):
        for v in fw.VARIANTS:
            h=H(v);choice,drive=h.picker();h.press(drive,0x21);h.press(drive,0x102);w=h.created[-1][0]
            self.assertIn('Папка недоступна',h.lines(w));h.press(w,6)
            before=dict(h.live);h.fail_create=True;h.press(drive,0x102);self.assertEqual(h.live,before)
    def test_root_choice_render_and_frame(self):
        for v in fw.VARIANTS:
            h=H(v);h.wr(CTX+0x24,1,2);h.call('paint',WIN)
            y=112+h.m['root_pitch']-14;self.assertEqual(h.fills,[(None,255),((32,y,680,68),0),((35,y+3,674,62),255)])
            self.assertEqual(len(h.bitmaps),1);self.assertEqual(h.draws[2]['font'],29)
            w=h.choice();h.draws.clear();h.call('paint',w)
            self.assertEqual([x['text'] for x in h.draws[:5]],['Сон','По умолчанию','Выбрать файл','Текущая картинка:','D:\\Screens\\sleep.bmp'])
            h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET']=b'S0';h.draws.clear();h.call('paint',w)
            self.assertEqual(h.draws[4]['text'],'По умолчанию')
    def test_existing_mode_records(self):
        for v in fw.VARIANTS:
            for record,result in ((None,1),(b'S0',0),(b'S1',1),(b'bad',1)):
                h=H(v)
                if record:h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET']=record
                h.put_module()
                self.assertEqual(h.call('read'),result)
                path=h.r(1);h.put_module();h.call(h.m['module_loader']);self.assertEqual(h.call('write',1,path),1)
            h=H(v);w=h.choice();ctx=h.rd(w+0x18)
            for index in (0,1,0):
                h.call('key',w,0x21,0);self.assertEqual(h.rd(ctx+0x24,2),index)
            self.assertFalse(any('SLEEP.BIN' in p for p,m in h.opens[1:]))
    def test_explicit_module_load_and_cache(self):
        for v in fw.VARIANTS:
            h=H(v);choice,w=h.picker();self.assertIn('Память',h.lines(w));self.assertIn('Карта',h.lines(w));self.assertTrue(h.rd(h.m['module_cache']))
            n=len(h.opens);h.press(w,6);h.wr(h.rd(choice+0x18)+0x24,1,2);h.call('key',choice,0x102,0)
            self.assertFalse(any('SLEEP.BIN' in p for p,m in h.opens[n:]))
    def test_missing_corrupt_module_and_allocation_failure(self):
        for v in fw.VARIANTS:
            for fail in ('missing','hash','alloc'):
                h=H(v)
                if fail!='missing':h.put_module(bad=fail=='hash')
                if fail=='alloc':h.fail_alloc=h.m['module']['size']
                self.assertEqual(h.call('create',WIN),0)
                self.assertFalse(h.rd(h.m['module_cache']));self.assertEqual(len(h.created),0)
    def test_browse_filter_unicode_folders_pages_and_cancel(self):
        for v in fw.VARIANTS:
            h=H(v);h.directories['D:\\']=[('папка',True),('z.BMP',False),('a.txt',False),('photo.png',False),('.hidden.bmp',False)]
            h.directories['D:\\папка\\']=[(f'{i:02}.bmp',False) for i in range(12)]
            choice,drive=h.picker();h.press(drive,0x102);root=h.created[-1][0];lines=h.lines(root)
            self.assertIn('[папка]',lines);self.assertIn('z.BMP',lines);self.assertNotIn('a.txt',lines);self.assertNotIn('photo.png',lines)
            h.press(root,0x102);folder=h.created[-1][0];h.press(folder,0x32);self.assertIn('08.bmp',h.lines(folder));self.assertNotIn('00.bmp',h.lines(folder))
            h.press(folder,6);h.press(root,6);h.press(drive,6);self.assertEqual(list(h.loaded_windows),[choice])
            self.assertEqual(set(h.live),{h.rd(h.m['module_cache']),h.rd(choice+0x18)})
    def test_select_validate_persist_and_actual_sleep_decode(self):
        good,expected=bmp()
        for v in fw.VARIANTS:
            disk='D' if v=='SYSTEM' else 'E';file=disk+':\\Мой сон.bmp';setting=disk+':\\.dexp-config\\SLEEP.SET';pth=disk+':\\.dexp-config\\SLEEP.PTH'
            h=H(v);h.native_files();h.directories[disk+':\\']=[('Мой сон.bmp',False)];h.fs[file]=good;h.fs[setting]=b'S0'
            choice,drive=h.picker()
            if disk=='E':h.press(drive,0x21)
            h.press(drive,0x102);folder=h.created[-1][0];h.press(folder,0x102)
            self.assertEqual(list(h.loaded_windows),[choice]);record=h.fs[pth];self.assertEqual(record[8:].decode('utf-16le').rstrip('\0'),file);self.assertEqual(h.fs[setting],b'S1');h.draws.clear();h.call('paint',choice);self.assertIn(file,[d['text'] for d in h.draws])
            self.assertIn((pth,'wb'),h.opens);self.assertIn((pth,'rb'),h.opens)
            # Cold model: no picker code loaded, saved path still works.
            cold=H(v);cold.native_files();cold.fs.update(h.fs);path=next(x['path'] for x in cold.r6['external_screens']['entry_edits'] if x['name']=='sleep')
            if v=='SYSTEM':cold.fs['D:\\Screens\\sleep.bmp']=good[:1078]+bytes([77])*(760*1024)
            pixels=cold.call('sleep',path);self.assertEqual(bytes(cold.u.mem_read(pixels,758*1024)),expected)
            self.assertFalse(any('Screens' in p for p,m in cold.opens));cold.call(cold.api['free'],pixels)
            self.assertNotEqual(cold.rd(cold.m['module_cache']),0)
            cold.fs[setting]=b'S0';self.assertEqual(cold.call('sleep',path),0)
    def test_native_r9_2_stat_was_not_rename(self):
        for v in fw.VARIANTS:
            h=H(v);h.native_files();h.stat_calls=[];prior=json.loads((HERE.parent/'dexp-sleep-r9-2'/(v+'.json')).read_text())
            old=prior['api']['rename'];path=h.alloc(120);h.u.mem_write(path,'D:\\.DEXP-CONFIG\\SLEEP.NEW\0'.encode('utf-16le'));out=h.alloc(576)
            h.fs['D:\\.DEXP-CONFIG\\SLEEP.NEW']=b'record';before=dict(h.fs)
            self.assertEqual(h.call(old,path,out),0);self.assertEqual(h.fs,before)
            self.assertEqual(h.stat_calls,[('D:\\.DEXP-CONFIG\\SLEEP.NEW',out,1)]);self.assertEqual(h.rd(out+0x210,1),5)
            self.assertNotIn('rename',h.api)
    def test_footer_current_mode_and_long_path(self):
        for v in fw.VARIANTS:
            h=H(v);w=h.choice();p='D:\\'+('длинная папка\\'*12)+'ночь.bmp'
            h.fs['D:\\.DEXP-CONFIG\\SLEEP.PTH']=struct.pack('<IHH',0x31504c53,len(p),0)+(p+'\0').encode('utf-16le');h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET']=b'S1'
            h.draws.clear();h.call('paint',w);self.assertEqual(''.join(d['text'] for d in h.draws[4:] if d['y']<802),p)
            self.assertTrue(all(d['y']<900 for d in h.draws[4:]));h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET']=b'S0'
            h.wr(h.rd(w+0x18)+0x24,1,2);h.draws.clear();h.call('paint',w);self.assertEqual(h.draws[4]['text'],'По умолчанию')
            h.wr(h.rd(w+0x18)+0x24,0,2);h.call('key',w,0x102,0);self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET'],b'S0')
    def test_bad_image_or_write_keeps_previous_choice(self):
        for v in fw.VARIANTS:
            h=H(v);h.directories['D:\\']=[('bad.bmp',False)];h.fs['D:\\bad.bmp']=b'not BMP';h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET']=b'S0'
            choice,drive=h.picker();h.press(drive,0x102);w=h.created[-1][0];h.press(w,0x102)
            self.assertIn('Не удалось применить',h.lines(w));self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET'],b'S0');self.assertNotIn('D:\\.DEXP-CONFIG\\SLEEP.PTH',h.fs)
    def test_mode_write_failure_restores_old_path(self):
        good,_=bmp()
        for v in fw.VARIANTS:
            h=H(v);h.directories['D:\\']=[('new.bmp',False)];h.fs['D:\\new.bmp']=good;h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET']=b'S0';old=struct.pack('<IHH',0x31504c53,10,0)+'D:\\old.bmp\0'.encode('utf-16le');h.fs['D:\\.DEXP-CONFIG\\SLEEP.PTH']=old
            h.fail_open.add(('D:\\.DEXP-CONFIG\\SLEEP.SET','wb'));choice,drive=h.picker();h.press(drive,0x102);w=h.created[-1][0];h.press(w,0x102)
            self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.PTH'],old);self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET'],b'S0');self.assertIn('Не удалось применить',h.lines(w))
    def test_missing_and_malformed_selected_path_fall_back(self):
        for v in fw.VARIANTS:
            for record in (b'',b'bad',struct.pack('<IHH',0x31504c53,5,0)+'C:\\x\0'.encode('utf-16le')):
                h=H(v);h.fs['D:\\.DEXP-CONFIG\\SLEEP.PTH']=record;path=next(x['path'] for x in h.r6['external_screens']['entry_edits'] if x['name']=='sleep');self.assertEqual(h.call('sleep',path),0)
            h=H(v);h.fs['D:\\.DEXP-CONFIG\\SLEEP.PTH']=struct.pack('<IHH',0x31504c53,10,0)+'D:\\bad.bmp\0'.encode('utf-16le');self.assertEqual(h.call('sleep',path),0)
    def test_exact_binary_changes(self):
        for v in fw.VARIANTS:
            h=H(v);raw=(HERE/(v+'.rkw')).read_bytes();prior=(HERE.parent/'dexp-sleep-r9-3'/(v+'.rkw')).read_bytes();self.assertEqual(len(raw),len(prior));self.assertTrue(fw.check_crc(raw))
            allowed=[(x['address']-BIAS,x['address']-BIAS+x['size']) for x in h.m['new_allocations']+h.m['data_edits']]+[(x['address']-BIAS,x['address']-BIAS+4) for x in h.m['edits']]+[(len(raw)-8,len(raw))]
            menu=h.m['render']['menu']
            allowed += [(p-BIAS,p-BIAS+4) for p in (menu['table_pointer'],menu['constructor']+0xa0)]
            allowed += [(int(x['file_offset'],16),int(x['file_offset'],16)+len(bytes.fromhex(x['bytes']))) for x in h.m['sleep_v2_plan']['items']]
            # Validate the R12.5 image first. Its painter is superseded by
            # R12.6, so overlapping diagnostics must be checked in order.
            previous=json.loads((BASE_DIR/(v+'.json')).read_text(encoding='utf8'))
            parent=(HERE.parent/'dexp-library-r12-5'/(v+'.rkw')).read_bytes()
            self.assertEqual(fw.digest(parent),previous['output_sha256'])
            self.assertEqual(fw.digest(parent),h.m['base_sha256'])
            for item in previous['release_edits']:
                offset=int(item['file_offset'],16)
                expected=bytes.fromhex(item['bytes'])
                self.assertEqual(parent[offset:offset+len(expected)],expected)
                allowed.append((offset,offset+len(expected)))
            for a,b in allowed:prior=prior[:a]+parent[a:b]+prior[b:]
            self.assertTrue(prior==parent)
            prior=bytearray(prior)
            for item in h.m['release_edits']:
                offset=int(item['file_offset'],16)
                expected=bytes.fromhex(item['bytes'])
                self.assertEqual(raw[offset:offset+len(expected)],expected)
                self.assertEqual(prior[offset:offset+len(expected)].hex(),item['before'])
                prior[offset:offset+len(expected)]=expected
            self.assertTrue(prior==raw)
            for x in h.m['new_allocations']:self.assertTrue(any(a<=x['address'] and x['address']+x['size']<=b for a,b in h.m['new_reserves']))

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if result.wasSuccessful():(HERE/'picker-verification.json').write_text(json.dumps({'cpu':'ARM926EJ-S','methods':result.testsRun,'physical_device_tested':False,'arm_invocations':base.INVOCATIONS,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS}},indent=2),encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
