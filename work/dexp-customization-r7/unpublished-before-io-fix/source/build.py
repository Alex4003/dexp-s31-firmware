"""Package the exact tested variants, then independently read them from IMG."""
from pathlib import Path
import sys,json,struct,hashlib,shutil
HERE=Path(__file__).resolve().parent
EDITOR=HERE.parent/'menu-editor'
sys.path.insert(0,str(EDITOR))
import firmware as fw,customization_firmware as custom,minimal_theme as theme
from verify_font_build import verify as verify_fonts
NAME='customization-r7-20261204'

def main():
    project=json.loads((EDITOR/'projects'/(NAME+'.json')).read_text(encoding='utf-8'));c=fw.validate(project['config']);out=EDITOR/'builds'/NAME
    variants={v:(HERE/(v+'.rkw')).read_bytes() for v in fw.VARIANTS}
    plans={v:json.loads((HERE/(v+'.json')).read_text(encoding='utf-8')) for v in fw.VARIANTS}
    verified=json.loads((HERE/'runtime-verification.json').read_text(encoding='utf-8'));regressions=json.loads((HERE/'regressions.json').read_text(encoding='utf-8'))
    assert verified['arm_tests']==40
    for v in fw.VARIANTS:
        p=(HERE/(v+'-CUSTM.BIN')).read_bytes();m=plans[v]['customization'];assert fw.digest(p)==m['module_sha256']==verified['files'][v]['module_sha256'];assert fw.digest(variants[v])==verified['files'][v]['base_sha256']==regressions[v]['base_sha256'];assert fw.digest((EDITOR/'customization/runtime.o').read_bytes())==m['object_sha256'];assert fw.check_crc(variants[v]);custom.PAYLOADS[v+'/CUSTM.BIN']=p
    def tested_base(raw,v,config):assert fw.digest(raw)==fw.VARIANTS[v][2];return variants[v]
    if not out.exists():fw.build(c,out,lambda x:print(x,flush=True),base_patcher=tested_base)
    else:assert json.loads((out/'project.json').read_text(encoding='utf-8'))==c
    manifest=json.loads((out/'manifest.json').read_text(encoding='utf-8'));image=(out/manifest['image_filename']).read_bytes();volume=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=volume.files()
    def read(path):return volume.read(entries[path][1],entries[path][2])
    for v in fw.VARIANTS:
        assert read(v+'/BASE.RKW')==variants[v];assert read(v+'/CUSTM.BIN')==custom.PAYLOADS[v+'/CUSTM.BIN'];shutil.copy2(HERE/(v+'.json'),out/(v+'-theme-plan.json'))
    bitmap=read('RESOURCE/BID/BMP0.BIN');assert bitmap[-8:]==bytes.fromhex('28000000524b5253')
    for i in range(struct.unpack_from('<H',bitmap,0x3e)[0]):fw.bitmap_record(bitmap,i)
    stock=fw.resource_file('RESOURCE/BID/BMP0.BIN')
    for rid in (0xb1d7,0xb1d8,0xb1db,0xb1eb,0xb1ec):
        a,n=fw.bitmap_record(bitmap,rid-0xb000);b,m=fw.bitmap_record(stock,rid-0xb000);assert bitmap[a:a+n]==stock[b:b+m],hex(rid)
    # All R6 rasters and fonts stay byte-identical; only the keyboard's small
    # frame resource B560 is new. Native stock sleep/off resources remain exact.
    old=EDITOR/'builds/minimal-all-screens-r6-20261203';old_manifest=json.loads((old/'manifest.json').read_text(encoding='utf-8'));old_image=(old/old_manifest['image_filename']).read_bytes();ov=fw.Fat16(memoryview(old_image)[fw.VOLUME:-32]);oe=ov.files();ob=ov.read(oe['RESOURCE/BID/BMP0.BIN'][1],oe['RESOURCE/BID/BMP0.BIN'][2]);compared=0
    for i in range(struct.unpack_from('<H',ob,0x3e)[0]):
        if i==0x560:continue
        a,n=fw.bitmap_record(bitmap,i);b,m=fw.bitmap_record(ob,i);assert bitmap[a:a+n]==ob[b:b+m],hex(i+0xb000);compared+=1
    font_checks=verify_fonts(c,out)
    assert hashlib.md5(image[:-32]).hexdigest().encode()==image[-32:]
    assert fw.digest(image)==manifest['output_sha256']
    manifest['customization']={'config':'customization.ini','default_ui':'R6 PressStart','screens':'BMP8 758x1024 BI_RGB','static_ttf':True,'reading_slots':6,'runtime_abi':1,'modules':{v:plans[v]['customization']['module_sha256'] for v in fw.VARIANTS},'hardware_tested':False}
    manifest['verification']={'arm_tests':verified['arm_tests'],'r6_arm_cases':sum(x['arm_cases'] for x in regressions.values()),'builder_tests':59,'hardware_tested':False}
    manifest['checks'].update(exact_tested_variants=True,exact_trusted_modules=True,r6_bitmaps_unchanged=compared,stock_screen_fallbacks_unchanged=True)
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'dexp-menu-project-minimal.json').write_text(json.dumps(project,ensure_ascii=False,indent=2),encoding='utf-8')
    for file in ('runtime-tests.log','runtime-verification.json','builder-tests.log','regression-tests.log','regressions.json','preview-overview.png'):
        if (HERE/file).exists():shutil.copy2(HERE/file,out/file)
    source=out/'source';source.mkdir(exist_ok=True)
    for file in EDITOR.glob('*.py'):shutil.copy2(file,source/file.name)
    shutil.copytree(EDITOR/'customization',source/'customization',dirs_exist_ok=True)
    for file in HERE.glob('*.py'):shutil.copy2(file,source/file.name)
    print(json.dumps({'image':str(out/manifest['image_filename']),'sha256':manifest['output_sha256'],'size':len(image),'r6_bitmaps_equal':compared},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
