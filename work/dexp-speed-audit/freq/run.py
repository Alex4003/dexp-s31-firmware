"""Run from the project root using python -B work/dexp-speed-audit/freq/run.py."""
import gc
import hashlib
import json
from functools import lru_cache
from ab import HERE, inputs, fw, Device, MainMenu, Book, NX, PREV
from epd import scenario


def epd_check(make,mode,ready,irq):
    vm=make(Device)
    vm.start()
    data=scenario(vm,ready,mode,irq=irq,repeat=True)
    data['wfi']=vm.sleeps
    assert len(vm.sleeps)==1
    for sample in (data,data['repeat']):
        assert sample['timer_calls']==(12 if irq and ready is not None else 82)
        assert sample['panel_delay_args']==[5,10,10,10]
        assert all(a['return']==int(ready is not None) for a in sample['activations'])
        signal=next(e for e in sample['events'] if e['step']=='signal')
        assert signal['ARM']==450 and signal['DSP']==(400 if vm.restored else 550)
        end=sample['events'][-1]
        assert not end['app41'] and not end['busy']
        assert end['DSP']==(24 if vm.restored else 550)
        assert signal['command']==('0x50' if mode==0 else '0xa0')
    assert vm.rd(vm.mask,8)==vm.active_mask
    assert data['repeat']['events'][0]['ARM']==24
    return data


def run(src,v,rev,b):
    def make(cls,*args,mem=2):
        return cls(src,*args,variant=v,restore=b,mem=mem)

    vm=make(Device)
    vm.start()
    result=dict(**vm.meta,init=vm.boot,foreground=vm.cold)
    assert vm.boot['mask']=='0x6' and vm.cold['mask']=='0x2000000002'
    on=vm.full_request(vm.start_pmu)
    duplicate=vm.full_request(vm.start_pmu)
    off=vm.full_request(vm.stop_pmu)
    assert on['loops']==({'scaled':33601,'raw':1251} if b else {})
    assert on['end']['dsp']==(400 if b else 550) and on['end']['arm']==450
    assert not off['loops'] and not duplicate['loops']
    assert off['end']['dsp']==(24 if b else 550)
    result['switch']=dict(acquire=on,duplicate=duplicate,release=off)
    result['idle']=vm.step(vm.stop_return)
    assert result['idle']['wfi'][0]['mask']=='0x2'
    # Repeat RTC resume and re-entry with the same simulated high ADC input.
    # Nothing here advances the battery model or creates external wake events.
    vm.prepare_sleep(False)
    for i in range(1,5):
        vm.service(vm.origin+i*1000-1)
        assert len(vm.sleeps)==i-1
        vm.service(vm.origin+i*1000)
        assert len(vm.sleeps)==i and vm.rd(vm.node,1)==1
    assert vm.alarms==[['min',300]]*4 and not any(op==['PMUStartAPP',41] for op in vm.ops)
    result['rtc_cycles']=dict(alarms=vm.alarms,wfi=vm.sleeps,ops=vm.ops)
    result['sleep']={}
    for auto in (False,True):
        path='automatic' if auto else 'button'
        normal=vm.sleep_test(auto)
        assert normal['wfi']['mask']=='0x2' and normal['resume']['arm']==24
        assert normal['wfi']['dsp']==normal['resume']['dsp']==(24 if b else 550)
        assert normal['timer']==1
        assert normal['wfi']['pll1']==('0x1d70c80' if b else '0x18b1120')
        clocks={628:normal['alarm']}
        for val in (610,600,589,567,560):
            p=vm.sleep_test(auto,val)
            assert p['wfi']==normal['wfi']
            clocks[val]=p['alarm']
        shutdown=vm.sleep_test(auto,628,3600)
        assert shutdown['timer']==0
        block=vm.blocked(auto)
        assert block['rearmed']==block['second_attempt']==(rev=='R12.5')
        result['sleep'][path]=dict(normal=normal,alarms_by_adc=clocks,
                                   poweroff_1h=shutdown,blocked=block)

    vm.start(keep1=False)
    result['artificial_remove_1']=dict(acquire=vm.step(vm.call,vm.start_pmu,41),
                                      release=vm.step(vm.call,vm.stop_pmu,41),
                                      sleep=vm.sleep_test(False,keep1=False))
    aux=result['artificial_remove_1']
    assert aux['acquire']['end']['dsp']==(376 if b else 550)
    assert aux['sleep']['wfi']['dsp']==(0 if b else 550)

    result['memory_modes']={2:normal['wfi']}
    if rev=='R12.5':
        for mode in (0,1,3):
            result['memory_modes'][mode]=make(Device,mem=mode).sleep_test(False)['wfi']
    for mode,s in result['memory_modes'].items():
        assert s['gates']==['0xfffcbefe','0xffff8001' if mode>=2 else '0xff3f8001','0x24']
    result['menu']=make(MainMenu,rev,v,False).after_pause()
    book=make(Book,False)
    result['pages']={name:book.after_pause(k) for name,k in [('next',NX),('previous',PREV)]}
    early=make(Device)
    early.call(0x6005627c+early.d)
    assert early.rd(early.mask,8)==6
    early.clear()
    startup=scenario(early,startup=True)
    assert early.rd(early.mask,8)==6 and early.rd(early.freq+4)==(24 if b else 550)
    signal=next(e for e in startup['events'] if e['step']=='signal')
    assert signal['command']=='0x60' and signal['DSP']==(400 if b else 550)
    assert signal['ARM']==450 and startup['timer_calls']==12
    result['early_boot']=startup
    delayed=make(Device)
    delayed.call(0x6005627c+delayed.d)
    delayed.clear()
    absent=scenario(delayed,startup=True,irq=False)
    assert absent['timer_calls']==82
    assert absent['events'][-1]['busy'] and absent['events'][-1]['app41']
    result['early_no_irq']=absent
    result['display']={'normal':epd_check(make,2,2,True),'full':epd_check(make,0,0,True)}
    if rev=='R12.5':
        result['display'].update(no_irq=epd_check(make,2,2,False),
                                 timeout=epd_check(make,2,None,False))
    return result


