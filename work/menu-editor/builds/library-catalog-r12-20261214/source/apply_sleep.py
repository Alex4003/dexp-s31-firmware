"""Preserve the exact released v2 timer instructions in the new UI build."""
import importlib.util,json,sys
from native_sleep import HERE,BASE_DIR,fw
sys.path.insert(0,str(HERE.parent/'dexp-sleep-timers-v2'))
import patch_sleep as sleep

def apply_sleep():
    base=json.loads((BASE_DIR/'manifest.json').read_text(encoding='utf-8'))
    image=(BASE_DIR/base['image_filename']).read_bytes();assert fw.digest(image)==base['output_sha256']
    volume=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=volume.files()
    for v in fw.VARIANTS:
        raw=(HERE/(v+'.rkw')).read_bytes();plan=sleep.plan_for(raw,v);patched=sleep.apply(raw,plan)
        check=HERE/'sleep-check';check.mkdir(exist_ok=True);(check/(v+'-input.rkw')).write_bytes(raw)
        e=entries[v+'/BASE.RKW'];known=volume.read(e[1],e[2])
        for item in plan['items']:
            off=int(item['file_offset'],16);n=len(bytes.fromhex(item['bytes']))
            assert known[off:off+n]==patched[off:off+n]
        (HERE/(v+'.rkw')).write_bytes(patched)
        m=json.loads((HERE/(v+'.json')).read_text());m['output_sha256']=fw.digest(patched);m['sleep_v2_plan']=plan
        (HERE/(v+'.json')).write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8')
        print(v,fw.digest(patched),'sleep v2 byte-verified',flush=True)

if __name__=='__main__':apply_sleep()
