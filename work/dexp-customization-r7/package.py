"""Add the user-drive starter kit, docs and immutable artifact inventory."""
from pathlib import Path
import json,shutil,hashlib,zipfile,re
from runtime_harness import Harness,HERE

def main():
    out=HERE.parent/'menu-editor/builds/customization-r7-20261204';assert out.is_dir()
    manifest=json.loads((out/'manifest.json').read_text(encoding='utf-8'))
    report=HERE/'2026-12-04_reverse-dexp-customization-r7-report.md'
    report.write_text(re.sub(r'(IMG SHA-256: `)[0-9a-f]{64}',lambda m:m[1]+manifest['output_sha256'],report.read_text(encoding='utf-8')),encoding='utf-8')
    h=Harness();cfg,ok=h.cfg('[meta]\nversion=1\nreading_revision=1\n');assert ok
    kit=out/'copy-to-reader';kit.mkdir(exist_ok=True)
    for folder in ('Screens','Fonts/UI','Fonts/Reading'):(kit/folder).mkdir(parents=True,exist_ok=True)
    (kit/'customization.ini').write_bytes(h.config_bytes(cfg))
    for name in ('README-customization.md','2026-12-04_reverse-dexp-customization-r7-report.md','scope.md','timeline.md','preview-overview.png'):
        shutil.copy2(HERE/name,out/name)
    shutil.copy2(HERE.parent/'dexp-minimal-r6/convert_screen.py',out/'convert_screen.py')
    for file in HERE.glob('*.py'):shutil.copy2(file,out/'source'/file.name)
    shutil.copy2(HERE/'compile.ps1',out/'source/compile.ps1')
    with zipfile.ZipFile(out/'copy-to-reader.zip','w',zipfile.ZIP_DEFLATED) as z:
        for folder in ('Screens/','Fonts/','Fonts/UI/','Fonts/Reading/'):z.writestr(folder,b'')
        z.write(kit/'customization.ini','customization.ini')
    hashes={str(p.relative_to(out)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob('*')) if p.is_file() and p.name!='artifact-hashes.json'}
    (out/'artifact-hashes.json').write_text(json.dumps(hashes,ensure_ascii=False,indent=2),encoding='utf-8');print('Packaged',len(hashes),'files')
if __name__=='__main__':main()
