import base64,json,sys
from io import BytesIO
from pathlib import Path
from PIL import Image,ImageChops
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent.parent
EDITOR=HERE.parent/'menu-editor'
sys.path.insert(0,str(EDITOR))
import firmware as fw
NAME='minimal-all-screens-r6-20261203'
p=EDITOR/'projects'/(NAME+'.json')
project=json.loads(p.read_text(encoding='utf-8'))
g=project['config']['graphics']
g['assets']=[a for a in g['assets'] if not a['id'].startswith('usb-r6-')]
g['replacements']=[r for r in g['replacements'] if r['resource_id'] not in (0xb21f,0xb220,0xb221)]
logo=Image.open(ROOT/'usb-logo.bmp').convert('L')
for size,rids in (((600,800),(0xb21f,)),((758,1024),(0xb220,0xb221))):
    im=Image.new('L',size,255);im.paste(logo,((size[0]-logo.width)//2,(size[1]-logo.height)//2))
    aid='usb-r6-'+str(size[0]);out=BytesIO();im.save(out,format='PNG')
    g['assets'].append({'id':aid,'name':'USB logo '+str(size[0]),'data':base64.b64encode(out.getvalue()).decode()})
    g['replacements'].extend({'resource_id':rid,'asset_id':aid} for rid in rids)
    im.save(HERE/('usb-background-'+str(size[0])+'.png'))
project['config']=fw.validate(project['config'])
p.write_text(json.dumps(project,ensure_ascii=False,indent=2),encoding='utf-8')
for file in ('verify_refinements.py','build_refinements.py','preview_reader.py','preview_context.py','check_context.py'):
    text=(HERE.parent/'dexp-minimal-r5'/file).read_text(encoding='utf-8').replace('minimal-all-screens-r5-20261203',NAME)
    if file=='verify_refinements.py':
        text=text.replace("else 602,8,176 if desc['role']=='pages' else 110","else 582,8,140 if desc['role']=='pages' else 124").replace("WIN,414 if", "WIN,438 if")
        text=text.replace('count+=context_check(data,original,meta,v,c)','count+=context_check(data,original,meta,v,c)\n        from check_external import check as external_check\n        count+=external_check(data,original,meta,v,c)\n        from check_rotation import check as rotation_check\n        count+=rotation_check(data,original,meta,v,c)')
    if file=='preview_reader.py':
        text=text.replace('SKINS=theme.resource_images(C,gfx.original_bitmap())','SKINS=theme.resource_images(C,gfx.original_bitmap())\nfor r in C["graphics"]["replacements"]:\n    asset=next(a for a in C["graphics"]["assets"] if a["id"]==r["asset_id"])\n    SKINS[r["resource_id"]]=gfx.asset_image(asset)[0].convert("L")')
    (HERE/file).write_text(text,encoding='utf-8')
# Keep earlier checkpoint assertions unchanged; use a local R6 copy.
text=(HERE.parent/'dexp-minimal-r4/check_reader.py').read_text(encoding='utf-8')
text=text.replace('609','meta[\'reader\'][\'usb\'][\'caption_y\']')
(HERE/'check_reader.py').write_text(text,encoding='utf-8')
print('Project ready; USB caption below',ImageChops.invert(im).getbbox())
