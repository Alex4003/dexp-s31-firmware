"""Repeat all three R12.5 comparisons and controls. Outputs only results.json."""
import gc
import hashlib
import json
from functools import lru_cache
from experiment import (HERE,inputs,fw,Keys,MenuRun,BookRun,POLICIES,MASK,DOWN,OK,
                        NX,PREV,POWER,Counter)
import test_sleep


def controls(vm):
    out={}
    for name in ('disabled_timer','other_period','low_power','shutdown','suspend',
                 'wallpaper','other_mask','special_mode','repeat','up','long_release',
                 'power','already_fast','absent_bit1'):
        vm.ready()
        code,phase=DOWN,1
        if name=='disabled_timer': vm.wr(vm.node,0,1)
        if name=='other_period': vm.wr(vm.node+4,2000)
        if name=='low_power': vm.wr(vm.state+32,1)
        if name=='shutdown': vm.wr(vm.state+28,1)
        if name=='suspend': vm.wr(vm.state+24,1)
        if name=='wallpaper': vm.wr(vm.state+36,0x71006000)
        if name=='other_mask': vm.wr(vm.mask,MASK+64,8)
        if name=='absent_bit1': vm.wr(vm.mask,MASK-2,8)
        if name=='special_mode': vm.wr(vm.freq-16,2)
        if name=='power': code=POWER
        if name=='repeat': phase=2
        if name=='up': phase=0
        if name=='long_release': phase=3
        if name=='already_fast': vm.call(vm.set_arm,450)
        r=vm.trace_key(code,phase)
        assert not r['boosts'] and not r['switches'],(name,r)
        out[name]=dict(routed=r['routed'],arm=r['state']['arm'],boosts=r['boosts'])
        vm.wr(vm.node+4,1000)
    return out


def cycles(vm):
    vm.ready()
    count=0
    masks=[]
    for i in range(12):
        now=vm.rd(vm.m['tick'])
        vm.wr(vm.m['tick'],now+100)
        event=vm.trace_key(DOWN if i%2==0 else OK)
        count+=event['boosts']
        assert len(event['routed'])==2
        assert [x[0] for x in event['routed']]==([32,34] if i%2==0 else [256,258])
        assert vm.rd(vm.mask,8)==MASK
        vm.service(now+1099)
        assert not vm.sleeps
        vm.service(now+1100)
        assert len(vm.sleeps)==1 and vm.rd(vm.freq)==24 and vm.rd(vm.node,1)
        masks.append(vm.sleeps[0]['mask'])
    assert count==12*int(vm.early)
    assert set(masks)=={'0x2'}
    return dict(pairs=12,boosts=count,stops=len(masks),wfi_mask=masks[0])


def indices(res):
    # This is a sensitivity index, not a time estimate. Attribute each hook
    # position to the current ARM cache, including busy waits and fixture entry.
    # Common omitted stages (physical key scan, panel and decoder) have no cost
    # in this index. It must not be interpreted as physical reader latency.
    def calc(count):
        assert set(count).issubset({24,450})
        return dict(hits=dict(count),index_24=round(count.get(24,0)+count.get(450,0)*24/450,3))
    out={}
    for path in ('menu_frame','page_next','page_prev'):
        rec=res[path]
        key=Counter(rec['key']['hits'])
        signal=key+Counter(rec['frame']['at_signal'])
        out[path]=dict(key=calc(key),to_signal=calc(signal))
    out['after_frame']=calc(res['menu_frame']['following']['hits'])
    out['second_without_frame']=calc(res['menu_only']['second']['hits'])
    return out


