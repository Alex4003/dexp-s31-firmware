"""Verify the read-only speed study against original images and trace files."""
import hashlib, json
from pathlib import Path
from governor import fw, WORK, HERE, RELEASES, modules

def read(name):
    return json.loads((HERE/name).read_text('utf8'))

def digest(path):
    with path.open('rb') as src:
        return hashlib.file_digest(src,'sha256').hexdigest()

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions must be enabled')
    gov=read('governor.json')['runs']
    menu=read('menu.json')['runs']
    turn=read('display/turn.json')
    refresh=read('display/refresh.json')
    group=read('library/grouping.json')['variants']
    meta=read('library/metadata.json')['variants']
    search=read('library/search_probe.json')['variants']
    reader=read('reader/bench.json')['files']
    baseline=json.loads((WORK/'BASELINE.json').read_text('utf8'))
    sums={}
    for rev,(folder,build) in RELEASES.items():
        path=WORK/'menu-editor'/'builds'/build
        m=json.loads((path/'manifest.json').read_text('utf8'))
        img=path/m['image_filename']
        h=digest(img)
        assert h==m['output_sha256']
        if rev=='R11.1':assert h==baseline['sha256']
        if rev=='R12.4':assert h==baseline['development_base']['sha256']
        if rev in ('R12.4','R12.5'):
            fat=fw.Fat16(memoryview(img.read_bytes())[fw.VOLUME:-32])
            entries=fat.files()
            for v in fw.VARIANTS:
                for name,suffix in [('BASE.RKW','.rkw'),('SLEEP.BIN','-SLEEP.BIN')]:
                    blob=fat.read(*entries[v+'/'+name][1:])
                    assert blob==(WORK/folder/(v+suffix)).read_bytes()
                    if suffix=='-SLEEP.BIN':
                        assert fw.digest(blob)==meta[v]['module_sha256']==group[v]['module_sha256']
            del fat
        sums[rev]=h
        print(rev,h)
    for v in fw.VARIANTS:
        for name,src in modules(v):
            ident=name+'/'+v
            record=gov[ident]
            assert fw.digest(src)==record['sha256']
            assert record['scenario']['first_down']==[[32,24],[34,24]]
            if name not in ('R12.4','R12.5'):continue
            assert record['prototype']['first_down']==[[32,450],[34,450]]
            assert ['SCU_STOP_requested',24] in record['prototype']['next_idle']
            assert record['sha256']==menu[ident]['sha256']==turn['files'][ident]['input_sha256']==refresh['files'][ident]['sha256']
            for mode,expected in [('released',24),('prototype',450)]:
                for i,event in enumerate(menu[ident][mode]['actions'],1):
                    assert ['invalidate',expected,i] in event['trace']
                for direction in ['next','previous']:
                    trace=turn['traces'][mode][direction]
                    assert [x[1] for x in trace if x[0]=='decoder']==[450]
                    assert [x[1] for x in trace if x[0]=='copy']==[450,450]
        assert reader[v]['module_sha256']==gov['R12.5/'+v]['sha256']
        assert reader[v]['matched_output_pairs']==348
        assert search[v]['calls']['book_info']==128
        for data,field in [(group[v],'rows_sha256'),(meta[v],'result_sha256')]:
            for key,base in data['base'].items():
                assert base[field]==data['experiment'][key][field]
    policy=refresh['policies']['BookReader']
    assert [policy[str(k)]['mode0_count'] for k in (1,3,5)]==[30,10,6]
    results=dict(verified_images=sums,governor_inputs=len(gov),menu_inputs=len(menu),
                 traces={f.relative_to(HERE).as_posix():digest(f) for f in HERE.rglob('*.json')
                         if f.name!='checks.json'})
    (HERE/'checks.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf8')
    print('PASS: image digests, test module identity, scenario results and output matches')
