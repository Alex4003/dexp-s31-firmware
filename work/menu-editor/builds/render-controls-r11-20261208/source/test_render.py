"""Execute rendered profiles/menus/persistence in the actual ARM build."""
import json,struct,unittest,random
from test_reading import Reader
from test_picker import HERE,fw,WIN,CTX,STACK,STOP,REGS,match
from native_patch import Asm,target,literal
import base_harness

FILE='D:\\.DEXP-CONFIG\\RENDER.CFG'
FB=0x71800000;DESC=0x71810000;PIX=0x71820000;COLOR=0x71830000;SURF=0x71840000;RECT=0x71841000

def cfg(ui_aa=0,ui_sat=0,reader_aa=0,reader_sat=0,revision=1):
    raw=struct.pack('<7I',0x31444e52,1,ui_aa,ui_sat,reader_aa,reader_sat,revision);h=2166136261
    for b in raw:h=((h^b)*16777619)&0xffffffff
    return raw+struct.pack('<I',h)

class RenderH(Reader):
    def __init__(self,v):
        super().__init__(v);self.refreshes=[];self.cache_ops=[];self.orig_commands=[]
        self.callbacks[self.api['render_font_index']]='render_font_index';self.callbacks[self.api['render_font_reset']]='render_font_reset'
        self.callbacks[self.api['render_original_command']]='render_original_command'
        self.index=3;self.manager=0x71700000;self.wr(self.api['render_manager'],self.manager)
        self.vt=0x71700100;self.wr(self.manager,self.vt);self.wr(self.manager+4,2)
        for off,at in [(0,0x71470000),(0x14,0x71470004)]:self.wr(self.vt+off,at);self.callbacks[at]='render_cache'
        self.raw=fw.resource_file(v+'/BASE.RKW')
    def hook(self,u,pc,size,user):
        n=self.callbacks.get(pc)
        if n=='render_native_create':
            w=self.alloc(128);c=self.alloc(0x78);self.wr(w+0x18,c);self.wr(w+0x28,0x321a,2);self.native_menu=w;self.ret(w);return
        if n=='render_native_message':
            if self.r(2)==9 and self.r(3)==self.m['render']['menu']['table']:
                self.populated=(self.r(0),self.r(2),self.r(3));self.wr(self.rd(self.r(0)+24)+0x2c,9)
            self.ret(1);return
        if n=='render_native_show':self.ret(1);return
        if n=='render_native_post':
            self.posted.append((self.r(0),self.r(1),self.r(2),self.strings(self.r(2))));self.ret(1);return
        if n=='render_font_index':self.ret(self.index);return
        if n=='render_font_reset':self.refreshes.append(self.r(0));self.ret(1);return
        if n=='render_cache':self.cache_ops.append(self.r(0));self.ret(0);return
        if n=='render_original_command':self.orig_commands.append((self.r(0),self.r(1),self.r(2)));self.ret(73);return
        super().hook(u,pc,size,user)
    def open(self,domain):
        self.ready();self.call(self.export('open_customization'),WIN);root=self.created[-1][0]
        self.wr(self.rd(root+24)+0x24,domain+3,2);self.call('key',root,0x102,0);return self.created[-1][0]
    def choose(self,domain,field,value):
        w=self.open(domain);self.wr(self.rd(w+24)+0x24,field,2);self.call('key',w,0x102,0);choice=self.created[-1][0]
        self.wr(self.rd(choice+24)+0x24,value,2);self.call('key',choice,0x102,0);return w,choice
    def values(self):return struct.unpack('<8I',self.fs[FILE])[2:6]
    def pixel_probe(self,tag=0xe3,tone=0,white=False,width=256,rows=1,stride=512,rect=(0,0,256,1),start=0):
        self.u.mem_write(FB,b'\xff'*(stride*8));self.u.mem_write(PIX,bytes(range(256))*8)
        self.u.mem_write(DESC,struct.pack('<6I',rows,width,256,4,256,PIX))
        self.u.mem_write(COLOR,bytes((255,255 if white else 0,tag,tone,255,255,8,0)))
        self.wr(SURF+0xa,8,2);self.wr(SURF+0x14,0,2);self.wr(SURF+0x16,0,2)
        self.u.mem_write(RECT,struct.pack('<hhHH',*rect))
        stub=0x71180000;a=Asm();a.push(0x43f0);a.sub(13,13,8);a.l(4,SURF);a.l(9,RECT)
        a.l(0,FB+start);a.l(1,FB+stride*8);a.l(2,DESC);a.l(3,COLOR);a.l(12,stride);a.store(12,13)
        a.l(12,target((HERE/(self.v+'.rkw')).read_bytes(),self.m['render']['gui_call']));a.e(0xe12fff3c);a.add(13,13,8);a.pop(0x83f0)
        self.u.mem_write(stub,a.build(stub));self.call(stub);return bytes(self.u.mem_read(FB,stride*8))

