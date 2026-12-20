"""Build with the public editor compiler, then compare every generated bitmap."""
import copy
import hashlib
import json
from pathlib import Path
from PIL import Image,ImageDraw
import firmware as fw
import graphics_firmware as gfx
import native_screens as scenes
import native_patch
from test_graphics import asset,element

HERE=Path(__file__).resolve().parent
NAME='all-options-editor-20261202-r2'

def project():
    c=copy.deepcopy(fw.DEFAULT)
    im=Image.new('RGBA',(60,60));d=ImageDraw.Draw(im)
    d.ellipse((4,4,55,55),outline='black',width=4);d.line((15,30,27,42,47,18),fill='black',width=4)
    c['graphics']['assets']=[asset(im)]
    for sid,p in scenes.definitions().items():
        root=p['elements'][0];c['options_layout'][root['key']]={'stroke':2,'tone':80}
        for e in p['elements'][1:]:
            if e['shape']=='text' and 'owner_index' in e:
                c['options_layout'][e['key']]={'font_size':20,'selected_font_size':30,'selected':{'tone':64,'spacing':1}}
            if e['shape']=='image' and 'marker_' in e['key']:
                c['options_layout'][e['key']]={'selected_resource_id':None,'selected_asset_id':'asset1','width':28,'height':28}
        win=scenes.window(c,sid)
        c['graphics']['elements'].append(element('text',id='label-'+sid,name='Метка '+p['title'],screen=sid,
          x=12,y=win['height']-50,width=win['width']-24,height=30,text='TEST · '+sid,font_size=18))
    c['options_layout']['time_value_0']['selected'].update(font_size=36)
    c['options_layout']['date_value_0']['selected'].update(font_size=36)
    c['options_layout']['information_value_2_0']={'font_size':18,'tone':96,'height':30}
    c['options_layout']['refresh_dialog_icon']={'asset_id':'asset1','width':60,'height':60}
    c['options_layout']['shutdown_choice_0'].update(x=20,y=176)
    c['options_layout']['options_row_0'].update(text='Тест обновления',height=46)
    return fw.validate(c)

def verify(c,out):
    image=(out/fw.image_filename(out.name)).read_bytes()
    volume=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=volume.files()
    _,chain,size=entries['RESOURCE/BID/BMP0.BIN'];bitmap=volume.read(chain,size)
    compared=0
    for index,expected in scenes.bitmap_records(c,gfx.original_bitmap()):
        off,n=fw.bitmap_record(bitmap,index)
        assert bitmap[off+14:off+n]==expected.tobytes(),hex(index)
        compared+=1
    variants={}
    for variant in fw.VARIANTS:
        _,chain,size=entries[variant+'/BASE.RKW'];data=volume.read(chain,size)
        assert fw.check_crc(data)
        original=(fw.SOURCE/'firmware'/variant/'BASE.RKW').read_bytes()
        assert data==fw.patch_base(original,variant,c),'BASE differs from reproducible editor compilation'
        probe=bytearray(original);meta=native_patch.patch(probe,original,variant,c)
        for a in meta['allocations']:
            off=a['address']-fw.BIAS
            size=a['size']
            if a['name']=='glyph dispatcher' and c['text'].get('contrast')=='enhanced':
                # The last branch chains to the main-menu E1 contrast adapter,
                # which only patch_base installs; the isolated native probe
                # correctly falls back to the original glyph function instead.
                size-=4
                prior=native_patch.target(data,a['address']+size)
                delta=-28 if variant=='SYSTEM00' else 0
                assert 0x600501e8+delta<=prior<0x600503a0+delta
            assert data[off:off+size]==probe[off:off+size],a['name']
        variants[variant]={'crc':True,'adapter_bytes':sum(a['size'] for a in meta['allocations']),'allocations':len(meta['allocations'])}
    result={'build':out.name,'sha256':hashlib.sha256(image).hexdigest(),'screens':len(scenes.compilation_plan(c)),
            'states':sum(p['states']*p['multiplier'] for p in scenes.compilation_plan(c).values()),'bitmaps_compared':compared,'variants':variants,'runtime_tested':False}
    (out/'native-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False),flush=True)
    for sid in scenes.PAGES:scenes.preview(c,sid,0).save(out/('preview-'+sid+'.png'))
    return result

if __name__=='__main__':
    c=project();out=HERE/'builds'/NAME
    if not out.exists():fw.build(c,out,lambda message:print(message,flush=True))
    else:assert json.loads((out/'project.json').read_text(encoding='utf-8'))==c,'Existing probe differs'
    (HERE/'projects'/(NAME+'.json')).write_text(json.dumps({'name':'Все опции · проверка IMG','config':c},ensure_ascii=False,indent=2),encoding='utf-8')
    verify(c,out)
