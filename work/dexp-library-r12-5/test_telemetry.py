"""Observe RAM counters under native sleep entry and the Information painter."""
import json, struct, sys, unittest
from native_sleep import HERE, fw, target, literal
from wake_power import STATS, RESUME, INK
sys.path.insert(0,str(HERE.parent/'dexp-sleep-audit-r12-4'))
from audit import Bench, STACK, REGS
from test_sleep import battery_minutes

REPORT = {}
WINDOW = 0x71004000

class Panel(Bench):
    def stats(self):
        return struct.unpack('<4HI',self.u.mem_read(STATS,12))

    def hook(self,u,pc,size,user):
        if pc == 0x600495a4 + self.s and getattr(self,'interrupt_before_scu',False):
            self.wr(self.state+0x48,1)
        if pc == getattr(self,'bitmap',None):
            self.panel_image=tuple(self.r(i) for i in range(3))
            self.ret()
            return
        if pc == getattr(self,'sid',None):
            self.labels[self.rd(self.r(13))]=(self.r(1),self.r(2))
            self.ret()
            return
        if pc == 0x600794fc + (-28 if self.s else 0):
            args=[self.rd(self.r(13)+n) for n in range(0,20,4)]
            text=bytes(u.mem_read(args[0],100)).decode('utf-16le',errors='replace').partition('\0')[0]
            self.drawn.append(([self.r(n) for n in range(4)],text,args[1:3],bytes(u.mem_read(args[3],8)),args[4]))
            self.ret(14)
            return
        return super().hook(u,pc,size,user)

    def paint(self):
        self.drawn=[]
        self.labels={}
        self.panel_image=None
        paint=target(self.raw,target(self.raw,0x6002235c)+16)
        self.bitmap=target(self.raw,paint+0xb4)
        self.sid=target(self.raw,target(self.raw,paint+0xd4)+0x88)
        self.hooks[target(self.raw,0x60022340)]='clear'
        frame=0x3d0 if self.s else 0x3d8
        self.u.reg_write(REGS[13],STACK)
        self.u.reg_write(REGS[0],WINDOW)
        self.u.mem_write(WINDOW,bytes(0x60))
        self.u.emu_start(0x60022308,RESUME,count=50000)
        assert self.r(15)==RESUME and self.r(4)==WINDOW and self.r(13)==STACK-32-frame
        assert self.r(5)==self.r(13)+(0x304 if self.s else 0x30c)
        assert self.panel_image==(99,284,0xb458)
        assert self.labels[41407]==(123,364) and self.labels[41406]==(123,434)
        return self.drawn

class Diagnostics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.units={}
        for v in fw.VARIANTS:
            raw=(HERE/(v+'.rkw')).read_bytes()
            vm=Panel(raw)
            assert vm.stats()==(0,0,0,0,0)
            cls.units[v]=vm
            REPORT[v]={}

    def setUp(self):
        for vm in self.units.values():
            vm.u.mem_write(STATS,bytes(12))

    def test_manual_and_auto_after_frequency_veto(self):
        for v,vm in self.units.items():
            for auto in (False,True):
                vm.u.mem_write(STATS,bytes(12))
                vm.start()
                vm.enter(auto)
                vm.guard('frequency',True)
                vm.wr(vm.freq-4,0x21)
                vm.service(vm.origin+1000)
                self.assertEqual(vm.stats(),(0,1,0,0,0x21))
                vm.wr(vm.freq-4,0)
                vm.guard('frequency',False)
                vm.service(vm.origin+2000)
                self.assertEqual(vm.stats(),(1,1,628,300,0x21))
                self.assertEqual(vm.stops,[['alarm_min',300]])
                vm.service(vm.origin+3000)
                self.assertEqual(vm.stats(),(2,1,628,300,0x21))
                REPORT[v]['auto' if auto else 'manual']=vm.stats()

    def test_cached_samples_and_deadline(self):
        for v,vm in self.units.items():
            for sample in [628,610,600,589,567,560]:
                vm.start(adc=sample)
                vm.enter()
                vm.service(1000)
                self.assertEqual(vm.stats()[2:4],(sample,battery_minutes(sample)))
            vm.start(adc=628,off=3600)
            vm.enter()
            vm.service(1000)
            self.assertEqual(vm.stats()[2:4],(628,60))

    def test_no_screen_or_skipped_stop(self):
        for v,vm in self.units.items():
            table=literal(vm.raw,0x602b44fc+(0x244 if vm.s else 0))
            vm.start()
            vm.guard('frequency',True)
            vm.service(1000)
            self.assertEqual(vm.stats(),(0,0,0,0,0))
            vm.start()
            vm.wr(table+4,9,2)
            vm.service(1000)
            self.assertEqual(len(vm.stops),1)
            self.assertEqual(vm.rd(table+4),0x00090001)
            self.assertEqual(vm.stats(),(0,0,0,0,0))
            vm.start()
            vm.enter()
            vm.wr(table+4,9,2)
            vm.service(1000)
            self.assertEqual(len(vm.stops),1)
            self.assertEqual(vm.rd(table+4),0x00090009)
            self.assertEqual(vm.stats()[0],1)
            REPORT[v]['first_tick_after_full_resume']={'page':1,'wallpaper':9,'reload':9}
            vm.u.mem_write(STATS,bytes(12))
            vm.start()
            vm.enter()
            # The flag is reset on entry. Inject an interrupt just before
            # the native decision, as if a GPIO interrupt arrived in setup.
            vm.interrupt_before_scu=True
            try:
                vm.service(1000)
            finally:
                vm.interrupt_before_scu=False
            self.assertEqual(len(vm.stops),0)
            self.assertEqual(vm.stats()[0],0)

    def test_full_line_native_printf_ascii_utf16(self):
        for v,vm in self.units.items():
            texts=[]
            for sample in [(0,0,0,0,0),(2,1,628,300,0x21),(65535,65535,1023,300,0xffffffff)]:
                s,f,a,t,p=sample
                vm.u.mem_write(STATS,struct.pack('<4HI',*sample))
                label=f'S{s} F{f} P{p:X} A{a} T{t}'
                self.assertLessEqual(len(label)*14,512)
                self.assertEqual(vm.paint(),[([WINDOW,123,412,512],label,[32767,14],INK,0)])
                self.assertEqual(vm.stats(),sample)
                texts.append(label)
            REPORT[v]['panel']=texts
            REPORT[v]['panel_rect']=[123,412,512,14]
            REPORT[v]['background_and_labels']=[vm.panel_image,vm.labels]

if __name__=='__main__':
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Diagnostics))
    if r.wasSuccessful():
        (HERE/'telemetry-verification.json').write_text(json.dumps(dict(
            passed=True,methods=r.testsRun,files={v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS},
            fixtures=['RTC transport','SCU return','cached ADC','draw call boundary','locks and external I/O'],
            hardware_tested=False,observations=REPORT),indent=2))
    raise SystemExit(not r.wasSuccessful())
