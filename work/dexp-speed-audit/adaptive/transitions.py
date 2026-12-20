"""Independent boot and key-to-EPD-to-idle cross-checks, including absent IRQ."""
import json
import hashlib
from functools import lru_cache

from policy import HERE, Reader, POLICIES, RELEASE, MASK, TAG, scenario, fw, inputs
import test_sleep


def boot(vm,irq):
    vm.call(0x6005627c+vm.d)
    vm.clear()
    d=scenario(vm,startup=True,irq=irq)
    signal=next(e for e in d['events'] if e['step']=='signal')
    end=d['events'][-1]
    assert signal['command']=='0x60'
    assert signal['DSP']==(550 if vm.policy==RELEASE else 400)
    assert bool(end['busy'])==end['app41']==(not irq)
    assert d['timer_calls']==(12 if irq else 82)
    assert vm.rd(TAG)==0
    return dict(command=signal,timer_calls=d['timer_calls'],end=end,mask=hex(vm.rd(vm.mask,8)))


def late(vm,irq):
    vm.ready()
    key=vm.press()
    # The wallpaper fixture also intercepts the EPD mode setter. Disable
    # these GUI fixtures only while the board display callbacks are running.
    saved=vm.gui_fixtures
    vm.gui_fixtures={}
    try:
        d=scenario(vm,mode=2,irq=irq)
    finally:
        vm.gui_fixtures=saved
    signal=next(e for e in d['events'] if e['step']=='signal')
    assert signal['command']=='0xa0' and d['timer_calls']==(12 if irq else 82)
    assert vm.rd(vm.mask,8)==MASK and not d['events'][-1]['busy']
    vm.wr(vm.blmode,1,2)
    vm.clear()
    before=vm.snap()
    vm.service(2499)
    assert not vm.sleeps
    vm.service(2500)
    assert len(vm.sleeps)==vm.rd(vm.node,1)==int(vm.dynamic)
    assert vm.rd(vm.freq)==(24 if vm.dynamic else 450)
    if vm.dynamic:
        assert vm.sleeps[0]['mask']==hex(MASK)
        assert vm.sleeps[0]['arm']==vm.sleeps[0]['dsp']==24
        assert vm.rd(TAG)==0 and vm.locks==0
    return dict(routed=key['down']['routed'],signal=signal,timer_calls=d['timer_calls'],
                before_idle=before,after_idle=vm.snap(),idle_enabled=vm.rd(vm.node,1),
                ops=vm.ops,wfi=vm.sleeps)


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    cached=lru_cache(maxsize=2)(test_sleep.locate)
    test_sleep.locate=lambda raw: cached(raw).copy()
    images,modules=inputs()
    result={}
    for v in fw.VARIANTS:
        src=modules['R12.5',v]
        result[v]={}
        for p in POLICIES:
            result[v][p]={}
            for test in (boot,late):
                for irq in (True,False):
                    name=test.__name__+('_irq' if irq else '_no_irq')
                    result[v][p][name]=test(Reader(src,v,p),irq)
        print(v,'OK',flush=True)
    for path,h in images.items():
        with path.open('rb') as f:
            assert hashlib.file_digest(f,'sha256').hexdigest()==h
    (HERE/'transitions.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print('Checks passed. Images unchanged.')
