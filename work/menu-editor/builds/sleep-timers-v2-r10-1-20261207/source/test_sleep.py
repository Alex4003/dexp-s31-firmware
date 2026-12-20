"""Run actual ARM926 IdleDetect, RTC drivers, deadline checker and idle dispatcher.

Only I2C register transport, OS locks, and poweroff event delivery are fixtures.
The SoC, physical RTC oscillator, display and current draw are not emulated.
"""
import argparse, itertools, json, struct, unittest
from inspect_firmware import HERE, STOCK, fw, locate, literal, target
from patch_sleep import plan_for, apply
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import *

STOP=0x73000000;STACK=0x72010000;CONFIG=0x71000000;NODE=0x71001000
REGS=[UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,
      UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,
      UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11,
      UC_ARM_REG_R12,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC]
INVOCATIONS=0
INPUT_DIR=None
OUTPUT_DIR=HERE

def bcd(x):return (x//10)*16+x%10
def decimal(x):return (x>>4)*10+(x&15)
def battery_minutes(x):
    if x>610:return 300
    if x>600:return 120
    if x>589:return 60
    if x>=568:return 30
    if x>560:return 10
    return 1


class VM:
    def __init__(self,raw):
        self.raw=raw;self.m=locate(raw);self.s=self.m['shift'];self.calls=0
        self.u=Uc(UC_ARCH_ARM,UC_MODE_ARM);self.u.ctl_set_cpu_model(UC_CPU_ARM_926)
        for at,size in [(0x60000000,0x1000000),(0x71000000,0x20000),(0x72000000,0x20000),(STOP,4096)]:self.u.mem_map(at,size)
        self.u.mem_write(fw.BIAS,raw)
        self.hooks={}
        for key,at in [('i2c_init',self.m['rtc_read']+0x20),('i2c_read',self.m['rtc_read']+0x34),
                       ('i2c_close',self.m['rtc_read']+0x38),('i2c_write',self.m['rtc_timer']+0x30),
                       ('lock',0x600498ac+self.s),('unlock',0x600498e0+self.s),
                       ('poweroff',0x600488b4+self.s)]:
            self.hooks[target(raw,at)]=key
        self.u.hook_add(UC_HOOK_CODE,self.hook)
        self.reset()

    def wr(self,p,v,n=4):self.u.mem_write(p,int(v&((1<<(8*n))-1)).to_bytes(n,'little'))
    def rd(self,p,n=4):return int.from_bytes(self.u.mem_read(p,n),'little')
    def r(self,n):return self.u.reg_read(REGS[n])
    def ret(self,value=0):
        lr=self.r(14)
        for n in (1,2,3,12):self.u.reg_write(REGS[n],0xdddd0000+n)
        self.u.reg_write(UC_ARM_REG_CPSR,(self.u.reg_read(UC_ARM_REG_CPSR)&0x0fffffff)|0x90000000)
        self.u.reg_write(REGS[0],value);self.u.reg_write(REGS[15],lr)
    def hook(self,u,pc,size,user):
        if pc==STOP:u.emu_stop();return
        if self.capture_callback and pc==self.m['backlight']:
            self.callbacks+=1;self.ret();return
        key=self.hooks.get(pc)
        if key is None:return
        a=[self.r(n) for n in range(4)]
        if key=='i2c_read':
            assert 0<=a[0]<16 and 0<a[2]<=16-a[0]
            u.mem_write(a[1],bytes(self.rtc[a[0]:a[0]+a[2]]))
        elif key=='i2c_write':
            assert 0<=a[0]<16 and 0<a[2]<=16-a[0]
            data=bytes(u.mem_read(a[1],a[2]));self.rtc[a[0]:a[0]+a[2]]=data
            self.writes.append((a[0],data.hex()))
        elif key=='poweroff':self.events.append(a)
        self.ret()
    def clock(self,h,m,sec=37):
        self.now=h*60+m;self.seconds=sec
        self.rtc[2:9]=bytes([bcd(sec),bcd(m),bcd(h),bcd(7),1,bcd(12),bcd(26)])
    def reset(self,manual=False,window=True,sleep=300,off=3600,battery=628,h=12,m=34,sec=37):
        self.rtc=bytearray(16);self.writes=[];self.events=[];self.callbacks=0;self.capture_callback=False
        self.u.mem_write(self.m['state'],bytes(0x50));self.u.mem_write(CONFIG,bytes(0x100))
        self.wr(self.m['settings_ptr'],CONFIG);self.wr(CONFIG+0x42,off,2);self.wr(CONFIG+0x70,sleep)
        self.wr(self.m['state']+8,1,2);self.wr(self.m['state']+0xc,0 if manual else 1,2)
        self.wr(self.m['state']+0x24,0x71002000 if window else 0)
        self.wr(self.m['battery'],battery,2);self.clock(h,m,sec)
    def call(self,addr,*args):
        global INVOCATIONS
        INVOCATIONS+=1;self.calls+=1
        for n in range(13):self.u.reg_write(REGS[n],0x44440000+n)
        saved={n:0x44440000+n for n in range(4,12)}
        for n,value in enumerate(args):self.u.reg_write(REGS[n],value)
        self.u.reg_write(REGS[13],STACK);self.u.reg_write(REGS[14],STOP)
        self.u.reg_write(UC_ARM_REG_CPSR,0x13)
        self.u.emu_start(addr,STOP+4,count=100000)
        assert self.r(15)==STOP,('instruction limit',hex(self.r(15)))
        assert self.r(13)==STACK
        for n,value in saved.items():assert self.r(n)==value,('callee register changed',n,hex(self.r(n)))
    def schedule(self):
        self.call(self.m['idle'])
        if self.rtc[1]&1:
            assert self.rtc[1]==1 and self.rtc[14]==0x82
            return ('timer',self.rtc[15])
        assert self.rtc[1]==2,('alarm not armed',self.rtc.hex())
        return ('alarm',(decimal(self.rtc[10])*60+decimal(self.rtc[9])-self.now)%1440)
    def expect(self,minutes):
        return ('timer',65-self.seconds) if minutes<=1 else ('alarm',minutes)


class SleepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vms={}
        for variant in fw.VARIANTS:
            raw=((INPUT_DIR/(variant+'-input.rkw')) if INPUT_DIR else (STOCK/variant/'BASE.RKW')).read_bytes()
            cls.vms[variant]=(VM(raw),VM(apply(raw,plan_for(raw,variant))))

    def test_01_reproduce_manual_minute_and_fix(self):
        for v,(old,new) in self.vms.items():
            old.reset(manual=True);new.reset(manual=True)
            self.assertEqual(old.schedule(),('timer',28),v)
            self.assertEqual(new.schedule(),('alarm',60),v)

    def test_02_battery_boundaries_unchanged(self):
        for v,(_,vm) in self.vms.items():
            for value,manual in itertools.product((535,560,561,567,568,589,590,600,601,610,611,628),(False,True)):
                vm.reset(battery=value,manual=manual,off=0)
                self.assertEqual(vm.schedule(),vm.expect(battery_minutes(value)),(v,value,manual))

    def test_03_autosleep_without_window_preserved(self):
        for v,(old,new) in self.vms.items():
            for sleep,off in itertools.product((0,300,600,900,1800,3600),(0,3600,7200,10800,14400)):
                old.reset(window=False,sleep=sleep,off=off);new.reset(window=False,sleep=sleep,off=off)
                expected=min([300]+([sleep//60] if sleep else [])+([off//60] if off else []))
                self.assertEqual(old.schedule(),old.expect(expected),(v,sleep,off))
                self.assertEqual(new.schedule(),new.expect(expected),(v,sleep,off))

    def test_04_open_window_does_not_schedule_display_again(self):
        for v,(_,vm) in self.vms.items():
            for sleep,off,manual in itertools.product((0,300,600,900,1800,3600),(0,3600,7200,10800,14400),(False,True)):
                vm.reset(window=True,sleep=sleep,off=off,manual=manual)
                expected=min(300,off//60) if off else 300
                self.assertEqual(vm.schedule(),vm.expect(expected),(v,sleep,off,manual))

    def test_05_midnight_and_autopoweroff_delivery(self):
        for v,(_,vm) in self.vms.items():
            for h,m,off,manual in itertools.product((0,12,23),(0,59),(3600,7200,10800,14400),(False,True)):
                vm.reset(h=h,m=m,off=off,manual=manual)
                self.assertEqual(vm.schedule(),('alarm',off//60),(v,h,m,off,manual))
                deadline=(h*60+m+off//60)%1440
                # Exercise the original RTC deadline checker and event 0xce.
                vm.clock(deadline//60,deadline%60,5)
                vm.call(0x60048840+vm.s)
                self.assertEqual(len(vm.events),1,(v,h,m,off,manual))
                self.assertEqual(vm.events[0][1],0xce)
                self.assertEqual(vm.rtc[1],0);self.assertEqual(vm.rtc[14:16],b'\0\0')

    def test_06_background_wake_keeps_absolute_poweroff(self):
        for v,(_,vm) in self.vms.items():
            vm.reset(h=23,m=50,off=3600,battery=568,manual=True)
            self.assertEqual(vm.schedule(),('alarm',30),v)
            deadline=(vm.rd(vm.m['state']+0x2c),vm.rd(vm.m['state']+0x30))
            vm.clock(0,20);vm.call(0x60048840+vm.s)
            self.assertEqual(vm.events,[])
            self.assertEqual(vm.schedule(),('alarm',30),v)
            self.assertEqual((vm.rd(vm.m['state']+0x2c),vm.rd(vm.m['state']+0x30)),deadline)
            vm.clock(0,50);vm.call(0x60048840+vm.s)
            self.assertEqual(len(vm.events),1,v)

    def test_07_old_rtc_interrupt_modes_replaced(self):
        for v,(_,vm) in self.vms.items():
            for battery,control in itertools.product((535,628),(0,1,2,3,0x0f)):
                vm.reset(battery=battery,manual=True)
                vm.rtc[1]=control;vm.rtc[14:16]=b'\x82\x01'
                self.assertEqual(vm.schedule(),vm.expect(min(battery_minutes(battery),60)),(v,battery,control))

    def test_08_seconds_countdown_bounds(self):
        for v,(old,new) in self.vms.items():
            for seconds in (0,1,30,58,59):
                for vm in (old,new):
                    vm.reset(battery=535,sec=seconds)
                    self.assertEqual(vm.schedule(),('timer',65-seconds),(v,seconds))

    def test_09_one_second_idle_callback_and_real_resume(self):
        for v,(old,new) in self.vms.items():
            for vm in (old,new):
                vm.reset();s=vm.s
                vm.u.mem_write(NODE,bytes(0x1c));vm.wr(vm.m['state']+0x28,NODE)
                vm.wr(NODE,1,1);vm.wr(NODE+4,200);vm.wr(NODE+8,1000);vm.wr(NODE+0xc,vm.m['backlight'])
                # Actual resume last=now, then actual service at 199 / 200 ticks.
                vm.wr(vm.m['tick'],1234);vm.call(0x60048984+s,vm.m['backlight'])
                self.assertEqual(vm.rd(NODE+8),1234)
                vm.capture_callback=True;vm.wr(vm.m['tick'],1433);vm.call(vm.m['service'])
                self.assertEqual(vm.callbacks,0)
                vm.wr(vm.m['tick'],1434);vm.call(vm.m['service'])
                self.assertEqual(vm.callbacks,1)

    def test_10_patch_guards_and_hardware_paths_unchanged(self):
        for v,(old,new) in self.vms.items():
            self.assertEqual(old.raw[0x41ac:0x60048df4+old.s-fw.BIAS],new.raw[0x41ac:0x60048df4+old.s-fw.BIAS])
            for a,b in [(0x6004913c,0x60049f00),(0x6005446c,0x60056100)]:
                self.assertEqual(old.raw[a+old.s-fw.BIAS:b+old.s-fw.BIAS],new.raw[a+old.s-fw.BIAS:b+old.s-fw.BIAS])
            self.assertTrue(fw.check_crc(new.raw))
            with self.assertRaises(AssertionError):plan_for(new.raw,v)

    def test_11_active_mode_zero_without_window_matches_stock(self):
        # The old test matrix mislabeled mode zero as manual sleep and only
        # compared active-screen behavior with mode one. Cover both states.
        for v,(old,new) in self.vms.items():
            for sleep,off,battery,seconds in itertools.product((0,300,600,900,1800,3600),(0,3600,14400),(535,568,600,628),(0,37,59)):
                for vm in (old,new):vm.reset(window=False,manual=True,sleep=sleep,off=off,battery=battery,sec=seconds)
                self.assertEqual(new.schedule(),old.schedule(),(v,sleep,off,battery,seconds))
                self.assertEqual(new.rtc,old.rtc,(v,sleep,off,battery,seconds))

    def test_12_real_main_menu_focus_is_active_mode_zero(self):
        import minimal_theme as mt
        canonical=(STOCK/'SYSTEM/BASE.RKW').read_bytes()
        for v,(old,new) in self.vms.items():
            stock=(STOCK/v/'BASE.RKW').read_bytes();src=mt.events(canonical,1022);dst=mt.events(stock,1022);self.assertEqual(len(src),len(dst));callbacks={a[1]:b[1] for a,b in zip(src,dst)}
            focus=callbacks[0x600506cc];clock_focus=callbacks[0x60021c98]
            for entry in (focus,clock_focus):
                for vm in (old,new):
                    vm.reset(window=False,manual=False,sleep=300,off=3600)
                    vm.call(entry,0x71004000)
                    self.assertEqual(vm.rd(vm.m['state']+12,2),0)
                self.assertEqual(old.schedule(),('timer',28),v)
                self.assertEqual(new.schedule(),('timer',28),v)

    def test_13_reproduce_v1_active_menu_regression_and_window_gate(self):
        from pathlib import Path
        evidence=[]
        for v,(old,new) in self.vms.items():
            raw=(HERE.parent/'dexp-sleep-timers/r10-1'/(v+'-patched.rkw')).read_bytes()
            previous=VM(raw)
            for vm in (old,previous,new):vm.reset(window=False,manual=True,sleep=300,off=3600)
            schedules=[vm.schedule() for vm in (old,previous,new)]
            self.assertEqual(schedules,[('timer',28),('alarm',5),('timer',28)],v)
            for vm in (previous,new):vm.reset(window=True,manual=True,sleep=300,off=3600)
            self.assertEqual(previous.schedule(),('alarm',60),v)
            self.assertEqual(new.schedule(),('alarm',60),v)
            evidence.append({'variant':v,'window_absent':{'stock':schedules[0],'v1':schedules[1],'v2':schedules[2]},'window_present_v2':['alarm',60]})
        (OUTPUT_DIR/'autowallpaper-reproduction.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')

    def test_14_native_auto_sleep_creates_and_requests_paint_before_stopping(self):
        class Flow(VM):
            def __init__(self,raw):
                super().__init__(raw);self.flow=[];self.paint_messages=[];self.endpoints={}
                sites=[(0x60049308,'audio',0),(0x60049318,'usb',0),(0x600495b0,'hardware_stop',0),
                       (0x6004918c,'prepare',0),(0x60049220,'orientation',0),
                       (0x60049224,'active_window',0x71004000),(0x60049274,'create_window',0x71006000),
                       (0x60049280,'drawing_mode',0),(0x6004928c,'clear_window',1),
                       (0x60049298,'invalidate_window',1),(0x600492ac,'paint_event',1),
                       (0x600492bc,'epd_standby1',0),(0x600492c8,'epd_standby2',0),
                       (0x600492d0,'delay',0),(0x600491f4,'gpio',0),
                       (0x60049200,'gpio_level',0),(0x60049204,'brightness',0)]
                for site,name,value in sites:self.endpoints[target(raw,site+self.s)]=(name,value)
            def hook(self,u,pc,size,user):
                if hasattr(self,'endpoints') and pc in self.endpoints:
                    name,value=self.endpoints[pc];self.flow.append(name)
                    if name=='paint_event':self.paint_messages.append([self.r(i) for i in range(4)])
                    self.ret(value);return
                super().hook(u,pc,size,user)
        for v,(old,new) in self.vms.items():
            for raw in (old.raw,new.raw):
                vm=Flow(raw);vm.reset(window=False,manual=True)
                vm.wr(vm.m['state']+0x28,NODE);vm.u.mem_write(NODE,bytes(0x1c));vm.wr(NODE,1,1);vm.wr(NODE+0xc,vm.m['backlight'])
                # Actual autosleep timeout handler arms the native pending flag.
                vm.call(0x600489b4+vm.s)
                self.assertEqual(vm.rd(vm.m['state']+0xa,2),1,v)
                vm.call(vm.m['backlight'])
                self.assertEqual(vm.rd(vm.m['state']+0x24),0x71006000,v)
                expected=['create_window','clear_window','invalidate_window','paint_event','epd_standby1','epd_standby2']
                flow=[x for x in vm.flow if x in expected];self.assertEqual(flow,expected,v);self.assertNotIn('hardware_stop',vm.flow,v);self.assertEqual(vm.paint_messages,[[0x71006000,1003,0,0]],v)
                self.assertEqual(vm.rd(vm.m['state']+0xa,2),0,v)


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--input-dir',type=__import__('pathlib').Path);args=ap.parse_args()
    if args.input_dir:INPUT_DIR=OUTPUT_DIR=args.input_dir.resolve()
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(SleepTests))
    evidence={'passed':result.wasSuccessful(),'methods':result.testsRun,'arm_invocations':INVOCATIONS,
              'cpu':'ARM926EJ-S','native_rtc_drivers':True,'native_divider':True,
              'native_deadline_checker':True,'native_idle_dispatcher':True,
              'fixtures':['I2C register transport','OS locks','poweroff event delivery','idle callback capture'],
              'physical_device_tested':False,
              'files':{v:{'before':fw.digest(pair[0].raw),'after':fw.digest(pair[1].raw)} for v,pair in SleepTests.vms.items()}}
    (OUTPUT_DIR/'sleep-verification.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    raise SystemExit(0 if result.wasSuccessful() else 1)
