"""Shutdown before/paint/destroy and the real native bitmap/damage pipeline."""
import json,struct,sys,unittest
from test_picker import H,WIN,CTX,STOP,REGS,HERE,fw,bmp
from native_sleep import literal,target,Asm,BIAS,match

FB=0x74000000;DC=0x71500000

class Shutdown(H):
    def __init__(self,v):
        super().__init__(v);self.native_files();self.original_calls=[];self.refresh_events=[];self.fs_offline=False
        raw=fw.resource_file(v+'/BASE.RKW');self.core=0 if v=='SYSTEM' else -28
        for name,entry in self.m['off']['entries'].items():
            if name!='resource':self.callbacks[entry+4]='original_'+name
        self.callbacks[target(raw,self.api['window_bitmap']+0x38)]='resource_handle'
        self.callbacks[0x60067cc4+self.core]='dc_pixels'
        self.gate=match(raw,v,0x6008783c,16)
        self.callbacks[match(raw,v,0x600a3a54,16)]='timer_schedule'
        self.callbacks[match(raw,v,0x600a55d4,16)]='cache'
        self.u.mem_map(FB,0x100000);self.u.mem_write(FB,bytes([63])*(758*1024))
        width=literal(raw,0x60077be4+self.core);height=literal(raw,0x60077bf4+self.core);frame=literal(raw,0x60077c04+self.core)
        self.wr(width,758,2);self.wr(height,1024,2);self.wr(frame,FB)
        self.bounds={k:literal(raw,at+self.core) for k,at in (('left',0x6007863c),('top',0x60078604),('right',0x60078650),('bottom',0x6007861c))}
        for k,value in (('left',758),('top',1024),('right',0),('bottom',0)):self.wr(self.bounds[k],value,2)
        table=literal(raw,0x60065104+self.core);self.wr(table+4*4,DC)
        for off,value in ((8,758),(0xc,758),(0xe,1024),(0x20,758),(0x22,1024)):self.wr(DC+off,value,2)
        self.wr(DC+0x34,1);self.wr(DC+0x7c,1);self.wr(DC+0xa0,FB)
        self.wr(WIN+0x40,0x400);self.wr(WIN+0x1c,0x20003)
        self.wr(literal(raw,0x60078784+self.core),1)
        self.damage=literal(raw,0x600787d0+self.core);self.u.mem_write(self.damage,bytes(40))
    def hook(self,u,pc,size,user):
        name=self.callbacks.get(pc)
        if self.fs_offline and name in ('backend_open','open'):raise AssertionError('late filesystem access during poweroff paint/destroy')
        if name in ('original_create','original_paint','original_destroy'):
            self.original_calls.append(name);mask={'original_create':[14],'original_paint':[4,5,14],'original_destroy':[4,14]}[name]
            sp=self.r(13)
            for i,reg in enumerate(mask):self.u.reg_write(REGS[reg],self.rd(sp+4*i))
            self.u.reg_write(REGS[13],sp+4*len(mask));self.ret(1);return
        if name=='resource_handle':self.ret(0);return
        if name=='dc_pixels':self.ret(FB);return
        if name=='timer_schedule':self.refresh_events.append((self.r(0),self.r(1),self.r(2)));self.ret(1);return
        super().hook(u,pc,size,user)
    def refresh_gate(self):
        a=Asm();a.push(0x4070);a.l(4,self.damage);a.mov(5,0);a.l(12,self.gate);a.e(0xe12fff1c)
        at=0x71180000;self.u.mem_write(at,a.build(at));self.call(at)

def record(path):return struct.pack('<IHH',0x31504c53,len(path),0)+(path+'\0').encode('utf-16le')

