"""Rebuild the Information-only test image from the released R12.6."""
import hashlib
import json
import shutil
import sys
import version_stamp as stamp
from information import HERE, WORK, EXPECTED, patch, fw

BUILDS=WORK/'menu-editor/builds'
BASE=BUILDS/'adaptive-wake-r12-6-20261216'
PIN='df9034529f7bd831b163ac70e0a0c4b35b9c1a5e1d168dc863ee6319be1be778'
NAME='info-r12-7-20261216'
OUT=BUILDS/NAME
PREVIOUS=WORK/'dexp-library-r12-6'


def read(p):
    return json.loads(p.read_text(encoding='utf8'))


def write(p,data):
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')


def md5(b):
    return hashlib.md5(memoryview(b)[:-32]).hexdigest().encode('ascii')


def base():
    cfg=read(WORK/'BASELINE.json')
    assert cfg['version']=='R11.1' and cfg['development_base']['version']=='R12.4'
    for row in [cfg,cfg['development_base']]:
        p=WORK.parent/row['image_path']
        assert p.stat().st_size==row['size_bytes'] and fw.digest(p.read_bytes())==row['sha256']
    prev=BUILDS/'sleep-keys-r12-5-20261215'
    m=read(prev/'manifest.json')
    assert m['base_sha256']==row['sha256'] and m['version']=='R12.5'
    assert fw.digest((prev/m['image_filename']).read_bytes())==m['output_sha256']
    info=read(BASE/'manifest.json')
    assert info['base_sha256']==m['output_sha256'] and info['version']=='R12.6'
    assert PIN in (WORK/'DEVICE-STATUS.md').read_text(encoding='utf8')
    image=(BASE/info['image_filename']).read_bytes()
    assert fw.digest(image)==PIN==info['output_sha256']
    assert len(image)==info['size'] and md5(image)==image[-32:]
    return image


def contents(image):
    volume=fw.Fat16(memoryview(image)[fw.VOLUME:-32])
    entries=volume.files()
    def get(name):
        return volume.read(*entries[name][1:])
    return volume,entries,get


def modules(get,save=False):
    updates={}
    for v in EXPECTED:
        key=v+'/BASE.RKW'
        src=get(key)
        assert src==(PREVIOUS/(v+'.rkw')).read_bytes()
        new,edits=patch(src,v)
        m=read(BASE/(v+'.json'))
        assert m['output_sha256']==fw.digest(src)
        m.update(base_sha256=fw.digest(src),output_sha256=fw.digest(new),
                 version='R12.7',release_edits=edits)
        sleep=get(v+'/SLEEP.BIN')
        assert fw.digest(sleep)==m['module']['sha256']
        if save:
            write(HERE/(v+'.json'),m)
            (HERE/(v+'.rkw')).write_bytes(new)
            (HERE/(v+'-SLEEP.BIN')).write_bytes(sleep)
        assert new==(HERE/(v+'.rkw')).read_bytes() and m==read(HERE/(v+'.json'))
        assert sleep==(HERE/(v+'-SLEEP.BIN')).read_bytes()
        updates[key]=new
    return updates


def assemble():
    image=base()
    volume,entries,get=contents(image)
    updates=modules(get)
    original=get(stamp.PATH)
    bitmap=bytearray(original)
    mark=stamp.apply(bitmap)
    updates[stamp.PATH]=bitmap
    for path,b in updates.items():
        assert len(b)==entries[path][2]
        volume.write(entries[path],b)
    assert volume.files()==entries
    before=memoryview(image)[fw.VOLUME:-32]
    cursor=0
    for lo,hi in sorted(volume.allowed):
        assert cursor<=lo<hi and before[cursor:lo]==volume.data[cursor:lo]
        cursor=hi
    assert before[cursor:]==volume.data[cursor:]
    result=bytearray(image)
    result[fw.VOLUME:-32]=volume.data
    result[-32:]=md5(result)
    assert len(result)==len(image) and result[:fw.VOLUME]==image[:fw.VOLUME]
    newvol,files,reopen=contents(result)
    assert entries==files
    for path,(_,chain,n) in entries.items():
        value=reopen(path)
        if path in updates:
            assert value==updates[path]
        else:
            assert value==b''.join(before[volume.offset(i):volume.offset(i)+4096] for i in chain)[:n]
    info=dict(version='R12.7',base_version='R12.6',base_sha256=PIN,hardware_tested=False,
              base_image=read(BASE/'manifest.json')['image_filename'],primary_version_unchanged='R11.1',
              image_filename=fw.image_filename(NAME),output_sha256=fw.digest(result),size=len(result),
              software_version=stamp.VERSION,version_stamp=mark,library_entry='Библиотека',
              changed_files=list(updates),unchanged_files=len(files)-len(updates),added_files=[],
              boot_prefix_unchanged=True,filesystem_layout_unchanged=True,sleep_modules_unchanged=True,
              files={p:dict(sha256=fw.digest(b),size=len(b)) for p,b in updates.items()},
              changes=['Remove duplicate Exit from Information','Show used and total storage in decimal GB in Russian'])
    return result,info


def package():
    assert not OUT.exists(),'Refusing to overwrite an existing build'
    result,info=assemble()
    hashes={v:info['files'][v+'/BASE.RKW']['sha256'] for v in EXPECTED}
    checks=read(HERE/'checks.json')
    assert checks['passed'] and checks['files']==hashes
    assert checks['bitmap']==info['files'][stamp.PATH]['sha256']
    for filename,h in checks['sources'].items():
        assert h==fw.digest((HERE/filename).read_bytes())
    info['verification']=checks
    payload=['README.md','BUILD.md','SYSTEM.json','SYSTEM00.json','checks.json',
             'preview.png','checks.log']
    assert all((HERE/p).is_file() for p in payload)
    OUT.mkdir()
    path=OUT/info['image_filename']
    path.write_bytes(result)
    assert path.read_bytes()==result and md5(result)==result[-32:]
    (OUT/'SHA256SUMS.txt').write_text(info['output_sha256']+'  '+path.name+'\n',encoding='ascii')
    write(OUT/'manifest.json',info)
    write(HERE/'artifacts.json',info)
    (OUT/'source').mkdir()
    for p in HERE.glob('*.py'):
        shutil.copy2(p,OUT/'source'/p.name)
    for p in payload:
        shutil.copy2(HERE/p,OUT/p)
    write(OUT/'artifact-hashes.json',{p.relative_to(OUT).as_posix():fw.digest(p.read_bytes())
                                    for p in OUT.rglob('*') if p.is_file()})
    print(path,info['output_sha256'])


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Checks must be enabled')
    if sys.argv[1:]==['prepare']:
        _,_,get=contents(base())
        for path,b in modules(get,save=True).items():
            print(path,fw.digest(b))
    elif sys.argv[1:]==['package']:
        package()
    else:
        raise SystemExit('Use prepare or package')
