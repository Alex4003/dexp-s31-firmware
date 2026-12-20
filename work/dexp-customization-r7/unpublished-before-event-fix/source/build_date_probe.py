"""Build the user's saved menu with dotted dates and re-extract both BASE files."""
import json
from pathlib import Path
import firmware as fw

HERE=Path(__file__).resolve().parent
NAME='date-dots-20261203'
SOURCE_PROJECT='20261203-113827-3eece9.json'


def main():
    project=json.loads((HERE/'projects'/SOURCE_PROJECT).read_text(encoding='utf-8'))
    c=fw.validate(project['config']);c['date_separator']='.'
    out=HERE/'builds'/NAME
    if not out.exists():fw.build(c,out,lambda message:print(message,flush=True))
    else:assert json.loads((out/'project.json').read_text(encoding='utf-8'))==c
    project={'name':project['name']+' · дата с точками','config':c}
    saved=HERE/'projects'/(NAME+'.json')
    if saved.exists():assert json.loads(saved.read_text(encoding='utf-8'))==project
    else:saved.write_text(json.dumps(project,ensure_ascii=False,indent=2),encoding='utf-8')
    image=(out/fw.image_filename(NAME)).read_bytes()
    volume=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=volume.files()
    result={'source_project':SOURCE_PROJECT,'date_separator':'.','files':{}}
    for directory in fw.VARIANTS:
        path=directory+'/BASE.RKW';_,chain,size=entries[path]
        data=volume.read(chain,size);off=0x441cc+(0 if directory=='SYSTEM' else -28)
        fmt=data[off:off+15]
        assert fmt==b'%02d.%02d.%04d\0'
        assert fw.check_crc(data)
        result['files'][path]={'offset':hex(off),'format':fmt[:-1].decode(),'example':fmt[:-1].decode()%(1,1,2026),'crc':True}
    result['output_sha256']=fw.digest(image)
    (out/'date-verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
