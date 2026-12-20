"""Read-only sleep analysis of three released IMG files. Run with python -B.

The CPU executes ARM code, including timer registration, the pre-checks,
dispatcher, the reader predicate, SleepWin, RTC selection and resume logic.
No wall time, power usage, I/O timing or device state is inferred from this.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0, str(WORK / 'dexp-sleep-timers-v2'))
from inspect_firmware import fw, literal, target
from test_sleep import VM, NODE, REGS, STACK, decimal
from unicorn.arm_const import UC_ARM_REG_CPSR

VERSIONS = {
    'R11': ('render-controls-r11-20261208', 'dexp-render-r11'),
    'R11.1': ('render-controls-r11-1-20261208', 'dexp-render-r11-1'),
    'R12.4': ('library-catalog-r12-4-20261214', 'dexp-library-r12-4'),
}


def extract(version):
    build, folder = VERSIONS[version]
    root = WORK / 'menu-editor' / 'builds' / build
    expected, filename = (root / 'SHA256SUMS.txt').read_text().split()
    image = (root / filename).read_bytes()
    assert fw.digest(image) == expected
    if version == 'R11.1':
        baseline = json.loads((WORK / 'BASELINE.json').read_text(encoding='utf-8-sig'))
        assert expected == baseline['sha256']
        assert (root / filename).resolve() == (WORK.parent / baseline['image_path']).resolve()
    vol = fw.Fat16(memoryview(image)[fw.VOLUME:-32])
    files = vol.files()
    hashes, modules = {}, {}
    for path, (_, chain, size) in files.items():
        data = vol.read(chain, size)
        hashes[path] = fw.digest(data)
        for variant in fw.VARIANTS:
            if path == variant + '/BASE.RKW':
                assert data == (WORK / folder / (variant+'.rkw')).read_bytes()
                modules[variant] = data
            if path == variant + '/SLEEP.BIN':
                assert data == (WORK / folder / (variant+'-SLEEP.BIN')).read_bytes()
    assert len(modules) == 2
    return expected, modules, hashes


def areas(variant):
    s = 0 if variant == 'SYSTEM' else -16
    t = 0 if variant == 'SYSTEM' else -28
    r = 0 if variant == 'SYSTEM' else 168
    return [(lo+offset, hi+offset) for lo, hi, offset in [
        (0x6004868c,0x60048edc,s), (0x60048f34,0x600493d4,s),
        (0x60049518,0x6004960c,s), (0x60049714,0x600499bc,s),
        (0x600499ec,0x60049b58,s), (0x60049c08,0x60049db4,s),
        (0x60049e60,0x60049f0c,s), (0x6005446c,0x60054bb4,t),
        (0x60055e9c,0x60055ffc,t), (0x60080398,0x60080454,t),
        (0x600e74ec,0x600e7560,r), (0x6006900c,0x6006937c,t),
        (0x6005eeb0,0x6005f784,t),
    ]]


class Bench(VM):
    def __init__(self, raw):
        super().__init__(raw)
        assert self.m['crc']
        self.state = self.m['state']
        self.tick = self.m['tick']
        self.light = literal(raw,0x600493b8+self.s)
        self.latch = literal(raw,0x6004931c+self.s)
        self.freq = literal(raw,0x60049398+self.s)
        self.reader = literal(raw,target(raw,0x600497dc+self.s)+0x18)+12
        self.audio = literal(raw,target(raw,0x60049308+self.s))+4
        self.peripherals = {}
        # Listed by call site so that branches in both binaries are followed.
        for site in [
            0x600486e0,0x600486e8,0x600486f0,0x60048708,0x60048714,0x60048754,
            0x6004875c,0x60048764,0x60048778,0x60048780,0x6004879c,
            0x60049580,0x60049584,0x60049598,0x600495dc,0x600495e0,
            0x600497f4,0x6004988c,0x60049894,0x60049870,0x6004987c,
            0x6004918c,0x60049220,0x60049280,0x600492bc,0x600492c8,0x600492d0,
            0x600491f4,0x60049200,0x60049204,0x6004928c,0x60049298,0x600492ac,
            0x60049224,0x60049274,0x6004993c,0x600495b0,0x60049c50,0x60049318,
        ]:
            self.peripherals[target(raw,site+self.s)] = site
        self.observed = {pc+self.s: name for pc,name in [
            (0x600493c8,'light'),(0x60049524,'audio'),(0x6004953c,'USB'),
            (0x60049554,'low_power'),(0x6004956c,'frequency'),
            (0x60049810,'busy_reset'),(0x600492e4,'BackLightSet'),
            (0x60049c48,'battery_poll'),(0x60049184,'SleepWin'),
            (0x60048c28,'IdleDetect'),(0x600495bc,'resume'),
        ]}
        self.key = 0x60080398 + (-28 if self.s else 0)
        assert target(raw,self.key+0xb4) == self.m['backlight']

    def hook(self,u,pc,size,user):
        if pc in self.observed:
            n = self.observed[pc]
            self.count[n] = self.count.get(n,0)+1
        site = self.peripherals.get(pc)
        if not site:
            return super().hook(u,pc,size,user)
        value = 0
        if site == 0x6004993c:
            assert self.r(0) == 28
            value = NODE + 32*self.nodes
            self.nodes += 1
        elif site == 0x60049318:
            value = int(self.usb)
        elif site == 0x60049224:
            value = 0x71004000
        elif site == 0x60049274:
            assert self.r(2) == 0x3201
            value = 0x71006000
        elif site in (0x6004928c,0x60049298,0x600492ac):
            value = 1
        elif site == 0x60049c50:
            value = 4  # independent ADC/gauge experiment in gauge.py
        elif site == 0x600495b0:
            # Intercept the SCU request. Simulate a return at the RTC target.
            if self.rtc[1] == 2:
                minute = decimal(self.rtc[10])*60+decimal(self.rtc[9])
                self.stops.append(['alarm_min',(minute-self.now)%1440])
                self.clock(minute//60,minute%60,0)
            else:
                assert self.rtc[1] == 1 and self.rtc[14] == 0x82
                self.stops.append(['countdown_s',self.rtc[15]])
                minute = (self.now+1)%1440
                self.clock(minute//60,minute%60,5)
        self.ret(value)

    def start(self,off=0,adc=628):
        self.reset(window=False,manual=False,off=off,battery=adc,sec=37)
        self.nodes = 0
        self.count,self.stops,self.usb = {},[],False
        for addr,value in [(self.freq,24),(self.light,0),(self.reader,0),
                           (self.tick,0),(self.latch,0)]:
            self.wr(addr,value)
        self.wr(self.audio,4,2)
        self.call(0x60049e60+self.s)
        assert self.nodes == 5
        self.table = {}
        p = self.rd(self.state+0x28)
        while p:
            assert self.rd(p,1)==1
            self.table[self.rd(p+12)] = p
            p = self.rd(p+24)
        self.bl = self.table[self.m['backlight']]
        assert self.rd(self.bl+4) == 1000
        assert self.rd(self.table[0x60049c48+self.s]+4) == 200

    def enter(self,auto=False):
        if auto:
            # Execute the actual timeout callback, then the GUI idle path.
            self.call(0x600489b4+self.s)
            self.service(1000)
        else:
            # Key decoded by GUI as 0x2a. Stop at the common event epilogue.
            self.u.reg_write(UC_ARM_REG_CPSR,0x13)
            self.u.reg_write(REGS[13],STACK)
            self.u.reg_write(REGS[4],0)
            self.wr(STACK+4,0x2a)
            self.u.emu_start(self.key,self.key+0xb8,count=20000)
            assert self.r(15) == self.key+0xb8
        assert self.rd(self.state+0x24) == 0x71006000 and not self.stops
        self.origin = self.rd(self.tick)
        self.count = {}

    def service(self,tick):
        self.wr(self.tick,tick)
        self.call(0x60049914+self.s)

    def book(self,flag=0,a=2,b=3):
        obj = 0x71007000
        self.wr(self.reader,obj)
        for field in [0x14,0x24,0x28]:
            self.wr(obj+field,obj+field*16)
        self.wr(obj+0x140+0x40,0,1)
        self.wr(obj+0x40,flag)
        self.wr(obj+0x240+0x10,a,1)
        self.wr(obj+0x280+0x10,b,1)

    def guard(self,reason,active):
        if reason == 'USB':
            self.usb = active
        elif reason == 'audio':
            self.wr(self.audio,1 if active else 4,2)
        elif reason == 'light':
            self.wr(self.light,int(active),2)
        elif reason == 'frequency':
            self.wr(self.freq,96 if active else 24)
        elif reason == 'low_power':
            self.wr(self.state+0x20,int(active))

    def run(self):
        self.start(off=3600)
        registration = {hex(k):self.rd(v+4) for k,v in self.table.items()}
        normal = {}
        for auto in [False,True]:
            self.start()
            self.wr(self.light,1,2)
            self.enter(auto)
            assert self.rd(self.light,2)==0
            for t in (200,400,600,800,999):
                self.service(self.origin+t)
            assert not self.stops
            self.service(self.origin+1000)
            assert self.stops == [['alarm_min',300]] and self.rd(self.bl,1)==1
            self.service(self.origin+1999)
            assert len(self.stops)==1
            self.service(self.origin+2000)
            assert self.stops == [['alarm_min',300]]*2
            normal['auto' if auto else 'key'] = dict(request_ticks=[1000,2000],rtc=self.stops)
        self.start(off=3600)
        self.enter()
        self.service(1000)
        assert self.stops==[['alarm_min',60]] and self.events[0][1]==0xce
        off = dict(rtc=self.stops,event=hex(self.events[0][1]))
        guards = {}
        for reason in ['frequency','audio','light','USB','low_power']:
            self.start()
            self.enter()
            self.guard(reason,True)
            self.service(1000)
            self.guard(reason,False)
            assert self.rd(self.bl,1)==0 and self.count.get(reason)==1 and not self.stops
            for t in range(1200,13000,200):
                self.service(t)
            assert not self.stops and self.rd(self.bl,1)==0
            assert self.count['BackLightSet']==1 and self.count['battery_poll']==60
            guards[reason] = dict(counts=dict(self.count),enabled=self.rd(self.bl,1),
                                  stop_calls=len(self.stops),rtc_writes=len(self.writes))
            self.call(0x6004895c+self.s)
            self.service(13799)
            assert not self.stops
            self.service(13800)
            assert len(self.stops)==1
            guards[reason]['stop_after_explicit_reenable_1000_ticks'] = True
        # A failed frequency check leaves the independent active auto-off
        # timer running. Jump to its deadline, with a display timeout in between.
        failures = {}
        for auto in [False, True]:
            self.start(off=3600)
            self.enter(auto)
            self.guard('frequency',True)
            self.service(self.origin+1000)
            self.guard('frequency',False)
            for tick in (60000,120000,180000,240000,300000,360000,420000,
                         480000,540000,600000,660000,719999):
                self.service(tick)
                assert not self.stops and self.rd(self.bl,1)==0 and not self.events
            self.service(720000)
            assert not self.stops and self.events[0][1] == 0xce
            failures['auto' if auto else 'key'] = dict(event='0xce',tick=720000,
                stop_calls=len(self.stops),retry_after_timeout=False)
        book = {}
        for flag,a,b,busy in [(0,2,3,False),(1,2,3,True),(0,1,3,True),(0,2,0,True)]:
            self.start()
            self.book(flag,a,b)
            self.enter()
            for t in range(200,6200,200):
                self.service(t)
            assert len(self.stops) == (0 if busy else 6)
            book[str((flag,a,b))] = dict(counts=dict(self.count),enabled=self.rd(self.bl,1),
                                         stop_calls=len(self.stops))
            if busy:
                self.book()
                self.service(6999)
                assert not self.stops
                self.service(7000)
                assert len(self.stops)==1
        adc = {}
        for reading in [0,535,560,561,567,568,589,590,600,601,610,611,628]:
            self.start(adc=reading)
            self.enter()
            self.service(1000)
            # Advance the RTC for the simulated five seconds after resume.
            self.clock(self.now//60,self.now%60,self.seconds+5)
            self.service(2000)
            adc[reading] = self.stops
            minutes = (300 if reading>610 else 120 if reading>600 else 60 if reading>=590
                       else 30 if reading>=568 else 10 if reading>560 else 1)
            expected = ([['alarm_min',minutes]]*2 if minutes>1 else
                        [['countdown_s',28],['countdown_s',55]])
            assert self.stops==expected
        return dict(registration_ticks=registration,normal=normal,off_one_hour=off,
                    failed_frequency_one_hour_active_off_timer=failures,
                    failed_once_60s_later=guards,reader_30s_active_ticks=book,
                    rtc_two_cycles_at_fixed_adc=adc)


def main():
    images, contents, checks = {}, {}, {}
    for version in VERSIONS:
        digest, mods, hashes = extract(version)
        images[version] = digest
        contents[version] = hashes
        checks[version] = {}
        if version == 'R11':
            reference = mods
        for name,raw in mods.items():
            for lo,hi in areas(name):
                part = slice(lo-fw.BIAS,hi-fw.BIAS)
                assert reference[name][part] == raw[part], (version,name,hex(lo))
            print(version,name,flush=True)
            vm = Bench(raw)
            checks[version][name] = vm.run()
            if version != 'R11':
                assert checks[version][name] == checks['R11'][name]
    diff = {ver:[p for p in listing if listing[p]!=contents['R11'][p]]
            for ver,listing in contents.items()}
    assert all(set(files)==set(contents['R11']) for files in contents.values())
    report = dict(sha256=images,files_differing_from_R11=diff,
                  identical_ranges_end_exclusive={v:[[hex(a),hex(b)] for a,b in areas(v)] for v in fw.VARIANTS},
                  results=checks,physical_device=False,
                  fixtures=['GUI and I/O endpoints','SCU request returns at programmed RTC target',
                            'PMU and ADC inputs','synthetic flags and elapsed ticks',
                            'no asynchronous OS events or user activity'])
    (HERE/'audit.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('OK')


if __name__ == '__main__':
    main()
