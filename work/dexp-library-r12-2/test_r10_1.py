"""Migration and real native fopen bridge, list SID call ABI and resource bounds."""
import json,struct,unittest,sys
from test_fonts import UI
from test_picker import H,WIN,STACK,HERE,fw
from native_patch import Asm,branch
from headers import patch,RIDS
from native_sleep import BASE_DIR

def mapped(p):return p[:3]+'.dexp-config\\'+p[3:]
class Storage(UI):
    def __init__(self,v):
        super().__init__(v);self.attribute_calls=[];self.attr=bytes([0,0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18]);self.no_dir=False
    def hook(self,u,pc,size,user):
        n=self.callbacks.get(pc)
        if n=='mkdir' and self.no_dir:self.ret(255);return
        if n=='attr_get':self.u.mem_write(self.r(1),self.attr);self.ret(0);return
        if n=='attr_set':
            self.attribute_calls.append((self.text(self.r(0)),bytes(self.u.mem_read(self.r(1),20)),self.r(2)));self.ret(0);return
        super().hook(u,pc,size,user)
    def ready_storage(self):self.put_module();self.call(self.m['module_loader']);self.call(self.export('ui_ready'),steps=2000000)
    def fopen(self,path,mode='rb'):
        p=self.alloc(2*(len(path)+1));self.u.mem_write(p,(path+'\0').encode('utf-16le'));m=self.alloc(4);self.u.mem_write(m,mode.encode()+b'\0');a=Asm();a.push(0x4070);a.l(12,self.m['reading']['entries']['open']);a.e(0xe12fff3c);a.mr(4,0);a.cmp(0,0);a.b('end',cond=0);a.l(12,self.api['close']);a.e(0xe12fff3c);a.mark('end');a.mr(0,4);a.pop(0x8070);at=0x71190000;self.u.mem_write(at,a.build(at));return self.call(at,p,m)
    def close(self,h):self.call(self.api['close'],h)