class RenderTests(unittest.TestCase):
    def test_01_groups_and_actual_native_event_dispatch(self):
        for v in fw.VARIANTS:
            h=RenderH(v)
            for domain,wid,title in [(0,0x6a30,'Текст интерфейса'),(1,0x6a31,'Текст чтения')]:
                w=h.open(domain);self.assertEqual(h.rd(w+0x28,2),wid)
                h.draws.clear();h.call('paint',w);text=[x['text'] for x in h.draws]
                for label in (title,'Сглаживание','Насыщенность','По умолчанию'):self.assertIn(label,text)
                h.call('key',w,0x16,0);self.assertEqual(h.rd(h.rd(w+24)+0x24,2),2)
                h.call('key',w,0x21,0);self.assertEqual(h.rd(h.rd(w+24)+0x24,2),0)
                before=len(h.opens);h.call('paint',w);self.assertEqual(len(h.opens),before)
                h.call('key',w,6,0)
    def test_02_four_controls_independent_and_persistent(self):
        for v in fw.VARIANTS:
            h=RenderH(v);h.native_files()
            for domain,field,value,wanted in [(0,0,2,(2,0,0,0)),(0,1,4,(2,4,0,0)),(1,0,1,(2,4,1,0)),(1,1,3,(2,4,1,3))]:
                parent,choice=h.choose(domain,field,value);self.assertIn(choice,h.destroyed);self.assertEqual(h.values(),wanted)
                cold=RenderH(v);cold.native_files();cold.fs.update(h.fs);cold.ready();self.assertEqual(cold.rd(cold.manager+4),0 if wanted[2]==1 else 2)
                w=cold.open(domain);cold.wr(cold.rd(w+24)+0x24,field,2);cold.call('key',w,0x102,0);c=cold.created[-1][0]
                self.assertEqual(cold.rd(cold.rd(c+24)+0x24,2),value)
            self.assertEqual(h.refreshes,[3,3]);self.assertEqual(h.rd(literal(h.raw,match(h.raw,v,0x6020d91c,12))),225)
    def test_03_default_reset_only_selected_domain(self):
        for v in fw.VARIANTS:
            h=RenderH(v);h.fs[FILE]=cfg(1,4,3,2);h.ready()
            for domain,expected in [(0,(0,0,3,2)),(1,(0,0,0,0))]:
                w=h.open(domain);h.wr(h.rd(w+24)+0x24,2,2);h.call('key',w,0x102,0);self.assertEqual(h.values(),expected)
    def test_04_bad_records_and_backup_recovery(self):
        for v in fw.VARIANTS:
            for bad in (b'bad',cfg(4,0,0,0),cfg(0,5,0,0),cfg(0,0,4,0),cfg(0,0,0,5),cfg()[:-1]+b'!'):
                h=RenderH(v);h.fs[FILE]=bad;h.ready();w=h.open(0);h.call('key',w,0x102,0);c=h.created[-1][0];self.assertEqual(h.rd(h.rd(c+24)+0x24,2),0)
            h=RenderH(v);h.fs[FILE]=b'bad';h.fs[FILE[:-3]+'BAK']=cfg(2,1,3,2);h.ready()
            self.assertEqual(h.rd(h.manager+4),2);self.assertEqual(h.rd(literal(h.raw,match(h.raw,v,0x6020d91c,12))),150)
            h.draws.clear();h.call('paint',h.open(0));self.assertIn('Восстановлено из копии',[x['text'] for x in h.draws])
    def test_05_save_failures_keep_live_profile(self):
        for v in fw.VARIANTS:
            for failure in ('short','close','open'):
                h=RenderH(v);h.fs[FILE]=cfg(2,0,0,0);h.ready()
                if failure=='short':h.short_write=True
                elif failure=='close':h.fail_close=True
                else:h.fail_open.add(('D:\\.dexp-config\\RENDER.NEW','wb'))
                p,c=h.choose(0,1,4);self.assertNotIn(c,h.destroyed);self.assertEqual(h.values(),(2,0,0,0))
                h.draws.clear();h.call('paint',c);self.assertIn('Не удалось сохранить',[x['text'] for x in h.draws])
    def test_06_ui_contexts_and_temporary_context_isolation(self):
        for v in fw.VARIANTS:
            h=RenderH(v);s=h.api['render_ui_state'];one=0x71600000;two=0x71604000;temporary=0x71608000
            for c in (one,two,temporary):
                for off,value in [(0x44,1),(0x48,1),(0x4c,1),(0x58,1)]:h.wr(c+off,value)
            h.wr(s+8,one);h.wr(s+0x18,two)
            for mode,flags in [(1,0x20200),(2,0x200),(3,0x10200),(0,0x10200)]:
                h.choose(0,0,mode)
                for c in (one,two):self.assertEqual(h.rd(c+0x40),flags)
                h.call(h.api['font_update'],temporary);self.assertEqual(h.rd(temporary+0x40),0x10200)
            self.assertEqual(h.refreshes,[])
    def test_07_pixel_saturation_monotonic_black_white_and_no_io(self):
        for v in fw.VARIANTS:
            h=RenderH(v);h.ready();previous=None
            for level in range(5):
                h.choose(0,1,level);before=len(h.opens)
                for tag in (0,0xe1,0xe3):
                    pixels=h.pixel_probe(tag);self.assertEqual(pixels[255],0);self.assertEqual(pixels[0],255)
                    self.assertTrue(all(pixels[i]>=pixels[i+1] for i in range(10,255)))
                actual=h.pixel_probe(0xe3)
                if previous:self.assertTrue(all(a<=b for a,b in zip(actual[:256],previous[:256])))
                previous=actual;white=h.pixel_probe(0xe3,255,True);self.assertEqual(white[255],255);self.assertEqual(len(h.opens),before)
    def test_08_clipping_and_legacy_default_pixels(self):
        for v in fw.VARIANTS:
            h=RenderH(v);h.ready()
            for tag in (0,0xe1,0xe3):
                p=h.pixel_probe(tag)
                for c in range(256):self.assertEqual(p[c],255 if c<=10 else (255-c if tag==0 else (255-c)*(256-c)//256))
            for left,top,width,height,start in [(20,0,55,1,0),(10,1,100,2,0),(100,0,30,4,80),(0,0,30,2,0)]:
                p=h.pixel_probe(0xe4,rows=4,rect=(left,top,width,height),start=start)
                for y in range(4):
                    for x in range(256):
                        offset=start+y*512+x;within=top<=y<top+height and left<=start+x<left+width
                        if not within:self.assertEqual(p[offset],255,(v,left,top,width,height,start,x,y))
    def test_09_reader_hooks_override_without_touching_ui(self):
        for v in fw.VARIANTS:
            h=RenderH(v);h.ready();weight=literal(h.raw,match(h.raw,v,0x6020d91c,12));entry=h.m['render']['entries']
            for selected in range(4):
                h.choose(1,0,selected)
                for requested in range(3):h.call(entry['aa'],h.manager,requested);self.assertEqual(h.rd(h.manager+4),selected-1 if selected else requested)
            for selected in range(5):
                h.choose(1,1,selected)
                for requested in (0,100,300):h.call(entry['weight'],requested);self.assertEqual(h.rd(weight),75*selected if selected else requested)
    def test_10_native_book_menu_row_and_command(self):
        for v in fw.VARIANTS:
            h=RenderH(v);h.ready();m=h.m['render'];self.assertEqual(m['menu']['count'],9)
            words=[h.rd(m['menu']['table']+i*12+4) for i in range(9)];self.assertEqual(words[7],0x6a40);self.assertEqual(words[8],0xa2b1)
            w=h.alloc(128);c=h.alloc(0x48);h.wr(w+0x18,c);h.wr(w+0x28,0x321a,2);h.wr(c+0x2c,9)
            for index in (0,5,6,8):h.wr(c+0x24,index,2);self.assertEqual(h.call(m['entries']['command'],w,0x141,0),73)
            h.wr(c+0x24,7,2);h.call(m['entries']['command'],w,0x141,0);self.assertEqual(h.rd(h.created[-1][0]+0x28,2),0x6a31)
            n=len(h.created);h.call(m['entries']['command'],w,0x140,0);self.assertEqual(len(h.created),n)
    def test_11_disabled_module_pixel_fallback_no_config_io(self):
        for v in fw.VARIANTS:
            h=RenderH(v);p=h.pixel_probe();self.assertEqual(p[255],0);self.assertEqual(h.rd(h.m['module_cache']),0);self.assertFalse(h.opens)
    def test_12_card_profile_loads_without_changing_other_records(self):
        for v in fw.VARIANTS:
            h=RenderH(v);file='E:\\.DEXP-CONFIG\\RENDER.CFG';h.fs[file]=cfg(3,2,1,4);h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET']=b'S0';h.ready()
            h.choose(0,1,1);self.assertEqual(struct.unpack('<8I',h.fs[file])[2:6],(3,1,1,4));self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET'],b'S0')
    def test_13_native_font_menu_constructor_and_label(self):
        for v in fw.VARIANTS:
            h=RenderH(v);h.ready();entry=h.m['render']['menu']['constructor'];h.populated=None
            for off,name in [(0x88,'render_native_create'),(0xa8,'render_native_message'),(0xcc,'render_native_show')]:
                h.callbacks[target(h.raw,entry+off)]=name
            h.call(entry,WIN);self.assertEqual(h.populated,(h.native_menu,9,h.m['render']['menu']['table']))
            color=h.alloc(8);h.u.mem_write(color,bytes([255,0,0xe3,0,255,255,8,0]));h.draws.clear()
            h.call_stack(h.m['reading']['entries']['label'],[h.native_menu,0x6a40,80,112,0,0,22,color,580])
            self.assertEqual(h.draws[-1]['kind'],'utf_draw');self.assertEqual(h.draws[-1]['text'],'Отрисовка текста')
    def test_14_native_reader_refresh_preserves_current_font(self):
        for v in fw.VARIANTS:
            h=RenderH(v);h.select_file(slot=3);h.ready();d=h.descriptor(3);wanted=h.strings(d);h.free_descriptor(d)
            h.callbacks.pop(h.api['render_font_reset']);entry=h.api['render_font_reset'];active=target(h.raw,entry+8)
            state=literal(h.raw,active);book=h.alloc(128);view=h.alloc(128);h.wr(state+12,book);h.wr(book+20,view);h.wr(view+0x40,0,1)
            h.posted=[];h.callbacks[target(h.raw,entry+0x58)]='render_native_post'
            h.choose(1,1,3);self.assertEqual(len(h.posted),1);self.assertEqual(h.posted[0][1],0x8176);self.assertEqual(h.posted[0][3],wanted)
            h.free_descriptor(h.posted[0][2]);h.wr(view+0x40,1,1);h.choose(1,0,1);self.assertEqual(len(h.posted),1)
    def test_15_module_missing_book_settings_row_exits_safely(self):
        for v in fw.VARIANTS:
            h=RenderH(v);w=h.alloc(128);c=h.alloc(0x78);h.wr(w+0x18,c);h.wr(c+0x24,7,2)
            h.call(h.m['render']['entries']['command'],w,0x141,0);self.assertIn(w,h.closed);self.assertFalse(h.opens)
            h.ready();h.callbacks.pop(h.api['render_original_command']);h.wr(c+0x24,8,2);h.wr(c+0x2c,9);h.closed.clear()
            before=len(h.opens);h.call(h.m['render']['entries']['command'],w,0x141,0)
            self.assertIn(w,h.closed);self.assertFalse(h.refreshes);self.assertEqual(len(h.opens),before)

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(RenderTests))
    evidence={'passed':result.wasSuccessful(),'methods':result.testsRun,'cpu':'ARM926EJ-S','ARM_calls':base_harness.INVOCATIONS,
              'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS},
              'modules':{v:fw.digest((HERE/(v+'-SLEEP.BIN')).read_bytes()) for v in fw.VARIANTS},
              'physical_device_tested':False,'native_file_wrappers':True,'native_gui_dispatcher':True,
              'native_font_update':True,'native_reader_AA_and_weight':True,'native_font_reset_wrapper':True,'native_font_menu_constructor':True,
              'fixtures':['filesystem backend','GUI creation/raster','reader cache cleanup','book font-reset event delivery','font parser']}
    (HERE/'render-verification.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8');raise SystemExit(0 if result.wasSuccessful() else 1)
