"""Preserved R6 behavior plus intentional text-only USB expectation."""
import sys,json,struct
from pathlib import Path
HERE=Path(__file__).resolve().parent
for p in ('menu-editor','dexp-minimal-r6','dexp-minimal','dexp-minimal-r4','dexp-minimal-r3','dexp-minimal-r5'):sys.path.append(str(HERE.parent/p))
import firmware as fw,verify_refinements as r6
from check_refinements import extra_checks
from check_reader import check as reader_check
from check_context import check as context_check
from check_rotation import check as rotation_check
from check_external import check as external_check

def main():
    result={}
    for kind,name in (('stable','minimal-r6-1-poweroff-usb-20261204'),('custom','customization-r8-20261204')):
        root=HERE/'stable' if kind=='stable' else HERE;c=fw.validate(json.loads((HERE.parent/'menu-editor/projects'/(name+'.json')).read_text(encoding='utf-8'))['config']);result[kind]={}
        for v in fw.VARIANTS:
            raw=fw.resource_file(v+'/BASE.RKW');tested=(root/(v+'.rkw')).read_bytes();data=bytearray(tested);meta=json.loads((root/(v+'.json')).read_text(encoding='utf-8'));m=meta['customization'];assert fw.check_crc(data)
            spans=sorted((x['address'],x['address']+x['size']) for x in meta['allocations']);assert all(a[1]<=b[0] for a,b in zip(spans,spans[1:]))
            for a,b in spans:assert any(p['entry']+8<=a and b<=p['end'] for p in meta['touch_disabled'])
            if m:
                for hook in m['hooks']:struct.pack_into('<I',data,hook['entry']-fw.BIAS,hook['before'])
                guard=m['revision_guard'];struct.pack_into('<I',data,guard['entry']-fw.BIAS,guard['before'])
            struct.pack_into('<I',data,len(data)-8,fw.crc(data[0x41ac:-8]));struct.pack_into('<I',data,len(data)-4,fw.crc(data[:-4]));n=0
            for title,fn in (('lists',r6.check),('refinements',extra_checks),('reader',reader_check),('context',context_check),('rotation',rotation_check)):
                count=fn(data,raw,meta,v,c);n+=count;print(kind,v,title,count,flush=True)
            if kind=='stable':n+=external_check(data,raw,meta,v,c,full=False)
            result[kind][v]={'base_sha256':fw.digest(tested),'arm_cases':n,'crc':True,'allocations_nonoverlapping':True}
    (HERE/'regressions.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
if __name__=='__main__':main()
