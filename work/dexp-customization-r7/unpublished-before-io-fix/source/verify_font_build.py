"""Build real images and verify UI/reading isolation after extraction."""
import base64
import copy
import json
from functools import lru_cache
from pathlib import Path
import firmware as fw
import fonts_firmware as fonts
from test_fonts import font_file

HERE=Path(__file__).resolve().parent

@lru_cache(maxsize=1)
def stock_fonts():
    image=(fw.SOURCE/'Dexp_S31_xcd_v21.06.02.img').read_bytes()
    v=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=v.files()
    return {slot:v.read(entries['FONT/'+slot][1],entries['FONT/'+slot][2]) for slot in fonts.READING_SLOTS}

def stock(slot):return stock_fonts()[slot]

def verify(c,out):
    result=(out/fw.image_filename(out.name)).read_bytes()
    v=fw.Fat16(memoryview(result)[fw.VOLUME:-32]);entries=v.files()
    def read(path):return v.read(entries[path][1],entries[path][2])
    expected=fonts.payloads(c,stock('VERDANA.TTF'),fw.decode_font)
    for path,raw in expected.items():assert read(path)==raw,path
    unchanged=[]
    for slot in fonts.READING_SLOTS:
        if slot not in c['fonts']['reading']:
            assert read('FONT/'+slot)==stock(slot),slot;unchanged.append(slot)
    variants={}
    for variant in fw.VARIANTS:
        raw=read(variant+'/BASE.RKW');assert fw.check_crc(raw)
        original=(fw.SOURCE/'firmware'/variant/'BASE.RKW').read_bytes();off=fonts.table_offset(original)+96
        assert raw[off:off+32]==fonts.UI_PATH.ljust(32,b'\0')
        variants[variant]={'table_file_offset':hex(off-96),'ui_path':fonts.UI_PATH.decode(),'crc':True}
    checks={'image_sha256':fw.digest(result),'fonts':fonts.describe(c),'payload_sha256':{k:fw.digest(value) for k,value in expected.items()},
            'unchanged_reading_slots':unchanged,'variants':variants,'runtime_tested':False}
    (out/'font-verification.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'build':out.name,'sha256':checks['image_sha256'],'unchanged_reading_fonts':len(unchanged)},ensure_ascii=False),flush=True)
    return checks

def main():
    c=copy.deepcopy(fw.DEFAULT);c['fonts']['system']=font_file()
    # A distinct reading face makes both independent choices observable.
    corbel={'name':'Corbel-reading.ttf','data':base64.b64encode(stock('CORBEL.TTF')).decode()}
    c['fonts']['reading']={'ARIAL.TTF':corbel,'VERDANA.TTF':corbel}
    c['options_layout']={'options_row_0':{'font_size':24,'selected_font_size':30}}
    c=fw.validate(c);out=HERE/'builds/fonts-independent-20261202'
    if not out.exists():fw.build(c,out,lambda message:print(message,flush=True))
    else:assert json.loads((out/'project.json').read_text(encoding='utf-8'))==c
    (HERE/'projects/fonts-independent-20261202.json').write_text(json.dumps({'name':'Системный и шрифты чтения · независимо','config':c},ensure_ascii=False,indent=2),encoding='utf-8')
    verify(c,out)

if __name__=='__main__':main()
