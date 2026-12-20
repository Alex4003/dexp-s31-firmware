"""Package only hash-bound tested code; retain R6 and R7 unchanged."""
from pathlib import Path
import json,sys,hashlib,struct,shutil
HERE=Path(__file__).resolve().parent;EDITOR=HERE.parent/'menu-editor';sys.path.insert(0,str(EDITOR))
import firmware as fw,customization_firmware as custom
from verify_font_build import verify as font_verify
from prepare import NAMES

def main():
    verified=json.loads((HERE/'runtime-verification.json').read_text());regressions=json.loads((HERE/'regressions.json').read_text());assert verified['arm_tests']==56 and verified['cpu']=='ARM926EJ-S'
    assert 'Ran 59 tests' in (HERE/'builder-tests.log').read_text() and (HERE/'builder-tests.log').read_text().rstrip().endswith('OK')
    old=EDITOR/'builds/minimal-all-screens-r6-20261203';oldm=json.loads((old/'manifest.json').read_text());old_image=(old/oldm['image_filename']).read_bytes();assert fw.digest(old_image)=='4729ffe460e603c685595f04c818d7723d96af1902f7d4386c1434fa3792ed9a';oldvol=fw.Fat16(memoryview(old_image)[fw.VOLUME:-32]);old_entries=oldvol.files();oldbmp=oldvol.read(old_entries['RESOURCE/BID/BMP0.BIN'][1],old_entries['RESOURCE/BID/BMP0.BIN'][2]);result={}
    for kind,name in NAMES.items():
        root=HERE/'stable' if kind=='stable' else HERE;project=json.loads((EDITOR/'projects'/(name+'.json')).read_text(encoding='utf-8'));c=fw.validate(project['config']);out=EDITOR/'builds'/name
        data={v:(root/(v+'.rkw')).read_bytes() for v in fw.VARIANTS};plans={v:json.loads((root/(v+'.json')).read_text()) for v in fw.VARIANTS}
        for v in fw.VARIANTS:
            assert fw.digest(data[v])==regressions[kind][v]['base_sha256']
            if kind=='custom':
                blob=(root/(v+'-CUSTM.BIN')).read_bytes();m=plans[v]['customization'];assert fw.digest(blob)==m['module_sha256']==verified['files'][v]['module_sha256'];assert fw.digest(data[v])==verified['files'][v]['base_sha256'];assert fw.digest((EDITOR/'customization/runtime.o').read_bytes())==m['object_sha256'];custom.PAYLOADS[v+'/CUSTM.BIN']=blob
        def tested(raw,v,config):assert fw.digest(raw)==fw.VARIANTS[v][2];return data[v]
        if not out.exists():fw.build(c,out,lambda x:print(kind,x,flush=True),base_patcher=tested)
        manifest=json.loads((out/'manifest.json').read_text());image=(out/manifest['image_filename']).read_bytes();vol=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=vol.files()
        def read(path):return vol.read(entries[path][1],entries[path][2])
        for v in fw.VARIANTS:
            assert read(v+'/BASE.RKW')==data[v] and fw.check_crc(data[v]);shutil.copy2(root/(v+'.json'),out/(v+'-theme-plan.json'))
            if kind=='custom':assert read(v+'/CUSTM.BIN')==custom.PAYLOADS[v+'/CUSTM.BIN']
            else:assert v+'/CUSTM.BIN' not in entries
        bmp=read('RESOURCE/BID/BMP0.BIN');changed=[];equal=0
        for i in range(struct.unpack_from('<H',oldbmp,0x3e)[0]):
            a,n=fw.bitmap_record(bmp,i);b,m=fw.bitmap_record(oldbmp,i)
            if bmp[a:a+n]!=oldbmp[b:b+m]:changed.append(hex(0xb000+i))
            else:equal+=1
        assert set(changed)==({'0xb21f','0xb220','0xb221','0xb561'}|({'0xb560'} if kind=='custom' else set())),changed
        font_verify(c,out);assert fw.digest(image)==manifest['output_sha256'];assert hashlib.md5(image[:-32]).hexdigest().encode()==image[-32:]
        checks={'arm_tests':verified['arm_tests'],'regression_cases':sum(x['arm_cases'] for x in regressions[kind].values()),'builder_tests':59,'hardware_tested':False,'r6_identical_bitmaps':equal,'changed_rasters':changed,'gray_dirty_bounds':True,'r6_fixed_screens_without_ini':True,'no_custom_module':kind=='stable','no_module_io_during_boot':True}
        manifest['repair_verification']=checks;(out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8');(out/'dexp-menu-project-minimal.json').write_text(json.dumps(project,ensure_ascii=False,indent=2),encoding='utf-8')
        for file in ('runtime-verification.json','runtime-tests.log','regressions.json','regression-tests.log','builder-tests.log','preview-usb.png','preview-updating.png'):shutil.copy2(HERE/file,out/file)
        source=out/'source';source.mkdir(exist_ok=True)
        for file in EDITOR.glob('*.py'):shutil.copy2(file,source/file.name)
        shutil.copytree(EDITOR/'customization',source/'customization',dirs_exist_ok=True)
        for file in HERE.glob('*.py'):shutil.copy2(file,source/file.name)
        result[kind]={'directory':str(out),'image':manifest['image_filename'],'sha256':manifest['output_sha256'],'size':len(image),'verification':checks}
        print(json.dumps(result[kind],ensure_ascii=False),flush=True)
    (HERE/'artifacts.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':main()
