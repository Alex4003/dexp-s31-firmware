"""ARM UI font transaction + native UI initializer/TTF wrapper routing.
FreeType face parsing, OS/mutex and filesystem backend are fixtures, explicitly.
"""
import json,struct,sys,unittest,random
from pathlib import Path
from test_picker import H,WIN,CTX,STACK,STOP,REGS,HERE,fw,match
from native_patch import literal,target
from unicorn.arm_const import *
from unicorn import UC_HOOK_CODE
FONT=Path('C:/Windows/Fonts/arial.ttf').read_bytes()
STOCK='C:\\FONT\\UIFONT.TTF'
def path_record(s):return struct.pack('<IHH',0x31504c53,len(s),0)+(s+'\0').encode('utf-16le')
class UI(H):
    def __init__(self,v):
        super().__init__(v);self.u.mem_map(0x76300000,0x3d00000);self.loads=[];self.fail_fonts=set();self.fail_context=False;self.init_calls=0;self.made={};self.seeks=[];self.continues=[]
        self.shift=self.api['ui_init']-0x600836c8
        for name in ('font_make','font_free','seek','tell'):self.callbacks[self.api[name]]=name
        for canon,name in ((0x60148dd0,'new_face'),(0x60147958,'done_face'),(0x6006b350,'small_alloc'),(0x6006b3f4,'calloc'),(0x600a51c8,'noop'),(0x600a4fa0,'noop'),(0x600857cc,'noop'),(0x600843f4,'noop'),(0x6009d1c4,'stock_exists'),(0x6009d1c8,'noop'),(0x60083c08,'glyph_cache'),(0x6005bdf8,'noop')):
            sites={0x600a51c8:8,0x600a4fa0:0x168,0x600857cc:0x68,0x600843f4:0x78,0x6009d1c4:0x94,0x6009d1c8:0xb0,0x60083c08:0xec,0x6005bdf8:0x160}
            native=fw.resource_file(v+'/BASE.RKW')
            at=target(native,self.api['ui_init']+sites[canon]) if canon in sites else match(native,v,canon,16)
            self.callbacks[at]=name
        self.callbacks[self.m['ui']['main_entry']+4]='main_continue'
        self.ui_state=literal(fw.resource_file(v+'/BASE.RKW'),self.api['ui_init']+0xc)
        self.cache=0x71580000
        config=literal(fw.resource_file(v+'/BASE.RKW'),self.api['ui_init']+0x7c);self.wr(config,0x71590000);self.wr(0x71590064,3)
        self.fs[STOCK]=FONT
        # Execute the new cached FT adapters. Only original kernel boundaries
        # are fixtures; the shared lower destructor runs through the C registry.
        ft=match(fw.resource_file(v+'/BASE.RKW'),v,0x60148dd0,16);self.callbacks.pop(ft)
        self.callbacks[self.api['original_ft_new']]='new_face';self.callbacks[self.api['original_ft_destroy']]='destroy_face'
        self.original_faces={};self.sample_draws=[]
        from native_patch import Asm
        a=Asm();a.push(0x4010);a.mr(1,0);a.mov(0,0);a.mov(2,0);a.l(12,self.m['reading']['entries']['ft_destroy']);a.e(0xe12fff3c);a.mov(0,0);a.pop(0x8010)
        self.u.mem_write(match(fw.resource_file(v+'/BASE.RKW'),v,0x60147958,16),a.build(match(fw.resource_file(v+'/BASE.RKW'),v,0x60147958,16)));self.callbacks.pop(match(fw.resource_file(v+'/BASE.RKW'),v,0x60147958,16))
        self.callbacks[self.api['window_bitmap']]='sample_bitmap'
        self.callbacks[target(fw.resource_file(v+'/BASE.RKW'),self.api['font_cmap']+20)]='cmap_fixture'
        self.callbacks[match(fw.resource_file(v+'/BASE.RKW'),v,0x6014f930,16)]='sbit_fixture'
        self.callbacks[match(fw.resource_file(v+'/BASE.RKW'),v,0x601497d8,16)]='noop' # FT_Select_Charmap; face parser fixture
        self.u.hook_add(UC_HOOK_CODE,self.observe)
    def observe(self,u,pc,size,user):
        if pc==self.api['ui_init']:self.init_calls+=1
    def native_files(self):
        super().native_files()
        for name in ('seek','tell'):self.callbacks.pop(self.api[name])
        for offset,name in ((8,'backend_seek'),(20,'backend_tell')):
            address=0x71410000+offset*4;self.wr(self.vtable+offset,address);self.callbacks[address]=name
    def hook(self,u,pc,size,user):
        name=self.callbacks.get(pc)
        if not name:return super().hook(u,pc,size,user)
        a=[self.r(i) for i in range(4)]
        if name in ('seek','backend_seek'):
            h=a[0];offset=a[2] if name=='backend_seek' else a[1];origin=self.rd(self.r(13)) if name=='backend_seek' else a[2]
            offset-=1<<32 if offset>>31 else 0;path,pos,mode=self.handles[h];new=offset+(len(self.fs[path]) if origin==2 else pos if origin==1 else 0)
            self.handles[h][1]=new;self.seeks.append((name,origin,new));self.ret(0 if new>=0 else 1);return
        if name in ('tell','backend_tell'):
            self.ret(self.handles[a[0]][1]);self.u.reg_write(REGS[1],0);return
        if name in ('small_alloc','calloc'):
            self.ret(self.alloc(a[0]*(a[1] if name=='calloc' else 1)));return
        if name=='font_make':
            c=0 if self.fail_context else self.alloc(0x3884)
            if c:
                self.made[c]=[];self.wr(c+0x3868,a[0]);self.wr(c+0x20,1)
                for offset in (0x44,0x48,0x4c):self.wr(c+offset,1)
            self.ret(c);return
        if name=='font_free':
            c=a[0];count=self.rd(c+0x18);entries=self.rd(c+0x14)
            for i in range(count):
                d=self.rd(entries+i*4);p=self.rd(d)
                if p:self.live.pop(p)
                self.live.pop(d)
            if entries:self.live.pop(entries)
            self.made.pop(c);self.live.pop(c);self.ret(0);return
        if name=='new_face':
            p=self.path(a[1]);self.loads.append(p);self.wr(a[3],0)
            if p not in self.fs or p.upper() in self.fail_fonts:self.ret(1);return
            face=self.alloc(0x200);self.wr(face,1);self.wr(face+0x10,0x1111);style=0;raw=self.fs[p]
            for i in range(struct.unpack_from('>H',raw,4)[0]):
                if raw[12+i*16:16+i*16]==b'head':off=struct.unpack_from('>I',raw,20+i*16)[0];m=struct.unpack_from('>H',raw,off+44)[0];style=(2 if m&1 else 0)|(1 if m&2 else 0);break
            self.wr(face+12,style);self.original_faces[face]=(0,style);self.wr(a[3],face);self.ret(0);return
        if name=='destroy_face':
            face=a[1];old=self.original_faces.pop(face);assert self.rd(face+0x14)==old[0] and self.rd(face+12)==old[1],('face metadata not restored',old);self.live.pop(face);self.ret(0);return
        if name=='cmap_fixture':self.ret(a[3]);return
        if name=='sbit_fixture':
            from io import BytesIO
            from PIL import ImageFont
            desc=self.rd(a[1]);file=self.path(self.rd(desc));font=ImageFont.truetype(BytesIO(self.fs[file]),self.rd(a[1]+4));mask,offset=font.getmask2(chr(a[3]),mode='L',anchor='ls');width,height=mask.size
            sb=0x715d0000;pixels=0x715d1000;self.u.mem_write(sb,bytes(16));self.wr(sb,width,1);self.wr(sb+1,height,1);self.wr(sb+2,offset[0],1);self.wr(sb+3,-offset[1],1);self.wr(sb+4,2,1);self.wr(sb+5,255,1);self.wr(sb+6,width,2);self.wr(sb+8,round(font.getlength(chr(a[3]))),1);self.wr(sb+12,pixels)
            if width*height:self.u.mem_write(pixels,bytes(mask))
            self.wr(self.rd(self.r(13)),sb);self.ret(0);return
        if name=='sample_bitmap':
            if a[3]==0x7ffc:
                sample=self.rd(self.export('sample_active'));self.sample_draws.append((a[:4],bytes(self.u.mem_read(sample,650*64))))
            self.ret(1);return
        if name=='noop':self.ret(0);return
        if name=='glyph_cache':self.ret(self.cache);return
        if name=='stock_exists':self.ret(1);return
        if name=='main_continue':
            self.continues.append(tuple(self.r(i) for i in range(4)));sp=self.r(13);lr=self.rd(sp+20)
            for i,r in enumerate(range(4,9)):self.u.reg_write(REGS[r],self.rd(sp+i*4))
            self.u.reg_write(REGS[13],sp+24);self.u.reg_write(REGS[14],lr);self.ret(77);return
        super().hook(u,pc,size,user)
    def boot_module(self):self.put_module();self.call(self.m['module_loader'])
    def wstr(self,s):p=self.alloc((len(s)+1)*2);self.u.mem_write(p,(s+'\0').encode('utf-16le'));return p
    def cfg(self,file,drive='D'):
        self.fs[drive+':\\UIFONT.SET']=b'S1';self.fs[drive+':\\UIFONT.PTH']=path_record(file)
    def ui_choice(self):
        self.boot_module();self.call(self.export('open_fonts'),WIN);group=self.created[-1][0];self.call('key',group,0x102,0);return group,self.created[-1][0]
    def choose(self,file='D:\\Menu.ttf'):
        self.fs[file]=FONT;drive=file[0];self.directories[drive+':\\']=[(file[3:],False)]
        group,w=self.ui_choice();self.wr(self.rd(w+0x18)+0x24,1,2);self.call('key',w,0x102,0);dr=self.created[-1][0]
        if drive=='E':self.press(dr,0x21)
        self.press(dr,0x102);folder=self.created[-1][0];self.press(folder,0x102);return group,w,folder

