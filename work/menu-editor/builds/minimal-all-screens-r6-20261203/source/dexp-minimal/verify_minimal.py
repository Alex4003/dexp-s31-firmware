"""Execute emitted ARM adapters and verify reproducible full-image contents."""
import hashlib
import json
from pathlib import Path
import struct
import sys

HERE=Path(__file__).resolve().parent
EDITOR=HERE.parent/'menu-editor'
sys.path.insert(0,str(EDITOR))
import firmware as fw
import minimal_theme as theme
from arm_check import Arm
from make_project import NAME

def adapter_checks(data,meta):
    cases=0
    for desc in meta['adapters']:
        for state,y in (('selected',210),('normal',110),('outside',20)):
            a=Arm();a.map(fw.BIAS,data)
            a.r=[0x12340000+i for i in range(16)]
            win=0x71000000;lst=0x71001000;sp=0x72000000;stop=0x73000000
            a.r[13]=sp;a.r[14]=stop
            a.write(win+0x20,0,2);a.write(win+0x22,0,2);a.write(win+0x24,758,2);a.write(win+0x26,1024,2)
            a.write(lst+2,90,2);a.write(lst+0x1a,100,2);a.write(lst+0x28,2,2);a.write(lst+0x24,12,2);a.write(lst+0x34,8)
            if desc['win_register'] is not None:a.r[desc['win_register']]=win
            if desc['list_register'] is not None:a.r[desc['list_register']]=lst
            a.r[0]=0;a.r[1]=80;a.r[2]=600;a.r[3]=0x1234
            kind,sizeoff,coloroff,yreg=desc['kind'];a.r[yreg]=y
            for off,value in ((0,0x74000000),(4,24),(8,0x74000100),(12,0),(16,0),(20,123)):
                a.write(sp+off,value)
            before=a.r.copy();called=[]
            def draw(cpu):
                called.append(cpu.r.copy())
                expected=18 if not desc['list_register'] or state=='outside' else desc['selected'] if state=='selected' else desc['normal']
                if desc['title']:expected=18
                assert cpu.read(sp+sizeoff)==expected,(desc,state,cpu.read(sp+sizeoff),expected)
                assert cpu.r[13]==sp
                assert cpu.r[4:12]==before[4:12],('ABI',desc)
                if desc['title']:
                    assert cpu.r[1:4]==[18,18,722],(desc,cpu.r)
                    assert cpu.read(sp+coloroff)==desc['white']
                elif desc['list_register'] and state!='outside':
                    assert cpu.read(sp+coloroff)==desc['black']
                cpu.r[0]=1
            a.stubs[desc['target']]=draw
            a.run(desc['address'],{stop},max_steps=1000)
            assert len(called)==1
            assert a.read(sp+20)==123,'Stack argument beyond renderer contract changed'
            cases+=1
    for allocation in meta['allocations']:
        if not allocation['name'].startswith('line frames '):continue
        draw=int(allocation['name'].rsplit(' ',1)[1],16)
        for rid in sorted(theme.LINE_FOCUS|theme.LINE_NORMAL|{0xb20b,0xb400,0xb1c8}):
            a=Arm();a.map(fw.BIAS,data);a.r[0:4]=[20,267,rid,0];a.r[13]=0x72000000;a.r[14]=0x73000000
            a.write(a.r[13],8);seen=[]
            def stub(cpu):seen.append(cpu.r[:4])
            a.stubs[draw]=stub;a.run(allocation['address'],{0x73000000})
            expected=[32,213,rid,0] if rid in theme.LINE_FOCUS|theme.LINE_NORMAL else [20,267,rid,0]
            assert seen==[expected],(seen,expected)
            assert a.read(a.r[13])==8
            cases+=1
    for desc in meta.get('special_adapters',[]):
        for x,y in ((222,200),(355,40)):
            a=Arm();a.map(fw.BIAS,data);a.r[1]=0x71000000;a.r[6]=x;a.r[13]=0x72000000;a.r[14]=0x73000000
            sp=a.r[13];a.write(sp+0x24,y);seen=[]
            def draw(cpu):
                seen.append(True)
                assert [cpu.read(cpu.r[1]+i,2) for i in (0,2,4,6)]==[x+18,y+18,278,26]
                assert cpu.r[3]==18 and cpu.read(sp)==desc['white']
                assert cpu.r[6]==x and cpu.r[13]==sp
            a.stubs[desc['target']]=draw;a.run(desc['address'],{0x73000000});assert seen==[True];cases+=1
    return cases

def verify_base(c,variant):
    original=fw.resource_file(variant+'/BASE.RKW')
    data=fw.patch_base(original,variant,c);meta=theme.LAST[variant]
    assert fw.check_crc(data)
    assert len(data)==len(original)
    for message in (1000,1001,1003,1004):
        assert theme.events(data,message)==theme.events(original,message),('event routing',variant,message)
    allocations=sorted((x['address'],x['address']+x['size']) for x in meta['allocations'])
    assert all(a[1]<=b[0] for a,b in zip(allocations,allocations[1:]))
    for start,end in allocations:
        assert any(p['entry']+8<=start and end<=p['end'] for p in meta['touch_disabled'])
    for p in meta['patches']:
        assert theme.u32(data,p['address'])==p['after']
        assert theme.u32(original,p['address'])==p['before']
        assert theme.target(data,p['address'])==p['adapter']
    cases=adapter_checks(data,meta)
    (HERE/(variant+'-theme-plan.json')).write_text(json.dumps(meta,indent=2),encoding='utf-8')
    result={'sha256':fw.digest(data),'screens':len(meta['screens']),'text_and_bitmap_call_sites':len(meta['patches']),
            'adapter_bytes':sum(x['size'] for x in meta['allocations']),'arm_execution_cases':cases,
            'crc':True,'key_actions_and_paint_tables_unchanged':True}
    return data,result

def main():
    c=fw.validate(json.loads((EDITOR/'projects'/(NAME+'.json')).read_text(encoding='utf-8'))['config'])
    result={'variants':{},'runtime_tested':False};patched={}
    for v in fw.VARIANTS:
        print('Checking '+v,flush=True)
        patched[v],result['variants'][v]=verify_base(c,v)
        print(json.dumps(result['variants'][v]),flush=True)
    base=fw.patch_bitmap(fw.resource_file('RESOURCE/BID/BMP0.BIN'),c)
    assert struct.unpack_from('<I',base,0x14)[0]==len(base)-8
    assert struct.unpack_from('<I',base,0x44)[0]==len(base)-8-struct.unpack_from('<I',base,0x34)[0]
    assert base[-8:]==bytes.fromhex('28000000524b5253')
    for i in range(struct.unpack_from('<H',base,0x3e)[0]):fw.bitmap_record(base,i)
    skins=theme.resource_images(c,fw.resource_file('RESOURCE/BID/BMP0.BIN'))
    for rid,im in skins.items():
        off,n=fw.bitmap_record(base,rid-0xb000)
        assert struct.unpack_from('<HH',base,off)==im.size
        assert base[off+14:off+n]==im.tobytes()
    result['reskinned_resources']=len(skins)
    result['bitmap_sha256']=fw.digest(base)
    result['blank_old_selection_erases_frame']=all(skins[r].getextrema()==(255,255) and skins[r].size==(680,68) for r in theme.LINE_NORMAL)
    (HERE/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