class PoweroffTests(unittest.TestCase):
    def test_native_bitmap_reaches_damage_and_refresh_gate(self):
        good,expected=bmp();expected=expected.replace(b'\x7f',b'\x7e')
        for v in fw.VARIANTS:
            h=Shutdown(v);h.put_module();h.fs['D:\\.DEXP-CONFIG\\POWEROFF.SET']=b'S1';h.fs['D:\\.DEXP-CONFIG\\POWEROFF.PTH']=record('D:\\Моя заставка.bmp');h.fs['D:\\Моя заставка.bmp']=good
            self.assertEqual(h.call(h.m['off']['entries']['create']),1)
            self.assertEqual(h.original_calls,['original_create']);pixels=h.rd(h.export('off_pixels'));self.assertTrue(pixels)
            h.fs_offline=True;h.call(h.m['off']['entries']['paint'],WIN)
            self.assertEqual(bytes(h.u.mem_read(FB,758*1024)),expected)
            self.assertEqual(tuple(h.rd(h.damage+32+2*i,2) for i in range(4)),(0,0,758,1024))
            h.refresh_gate();self.assertEqual(h.refresh_events[-1][1:],(502,0))
            h.call(h.m['off']['entries']['destroy'],WIN);self.assertEqual(h.rd(h.export('off_pixels')),0);self.assertNotIn(pixels,h.live)
            self.assertEqual(h.original_calls,['original_create','original_destroy'])
    def test_previous_gray_method_has_no_surface_damage(self):
        for v in fw.VARIANTS:
            h=Shutdown(v);pixels=h.alloc(758*1024);h.u.mem_write(pixels,bytes([77])*(758*1024));rect=h.alloc(8);h.u.mem_write(rect,struct.pack('<4H',0,0,758,1024))
            h.call(h.r6['external_screens']['api']['gray'],0,0,pixels,rect)
            self.assertEqual(h.rd(h.bounds['right'],2),758);self.assertEqual(bytes(h.u.mem_read(h.damage,40)),bytes(40))
            h.refresh_gate();self.assertFalse(h.refresh_events);self.assertEqual(h.rd(h.bounds['right'],2),0)
    def test_default_missing_file_and_module_keep_native_shutdown(self):
        for v in fw.VARIANTS:
            for mode in ('default','missing','bad','module'):
                h=Shutdown(v)
                if mode!='module':h.put_module()
                if mode in ('missing','bad'):
                    h.fs['D:\\.DEXP-CONFIG\\POWEROFF.SET']=b'S1';h.fs['D:\\.DEXP-CONFIG\\POWEROFF.PTH']=record('D:\\missing.bmp')
                    if mode=='bad':h.fs['D:\\missing.bmp']=b'invalid'
                h.call(h.m['off']['entries']['create']);h.fs_offline=True;h.call(h.m['off']['entries']['paint'],WIN);h.call(h.m['off']['entries']['destroy'],WIN)
                self.assertEqual(h.original_calls,['original_create','original_paint','original_destroy'])
    def test_poweroff_menu_setting_does_not_change_sleep(self):
        for v in fw.VARIANTS:
            h=H(v);h.put_module();h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET']=b'S1';h.fs['D:\\.DEXP-CONFIG\\SLEEP.PTH']=record('D:\\sleep.bmp');before=dict(h.fs)
            h.call(h.m['module_loader']);h.call(h.export('open_wallpapers'),WIN);group=h.created[-1][0];h.call('key',group,0x21,0);h.call('key',group,0x102,0);w=h.created[-1][0]
            self.assertEqual(h.rd(w+0x28,2),0x6a22);h.draws.clear();h.call(h.export('paint_choice'),w)
            self.assertEqual(h.draws[0]['text'],'Выключение');self.assertEqual([d['text'] for d in h.draws if d['y']<802][-1],'По умолчанию')
            h.call(h.export('choice_enter'),w);self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\POWEROFF.SET'],b'S0')
            for p in ('D:\\.DEXP-CONFIG\\SLEEP.SET','D:\\.DEXP-CONFIG\\SLEEP.PTH'):self.assertEqual(h.fs[p],before[p])

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(PoweroffTests))
    if result.wasSuccessful():(HERE/'poweroff-verification.json').write_text(json.dumps({'cpu':'ARM926EJ-S','methods':result.testsRun,'native_bitmap_and_damage_executed':True,'native_refresh_gate_executed':True,'late_io_rejected':True,'hardware_tested':False,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS}},indent=2),encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
