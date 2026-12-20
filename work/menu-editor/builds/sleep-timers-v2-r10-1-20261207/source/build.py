"""Prepare, test, then package the timer patch on an immutable published IMG."""
import argparse, hashlib, json, shutil, struct
from inspect_firmware import HERE, ROOT, fw, locate, disassemble, STOCK, target
from patch_sleep import plan_for, apply

BASES={
    'r9-7':('paratype-preview-r9-7-20261207','ddc3897434aa1b247766c2fb976ef5ecf5833feb93024c23f3904ed6f00a7670'),
    'r10':('customization-r10-20261207','94cbbc481186fb67642c8d633946c8bec0938faf024843221b5c0ad430a88e65'),
    'r10-1':('config-header-r10-1-20261207','2eb49c7d7ef6b003a18b183b5e10e6ae831ad4211e2c6b0db0c4c91f2f26ebd3'),
}
BUILDS=ROOT/'work/menu-editor/builds'


def input_image(base):
    name,sha=BASES[base];folder=BUILDS/name
    manifest=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
    path=folder/manifest['image_filename'];image=path.read_bytes()
    assert fw.digest(image)==manifest['output_sha256']==sha,'Unexpected base IMG'
    assert image[-32:]==hashlib.md5(image[:-32]).hexdigest().encode('ascii')
    return path,image


def reference_check(raw,variant):
    stock=(STOCK/variant/'BASE.RKW').read_bytes();s=locate(raw)['shift']
    assert s==locate(stock)['shift']
    a,b=0x60048c28+s-fw.BIAS,0x60049184+s-fw.BIAS
    assert raw[a:b]==stock[a:b], 'The published IdleDetect differs from the analyzed original'
    # No incoming direct branch / address literal to the overwritten dead log body.
    first,last=0x60049018+s,0x60049048+s
    references=[]
    for off in range(0x41ac,len(raw)-8,4):
        word=struct.unpack_from('<I',raw,off)[0];src=off+fw.BIAS
        if word&0x0e000000==0x0a000000:
            dest=target(raw,src)
            if first<=dest<last and not first<=src<0x600490c0+s:
                references.append({'source':hex(src),'target':hex(dest),'type':'branch'})
        if first<=word<last:
            references.append({'source':hex(src),'target':hex(word),'type':'literal'})
    assert not references, references
    return {'idle_detect_matches_stock':True,'incoming_references_to_reused_log_block':references}


def prepare(base):
    path,image=input_image(base);volume=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=volume.files()
    out=HERE/base;out.mkdir(exist_ok=True)
    metadata={}
    for variant in fw.VARIANTS:
        _,chain,size=entries[variant+'/BASE.RKW'];raw=volume.read(chain,size)
        metadata[variant]=reference_check(raw,variant)
        plan=plan_for(raw,variant);patched=apply(raw,plan)
        (out/(variant+'-input.rkw')).write_bytes(raw)
        (out/(variant+'-patched.rkw')).write_bytes(patched)
        (out/(variant+'-patch-plan.json')).write_text(json.dumps(plan,indent=2),encoding='utf-8')
        s=locate(raw)['shift']
        (out/(variant+'-patched-disassembly.txt')).write_text(disassemble(patched,0x60048de4+s,0x6004913c+s),encoding='utf-8')
        metadata[variant].update({'before_sha256':fw.digest(raw),'after_sha256':fw.digest(patched),'size':len(patched)})
    (out/'preparation.json').write_text(json.dumps({'base':str(path),'base_sha256':fw.digest(image),'files':metadata},indent=2),encoding='utf-8')
    print('Prepared',base,flush=True)


