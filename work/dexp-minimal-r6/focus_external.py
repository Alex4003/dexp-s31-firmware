import json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'menu-editor'))
import firmware as fw
from check_external import check
from check_rotation import check as rotation
v='SYSTEM';data=(HERE/(v+'-patched.rkw')).read_bytes()
meta=json.loads((HERE/(v+'-theme-plan.json')).read_text())
original=fw.resource_file(v+'/BASE.RKW')
print('Focused cases',check(data,original,meta,v,{},full=False),rotation(data,original,meta,v,{}))
