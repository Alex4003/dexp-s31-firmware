"""Execute emitted ARM and native menu/orientation paint paths for both variants."""
import json,struct,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
EDITOR=HERE.parent/'menu-editor'
sys.path.insert(0,str(EDITOR));sys.path.insert(1,str(HERE.parent/'dexp-minimal'));sys.path.append(str(HERE.parent/'dexp-minimal-r4'))
import firmware as fw,minimal_theme as theme,minimal_repairs as repairs
from arm_check import Arm
from verify_minimal import adapter_checks

NAME='minimal-all-screens-r6-20261203'
STOP=0x73000000;WIN=0x71000000;LST=0x71001000;SP=0x72000000

def cpu(data):
    a=Arm();a.map(fw.BIAS,data);a.r[13]=SP;a.r[14]=STOP
    for off,value in ((0x20,0),(0x22,0),(0x24,758),(0x26,1024)):a.write(WIN+off,value,2)
    a.write(WIN+0x18,LST);return a

def check(data,original,meta,variant,c):
    cases=adapter_checks(data,meta)
    for desc in meta['adapters']:
        if not desc['full'] or desc['win_register'] is None:continue
        for x,y in ((80,210),(640,210),(80,994)):
            a=cpu(data);a.r[desc['win_register']]=WIN
            lr=desc['list_register']
            if lr is not None:a.r[lr]=LST
            a.write(LST+2,90,2);a.write(LST+0x1a,100,2);a.write(LST+0x28,2,2);a.write(LST+0x34,8)
            kind,sz,col,yr=desc['kind'];xr=0 if kind in ('auto','sid_auto','printf') else 1
            a.r[xr]=x;a.r[yr]=y
            widthreg=2 if xr==0 else 3;a.r[widthreg]=96 if x==640 else 458
            a.write(SP+sz,28);a.write(SP+col,0x74000000)
            before=a.r.copy();seen=[]
            def draw(z):
                seen.append(True);assert z.r[xr]==(x if x==640 else 36) and z.r[widthreg]==(before[widthreg] if x==640 else 576),'column geometry changed'
                expected=14 if x==640 and lr else 22 if lr else 18
                assert z.read(SP+sz)==expected,(desc,x,z.read(SP+sz),expected)
            a.stubs[desc['target']]=draw;a.run(desc['address'],{STOP})
            assert len(seen)==(0 if y==994 else 1),(desc,x,y,seen)
            assert a.r[13]==SP and a.r[4:12]==before[4:12]
            cases+=1
    r=meta['repairs']
    for desc in r['white_status']:
        a=cpu(data);a.write(SP,0x74001000);a.write(SP+4,28);a.write(SP+8,0x74000000)
        a.r[:4]=[WIN,500,10,200];before=a.r.copy();seen=[]
        def draw(z):
            seen.append(True);assert z.r[:4]==[WIN,430 if desc['role']=='pages' else 590,8,160 if desc['role']=='pages' else 124] and z.r[13]==SP
            assert z.read(SP)==0x74001000 and z.read(SP+4)==22
            assert z.read(z.read(SP+8),8)==int.from_bytes(bytes((255,255,0xe3,255,255,255,8,0)),'little')
        a.stubs[desc['target']]=draw;a.run(desc['adapter'],{STOP});assert seen==[True];cases+=1
    early=theme.mapping(variant)[0x600ea0ac]-0x600ea0ac
    late=theme.mapping(variant)[0x6010ade8]-0x6010ade8
    core=0 if variant=='SYSTEM' else -28
    # Execute the original grid painter with 15 entries, every selected index,
    # in all four orientations. Observe the actual native bitmap/text calls.
    for angle in (0,90,180,270):
        for selected in range(15):
            a=cpu(data);a.r[0]=WIN;a.write(WIN+0x34,angle);a.write(WIN+0x2a,0x8000,2)
            a.write(WIN+0x20,10,2);a.write(WIN+0x22,70,2);a.write(WIN+0x24,738,2);a.write(WIN+0x26,680 if angle in (90,270) else 900,2)
            a.write(LST+0x24,selected,2);a.write(LST+0x28,selected+1,2)
            a.write(LST+0x34,16);a.write(LST+0x2c,15);a.write(WIN+0x2e,0xb254,2)
            bitmaps=[];texts=[]
            for entry in (theme.target(original,p+late) for p in (0x6010c2c4,0x6010c354,0x6010c364,0x6010c370)):
                a.stubs[entry]=lambda z:setattr(z,'r',[0]+z.r[1:])
            a.stubs[theme.target(original,0x6010c420+late)]=lambda z:z.r.__setitem__(0,0x71002000+z.r[1]*16)
            a.stubs[0x6010aaa8+late]=lambda z:bitmaps.append(z.r[:4])
            def text(z):texts.append((z.r[1],z.r[2],z.read(z.r[13]+4),z.read(z.r[13]+8)))
            a.stubs[0x6010ad10+late]=text
            a.run(theme.mapping(variant)[0x6010c270],{STOP},max_steps=10000)
            frames=[p for p in bitmaps if p[2]==0xb257]
            assert len(frames)==1,(angle,selected,frames)
            assert len(texts)==16 and sum(t[2]==20 for t in texts)==1,(angle,selected,texts)
            # At the logical point before orientation dispatch, the corrected
            # frame encloses the selected label with 12px top and 20px left.
            frame=frames[0];label=texts[selected+1]
            assert frame[0]+20<=label[0]<=frame[0]+20+350-300
            assert frame[1]-54<=label[1]<=frame[1],(angle,selected,frame,label)
            cases+=1
    # Test native orientation dispatcher end-to-end to the raster primitives:
    # frame correction must be applied exactly once, including 180 degrees.
    for angle in (0,90,180,270):
        for rid in (0xb257,0xb0c4,0xb0c5,0xb20b):
            a=cpu(data);a.r[:4]=[10,228,rid,angle];seen=[]
            for t in (0x6007882c,0x60078858,0x600788b0):
                a.stubs[t+core]=lambda z:seen.append(z.r[:3])
            a.stubs[0x60073070+core]=lambda z:seen.append([z.r[1],z.r[2],z.r[3]])
            a.run(0x6010aaa8+late,{STOP})
            expected=[30,174,rid] if rid==0xb257 else [14,169,rid] if rid in (0xb0c4,0xb0c5) else [22,174,rid] if rid in theme.LINE_FOCUS|theme.LINE_NORMAL else [10,228,rid]
            assert seen==[expected],(variant,angle,rid,seen,expected);cases+=1
    d=r['waiting']
    for angle in (0,90,180,270):
        for sid in (0xa2df,0xa2a5,0xa2a0,0xa2ad):
            a=cpu(data);a.r[0]=WIN;a.write(LST+6,sid,2);a.write(WIN+0x34,angle)
            a.write(WIN+0x20,222,2);a.write(WIN+0x22,410,2);a.write(WIN+0x24,358,2);a.write(WIN+0x26,203,2)
            clear=[];seen=[];before=a.r.copy()
            a.stubs[d['clear']]=lambda z:clear.append(z.r[:2])
            a.stubs[d['bitmap']]=lambda z:seen.append(z.r[:4])
            if sid==0xa2ad:
                a.run(d['entry'],{d['fallback']});assert not seen and not clear
                assert a.r[13]==SP-16 and a.read(SP-4)==STOP
            else:
                a.run(d['entry'],{STOP});assert clear==[[WIN,2]]
                rid=repairs.WAIT_BASE+(sid!=0xa2df)+(2 if angle in (90,270) else 0)
                assert seen==[[0,0,rid,angle]],(angle,sid,seen)
                assert [a.read(WIN+o,2) for o in (0x20,0x22,0x24,0x26)]==([0,0,1024,758] if angle in (90,270) else [0,0,758,1024])
                assert a.r[13]==SP and a.r[4:12]==before[4:12]
            cases+=1
    assert b'%02d.%02d.%04d\0' in data
    for p in r['list_counter_formats']:
        off=p['address']-fw.BIAS;assert original[off:off+6]==b'%d/%d\0' and data[off:off+6]==b'\0d/%d\0'
    for start in (0x600e94cc+early,0x6010d3a0+late):
        off=start-fw.BIAS;assert data[off:off+6]==original[off:off+6]==b'%d/%d\0'
    assert fw.check_crc(data)
    for msg in (1000,1001,1003,1004):assert theme.events(data,msg)==theme.events(original,msg)
    for p in meta['patches']:
        assert theme.u32(data,p['address'])==p['after'] and theme.target(data,p['address'])==p['adapter']
    return cases

