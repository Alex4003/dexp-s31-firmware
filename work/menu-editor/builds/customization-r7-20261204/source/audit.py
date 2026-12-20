"""Final handoff integrity, bound test evidence and untouched R6 check."""
import json,hashlib,zipfile
from runtime_harness import Harness,HERE

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    out=HERE.parent/'menu-editor/builds/customization-r7-20261204'
    inventory=json.loads((out/'artifact-hashes.json').read_text(encoding='utf-8'))
    for path,expected in inventory.items():assert sha(out/path)==expected,path
    m=json.loads((out/'manifest.json').read_text(encoding='utf-8'));assert sha(out/m['image_filename'])==m['output_sha256']
    assert m['verification']=={'arm_tests':42,'r6_arm_cases':2148,'builder_tests':59,'hardware_tested':False}
    evidence=json.loads((out/'runtime-verification.json').read_text());reg=json.loads((out/'regressions.json').read_text())
    for v in ('SYSTEM','SYSTEM00'):
        plan=json.loads((out/(v+'-theme-plan.json')).read_text())['customization']
        assert plan['module_sha256']==evidence['files'][v]['module_sha256']==m['files'][v+'/CUSTM.BIN']['sha256']
        assert evidence['files'][v]['base_sha256']==reg[v]['base_sha256']==m['files'][v+'/BASE.RKW']['sha256']
        assert sha(out/'source/customization/runtime.o')==plan['object_sha256']
    report=(out/'2026-12-04_reverse-dexp-customization-r7-report.md').read_text(encoding='utf-8');assert m['output_sha256'] in report
    h=Harness();ini=(out/'copy-to-reader/customization.ini').read_bytes();assert h.cfg(ini)[1]==1;assert b'enabled=1' not in ini
    with zipfile.ZipFile(out/'copy-to-reader.zip') as z:
        assert set(z.namelist())=={'Screens/','Fonts/','Fonts/UI/','Fonts/Reading/','customization.ini'};assert z.read('customization.ini')==ini
    old=HERE.parent/'menu-editor/builds/minimal-all-screens-r6-20261203/DEXP-S31-minimal-all-screens-r6-20261203.img'
    assert sha(old)=='4729ffe460e603c685595f04c818d7723d96af1902f7d4386c1434fa3792ed9a'
    print(json.dumps({'handoff':'OK','inventory_files':len(inventory),'image_sha256':m['output_sha256'],'checks':m['verification'],'previous_r6_unchanged':True},ensure_ascii=False))
if __name__=='__main__':main()