def package(base):
    work=HERE/base;verified=json.loads((work/'sleep-verification.json').read_text())
    assert verified['passed'] and verified['methods']==14 and verified['cpu']=='ARM926EJ-S'
    assert verified['arm_invocations']==1442
    assert (work/'sleep-tests.log').read_text(encoding='utf-8').rstrip().endswith('OK')
    prep=json.loads((work/'preparation.json').read_text(encoding='utf-8'))
    path,image=input_image(base);assert fw.digest(image)==prep['base_sha256']
    before=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=before.files()
    volume=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);replacements={}
    for variant in fw.VARIANTS:
        name=variant+'/BASE.RKW';entry=entries[name];raw=before.read(entry[1],entry[2])
        plan=json.loads((work/(variant+'-patch-plan.json')).read_text())
        patched=(work/(variant+'-patched.rkw')).read_bytes()
        assert patched==apply(raw,plan) and fw.check_crc(patched)
        assert fw.digest(raw)==verified['files'][variant]['before']
        assert fw.digest(patched)==verified['files'][variant]['after']==prep['files'][variant]['after_sha256']
        volume.write(entry,patched);replacements[name]=patched
    assert set(volume.files())==set(entries)
    for name,(_,chain,size) in volume.files().items():
        assert volume.read(chain,size)==replacements.get(name,before.read(entries[name][1],entries[name][2])),name
    # Same-size payloads must leave directory, both FATs and every other byte intact.
    pos=0
    for a,b in sorted(volume.allowed):assert before.data[pos:a]==volume.data[pos:a];pos=max(pos,b)
    assert before.data[pos:]==volume.data[pos:]
    result=bytearray(image);result[fw.VOLUME:-32]=volume.data
    result[-32:]=hashlib.md5(result[:-32]).hexdigest().encode('ascii')
    assert len(result)==len(image) and result[:fw.VOLUME]==image[:fw.VOLUME]
    folder=BUILDS/('sleep-timers-v2-'+base+'-20261207');assert not folder.exists(),'Preserve existing builds'
    folder.mkdir();filename='DEXP-S31-sleep-timers-v2-'+base+'-20261207.img'
    destination=folder/filename;destination.write_bytes(result)
    final=destination.read_bytes();assert fw.digest(final)==fw.digest(result)
    assert final[-32:]==hashlib.md5(final[:-32]).hexdigest().encode('ascii')
    check=fw.Fat16(memoryview(final)[fw.VOLUME:-32]);final_entries=check.files()
    assert final_entries==entries
    for variant in fw.VARIANTS:
        name=variant+'/BASE.RKW';_,chain,n=final_entries[name]
        assert check.read(chain,n)==replacements[name] and fw.check_crc(check.read(chain,n))
    manifest={'image_filename':filename,'output_sha256':fw.digest(final),'size':len(final),
              'base_image':str(path),'base_sha256':fw.digest(image),'base_version':base,
              'patch_revision':2,'hardware_tested':False,'boot_prefix_unchanged':True,'fat_and_directory_unchanged':True,
              'changed_files':list(replacements),'unchanged_files':len(entries)-len(replacements),
              'code_patch_bytes_per_variant':60,'crc_bytes_per_variant':8,
              'sleep_verification':verified,'input_analysis':prep['files'],
              'behavior':['Active main-menu updates preserved until the sleep window exists','No repeated display deadline with an open sleep window',
                          'Native battery intervals and RTC auto poweroff preserved']}
    manifest['base_features_preserved'] = ['Configuration directory and migration', 'Header layout',
        'Sleep and poweroff wallpapers', 'Interface and reading fonts', 'External CSS'] if base=='r10-1' else []
    (folder/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    (folder/'SHA256SUMS.txt').write_text(manifest['output_sha256']+'  '+destination.name+'\n',encoding='ascii')
    for filename in ['sleep-verification.json','sleep-tests.log','SYSTEM-patch-plan.json','SYSTEM00-patch-plan.json',
                     'SYSTEM-patched-disassembly.txt','SYSTEM00-patched-disassembly.txt','preparation.json','autowallpaper-reproduction.json']:
        shutil.copy2(work/filename,folder/filename)
    for filename in ['scope.md','README.md','2026-12-07_reverse-dexp-sleep-timers-v2-report.md','survey.json','timeline.md',
                     'E-imports.md','SYSTEM-stock-disassembly.txt','SYSTEM00-stock-disassembly.txt']:
        shutil.copy2(HERE/filename,folder/filename)
    if base=='r10-1':
        shutil.copy2(HERE/'r10-1-integration.md',folder/'r10-1-integration.md')
        shutil.copy2(ROOT/'work/re/SLEEP-ANALYSIS-CORRECTIONS.md',folder/'SLEEP-ANALYSIS-CORRECTIONS.md')
        for variant in fw.VARIANTS:
            shutil.copy2(work/(variant+'-plan-dry-run.log'),folder/(variant+'-plan-dry-run.log'))
    source=folder/'source';source.mkdir()
    for filename in HERE.glob('*.py'):shutil.copy2(filename,source/filename.name)
    (folder/'artifact-hashes.json').write_text(json.dumps({str(f.relative_to(folder)):fw.digest(f.read_bytes())
        for f in folder.rglob('*') if f.is_file()},indent=2),encoding='utf-8')
    print(json.dumps({'image':str(destination),'sha256':manifest['output_sha256'],
                      'size':len(final),'unchanged_files':manifest['unchanged_files']},ensure_ascii=False),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','package']);ap.add_argument('base',choices=list(BASES));a=ap.parse_args()
    (prepare if a.stage=='prepare' else package)(a.base)
