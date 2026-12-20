"""Rebuild the reported font probe with the menu fixes and inspect its IMG."""
import json
from pathlib import Path
import firmware as fw
import native_screens as scenes
import native_patch
import native_localization as l10n
from build_native_probe import verify as verify_native
from verify_font_build import verify as verify_fonts

HERE=Path(__file__).resolve().parent
NAME='menu-fixes-20261203'

def main():
    c=json.loads((HERE/'builds/fonts-independent-20261202/project.json').read_text(encoding='utf-8'))
    c['text']['contrast']='enhanced'
    for p in scenes.definitions().values():
        for e in p['elements']:
            if e['defaults'].get('header_shape'):c['options_layout'].setdefault(e['key'],{})['header_shape']='rect'
    for i in range(7):c['options_layout'].setdefault('options_row_'+str(i),{})['width']=525
    c=fw.validate(c);out=HERE/'builds'/NAME
    if not out.exists():fw.build(c,out,lambda message:print(message,flush=True))
    else:assert json.loads((out/'project.json').read_text(encoding='utf-8'))==c,'Existing probe differs'
    (HERE/'projects'/(NAME+'.json')).write_text(json.dumps({'name':'Исправления меню · контраст, язык, заголовки','config':c},ensure_ascii=False,indent=2),encoding='utf-8')
    native=verify_native(c,out);verify_fonts(c,out)
    image=(out/fw.image_filename(NAME)).read_bytes();v=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=v.files()
    raw=v.read(entries['RESOURCE/SID/STRINGID.BIN'][1],entries['RESOURCE/SID/STRINGID.BIN'][2])
    assert raw==fw.resource_file('RESOURCE/SID/STRINGID.BIN')
    for variant in fw.VARIANTS:
        data=v.read(entries[variant+'/BASE.RKW'][1],entries[variant+'/BASE.RKW'][2])
        assert native_patch.u32(data,0x60079188-(28 if variant=='SYSTEM00' else 0))==0xe3a02004
    for lang in (1,9):
        for sid in ('options','power','clock','time','information'):
            scenes.preview(c,sid,0,language=lang).save(out/f'preview-{sid}-lang{lang}.png')
    checks={'sha256':fw.digest(image),'stock_stringid_unchanged':True,'stock_stringid_sha256':fw.digest(raw),
            'runtime_localized_labels':len(l10n.SID),'contrast':'enhanced','all_headers':'rect',
            'native_screens':native['screens'],'states':native['states'],'runtime_tested':False}
    (out/'menu-fixes-verification.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(checks,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
