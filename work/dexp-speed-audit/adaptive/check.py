"""Run from the DEXP root with python -B -X utf8 work/dexp-speed-audit/adaptive/check.py."""
import gc
import hashlib
import json
from collections import Counter
from functools import lru_cache

from policy import (HERE,RELEASE,OLD,EDGE,BURST,POLICIES,MASK,TAG,DOWN,OK,NX,PREV,
                    Reader,Menu,Book,inputs,fw,target,literal,controls,cycles)
import test_sleep


def describe(vm):
    return dict(arm=vm.rd(vm.freq),dsp=vm.rd(vm.freq+4),mask=hex(vm.rd(vm.mask,8)),
                mode=hex(vm.rd(vm.freq-16)),idle=vm.rd(vm.node,1),tag=vm.rd(TAG),
                stops=len(vm.sleeps),locks=vm.locks)


def impact(vm,case='late',frame=False,busy=None):
    vm.ready()
    if case=='early':
        vm.wr(vm.blmode,1,2)
    action=vm.press()
    assert action['down']['boosts']==int(vm.early and case!='early')
    if frame:
        vm.call(vm.start_pmu,41)
        vm.call(vm.stop_pmu,41)
    if case in ('late','persistent'):
        vm.wr(vm.blmode,1,2)
    if busy is not None:
        vm.call(vm.start_pmu,busy)
    vm.clear()
    check=[]
    for t in (2499,2500,3499,3500,4500):
        vm.service(t)
        check.append(describe(vm))
        if t==2500:
            if case=='late':
                vm.wr(vm.blmode,0,2)
            if busy is not None:
                vm.call(vm.stop_pmu,busy)
    assert not check[0]['stops'] and all(s['locks']==0 for s in check)
    if vm.dynamic:
        if busy is not None:
            assert check[1]==check[0],check
            assert not check[2]['stops'] and check[3]['stops']==1,check
        else:
            assert check[1]['stops']==1 and check[4]['stops']==3,check
        if case in ('persistent','late') and busy is None:
            assert check[0]['mode']==check[1]['mode'] and check[1]['mask']==hex(MASK)
        assert check[-1]['arm']==check[-1]['dsp']==24 and check[-1]['idle']==1
        assert check[-1]['tag']==0 and check[-1]['mask']==hex(MASK)
        assert all(s['arm']==s['dsp']==24 for s in vm.sleeps)
    return dict(states=check,operations=vm.ops.copy(),wfi=vm.sleeps.copy())


def veto(make,reason):
    vm=make(Reader)
    vm.ready()
    vm.press()
    vm.call(vm.start_pmu,41)
    vm.call(vm.stop_pmu,41)
    vm.wr(vm.blmode,1,2)
    if reason=='light':vm.wr(literal(vm.raw,0x600493b8+vm.s),1,2)
    if reason=='usb':vm.gui_fixtures[target(vm.raw,0x60049318+vm.s)]=1
    if reason=='audio':vm.wr(literal(vm.raw,target(vm.raw,0x60049308+vm.s))+4,1,2)
    if reason=='low_power':vm.wr(vm.state+32,1)
    if reason=='shutdown':vm.wr(vm.state+28,1)
    if reason=='special':vm.wr(vm.freq-16,2)
    vm.clear()
    vm.service(2500)
    assert not vm.sleeps and vm.locks==0
    assert vm.fix_hits==int(reason in ('light','usb','audio'))
    return describe(vm)


def mixed(vm):
    # A request without our marker must keep factory handling. Compare PMU
    # responses for all other valid IDs to an independent stock-DSP control.
    out={}
    for owner in range(44):
        if owner in (1,37,41):
            continue
        vm.start()
        vm.clear()
        vm.call(vm.start_pmu,owner)
        begin=describe(vm)
        vm.call(vm.stop_pmu,owner)
        out[owner]=dict(begin=begin,end=describe(vm))
        assert not vm.rd(TAG) and vm.rd(vm.mask,8)==MASK
    return out


def late_series(vm,frames,m=12):
    vm.ready()
    pwm=target(vm.raw,0x6005f0d4+vm.d)
    assert pwm not in vm.stubs
    vm.call(pwm-0x244,0,30000,100)
    def read_pwm():
        return [vm.rd(0x18012000+i) for i in (4,8,12)]
    initial=read_pwm()
    assert initial==[66,66,9]
    n=vm.fix_hits
    for i in range(m):
        vm.wr(vm.blmode,0,2)
        tick=vm.rd(vm.m['tick'])+100
        vm.wr(vm.m['tick'],tick)
        r=vm.trace_key(DOWN if i%2==0 else OK)
        assert r['boosts']==1 and len(r['routed'])==2
        if frames:
            vm.call(vm.start_pmu,41)
            assert vm.rd(vm.freq+4)==550
            vm.call(vm.stop_pmu,41)
        assert vm.rd(vm.freq)==450 and read_pwm()==initial
        vm.wr(vm.blmode,1,2)
        before=describe(vm)
        vm.service(tick+999)
        assert not vm.sleeps
        vm.service(tick+1000)
        after=describe(vm)
        assert after['mode']==before['mode']
        assert after['arm']==after['dsp']==24 and after['tag']==0
        assert after['stops']==after['idle']==1 and after['mask']==hex(MASK)
        assert read_pwm()==initial and vm.locks==0
    assert vm.fix_hits==n+m
    return dict(pairs=m,fixes=vm.fix_hits-n,stops=m,with_screen=frames,
                pwm0_before=initial,pwm0_after=read_pwm(),last=after)


