"""Compile separately, then build variant-bound payloads and guarded BASE files."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[2]
EDITOR=ROOT/'work/menu-editor'
sys.path.insert(0,str(EDITOR))
import firmware as fw
import minimal_theme,customization_firmware

def main():
    c=fw.validate(json.loads((EDITOR/'projects/customization-r7-20261204.json').read_text(encoding='utf-8'))['config'])
    out=Path(__file__).resolve().parent
    for variant in fw.VARIANTS:
        raw=fw.resource_file(variant+'/BASE.RKW')
        data=fw.patch_base(raw,variant,c)
        (out/(variant+'.rkw')).write_bytes(data)
        (out/(variant+'.json')).write_text(json.dumps(minimal_theme.LAST[variant],ensure_ascii=False,indent=2),encoding='utf-8')
        (out/(variant+'-CUSTM.BIN')).write_bytes(customization_firmware.PAYLOADS[variant+'/CUSTM.BIN'])
        print(variant,len(data),fw.digest(data),flush=True)
if __name__=='__main__':main()
