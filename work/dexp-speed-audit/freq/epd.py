"""Replay R12.5 EPD init -> frame -> completion on an initialized governor.Trace.

The ARM loader interprets the real embedded RKDSP data. Hardware readiness,
IRQ delivery, event scheduling and frame data are synthetic. Counts of polls,
kernel delay requests and timer callbacks are not elapsed times.
"""
import hashlib
from unicorn import UC_HOOK_CODE
from governor import target, literal


def scenario(vm, ready_after=2, mode=2, *, hold_ticks=None, irq=True, repeat=False,
             startup=False):
    """ready_after counts failed reads before each success. None means timeout.

    Run on a fresh VM after PMU startup. The first update reuses the loaded
    program, with no artificial PMU release between init and update. With
    repeat=True, re-enter the native update path after a simulated STOP return.
    For startup=True, supply a VM after 6005627c (before #37). Execute the
    separate 0x60 command from 6004fa0c with the IRQ delivered outside the
    synchronous wait. This command has no frame mode and no second activation.
    Without its completion IRQ, sample 82 callbacks and stop the simulation
    with the software busy flag untouched. No 30-million countdown is run.
    """
    u, raw, rd, wr = vm.u, vm.raw, vm.rd, vm.wr
    z = 0x244 if vm.s else 0
    def bl(a):
        return target(raw, a+z)

    cmd = literal(raw, 0x6015e90c+z)
    state = literal(raw, 0x6015e3a8+z)
    loaded = literal(raw, 0x601d80a4+z)
    table = literal(raw,0x6010a818+z)
    board = literal(raw,0x6006c630+vm.d)
    frame = 0x60a00000
    assert cmd == 0x10002000
    assert rd(state+0x18)==cmd
    assert bl(0x6010a830)==0x6015eb90+z
    assert target(raw,0x6006c66c+vm.d)==0x6010a7f8+z
    if startup:
        assert not repeat
        assert not (rd(vm.mask,8) & (1<<37))
        assert target(raw,0x6004fa0c+vm.d)==0x6010a430+z
    assert bl(0x6015e91c) == 0x601d7c70+z
    assert bl(0x6015e930) == bl(0x6015e3f8) == 0x601d8098+z
    for page in [cmd, 0x80130000, 0x80132000]:
        if not any(lo <= page <= hi for lo,hi,_ in u.mem_regions()):
            u.mem_map(page, 4096)

    pending = []
    def event(name, **params):
        events.append(dict(step=name, ARM=rd(vm.freq), DSP=rd(vm.freq+4),
                           app41=bool(rd(vm.mask,8) & (1<<41)), **params))

    alloc, free, copy = map(bl, (0x601d7c88, 0x601d7fac, 0x601d7eb0))
    fill, zero, temp = map(bl, (0x6015e9a4, 0x6015e9e0, 0x6015e94c))
    send = bl(0x6015dfa4)
    # IRQ setup, sensor, OS registration, display I/O, waveform selection,
    # pixel conversion, GPIO. The PMU, loader, activate, issue, interrupt
    # handler, timeout and gate-control functions themselves execute natively.
    stubs = {bl(a) for a in (0x6015e93c, 0x6015e944, 0x6015ea04, 0x6015ea10,
                             0x6015ea18, 0x6015e4a4, 0x6015e524, 0x6015e65c)}
    stubs.update([0x6015c68c+z, 0x6015d9f8+z, free,
                  bl(0x6010a534), bl(0x6010a540)])
    if startup:
        stubs.update(target(raw,a+vm.d) for a in
                     (0x60061abc,0x60061ad0,0x6006c868,0x6006c870,
                      0x6006c890,0x6006c8b0,0x6006c98c,0x6006c9c0))
    if not hasattr(vm,'delay'):
        stubs.add(bl(0x6010a548))
    timer_register=bl(0x6010a4b0)
    timer={}
    special = {alloc, copy, fill, zero, temp, send}
    special.add(timer_register)
    probes = {a+z for a in (0x601d7c70, 0x6015e920, 0x601d8098, 0x601d8110,
                            0x601d80fc, 0x601d8120,
                            0x6010a548, 0x6010a598, 0x6010a5d0, 0x6010a5f4,
                            0x6015e934, 0x6015e3fc, 0x6015e25c, 0x6015dfac)}
    probes.update([vm.start_pmu, vm.stop_pmu])
    heap = 0x60b00000
    def hook(uc, pc, size, data):
        nonlocal heap
        a,b,c = vm.r(0),vm.r(1),vm.r(2)
        if pc == alloc:
            p = heap
            memsizes.append(a)
            heap += (a+63)&~63
            assert heap <= 0x60e00000
            vm.ret(p)
        elif pc == copy:
            if c:
                u.mem_write(a, bytes(u.mem_read(b,c)))
            vm.ret(a)
        elif pc in (fill, zero):
            u.mem_write(a, bytes([c&255 if pc==fill else 0])*b)
            vm.ret(a)
        elif pc == temp:
            wr(a,25,1)
            vm.ret()
        elif pc == send:
            pending.append(b)
            vm.ret(1)
        elif pc == timer_register:
            assert (a,b,c)==(0,50000,0x6010a3bc+z)
            timer.update(index=a,period_arg=b,callback=c)
            vm.ret()
        elif pc-z in (0x6010a548,0x6010a598,0x6010a5d0,0x6010a5f4):
            panel_delays.append(a)
        elif pc-z in (0x601d80fc,0x601d8120):
            # Count at the caller. The outer VM may already intercept 9ae94.
            assert a == 1
            activations[-1]['delay_1_calls'] += 1
        elif pc in stubs:
            vm.ret()
        elif pc in (vm.start_pmu,vm.stop_pmu):
            event('PMUStartAPP' if pc==vm.start_pmu else 'PMUStopAPP', app=a)
        elif pc == 0x601d7c70+z:
            event('loader', path=bytes(u.mem_read(a,32)).split(b'\0')[0].decode('ascii'))
        elif pc == 0x6015e920+z:
            assert a==1 and rd(loaded) and rd(loaded+4)
            event('loaded', program=hex(rd(loaded)), bootstrap=hex(rd(loaded+4)),
                  sha256_ram=hashlib.sha256(u.mem_read(rd(loaded),0x40000)).hexdigest())
        elif pc == 0x601d8098+z:
            assert (a,b,c) == (cmd+0x10,cmd+0x18,cmd+0x14)
            activations.append(dict(reads=0,delay_1_calls=0,previous_status=rd(c)))
            wr(c,0)
            event('activate')
        elif pc == 0x601d8110+z:
            act=activations[-1]
            if act['reads']==ready_after:
                wr(cmd+0x14,3)
            act['reads'] += 1
        elif pc-z in (0x6015e934,0x6015e3fc):
            activations[-1]['return']=a
            event('activated' if a else 'activation_timed_out',
                  bootstrap=hex(rd(0x18019018)), gate4=(rd(0x18018028)>>4)&1)
        elif pc == 0x6015e25c+z:
            event('signal',command=hex(rd(cmd+8)), flags=[rd(cmd+4),rd(cmd+0x10)])
        elif pc == 0x6015dfac+z:
            event('finish', state=rd(state+0x8c))

    def invoke(off,*args):
        vm.call(rd(table+off),*args)

    def deliver():
        while pending:
            msg = pending.pop(0)
            event('message', value=hex(msg))
            vm.call(0x6015e7dc+z, msg)

    def update(init):
        start = len(vm.ops)
        if init:
            if startup:
                vm.call(0x60061ab4+vm.d,0)
                assert vm.r(0)==0
            else:
                vm.call(0x6006c608+vm.d)
                vm.call(rd(board+0x40))
            assert rd(board+0x40)==0x6010a458+z
            assert (rd(board+0x38),rd(board+0x3c))==(1024,758)
            assert rd(state+0x38)==10
            if hold_ticks is not None:
                invoke(0x5c,hold_ticks)
        else:
            # The receiver has consumed the preceding command.
            wr(0x8013043c,rd(0x8013043c)&~0x100)
        hold=rd(state+0x38)
        if startup:
            vm.call(0x6010a2d4+z,3)
            # Same slot as 6010a430, then complete asynchronously below.
            invoke(0x10)
        else:
            vm.call(0x6010a340+z,mode)
            vm.call(0x6010a2e0+z,frame,758,1024,0)
            vm.call(0x6010a37c+z)
        event('issued', busy=rd(state+1,1), status=rd(state+0x8c),
              signal_bit=(rd(0x8013043c)>>8)&1)
        notify = bool(irq and activations[-1]['return'])
        if notify:
            wr(0x8013204c,8)
            wr(0x8013203c,2)
            vm.call(0x6015df24+z)
            deliver()
        ticks = 0
        limit = 82 if startup and not notify else 85+hold
        while rd(state+1,1) and ticks < limit:
            vm.call(timer['callback'])
            ticks+=1
            deliver()
        event('end',busy=rd(state+1,1),gate4=(rd(0x18018028)>>4)&1)
        assert len(activations)==1+int(init and not startup)
        assert bool(rd(state+1,1)) == bool(startup and not notify)
        if startup:
            assert rd(cmd+8)==0x60
            if notify:
                vm.call(0x6010a3fc+z)
            else:
                assert rd(state+0x8c)==0 and rd(vm.mask,8)&(1<<41)
        assert len([e for e in events if e['step']=='signal'])==1
        return dict(mode=None if startup else mode, ready_after=ready_after, hold_ticks=hold,
                    panel_delay_args=panel_delays, timer=timer.copy(),
                    activations=activations, events=events, loader_alloc_bytes=memsizes,
                    timer_calls=ticks,operations=vm.ops[start:])

    keyalloc,malloc,saved = vm.keyalloc,vm.malloc,vm.stubs.copy()
    saved_hooks=vm.hooks.copy()
    handles=[]
    try:
        vm.keyalloc=vm.malloc=None
        vm.stubs.difference_update(special|stubs)
        vm.hooks.pop(send,None)
        for pc in probes|stubs|special:
            handles.append(u.hook_add(UC_HOOK_CODE, hook, begin=pc,end=pc))
        events, activations, memsizes, panel_delays = [], [], [], []
        out=update(True)
        if repeat:
            assert not (rd(vm.mask,8) & (1<<41))
            events, activations, memsizes, panel_delays = [], [], [], []
            resume = vm.stop_return()
            events, activations, memsizes, panel_delays = [], [], [], []
            out['repeat']=update(False)
            out['repeat']['from_stop']=resume
            assert not memsizes and not any(e['step']=='loader' for e in events)
        return out
    finally:
        for handle in handles:
            u.hook_del(handle)
        vm.stubs.update(saved)
        vm.hooks.update(saved_hooks)
        vm.keyalloc,vm.malloc=keyalloc,malloc