class FontTests(unittest.TestCase):
    def test_native_init_boot_stock_no_filesystem_config(self):
        for v in fw.VARIANTS:
            h=UI(v);h.cfg('D:\\bad.ttf');self.assertEqual(h.call(h.api['ui_init']),1)
            self.assertEqual(h.loads,[STOCK]);self.assertEqual(h.rd(h.m['module_cache']),0);self.assertFalse(h.opens)
    def test_first_main_action_loads_once_and_preserves_args(self):
        for v in fw.VARIANTS:
            for drive in 'DE':
                h=UI(v);h.native_files();file=drive+':\\Fonts\\Menu.ttf';h.fs[file]=FONT;h.cfg(file,drive);h.put_module()
                self.assertEqual(h.call(h.m['ui']['main_entry'],WIN,0x21,0x1234),77)
                self.assertEqual(h.continues[-1][:3],(WIN,0x21,0x1234));self.assertEqual(h.loads,[file,file]);self.assertEqual(h.init_calls,1)
                n=len(h.opens);h.call(h.m['ui']['main_entry'],WIN,0x16,0);self.assertEqual(len(h.opens),n);self.assertEqual(h.init_calls,1)
                self.assertTrue(any(x[0]=='backend_seek' and x[1]==2 for x in h.seeks))
    def test_missing_corrupt_module_preserves_main_boot(self):
        for v in fw.VARIANTS:
            for bad in (False,True):
                h=UI(v)
                if bad:h.put_module(bad=True)
                self.assertEqual(h.call(h.m['ui']['main_entry'],WIN,0x21,0),77);self.assertEqual(h.init_calls,0);self.assertEqual(h.rd(h.m['module_cache']),0)
    def test_valid_selection_then_pressstart_reset_independent_records(self):
        for v in fw.VARIANTS:
            h=UI(v);h.native_files();h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET']=b'S1';h.fs['D:\\.DEXP-CONFIG\\POWEROFF.SET']=b'S1'
            group,w,folder=h.choose();self.assertIn(folder,h.destroyed);self.assertEqual(h.loads,['D:\\Menu.ttf']*2)
            self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\UIFONT.SET'],b'S1');self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\UIFONT.PTH'],path_record('D:\\Menu.ttf'))
            h.call('key',w,0x16,0);h.call('key',w,0x102,0);self.assertEqual(h.loads[-1],STOCK);self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\UIFONT.SET'],b'S0')
            self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET'],b'S1');self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\POWEROFF.SET'],b'S1');self.assertEqual(list(h.loaded_windows),[group])
    def test_native_parse_failure_and_commit_failure_restore_previous(self):
        for v in fw.VARIANTS:
            for failure in ('parse','load_after_trial','save'):
                h=UI(v);h.fs['D:\\Old.ttf']=FONT;h.cfg('D:\\Old.ttf');h.boot_module();h.call(h.export('ui_ready'));old=h.fs['D:\\.DEXP-CONFIG\\UIFONT.PTH']
                if failure=='parse':h.fail_fonts.add('D:\\MENU.TTF')
                if failure=='save':h.fail_open.add(('D:\\.DEXP-CONFIG\\UIFONT.PTH','wb'))
                if failure=='load_after_trial':
                    def observe(u,pc,size,user):
                        if pc==h.api['ui_init'] and h.init_calls>=2:h.fail_fonts.add('D:\\MENU.TTF')
                    h.u.hook_add(UC_HOOK_CODE,observe)
                group,w,folder=h.choose();self.assertNotIn(folder,h.destroyed);self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\UIFONT.PTH'],old)
                self.assertIn('Не удалось применить',h.lines(folder));self.assertEqual(h.rd(h.export('ui_active'),1),1)
                if failure!='parse':self.assertEqual(h.loads[-1],'D:\\Old.ttf')
    def test_bad_saved_font_falls_back_without_initializing_custom(self):
        for v in fw.VARIANTS:
            for raw in (None,b'bad',b'OTTO'+bytes(100)):
                h=UI(v);file='D:\\Menu.ttf';h.cfg(file)
                if raw:h.fs[file]=raw
                h.put_module();h.call(h.m['ui']['main_entry'],WIN,0x21,0);self.assertEqual(h.init_calls,0);self.assertEqual(h.rd(h.export('ui_active'),1),0)
    def test_validator_bounds_glyphs_ascii_path_context_and_globals(self):
        for v in fw.VARIANTS:
            h=UI(v);h.boot_module();file='D:\\Menu.ttf';p=h.wstr(file);h.fs[file]=FONT;h.wr(h.api['ft_error'],77);h.wr(h.api['ft_face'],88);before=dict(h.live)
            self.assertEqual(h.call(h.export('ui_validate'),p),1);self.assertEqual(h.live,before);self.assertEqual((h.rd(h.api['ft_error']),h.rd(h.api['ft_face'])),(77,88))
            h.fail_context=True;self.assertEqual(h.call(h.export('ui_validate'),p),0);h.fail_context=False
            for data in (b'',b'OTTO'+FONT[4:],FONT[:100],FONT+bytes(2*1024*1024),bytes(20)):
                h.fs[file]=data;self.assertEqual(h.call(h.export('ui_validate'),p),0)
            q=h.wstr('D:\\шрифт.ttf');h.fs['D:\\шрифт.ttf']=FONT;n=len(h.opens);self.assertEqual(h.call(h.export('ui_validate'),q),0);self.assertEqual(len(h.opens),n)
            # cmap omission and OTF/variable tags are rejected in the compiled checker.
            for tag in (b'cmap',b'fvar',b'CFF '):
                bad=bytearray(FONT);at=12 if tag!=b'cmap' else next(i for i in range(12,12+struct.unpack_from('>H',FONT,4)[0]*16,16) if FONT[i:i+4]==b'cmap')
                bad[at:at+4]=b'nope' if tag==b'cmap' else tag;h.fs[file]=bytes(bad);self.assertEqual(h.call(h.export('ui_validate'),p),0)
    def test_default_commit_failure_keeps_active_font(self):
        for v in fw.VARIANTS:
            h=UI(v);h.choose();old=h.fs['D:\\.DEXP-CONFIG\\UIFONT.PTH'];w=h.created[1][0]
            # Find the retained UI choice, not a closed picker.
            w=next(w for w in h.loaded_windows if h.rd(w+0x28,2)==0x6a25)
            h.fail_open.add(('D:\\.DEXP-CONFIG\\UIFONT.SET','wb'));h.wr(h.rd(w+0x18)+0x24,0,2);h.call('key',w,0x102,0)
            self.assertEqual(h.loads[-2:],[STOCK,'D:\\Menu.ttf']);self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\UIFONT.PTH'],old);self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\UIFONT.SET'],b'S1')
            h.draws.clear();h.call('paint',w);self.assertIn('D:\\Menu.ttf',[x['text'] for x in h.draws]);self.assertIn('Не сохранено',[x['text'] for x in h.draws])
    def test_groups_and_ttf_filter_paint_no_font_init(self):
        for v in fw.VARIANTS:
            h=UI(v);h.boot_module();h.call(h.export('open_wallpapers'),WIN);g=h.created[-1][0]
            h.call('paint',g);self.assertEqual([x['text'] for x in h.draws],['Обои','Сон','Выключение']);self.assertEqual(h.draws[1]['font'],29)
            for index in (0,1):
                h.wr(h.rd(g+0x18)+0x24,index,2);h.call('key',g,0x102,0);w=h.created[-1][0];self.assertEqual(h.rd(w+0x28,2),0x6a22 if index else 0x6a20);h.call('key',w,6,0)
            h.call('key',g,6,0);self.assertFalse(h.loaded_windows)
            group,w=h.ui_choice();h.directories['D:\\']=[('Menu.TTF',False),('a.bmp',False),('fonts',True)];h.call('key',w,0x21,0);h.call('key',w,0x102,0);h.press(h.created[-1][0],0x102);folder=h.created[-1][0]
            lines=h.lines(folder);self.assertIn('Выбор TTF',lines);self.assertIn('Menu.TTF',lines);self.assertIn('[fonts]',lines);self.assertNotIn('a.bmp',lines)
            h.call('paint',w);self.assertIn('PressStart',[x['text'] for x in h.draws]);self.assertEqual(h.init_calls,0)

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(FontTests))
    if result.wasSuccessful():(HERE/'font-verification.json').write_text(json.dumps({'methods':result.testsRun,'cpu':'ARM926EJ-S','native_ui_initializer':True,'native_ttf_loader_wrapper':True,'native_file_wrappers':True,'freetype_face_parser_fixture':True,'os_fixture':True,'physical_device_tested':False,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS}},indent=2),encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
