"""Observe RAM counters under native sleep entry and the Information painter."""
import json, struct, sys, unittest
from native_sleep import HERE, fw, target, literal
from wake_power import STATS, RESUME, INK
from wake_time import TIME, PENDING
sys.path.insert(0,str(HERE.parent/'dexp-sleep-audit-r12-4'))
from audit import Bench, STACK, REGS
from test_sleep import battery_minutes

REPORT = {}
WINDOW = 0x71004000

class Panel(Bench):
    def stats(self):
        return struct.unpack('<4HI',self.u.mem_read(STATS,12))

    def stamp(self):
        assert self.rd(PENDING,2)==0
        return tuple(self.u.mem_read(TIME,2))

    def hook(self,u,pc,size,user):
        if pc == 0x600495a4 + self.s and getattr(self,'interrupt_before_scu',False):
            self.wr(self.state+0x48,1)
        if self.peripherals.get(pc)==0x600495b0 and self.rd(self.state+0x24):
            # The bench records the programmed alarm then supplies a hardware
            # return. Optionally replace only the return time, before the
            # firmware performs its own clock read and deadline comparison.
            super().hook(u,pc,size,user)
            if getattr(self,'return_at',None) is not None:
                self.clock(*self.return_at,0)
                self.return_at=None
            return
        if self.hooks.get(pc)=='i2c_read':
            self.rtc_reads=getattr(self,'rtc_reads',0)+1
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
        reads=getattr(self,'rtc_reads',0)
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
        assert getattr(self,'rtc_reads',0)==reads
        return self.drawn

class Diagnostics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.units={}
        for v in fw.VARIANTS:
            raw=(HERE/(v+'.rkw')).read_bytes()
            vm=Panel(raw)
            assert vm.stats()==(0,0,0,0,0)
            assert vm.stamp()==(0,0)
            cls.units[v]=vm
            REPORT[v]={}

    def setUp(self):
        for vm in self.units.values():
            vm.u.mem_write(STATS,bytes(16))
            vm.return_at=None
            vm.interrupt_before_scu=False

    def test_manual_and_auto_after_frequency_veto(self):
        for v,vm in self.units.items():
            for auto in (False,True):
                vm.u.mem_write(STATS,bytes(16))
                vm.start()
                vm.enter(auto)
                vm.guard('frequency',True)
                vm.wr(vm.freq-4,0x21)
                vm.service(vm.origin+1000)
                self.assertEqual(vm.stats(),(0,1,0,0,0x21))
                self.assertEqual(vm.stamp(),(0,0))
                vm.wr(vm.freq-4,0)
                vm.guard('frequency',False)
                vm.service(vm.origin+2000)
                self.assertEqual(vm.stats(),(1,1,628,300,0x21))
                self.assertEqual(vm.stops,[['alarm_min',300]])
                self.assertEqual(vm.stamp(),(17,34))
                vm.service(vm.origin+3000)
                self.assertEqual(vm.stats(),(2,1,628,300,0x21))
                self.assertEqual(vm.stamp(),(22,34))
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
            self.assertEqual(vm.stamp(),(0,0))
            vm.start()
            vm.enter()
            vm.wr(table+4,9,2)
            vm.service(1000)
            self.assertEqual(len(vm.stops),1)
            self.assertEqual(vm.rd(table+4),0x00090009)
            self.assertEqual(vm.stats()[0],1)
            self.assertEqual(vm.stamp(),(17,34))
            REPORT[v]['first_tick_after_full_resume']={'page':1,'wallpaper':9,'reload':9}
            vm.u.mem_write(STATS,bytes(16))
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
            self.assertEqual(vm.stamp(),(0,0))

    def test_same_timer_different_return(self):
        for v,vm in self.units.items():
            cases=[]
            for at,expected,events in [(None,(14,53),[0xce]),((9,45),(9,45),[])]:
                vm.u.mem_write(STATS,bytes(16))
                vm.start(off=3600,adc=643)
                vm.clock(13,53,0)
                self.assertEqual(vm.paint()[0][1],'S0 F0 P0 A0 T0 C643 W00:00')
                vm.service(1000)
                self.assertEqual(vm.stamp(),(0,0))
                vm.service(2000)
                vm.return_at=at
                vm.service(3000)
                self.assertEqual(vm.stops,[['alarm_min',5],['alarm_min',55]])
                self.assertEqual([e[1] for e in vm.events],events)
                self.assertEqual(vm.stamp(),expected)
                self.assertEqual(vm.stats(),(1,0,643,55,0))
                vm.wr(vm.m['battery'],638,2)
                vm.clock(10,11,0)  # opening Information later must not change W
                h,m=expected
                label=vm.paint()[0][1]
                self.assertEqual(label,f'S1 F0 P0 A643 T55 C638 W{h:02}:{m:02}')
                cases.append(dict(panel=label,events=events,rtc=vm.stops))
            REPORT[v]['same_timer_different_return']=cases

    def test_midnight_and_one_shot(self):
        for v,vm in self.units.items():
            vm.start(adc=643)
            vm.clock(19,0,0)
            vm.enter()
            vm.service(1000)
            self.assertEqual(vm.paint()[0][1],'S1 F0 P0 A643 T300 C643 W00:00')
            vm.return_at=(5,3)
            vm.service(2000)
            self.assertEqual(vm.paint()[0][1],'S2 F0 P0 A643 T300 C643 W05:03')
            # No new counted SCU return. A standalone deadline check, a
            # screen-on idle stop or a skipped call must not replace W.
            vm.clock(7,15,0)
            vm.call(0x60048840+vm.s)
            self.assertEqual(vm.stamp(),(5,3))
            vm.start()
            vm.service(1000)
            self.assertEqual(vm.stamp(),(5,3))
            vm.start()
            vm.enter()
            vm.interrupt_before_scu=True
            try:
                vm.service(1000)
            finally:
                vm.interrupt_before_scu=False
            self.assertEqual(vm.stats()[0],2)
            self.assertEqual(vm.stamp(),(5,3))

    def test_overnight_without_shutdown(self):
        for v,vm in self.units.items():
            vm.start(off=0,adc=643)
            vm.clock(13,53,0)
            vm.enter()
            for i in range(1,5):
                if i==4:
                    vm.return_at=(9,45)
                vm.service(1000*i)
            self.assertEqual(vm.stops,[['alarm_min',300]]*4)
            self.assertEqual(vm.events,[])
            label=vm.paint()[0][1]
            self.assertEqual(label,'S4 F0 P0 A643 T300 C643 W09:45')
            REPORT[v]['overnight_simulated']=label

    def test_full_line_native_printf_ascii_utf16(self):
        for v,vm in self.units.items():
            texts=[]
            for sample,cache,h,m in [((0,0,0,0,0),0,0,0),((2,1,628,300,0x21),612,9,5),
                                     ((65535,65535,1023,300,0xffffffff),1023,23,59),
                                     ((65535,65535,65535,300,0xffffffff),65535,23,59)]:
                s,f,a,t,p=sample
                vm.u.mem_write(STATS,struct.pack('<4HI',*sample))
                vm.u.mem_write(TIME,bytes((h,m)))
                vm.wr(vm.m['battery'],cache,2)
                label=f'S{s} F{f} P{p:X} A{a} T{t} C{cache} W{h:02}:{m:02}'
                size=14 if len(label)<=512//14 else 10
                self.assertLessEqual(len(label)*size,512)
                self.assertEqual(vm.paint(),[([WINDOW,123,412,512],label,[32767,size],INK,0)])
                self.assertEqual(vm.stats(),sample)
                self.assertEqual(vm.stamp(),(h,m))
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
