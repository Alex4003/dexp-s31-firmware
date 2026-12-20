"""Replay the released ARM tests with R12.8 bytes and the R12.7 parent."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

from native_sleep import HERE, BIAS, fw

OLD = HERE.parent/'dexp-library-r12-6'
PREV = HERE.parent/'dexp-library-r12-7'
JOBS = dict(render='RenderTests', battery='BatteryTests', poweroff='PoweroffTests',
            picker='Tests', catalog='CatalogTests', sleep_policy='FinalSleepTests',
            adaptive='AdaptiveFirmware', mono='MonoTests', reading='ReadingTests',
            fonts='FontTests', r10='R10Tests', paratype='ParatypeTests',
            navigation='NavigationTests', r10_1='FixTests', redraw='RedrawTests',
            catalog_stress='StressTests', regression=None, retry='Retry', wake_keys='WakeKeys',
            search_power='SearchPowerTests', continuous='ListTests', backend='BackendTests',
            persistence='SaveTests', telemetry='Diagnostics', poweroff_menu='MenuTests',
            info_screen='InfoScreen', storage='Quantities', isolation='Isolation')


def signature(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def inputs():
    return {p.name:signature(p) for v in fw.VARIANTS for p in
            (HERE/(v+'.rkw'),HERE/(v+'-SLEEP.BIN'),HERE/(v+'.json'))}


def fixed_ranges(v):
    # Explicit bounds independent of the patch manifest.
    entry, pool = {'SYSTEM':(0x6020bf24,0x600ebc20),
                   'SYSTEM00':(0x6020c168,0x600ebcc8)}[v]
    return [(entry+0x9c,entry+0x13c),(entry+0x248,entry+0x2b0),(pool,pool+32)]


def exact_changes(self):
    for v in fw.VARIANTS:
        original = (PREV/(v+'.rkw')).read_bytes()
        final = (HERE/(v+'.rkw')).read_bytes()
        self.assertEqual(len(original),len(final))
        meta = json.loads((HERE/(v+'.json')).read_text(encoding='utf8'))
        self.assertEqual(meta['base_sha256'],fw.digest(original))
        self.assertEqual(meta['output_sha256'],fw.digest(final))
        spans = fixed_ranges(v) + [(BIAS+len(final)-8,BIAS+len(final)-4),
                                  (BIAS+len(final)-4,BIAS+len(final))]
        replay = bytearray(original)
        self.assertEqual(len(spans),len(meta['release_edits']))
        for (start,end),e in zip(spans,meta['release_edits']):
            i,j = start-BIAS,end-BIAS
            self.assertEqual(int(e['addr'],16),start)
            self.assertEqual(int(e['file_offset'],16),i)
            self.assertEqual(original[i:j].hex(),e['before'])
            self.assertEqual(final[i:j].hex(),e['bytes'])
            replay[i:j]=bytes.fromhex(e['bytes'])
        self.assertTrue(replay==final and fw.check_crc(final))
        self.assertTrue(all(any(a<=x['address'] and x['address']+x['size']<=b
                                for a,b in meta['new_reserves']) for x in meta['new_allocations']))


def exercise(name):
    # Import the shared harness only after loading this release's native_sleep.
    sys.path[1:1]=[str(PREV), str(OLD)]
    if name=='regression':
        import regression
        assert regression.HERE==HERE
        regression.main()
        return
    test = importlib.import_module('test_'+name)
    test.HERE = HERE
    case = getattr(test,JOBS[name])
    if hasattr(test,'PROVISIONAL'):
        assert not test.PROVISIONAL
    if 'base_harness' in sys.modules:
        assert sys.modules['base_harness'].HERE==HERE
    if name=='picker':
        # R12.6 compared to R12.5. Use the same binary accounting on R12.7→8.
        case.test_exact_binary_changes=exact_changes
    if name=='isolation':
        case.test_limit_to_explicit_spans_and_crc=exact_changes
    if name=='sleep_policy':
        old_ranges = test.extra_ranges
        def extra_ranges(shift):
            yield from old_ranges(shift)
            v = 'SYSTEM00' if shift else 'SYSTEM'
            prev = json.loads((PREV/(v+'.json')).read_text(encoding='utf8'))
            for change in prev['release_edits']:
                if change['reason']=='RKW CRC':
                    continue
                addr=int(change['addr'],16)
                assert 0x60022950<=addr<0x6002ae80
                yield addr,addr+len(change['bytes'])//2
            yield from fixed_ranges(v)
        test.extra_ranges=extra_ranges
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(case)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    assert result.testsRun and result.wasSuccessful() and not result.skipped
    if name=='adaptive':
        (HERE/'clock.json').write_text(json.dumps(test.REPORT,indent=2)+'\n',encoding='utf8')


def run(name):
    original=inputs()
    path=HERE/(name+'-tests.log')
    with path.open('wb') as f:
        r=subprocess.run([sys.executable,'-B','-X','utf8',__file__,'--job',name],
                         stdout=f,stderr=subprocess.STDOUT)
    assert original==inputs()
    src=(PREV if name in ('info_screen','storage') else OLD)/(
        'regression.py' if name=='regression' else 'test_'+name+'.py')
    log=path.read_text(encoding='utf8')
    count=sum(' ... ok' in ln for ln in log.splitlines())
    if name!='regression' and not r.returncode:
        import re
        count=int(re.search(r'Ran (\d+) test',log)[1])
    status=dict(passed=r.returncode==0, inputs=original, methods=count,
                source=signature(src), runner=signature(Path(__file__)), log=signature(path))
    print(name, r.returncode, count, flush=True)
    return name,status


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    if sys.argv[1:2]==['--job']:
        exercise(sys.argv[2])
    else:
        path=HERE/'regress.json'
        jobs=sys.argv[1:] or list(JOBS)
        assert set(jobs)<=JOBS.keys()
        results=json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
        with ThreadPoolExecutor(max_workers=6) as pool:
            for name,status in pool.map(run,jobs):
                results[name]=status
                path.write_text(json.dumps(results,indent=2)+'\n',encoding='utf8')
        assert all(results[n]['passed'] for n in jobs)
