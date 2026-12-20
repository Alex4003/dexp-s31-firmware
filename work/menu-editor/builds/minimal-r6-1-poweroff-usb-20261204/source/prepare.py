"""Keep the hardware-confirmed R6 and failed R7 outputs immutable."""
from pathlib import Path
from io import BytesIO
import json,sys,base64
HERE=Path(__file__).resolve().parent;EDITOR=HERE.parent/'menu-editor';sys.path.insert(0,str(EDITOR))
import firmware as fw,minimal_theme as theme,customization_firmware as custom,minimal_repairs as repairs
NAMES={'stable':'minimal-r6-1-poweroff-usb-20261204','custom':'customization-r8-20261204'}

def project(kind):
    old='minimal-all-screens-r6-20261203' if kind=='stable' else 'customization-r7-20261204'
    p=json.loads((EDITOR/'projects'/(old+'.json')).read_text(encoding='utf-8'));c=p['config']
    c.update(external_refresh=True,usb_transfer_text=True,deferred_customization=kind=='custom')
    # Explicit project replacements take precedence over theme resources.
    for asset in c['graphics']['assets']:
        used=[r['resource_id'] for r in c['graphics']['replacements'] if r['asset_id']==asset['id']]
        if any(r in (0xb21f,0xb220,0xb221) for r in used):
            size=(600,800) if 0xb21f in used else (758,1024);im=repairs.waiting_image(c,size,'Передача\nфайлов');buf=BytesIO();im.save(buf,format='PNG');asset['data']=base64.b64encode(buf.getvalue()).decode();asset['name']='Передача файлов'
    p['name']=NAMES[kind];(EDITOR/'projects'/(NAMES[kind]+'.json')).write_text(json.dumps(p,ensure_ascii=False,indent=2),encoding='utf-8');return fw.validate(c)

def main():
    for kind in ([sys.argv[1]] if len(sys.argv)>1 else NAMES):
        c=project(kind);out=HERE/'stable' if kind=='stable' else HERE;out.mkdir(exist_ok=True)
        for variant in fw.VARIANTS:
            data=fw.patch_base(fw.resource_file(variant+'/BASE.RKW'),variant,c);(out/(variant+'.rkw')).write_bytes(data);(out/(variant+'.json')).write_text(json.dumps(theme.LAST[variant],ensure_ascii=False,indent=2),encoding='utf-8')
            if kind=='custom':(out/(variant+'-CUSTM.BIN')).write_bytes(custom.PAYLOADS[variant+'/CUSTM.BIN'])
            print(kind,variant,fw.digest(data),flush=True)
if __name__=='__main__':main()
