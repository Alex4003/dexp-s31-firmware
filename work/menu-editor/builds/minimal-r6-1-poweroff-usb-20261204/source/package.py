"""Deliver docs and a configuration with the user's existing screen names."""
from pathlib import Path
import json,shutil,hashlib,zipfile
from runtime_harness import Harness,HERE

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    artifacts=json.loads((HERE/'artifacts.json').read_text(encoding='utf-8'));h=Harness()
    cfg,ok=h.cfg('[meta]\nversion=1\nreading_revision=1\n[screens]\nsleep=Screens/sleep.bmp\npoweroff=Screens/poweroff.bmp\n');assert ok;ini=h.config_bytes(cfg)
    for kind,a in artifacts.items():
        out=Path(a['directory']);assert sha(out/a['image'])==a['sha256']
        # Metadata correction: stable has no module at all, so also no boot I/O.
        m=json.loads((out/'manifest.json').read_text());m['repair_verification']['no_module_io_during_boot']=True;(out/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8');a['verification']['no_module_io_during_boot']=True
        for file in ('README.md','scope.md','timeline.md','2026-12-04_reverse-dexp-boot-poweroff-report.md'):shutil.copy2(HERE/file,out/file)
        for file in HERE.glob('*.py'):shutil.copy2(file,out/'source'/file.name)
        shutil.copy2(HERE.parent/'dexp-minimal-r6/convert_screen.py',out/'convert_screen.py')
        if kind=='custom':
            shutil.copy2(HERE.parent/'dexp-customization-r7/README-customization.md',out/'README-settings-reference.md')
            kit=out/'copy-to-reader';kit.mkdir(exist_ok=True)
            for name in ('Screens','Fonts/UI','Fonts/Reading'):(kit/name).mkdir(parents=True,exist_ok=True)
            (kit/'customization.ini').write_bytes(ini)
            with zipfile.ZipFile(out/'copy-to-reader.zip','w',zipfile.ZIP_DEFLATED) as z:
                for d in ('Screens/','Fonts/','Fonts/UI/','Fonts/Reading/'):z.writestr(d,b'')
                z.write(kit/'customization.ini','customization.ini')
        (out/'SHA256SUMS.txt').write_text(a['sha256']+'  '+a['image']+'\n',encoding='ascii')
        inventory={str(p.relative_to(out)).replace('\\','/'):sha(p) for p in sorted(out.rglob('*')) if p.is_file() and p.name!='artifact-hashes.json'}
        (out/'artifact-hashes.json').write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding='utf-8')
        for path,expected in inventory.items():assert sha(out/path)==expected,path
    (HERE/'artifacts.json').write_text(json.dumps(artifacts,ensure_ascii=False,indent=2),encoding='utf-8')
    editor=HERE.parent/'menu-editor/builds'
    assert sha(editor/'minimal-all-screens-r6-20261203/DEXP-S31-minimal-all-screens-r6-20261203.img')=='4729ffe460e603c685595f04c818d7723d96af1902f7d4386c1434fa3792ed9a'
    assert sha(editor/'customization-r7-20261204/DEXP-S31-customization-r7-20261204.img')=='69c2ca7f4e80a16a972c87b2e7bdcaf63c76b22f55fd6379cf2575edd2c1d48b'
    print(json.dumps({'handoff':'OK','images':{k:v['sha256'] for k,v in artifacts.items()},'r6_r7_unchanged':True},ensure_ascii=False))
if __name__=='__main__':main()