def profile(d):
    # Frequency-weighted hook positions, not cycles, latency or power.
    total=Counter(d['key']['hits'])+Counter(d['frame']['at_signal'])
    assert set(total).issubset({24,450})
    return dict(positions=dict(total),index_24=round(total[24]+total[450]*24/450,3),
                dsp=d['signal']['DSP'],arm=d['signal']['ARM'],
                epd_spins=d['frame']['spins'],dsp_after=d['frame']['state']['dsp'],
                wfi=d['after']['wfi'][0]['dsp'])


def tests(src,v,p):
    def make(cls,mem=2):
        return cls(src,v,p,mem)
    vm=make(Reader)
    r={'setup':vm.meta,'frames':{},'summary':{},'mode_tests':{},'wallpaper':{}}
    for path,cls,code in [('menu',Menu,DOWN),('next',Book,NX),('previous',Book,PREV)]:
        for hot in (False,True):
            name=path+('_repeat' if hot else '_after_stop')
            data=make(cls).frame(code,hot)
            r['frames'][name]=data
            r['summary'][name]=profile(data)
            assert bool(data['prior_stop'])!=hot
            # With A the cold menu first switches ARM inside the frame.
            # On the book path #43 already paid the same spin in the key pair.
            expected={} if p==RELEASE or (hot and p==BURST) else {'scaled':33601,'raw':1251}
            if p==RELEASE and not hot and code==DOWN:
                expected={'raw':1251}
            assert data['frame']['spins']==expected,(name,data['frame']['spins'])
    r['no_irq']=make(Menu).frame(DOWN,hot=True,irq=False)
    for case in ('normal','early','late','persistent'):
        for frame in (False,True):
            r['mode_tests'][case+('_frame' if frame else '_key')]=impact(vm,case,frame)
    r['late_busy_41']=impact(vm,'persistent',True,41)
    for auto in (False,True):
        r['wallpaper']['auto' if auto else 'button']={
            'normal':vm.wallpaper(auto),
            'shutdown_1h':vm.wallpaper(auto,off=3600),
            'battery_560':vm.wallpaper(auto,adc=560),
            'display_veto':vm.wallpaper(auto,block=True)}
    r['controls']=controls(vm)
    r['cycles']=cycles(vm)
    if p!=RELEASE:
        r['other_pmu']=mixed(vm)
    if vm.dynamic:
        r['busy']={i:impact(vm,'persistent',True,i) for i in (2,6,32,33,39,41,43)}
        r['veto']={i:veto(make,i) for i in
                   ('light','usb','audio','low_power','shutdown','special')}
        r['series']=[late_series(vm,x) for x in (False,True)]
        r['memory']={m:impact(make(Reader,m),'persistent',True) for m in range(4)}
    return r


def verify(r):
    a,c,e,f=(r[k] for k in POLICIES)
    assert c['other_pmu']==e['other_pmu']==f['other_pmu']
    assert a['controls']==c['controls']==e['controls']==f['controls']
    for name in ('late_key','persistent_key'):
        assert c['mode_tests'][name]['states'][-1]['arm']==450
        assert not c['mode_tests'][name]['states'][-1]['stops']
        assert a['mode_tests'][name]['states'][-1]['stops']==3
    for x in (a,c):
        assert x['late_busy_41']['states'][-1]['stops']==0
    for label in a['frames']:
        for field in ('ticks','polls','panel_delays'):
            assert all(r[p]['frames'][label][field]==a['frames'][label][field] for p in POLICIES)
        assert c['frames'][label]['after']['wfi']==f['frames'][label]['after']['wfi']
    for how in ('auto','button'):
        for name,control in c['wallpaper'][how].items():
            for case in (e,f):
                got=case['wallpaper'][how][name]
                assert got['rtc']==control['rtc']==a['wallpaper'][how][name]['rtc']
                assert got['wfi']==control['wfi'] and got['wake']==control['wake']


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    cached=lru_cache(maxsize=2)(test_sleep.locate)
    test_sleep.locate=lambda raw: cached(raw).copy()
    images,modules=inputs()
    report=dict(scope='Unicorn only. Positions and requested frequencies are not time, '
                'measured current or DSP execution. Mode changes and peripheral replies simulated.',
                images={p.name:h for p,h in images.items()},variants={})
    for v in fw.VARIANTS:
        src=modules['R12.5',v]
        r=dict(module_sha256=fw.digest(src))
        for p in POLICIES:
            print(v,p,flush=True)
            r[p]=tests(src,v,p)
            gc.collect()
        verify(r)
        report['variants'][v]=r
        print(v,'OK',flush=True)
    for path,h in images.items():
        with path.open('rb') as f:
            assert hashlib.file_digest(f,'sha256').hexdigest()==h
    report['verified_after']=True
    (HERE/'results.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    print('All checks passed. Published image hashes unchanged.')
