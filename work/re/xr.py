import base, struct
d=base.load()
def refs(va,span=0x40):
    out=[]
    for cand in range(va-span, va+span+1):
        for ins,kind in base.xrefs(d,cand):
            out.append((ins,kind,cand-va))
    # dedupe
    seen=set();res=[]
    for x in out:
        k=(x[0],x[1])
        if k in seen: continue
        seen.add(k);res.append(x)
    return sorted(res)
strings={
 'SysAutoSleep=%d':0x1CDD5,
 'IdleDetect:SysAutoSleep':0x3CC92,
 'fm_enable_sleep':0x31690,
 'fm_disable_sleep':0x316A7,
 'IdleProcInit':0x3E2F0,
 'SleepWin LcdWakeup_kk':0x3D59A,
 'Lowpower count start':0x3D7F8,
 'Rtc_ChkPowerOff ok':0x3CC2C,
 'batt RTCWakeUp display sleep':0x2D4360,
}
for name,off in strings.items():
    va=base.to_va(off)
    r=refs(va)
    print("==",name,hex(va),"refs",len(r))
    for ins,kind,delta in r[:12]:
        print("   %08x %s delta=%d"%(ins,kind,delta))
