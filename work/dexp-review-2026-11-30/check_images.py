from pathlib import Path
import sys,struct,hashlib,json,importlib.util
sys.stdout.reconfigure(encoding='utf-8')
root=Path.cwd()
sys.path.insert(0,str(root/'work/dexp-menu-audit'))
from audit_menu import checksums,VARIANTS
spec=importlib.util.spec_from_file_location('reader',root/'work/dexp-s31-ui/fat16_replace.py'); m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def walk(v):
    files={}; owners={}; errors=[]
    def visit(raw,prefix):
        for i in range(0,len(raw),32):
            e=raw[i:i+32]
            if e[0]==0:break
            if e[0]==229 or e[11]==15 or e[11]&8 or e[:1]==b'.':continue
            name=e[:8].decode('ascii').rstrip(); ext=e[8:11].decode('ascii').rstrip(); name+=('.'+ext if ext else '')
            path=prefix+name; c=struct.unpack_from('<H',e,26)[0];size=struct.unpack_from('<I',e,28)[0]
            chain=v.clusters(c) if c else []
            for k in chain:
                if k in owners:errors.append('crosslink '+path+' '+owners[k])
                owners[k]=path
                if v.cluster_offset(k)+4096>len(v.data):errors.append('out of bounds '+path)
            data=v.read_chain(c,size) if c else b''
            if e[11]&16:visit(data,path+'/')
            else:files[path]={'size':size,'sha256':hashlib.sha256(data).hexdigest()}
    visit(v.data[v.root_offset:v.root_offset+v.root_entries*32],'')
    fatlen=v.fat_sectors*512
    # Original firmware already has a zeroed second FAT; compare provenance separately.
    return files,errors
source=next(root.glob('FW_L31*'))/'Dexp_S31_xcd_v21.06.02.img'
original=source.read_bytes();v=m.Fat16(bytearray(original[148348:-32]));basefiles,errs=walk(v)
paths=[root/'work/dexp-menu-test-v1/output/Dexp_S31_v21.06.02_main-menu-test-v1.img']+sorted((root/'work/flipper-reader-concept/output').glob('Dexp*.img'))+sorted((root/'work/flipper-reader-concept').glob('test-fontswap*.img'))
results=[]
for p in paths:
    b=p.read_bytes();v=m.Fat16(bytearray(b[148348:-32]));fs,errs=walk(v)
    rec={'file':str(p.relative_to(root)),'sha256':hashlib.sha256(b).hexdigest(),'md5_ok':hashlib.md5(b[:-32]).hexdigest().encode()==b[-32:],'boot_unchanged':b[:148348]==original[:148348],'fat_errors':errs,'changed_files':[k for k in fs if fs[k]!=basefiles.get(k)],'rkw':{},'resources':{}}
    for d,(table,count,_) in VARIANTS.items():
        c,s=v.find(d+'/BASE.RKW');r=v.read_chain(c,s);cs=checksums(r)
        rec['rkw'][d]={'crc_ok':all(x['computed']==x['stored'] for x in cs.values()),'rows':[struct.unpack_from('<IHHII',r,table+i*16) for i in range(5)],'selection_y':struct.unpack_from('<8h',r,table+128),'frame_instructions':r[0x44144+(0 if d=='SYSTEM' else -28):0x4414c+(0 if d=='SYSTEM' else -28)].hex()}
    for path in ['RESOURCE/BID/BMP0.BIN','RESOURCE/SID/STRINGID.BIN']:
        c,s=v.find(path);r=v.read_chain(c,s)
        info={'size':s,'declared_at_14':struct.unpack_from('<I',r,0x14)[0],'footer':r[-8:].hex()}
        if 'BMP0' in path:
            n,o=struct.unpack_from('<II',r,0x800+(0xb1fd-0xb000)*8); info['frame']={'size':n,'offset':o,'dimensions':struct.unpack_from('<HH',r,o)}
            info['declared_at_44']=struct.unpack_from('<I',r,0x44)[0]
        rec['resources'][path]=info
    results.append(rec); print(json.dumps(rec,ensure_ascii=False),flush=True)
(root/'work/dexp-review-2026-11-30/image-audit.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
