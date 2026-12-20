"""Build the sleep/key test release directly from the owner-tested R12.4 IMG."""
import hashlib, json, shutil, struct, sys
from native_sleep import HERE, EDITOR, BASE_DIR, BASE_HASH, NAME, fw, BIAS
import search_power, sleep_retry, wake_power, version_stamp

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")

def md5(data):
    return hashlib.md5(memoryview(data)[:-32]).hexdigest().encode("ascii")

def base():
    cfg=read(HERE.parent/'BASELINE.json')
    dev=cfg['development_base']
    primary=HERE.parents[1]/cfg['image_path']
    assert cfg['version']=='R11.1' and fw.digest(primary.read_bytes())==cfg['sha256']
    info=read(BASE_DIR/'manifest.json')
    assert dev['version']==info['version']=='R12.4'
    path=BASE_DIR/info['image_filename']
    assert path==HERE.parents[1]/dev['image_path']
    image=path.read_bytes()
    assert fw.digest(image)==dev['sha256']==info['output_sha256']==BASE_HASH
    assert len(image)==dev['size_bytes'] and image[-32:]==md5(image)
    volume=fw.Fat16(memoryview(image)[fw.VOLUME:-32])
    return image, volume, volume.files()

def overlay(old, v):
    meta=read(BASE_DIR/(v+'.json'))
    assert fw.check_crc(old) and fw.digest(old)==meta['output_sha256']
    b=bytearray(old)
    retry=sleep_retry.apply(b,v)
    search=search_power.apply(b,v)
    wake=wake_power.apply(b,v)
    struct.pack_into('<I',b,len(b)-8,fw.crc(b[0x41ac:-8]))
    struct.pack_into('<I',b,len(b)-4,fw.crc(b[:-4]))
    assert fw.check_crc(b)
    items=retry['items']+wake['items']
    def item(off,desc):
        return dict(file_offset=hex(off),reason=desc,before=old[off:off+4].hex(),bytes=b[off:off+4].hex())
    items+=[item(search['site']-BIAS,'Search PMU release'),item(len(b)-8,'body CRC'),item(len(b)-4,'file CRC')]
    check=bytearray(old)
    end=0
    for part in sorted(items,key=lambda i:int(i['file_offset'],16)):
        offset=int(part['file_offset'],16)
        assert offset>=end
        raw=bytes.fromhex(part['bytes'])
        end=offset+len(raw)
        assert check[offset:end].hex()==part['before']
        check[offset:end]=raw
    assert check==b
    for addr,code in sleep_retry.V2.items():
        off=addr-BIAS-(16 if v=='SYSTEM00' else 0)
        assert b[off:off+len(code)//2].hex()==code
    meta.update(base_sha256=fw.digest(old), output_sha256=fw.digest(b),version='R12.5',
                release_edits=items,search_power=search, sleep_retry=retry, wake_power=wake)
    return bytes(b),meta

def prepare():
    _,vol,entries=base()
    for v in fw.VARIANTS:
        old=vol.read(*entries[v+'/BASE.RKW'][1:])
        b,m=overlay(old,v)
        mod=vol.read(*entries[v+'/SLEEP.BIN'][1:])
        assert fw.digest(mod)==m['module']['sha256']
        (HERE/(v+'-SLEEP.BIN')).write_bytes(mod)
        write(HERE/(v+'.json'),m)
        (HERE/(v+'.rkw')).write_bytes(b)
        print(v,fw.digest(b),flush=True)

def assemble():
    image,vol,entries=base()
    updates={}
    for v in fw.VARIANTS:
        path=v+'/BASE.RKW'
        reference=vol.read(*entries[path][1:])
        b,m=overlay(reference,v)
        assert b==(HERE/(v+'.rkw')).read_bytes()
        assert m==read(HERE/(v+'.json'))
        mod=vol.read(*entries[v+'/SLEEP.BIN'][1:])
        assert fw.digest(mod)==m['module']['sha256']
        assert mod==(HERE/(v+'-SLEEP.BIN')).read_bytes()
        updates[path]=b
    bmp=bytearray(vol.read(*entries[version_stamp.PATH][1:]))
    stamp=version_stamp.apply(bmp)
    updates[version_stamp.PATH]=bmp
    before=memoryview(image)[fw.VOLUME:-32]
    # All three files retain the same cluster chains and file sizes.
    for path,b in updates.items():
        assert len(b)==entries[path][2]
        vol.write(entries[path],b)
    assert vol.files()==entries
    cursor=0
    for start,end in sorted(vol.allowed):
        assert cursor<=start<end
        assert before[cursor:start]==vol.data[cursor:start]
        cursor=end
    assert before[cursor:]==vol.data[cursor:]
    result=bytearray(image)
    result[fw.VOLUME:-32]=vol.data
    result[-32:]=md5(result)
    assert len(result)==len(image) and result[:fw.VOLUME]==image[:fw.VOLUME]
    del vol
    # Re-open the finished byte stream. Check every file, including padding
    # outside the marked areas above, and pin the version resource.
    checked=fw.Fat16(memoryview(result)[fw.VOLUME:-32])
    assert checked.files()==entries
    for path,(_,chain,size) in entries.items():
        installed=checked.read(chain,size)
        if path in updates:
            assert installed==updates[path],path
        else:
            assert installed==b''.join(before[checked.offset(c):checked.offset(c)+4096] for c in chain)[:size],path
    name=fw.image_filename(NAME)
    summary=dict(image_filename=name,output_sha256=fw.digest(result),size=len(result),
        version='R12.5',base_version='R12.4',base_image=read(BASE_DIR/'manifest.json')['image_filename'],
        base_sha256=BASE_HASH,base_hardware_tested=True,hardware_tested=False,primary_version_unchanged='R11.1',
        library_entry='Библиотека',software_version=version_stamp.VERSION,version_stamp=stamp,
        boot_prefix_unchanged=True,filesystem_layout_unchanged=True,added_files=[],
        changed_files=list(updates),unchanged_files=len(entries)-len(updates),
        files={p:dict(sha256=fw.digest(b),size=len(b)) for p,b in updates.items()},
        sleep_modules_unchanged=True,sleep_v2_instructions_identical_to_base=True,
        changes=['BookSearch releases PMU 32','Retry native STOP after temporary veto with wallpaper',
                 'One early scan after idle without wallpaper','RAM diagnostics under software version'])
    return result,summary

def verification(summary):
    from verify_all import JOBS
    suite=read(HERE/'suite-results.json')
    assert [r['name'] for r in suite]==[name for name,_ in JOBS]
    assert all(r['exit_code']==0 for r in suite)
    h={v:summary['files'][v+'/BASE.RKW']['sha256'] for v in fw.VARIANTS}
    checks={}
    regress=read(HERE/'regressions.json')
    for name,_ in JOBS:
        if name=='regression':
            assert all(regress[v]['base_sha256']==h[v] and regress[v]['arm_cases']==1074 for v in h)
            continue
        assert (HERE/(name+'-tests.log')).read_text(encoding='utf-8').rstrip().endswith('OK'),name
        check=read(HERE/(name+'-verification.json'))
        assert check.get('passed',True) and check['methods']>0,name
        if name=='version':
            assert check['bmp_sha256']==summary['files'][version_stamp.PATH]['sha256']
            assert check['version_stamp']==summary['version_stamp']
        elif name=='sleep':
            assert {v:check['files'][v]['after'] for v in h}==h
        elif name=='wake-keys':
            assert {v:check['variants'][v]['after_sha256'] for v in h}==h
        else:
            assert check['files']==h,name
        checks[name]=check
    for name in ('render','mono'):
        assert all(checks[name]['modules'][v]==fw.digest((HERE/(v+'-SLEEP.BIN')).read_bytes()) for v in h)
    for name,n in {'sleep':14,'search-power':7,'retry':7,'wake-keys':7,'telemetry':4,'version':3,
                   'continuous':7,'navigation':14,'picker':14,'render':15,'mono':7}.items():
        assert checks[name]['methods']==n,name
    assert checks['mono']['legacy_mono_corruption_reproduced'] and checks['navigation']['r12_stuck_cursor_reproduced']
    summary.update(suite=suite,verification=checks,
        arm_test_methods=sum(c['methods'] for n,c in checks.items() if n!='version'),
        bitmap_test_methods=checks['version']['methods'],
        legacy_layout_regression_cases=sum(r['arm_cases'] for r in regress.values()))

def package():
    import subprocess
    out=EDITOR/'builds'/NAME
    assert not out.exists(),'Preserve existing builds'
    result,summary=assemble()
    verification(summary)
    for file in ('README.md','BUILD.md'):
        assert (HERE/file).is_file()
    out.mkdir()
    img=out/summary['image_filename']
    img.write_bytes(result)
    assert img.read_bytes()==result and md5(result)==result[-32:]
    subprocess.run([sys.executable,'-B','-X','utf8',str(HERE/'test_version.py'),
                    '--image',str(img),'--report',str(HERE/'version-verification.json')],check=True)
    verification(summary)
    assert summary['verification']['version']['packaged_image_checked']
    write(out/'manifest.json',summary)
    write(HERE/'artifacts.json',summary)
    (out/'SHA256SUMS.txt').write_text(summary['output_sha256']+'  '+img.name+'\n',encoding='ascii')
    source=out/'source'
    source.mkdir()
    for path in HERE.glob('*.py'):
        shutil.copy2(path,source/path.name)
    for file in ('catalog.c','fb2-schema-codes.txt'):
        shutil.copy2(HERE/file,source/file)
    for file in ('README.md','BUILD.md','SYSTEM.json','SYSTEM00.json','suite-results.json',
                 'regressions.json','preview-version.png','autowallpaper-reproduction.json'):
        shutil.copy2(HERE/file,out/file)
    for pattern in ('*-tests.log','*-verification.json'):
        for file in HERE.glob(pattern):
            shutil.copy2(file,out/file.name)
    hashes={p.relative_to(out).as_posix():fw.digest(p.read_bytes()) for p in out.rglob('*') if p.is_file()}
    assert hashes[img.name]==summary['output_sha256']
    write(out/'artifact-hashes.json',hashes)
    print({k:summary[k] for k in ('image_filename','output_sha256','size','unchanged_files',
          'arm_test_methods','bitmap_test_methods','legacy_layout_regression_cases')})


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError("Run with verification enabled")
    if sys.argv[1:]==['prepare']:
        prepare()
    elif sys.argv[1:]==['package']:
        package()
    else:
        raise SystemExit('build.py prepare | package')
