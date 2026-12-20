"""Reproduce the performance image from the released R12.7, keeping FAT chains."""
import hashlib
import json
import shutil
import struct
import sys
from native_sleep import HERE, EDITOR, BASE_DIR, BASE_HASH, NAME, fw, BIAS
from compile_ui import sources, PREV, fnv
import version_stamp as stamp

WORK = HERE.parent
OUT = EDITOR/'builds'/NAME
BUILDS = OUT.parent
VARIANTS = ('SYSTEM','SYSTEM00')


def read(p):
    return json.loads(p.read_text(encoding='utf8'))


def write(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf8')


def md5(b):
    return hashlib.md5(memoryview(b)[:-32]).hexdigest().encode('ascii')


def base():
    cfg = read(WORK/'BASELINE.json')
    assert cfg['version']=='R11.1' and cfg['development_base']['version']=='R12.4'
    for row in (cfg, cfg['development_base']):
        p = WORK.parent/row['image_path']
        assert p.stat().st_size==row['size_bytes'] and fw.digest(p.read_bytes())==row['sha256']
    parent = row['sha256']
    for path, version in [(BUILDS/'sleep-keys-r12-5-20261215','R12.5'),
                          (BUILDS/'adaptive-wake-r12-6-20261216','R12.6'),
                          (BASE_DIR,'R12.7')]:
        info = read(path/'manifest.json')
        assert info['base_sha256']==parent and info['version']==version
        image = (path/info['image_filename']).read_bytes()
        parent = fw.digest(image)
        assert parent==info['output_sha256'] and len(image)==info['size'] and md5(image)==image[-32:]
    assert parent==BASE_HASH and parent in (WORK/'DEVICE-STATUS.md').read_text(encoding='utf8')
    return image


def contents(image):
    vol = fw.Fat16(memoryview(image)[fw.VOLUME:-32])
    files = vol.files()
    def get(name):
        return vol.read(*files[name][1:])
    return vol, files, get


def module_table(m):
    return struct.pack('<8I',m['size'],m['size'],2166136261,m['size'],16777619,
                       m['fnv'],m['relocation_offset'],len(m['relocations']))


def patch(raw, v, meta, ui, with_glyph=True):
    assert fw.digest(raw)==meta['output_sha256'] and fw.check_crc(raw)
    if with_glyph:
        import glyph
        result, edits = glyph.patch(raw,v)
        assert edits and len(result)==len(raw)
    else:
        result, edits = raw, []
    out = bytearray(result)
    def put(addr, blob, reason):
        offset = addr-BIAS
        before = raw[offset:offset+len(blob)]
        assert len(before)==len(blob) and out[offset:offset+len(blob)]==before
        out[offset:offset+len(blob)] = blob
        edits.append(dict(addr=hex(addr),file_offset=hex(offset),before=before.hex(),
                          bytes=blob.hex(),reason=reason))
    loader, = [x for x in meta['allocations'] if x['name']=='screens explicit load fragment 0']
    at = loader['address']+240
    expected = module_table(meta['module'])
    assert loader['size']==272 and raw.count(expected)==1 and raw[at-BIAS:at-BIAS+32]==expected
    put(at,module_table(ui),'Update UI loader length, FNV and relocation table')
    for offset, start in [(len(out)-8,0x41ac),(len(out)-4,0)]:
        put(BIAS+offset,struct.pack('<I',fw.crc(out[start:offset])),'RKW CRC')
    replay = bytearray(raw)
    for e in edits:
        a = int(e['file_offset'],16)
        b = a+len(e['bytes'])//2
        assert int(e['addr'],16)==BIAS+a and 0<=a<b<=len(raw)
        assert replay[a:b].hex()==e['before']==raw[a:b].hex()
        replay[a:b] = bytes.fromhex(e['bytes'])
    assert replay==out and fw.check_crc(out)
    return bytes(out), edits


def modules(get, save=False, with_glyph=True):
    assert sources()==read(HERE/'compiled.json')
    changes = {}
    for v in VARIANTS:
        key, mk = v+'/BASE.RKW', v+'/SLEEP.BIN'
        raw, old = get(key), get(mk)
        assert raw==(PREV/(v+'.rkw')).read_bytes() and old==(PREV/(v+'-SLEEP.BIN')).read_bytes()
        m = read(BASE_DIR/(v+'.json'))
        assert m['module']['sha256']==fw.digest(old)
        ui = read(HERE/(v+'-ui.json'))
        data = (HERE/(v+'-SLEEP.BIN')).read_bytes()
        assert ui['size']==len(data) and ui['fnv']==fnv(data) and ui['sha256']==fw.digest(data)
        assert ui['bridges']==m['module']['bridges'] and ui['api']==m['api']
        assert ui['exports']['paint_choice']==m['module']['exports']['paint_choice']
        assert struct.unpack_from('<8I',data)==(0x32504c53,1+VARIANTS.index(v),len(data),
            ui['relocation_offset'],len(ui['relocations']),ui['exports']['open_picker'],1,0)
        assert data[ui['relocation_offset']:]==struct.pack('<%dI'%len(ui['relocations']),*ui['relocations'])
        new, edits = patch(raw,v,m,ui,with_glyph)
        m.update(base_sha256=fw.digest(raw),output_sha256=fw.digest(new),module=ui,
                 version='R12.8' if with_glyph else 'catalog-stage',release_edits=edits)
        if save:
            write(HERE/(v+'.json'),m)
            (HERE/(v+'.rkw')).write_bytes(new)
        assert m==read(HERE/(v+'.json')) and new==(HERE/(v+'.rkw')).read_bytes()
        changes.update({key:new,mk:data})
    return changes


def check_volume(source, result, changes):
    assert len(result)==len(source) and result[:fw.VOLUME]==source[:fw.VOLUME]
    assert result[-32:]==md5(result)
    vol, before, previous = contents(source)
    dest, after, reopen = contents(result)
    assert before.keys()==after.keys()
    assert dest.block==vol.block==4096
    for path,entry in after.items():
        assert entry[:2]==before[path][:2],path
        if path in changes:
            assert reopen(path)==changes[path] and previous(path)!=changes[path],path
        else:
            assert entry==before[path] and reopen(path)==previous(path),path
    # The only directory changes allowed are the two length words.
    original = memoryview(source)[fw.VOLUME:-32]
    updated = memoryview(result)[fw.VOLUME:-32]
    ranges = []
    for name,payload in changes.items():
        at,chain,size = before[name]
        if size!=len(payload):
            assert name.endswith('/SLEEP.BIN')
            ranges.append((at+28,at+32))
        for i,sector in enumerate(chain):
            pos=vol.offset(sector)
            ranges.append((pos,pos+min(4096,len(payload)-4096*i)))
    cursor=0
    for start,end in sorted(ranges):
        assert cursor<=start<end and original[cursor:start]==updated[cursor:start]
        cursor=end
    assert original[cursor:]==updated[cursor:]
    return len(after)-len(changes)


def assemble():
    source = base()
    volume, files, get = contents(source)
    changes = modules(get)
    panel = bytearray(get(stamp.PATH))
    mark = stamp.apply(panel)
    changes[stamp.PATH] = panel
    for name,data in changes.items():
        assert (len(data)+4095)//4096==len(files[name][1])
        volume.write(files[name],data)
    updated = bytearray(source)
    updated[fw.VOLUME:-32] = volume.data
    updated[-32:] = md5(updated)
    del volume, get
    unchanged=check_volume(source,updated,changes)
    info=dict(version='R12.8',base_version='R12.7',base_sha256=BASE_HASH,hardware_tested=False,
              base_image=read(BASE_DIR/'manifest.json')['image_filename'],primary_version_unchanged='R11.1',
              image_filename=fw.image_filename(NAME),output_sha256=fw.digest(updated),size=len(updated),
              software_version=stamp.VERSION,version_stamp=mark,library_entry='Библиотека',
              changed_files=list(changes),unchanged_files=unchanged,added_files=[],
              boot_prefix_unchanged=True,filesystem_layout_unchanged=True,sleep_modules_unchanged=False,
              sleep_policy_unchanged=True,frequency_policy_unchanged=True,
              files={p:dict(sha256=fw.digest(b),size=len(b)) for p,b in changes.items()},
              changes=['Cache repeated author/genre rows before sorting',
                       'Read FB2 metadata in two stages (4 KiB, then up to 128 KiB)',
                       'Use an in-place 8-bit black text compositor in CRengine'])
    return updated,info


def package():
    assert not OUT.exists(), 'Refusing to overwrite an existing build'
    result, info = assemble()
    from verify import checks
    report=checks(info)
    assert report==read(HERE/'checks.json')
    info['verification']=report
    payload=['README.md','BUILD.md','SYSTEM.json','SYSTEM00.json','compiled.json',
             'checks.json','regress.json','regressions.json','clock.json',
             'glyph-verification.json','fast-catalog-verification.json','preview.png',
             'profile.json','fb2-schema-codes.txt']
    assert all((HERE/p).is_file() for p in payload)
    OUT.mkdir()
    path=OUT/info['image_filename']
    with path.open('xb') as f:
        f.write(result)
    saved=path.read_bytes()
    assert saved==result and fw.digest(saved)==info['output_sha256'] and md5(saved)==saved[-32:]
    _,_,get=contents(saved)
    for name,m in info['files'].items():
        blob=get(name)
        assert fw.digest(blob)==m['sha256']
        if name.endswith('.RKW'):
            assert fw.check_crc(blob)
    (OUT/'SHA256SUMS.txt').write_text(info['output_sha256']+'  '+path.name+'\n',encoding='ascii')
    write(OUT/'manifest.json',info)
    write(HERE/'artifacts.json',info)
    (OUT/'source').mkdir()
    (OUT/'logs').mkdir()
    for p in [*HERE.glob('*.py'),*HERE.glob('*.c')]:
        shutil.copy2(p,OUT/'source'/p.name)
    for p in HERE.glob('*-tests.log'):
        shutil.copy2(p,OUT/'logs'/p.name)
    for p in payload:
        shutil.copy2(HERE/p,OUT/p)
    write(OUT/'artifact-hashes.json',{p.relative_to(OUT).as_posix():fw.digest(p.read_bytes())
                                    for p in OUT.rglob('*') if p.is_file()})
    print(path,info['output_sha256'])


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Run with assertions enabled')
    if sys.argv[1:] in (['prepare'],['catalog-stage']):
        _,_,get = contents(base())
        for path, data in modules(get,True,sys.argv[1]=='prepare').items():
            print(path,fw.digest(data))
    elif sys.argv[1:]==['package']:
        package()
    else:
        raise SystemExit('Use prepare or package')