def run(src,v,p):
    def make(cls,mem=2):
        return cls(src,variant=v,policy=p,mem=mem)

    vm=make(Keys)
    data={'setup':vm.meta}
    data['visible']={case:vm.idle_after_key(case)
                     for case in ('normal','already_on','late','persistent')}
    data['wallpaper']={}
    for auto in (False,True):
        path='automatic' if auto else 'button'
        data['wallpaper'][path]={
            'normal':vm.wallpaper(auto),
            'shutdown_1h':vm.wallpaper(auto,off=3600),
            'battery_560':vm.wallpaper(auto,adc=560),
            'display_veto':vm.wallpaper(auto,block=True)}
    data['guards']=controls(vm)
    data['repeated']=cycles(vm)
    if p=='D_retry_once':
        return data
    data['menu_only']=make(MenuRun).sequence()
    data['menu_frame']=make(MenuRun).with_frame(DOWN,2)
    data['no_irq']=make(MenuRun).with_frame(DOWN,2,irq=False)
    data['page_next']=make(BookRun).pages(NX)
    data['page_prev']=make(BookRun).pages(PREV)
    data['index']=indices(data)
    if vm.early:
        data['memory_modes']={}
        for m in range(4):
            alt=make(Keys,m)
            alt.ready()
            r=alt.trace_key(OK)
            assert r['routed']==[[256,450],[258,450]] and r['boosts']==1
            assert r['spins']=={'raw':1251}
            back=alt.step(alt.stop_return)
            assert back['wfi'][0]['arm']==24 and back['end']['arm']==24
            data['memory_modes'][m]=dict(key=r,sleep=back)
    return data


def compare(r):
    a,b,c,d=[r[k] for k in (*POLICIES,'D_retry_once')]
    assert a['guards']==b['guards']==c['guards']==d['guards']
    for path in ('automatic','button'):
        for name in a['wallpaper'][path]:
            cases=[x['wallpaper'][path][name] for x in (a,b,c,d)]
            for field in ('rtc','shutdown','retry'):
                assert all(i[field]==cases[0][field] for i in cases)
            for field in ('wfi','wake'):
                assert cases[1][field]==cases[2][field]==cases[3][field]
    for path in ('menu_frame','page_next','page_prev','no_irq'):
        left,mid,right=[x[path] for x in (a,b,c)]
        assert left['key']['hits']==mid['key']['hits']
        assert right['key']['boosts']==1
        assert right['key']['spins']=={'raw':1251}
        for field in ('timer_calls','panel_delays','activations'):
            assert left['frame'][field]==mid['frame'][field]==right['frame'][field]
        assert mid['frame']['command']==right['frame']['command']
        assert mid['after']['wfi']==right['after']['wfi']
        for case in (left,mid,right):
            assert case['after']['end']['arm']==24
            assert case['after']['wfi'][0]['arm']==24
            assert case['after']['end']['mask']==hex(MASK)
        assert left['frame']['command']['DSP']==550 and right['frame']['command']['DSP']==400
    assert a['menu_only']['first']['hits']==b['menu_only']['first']['hits']
    assert c['menu_only']['first']['boosts']==1 and c['menu_only']['second']['boosts']==0
    assert c['menu_only']['after_idle']['boosts']==1


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    cached=lru_cache(maxsize=2)(test_sleep.locate)
    test_sleep.locate=lambda raw: cached(raw).copy()
    images,modules=inputs()
    report={'scope':'R12.5 Unicorn only. Delays in the two PLL spin routines executed. '
            'Cached frequencies and weighted instruction hook counts are not physical times, current or battery life.',
            'sha256':{p.name:h for p,h in images.items()},'runs':{}}
    for v in fw.VARIANTS:
        src=modules['R12.5',v]
        r={'module_sha256':fw.digest(src)}
        for p in (*POLICIES,'D_retry_once'):
            print(v,p,flush=True)
            r[p]=run(src,v,p)
            gc.collect()
        compare(r)
        report['runs'][v]=r
        print(v,'OK',flush=True)
    for path,sha in images.items():
        with path.open('rb') as f:
            assert hashlib.file_digest(f,'sha256').hexdigest()==sha
    report['verified_after']=True
    (HERE/'results.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print('All checks passed. Published image hashes unchanged.')