def compare(a,b):
    def operations(seq):
        return [x for x in seq if x[0]!='DSP_request']
    def strip(record):
        return {k:v for k,v in record.items() if k not in ('dsp','pll1')}
    assert a['menu']==b['menu']
    assert operations(a['rtc_cycles']['ops'])==operations(b['rtc_cycles']['ops'])
    assert operations(a['early_boot']['operations'])==operations(b['early_boot']['operations'])
    assert operations(a['early_no_irq']['operations'])==operations(b['early_no_irq']['operations'])
    for key in a['pages']:
        x,y=a['pages'][key],b['pages'][key]
        assert operations(x['ops'])==operations(y['ops']) and x['waits']==y['waits']
    for mode in a['memory_modes']:
        assert strip(a['memory_modes'][mode])==strip(b['memory_modes'][mode])
    for key in a['sleep']:
        x,y=a['sleep'][key],b['sleep'][key]
        assert x['alarms_by_adc']==y['alarms_by_adc']
        for sub in ('normal','poweroff_1h'):
            left,right=x[sub],y[sub]
            for k in ('events','timer','waits','alarm'):
                assert left[k]==right[k]
            assert strip(left['wfi'])==strip(right['wfi'])
            assert operations(left['ops'])==operations(right['ops'])
        assert operations(x['blocked']['ops'])==operations(y['blocked']['ops'])
    for key in a['display']:
        for repeat in (False,True):
            x,y=a['display'][key],b['display'][key]
            if repeat:
                x,y=x['repeat'],y['repeat']
            for field in ('activations','panel_delay_args','timer_calls','loader_alloc_bytes','timer'):
                assert x[field]==y[field]
            assert operations(x['operations'])==operations(y['operations'])
            def events(z):
                return [{k:v for k,v in e.items() if k!='DSP'} for e in z['events']]
            assert events(x)==events(y)


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    # Reuse only the static lookup and CRC for identical immutable RKW bytes.
    # Each new VM still gets a new memory map and an independent metadata dict.
    import test_sleep
    metadata=lru_cache(maxsize=4)(test_sleep.locate)
    test_sleep.locate=lambda raw: metadata(raw).copy()
    images,modules=inputs()
    report={'scope':'ARM926 emulation only. External peripheral responses and interrupts are fixtures. '
            'Cached frequencies, instruction hooks and timer calls are not measurements of power or latency.',
            'sha256':{p.name:h for p,h in images.items()},'runs':{}}
    for (rev,v),src in reversed(list(modules.items())):
        cases={}
        for name,b in [('A_freq',False),('B_stock_DSP',True)]:
            print(rev,v,name,flush=True)
            cases[name]=run(src,v,rev,b)
            gc.collect()
        compare(*cases.values())
        report['runs'][rev+'/'+v]=dict(module_sha256=fw.digest(src),**cases)
        print('  A/B OK',flush=True)
    for path,sha in images.items():
        with path.open('rb') as f:
            assert hashlib.file_digest(f,'sha256').hexdigest()==sha
    report['verified_after']=True
    (HERE/'results.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print('All checks passed. Published image hashes unchanged.')
