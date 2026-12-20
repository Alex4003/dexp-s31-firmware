"""R6 paint regressions on R7 code, with intentional C entry bridges removed.

Each removed bridge is independently executed by test_runtime.py. BMP has
separate full-decoder tests using the configured drive and long paths.
"""
import sys,json,struct
from pathlib import Path
HERE=Path(__file__).resolve().parent
for p in ('menu-editor','dexp-minimal-r6','dexp-minimal','dexp-minimal-r4','dexp-minimal-r3','dexp-minimal-r5'):
    sys.path.append(str(HERE.parent/p))
import firmware as fw,verify_refinements as r6
from check_refinements import extra_checks
from check_reader import check as reader_check
from check_context import check as context_check
from check_rotation import check as rotation_check

def main():
    c=fw.validate(json.loads((HERE.parent/'menu-editor/projects/customization-r7-20261204.json').read_text(encoding='utf-8'))['config']);result={}
    for v in fw.VARIANTS:
        raw=fw.resource_file(v+'/BASE.RKW');data=bytearray((HERE/(v+'.rkw')).read_bytes());meta=json.loads((HERE/(v+'.json')).read_text(encoding='utf-8'));m=meta['customization']
        assert fw.check_crc(data)
        allocations=sorted((x['address'],x['address']+x['size']) for x in meta['allocations'])
        assert all(a[1]<=b[0] for a,b in zip(allocations,allocations[1:]))
        for a,b in allocations:assert any(p['entry']+8<=a and b<=p['end'] for p in meta['touch_disabled'])
        for kind in range(1,10):assert struct.pack('<I',0x6a10+kind) not in raw
        for hook in m['hooks']:assert fw.BIAS<=hook['shim']<fw.BIAS+len(data);struct.pack_into('<I',data,hook['entry']-fw.BIAS,hook['before'])
        guard=m['revision_guard'];struct.pack_into('<I',data,guard['entry']-fw.BIAS,guard['before'])
        # CRC reflects the intentional restored entry words for legacy checks.
        struct.pack_into('<I',data,len(data)-8,fw.crc(data[0x41ac:-8]));struct.pack_into('<I',data,len(data)-4,fw.crc(data[:-4]))
        count=0
        for name,fn in (('lists',r6.check),('refinements',extra_checks),('reader',reader_check),('context',context_check),('rotation',rotation_check)):
            n=fn(data,raw,meta,v,c);count+=n;print(v,name,n,flush=True)
        result[v]={'base_sha256':fw.digest((HERE/(v+'.rkw')).read_bytes()),'arm_cases':count,'crc':True,'allocations_nonoverlapping':True,'new_window_ids_unused':True}
    (HERE/'regressions.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result),flush=True)
if __name__=='__main__':main()