def main():
    c=fw.validate(json.loads((EDITOR/'projects'/(NAME+'.json')).read_text(encoding='utf-8'))['config'])
    result={'variants':{},'runtime_tested':False,'date':'DD.MM.YYYY'}
    for v in fw.VARIANTS:
        original=fw.resource_file(v+'/BASE.RKW');data=fw.patch_base(original,v,c);meta=theme.LAST[v]
        (HERE/(v+'-patched.rkw')).write_bytes(data)
        (HERE/(v+'-theme-plan.json')).write_text(json.dumps(meta,indent=2),encoding='utf-8')
        print(v,'checking reader/browser regressions',flush=True)
        count=check(data,original,meta,v,c)
        sys.path.append(str(HERE.parent/'dexp-minimal-r3'))
        from check_refinements import extra_checks
        count+=extra_checks(data,original,meta,v,c)
        from check_reader import check as reader_check
        count+=reader_check(data,original,meta,v,c)
        from check_context import check as context_check
        count+=context_check(data,original,meta,v,c)
        from check_external import check as external_check
        print(v,'checking external BMP decoder',flush=True)
        count+=external_check(data,original,meta,v,c)
        from check_rotation import check as rotation_check
        count+=rotation_check(data,original,meta,v,c)
        (HERE/(v+'-patched.rkw')).write_bytes(data)
        (HERE/(v+'-theme-plan.json')).write_text(json.dumps(meta,indent=2),encoding='utf-8')
        result['variants'][v]={'sha256':fw.digest(data),'arm_execution_cases':count,'crc':True,'key_actions_and_paint_tables_unchanged':True}
        print(v,count,flush=True)
    base=fw.patch_bitmap(fw.resource_file('RESOURCE/BID/BMP0.BIN'),c)
    original=fw.resource_file('RESOURCE/BID/BMP0.BIN');skins=theme.resource_images(c,original)
    for i in range(struct.unpack_from('<H',base,0x3e)[0]):fw.bitmap_record(base,i)
    for rid,im in skins.items():
        off,n=fw.bitmap_record(base,rid-0xb000);assert base[off+14:off+n]==im.tobytes(),hex(rid)
    for rid in range(0xb209,0xb21d):
        x,n=fw.bitmap_record(base,rid-0xb000);y,m=fw.bitmap_record(original,rid-0xb000)
        assert base[x:x+n]==original[y:y+m],'non-reader battery modified'
    for rid in range(repairs.BATTERY_BASE,repairs.BATTERY_BASE+20):assert set(skins[rid].getdata())=={0,255}
    result['bitmap_sha256']=fw.digest(base);result['reskinned_resources']=len(skins)
    (HERE/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result),flush=True)

if __name__=='__main__':main()