class FixTests(unittest.TestCase):
    def test_move_all_named_records_and_hide_preserving_metadata(self):
        for v in fw.VARIANTS:
            h=Storage(v);names=[n+e for n in ('SLEEP','POWEROFF','UIFONT') for e in ('.SET','.PTH','.NEW','.BAK')]+[f'{n}{i}{e}' for n,count in [('READ',6),('CSS',8)] for i in range(count) for e in ('.CFG','.NEW','.BAK')]+['customization.ini']
            for d in 'DE':
                for i,n in enumerate(names):h.fs[d+':\\'+n]=bytes([i])*((i+1)*65)
            before={p:b for p,b in h.fs.items() if p[0] in 'DE'};h.fs['D:\\Notes.txt']=b'mine';h.ready_storage()
            for p,b in before.items():self.assertNotIn(p,h.fs);self.assertEqual(h.fs[mapped(p)],b)
            self.assertEqual(h.fs['D:\\Notes.txt'],b'mine');self.assertEqual(len(h.attribute_calls),2)
            for p,b,wide in h.attribute_calls:self.assertTrue(p.endswith('.dexp-config'));self.assertEqual(wide,1);self.assertEqual(b[1],1);self.assertEqual(b[:1]+b[2:],h.attr[:1]+h.attr[2:])
            after=dict(h.fs);h.call(h.export('ui_ready'));self.assertEqual(dict(h.fs),after)
    def test_conflicts_keep_current_config_and_preserve_root_as_legacy(self):
        for v in fw.VARIANTS:
            h=Storage(v);h.fs['D:\\SLEEP.SET']=b'S0';h.fs[mapped('D:\\SLEEP.SET')]=b'S1';h.ready_storage();self.assertEqual(h.fs[mapped('D:\\SLEEP.SET')],b'S1');self.assertEqual(h.fs['D:\\.dexp-config\\legacy0-SLEEP.SET'],b'S0');self.assertNotIn('D:\\SLEEP.SET',h.fs)
    def test_readback_or_write_failure_never_deletes_root(self):
        for v in fw.VARIANTS:
            for flag in ('short_write','corrupt_write','fail_close'):
                h=Storage(v);h.fs['D:\\READ0.CFG']=bytes(range(256))*5;setattr(h,flag,True);h.ready_storage();self.assertEqual(h.fs['D:\\READ0.CFG'],bytes(range(256))*5)
    def test_existing_hidden_records_are_read_without_migration_and_native_sleep_uses_them(self):
        for v in fw.VARIANTS:
            h=Storage(v);h.fs[mapped('D:\\SLEEP.SET')]=b'S0';h.put_module();self.assertEqual(h.rd(h.m['module_cache']),0);self.assertEqual(h.call('read'),0);self.assertNotEqual(h.rd(h.m['module_cache']),0)
            self.assertTrue(any(p.lower()==mapped('D:\\SLEEP.SET').lower() and m=='rb' for p,m in h.opens));self.assertFalse(h.attribute_calls)
    def test_unavailable_directory_and_nonconfiguration_paths(self):
        for v in fw.VARIANTS:
            h=Storage(v);h.no_dir=True;h.fs['D:\\SLEEP.SET']=b'S0';h.ready_storage();self.assertEqual(h.fs['D:\\SLEEP.SET'],b'S0');self.assertEqual(h.fopen('D:\\SLEEP.SET','wb'),0)
            h.fs['D:\\Other.CFG']=b'untouched';f=h.fopen('D:\\Other.CFG');self.assertTrue(f);self.assertEqual(h.fs['D:\\Other.CFG'],b'untouched')
    def test_native_fopen_wrapper_and_cold_read_use_hidden_path(self):
        for v in fw.VARIANTS:
            h=Storage(v);h.native_files();h.fs[mapped('D:\\CSS4.CFG')]=b'abc';h.put_module();h.call(h.m['module_loader']);f=h.fopen('D:\\CSS4.CFG');self.assertTrue(f);self.assertEqual(h.opens[-1][0].lower(),mapped('D:\\CSS4.CFG').lower())
    def test_header_native_sid_call_and_nonheader_are_separate(self):
        for v in fw.VARIANTS:
            h=H(v);h.put_module();h.call(h.m['module_loader']);h.callbacks[h.api['original_sid']]='sid_draw';color=h.alloc(8);h.u.mem_write(color,bytes([255])*8)
            for header,expected_y,expected_x in [(True,9,220),(False,21,326)]:
                a=Asm();a.push(0x4010);a.sub(13,13,16);a.l(12,0xa0cf);a.store(12,13);a.mov(12,24);a.store(12,13,4);a.l(12,color);a.store(12,13,8);a.mov(12,0);a.store(12,13,12);a.l(12,h.m['reading']['entries']['sid']);a.e(0xe12fff3c);a.add(13,13,16);a.pop(0x8010)
                at=h.api['header0_start']+0x40 if header else 0x71180000;h.u.mem_write(at,a.build(at));h.draws.clear();h.call(at,WIN,326,21,270);self.assertEqual(h.draws[-1]['x'],expected_x);self.assertEqual(h.draws[-1]['y'],expected_y);self.assertEqual(h.draws[-1]['font'],18 if header else 24)
    def test_counter_right_edge_vertical_center_all_angles(self):
        for v in fw.VARIANTS:
            h=H(v);h.put_module();h.call(h.m['module_loader']);out=h.alloc(100)
            for angle,width in [(0,758),(90,1024),(180,758),(270,1024)]:
                h.wr(WIN+0x34,angle);h.wr(WIN+0x24,width,2);h.draws.clear();h.call(h.export('list_pages'),out,WIN,10,123);d=h.draws[-1];self.assertEqual(d['x']+d['width'],width-12);self.assertEqual(d['y'],9)
                h.draws.clear();h.call(h.export('list_pages'),out,WIN,1,1);self.assertFalse(h.draws)
    def test_real_list_strips_are_full_width_and_36_pixels(self):
        m=json.loads((BASE_DIR/'manifest.json').read_text());vol=fw.Fat16(memoryview((BASE_DIR/m['image_filename']).read_bytes())[fw.VOLUME:-32]);e=vol.files()['RESOURCE/BID/BMP0.BIN'];base=vol.read(e[1],e[2]);new=patch(base)
        for rid in RIDS:
            off,n=fw.bitmap_record(new,rid-0xb000);self.assertEqual(struct.unpack_from('<HH',new,off),(758,36));self.assertEqual(new[off+14:off+n],bytes(758*36))

if __name__=='__main__':
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(FixTests))
    if r.wasSuccessful():(HERE/'r10-1-verification.json').write_text(json.dumps({'methods':r.testsRun,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS},'hardware_tested':False},indent=2))
    sys.exit(0 if r.wasSuccessful() else 1)
