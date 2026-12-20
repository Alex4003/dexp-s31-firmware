"""Final-destination verification through the actual native file wrappers."""
import json,struct,sys,unittest
from test_picker import H,WIN,HERE,fw

def path_record(s):return struct.pack('<IHH',0x31504c53,len(s),0)+(s+'\0').encode('utf-16le')

class FaultH(H):
    corrupt_path_once=False
    def hook(self,u,pc,size,user):
        name=self.callbacks.get(pc)
        if name=='backend_write' and self.corrupt_path_once and self.handles[self.r(3)][0].upper()=='D:\\.DEXP-CONFIG\\SLEEP.PTH':
            self.corrupt_path_once=False;self.corrupt_write=True
            try:super().hook(u,pc,size,user)
            finally:self.corrupt_write=False
            return
        super().hook(u,pc,size,user)

class SaveTests(unittest.TestCase):
    def setup(self,v):
        h=FaultH(v);h.native_files();choice,drive=h.picker();menu=h.rd(drive+0x18)
        file='D:\\Screens\\иной файл.bmp';ptr=h.alloc(100);h.u.mem_write(ptr,(file+'\0').encode('utf-16le'))
        old=path_record('D:\\old.bmp');h.fs['D:\\.DEXP-CONFIG\\SLEEP.PTH']=old;h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET']=b'S0'
        return h,menu,file,ptr,old
    def test_write_success_reads_final_path_and_enables_it(self):
        for v in fw.VARIANTS:
            h,menu,file,ptr,old=self.setup(v)
            self.assertEqual(h.call(h.export('save'),menu,ptr),1)
            self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.PTH'],path_record(file));self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET'],b'S1')
            self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.BAK'],old)
            dest=[mode for path,mode in h.opens if path.upper()=='D:\\.DEXP-CONFIG\\SLEEP.PTH'];self.assertEqual(dest[-2:],['wb','rb'])
    def test_corrupt_final_write_is_detected_and_previous_path_restored(self):
        for v in fw.VARIANTS:
            h,menu,file,ptr,old=self.setup(v);h.corrupt_path_once=True
            self.assertEqual(h.call(h.export('save'),menu,ptr),0)
            self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.PTH'],old);self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET'],b'S0')
    def test_refused_final_write_does_not_report_success(self):
        for v in fw.VARIANTS:
            h,menu,file,ptr,old=self.setup(v);h.fail_open.add(('D:\\.DEXP-CONFIG\\SLEEP.PTH','wb'))
            self.assertEqual(h.call(h.export('save'),menu,ptr),0)
            self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.PTH'],old);self.assertEqual(h.fs['D:\\.DEXP-CONFIG\\SLEEP.SET'],b'S0')

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SaveTests))
    if result.wasSuccessful():(HERE/'persistence-verification.json').write_text(json.dumps({'methods':result.testsRun,'actual_native_file_wrappers':True,'final_destination_readback':True,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS}},indent=2),encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
