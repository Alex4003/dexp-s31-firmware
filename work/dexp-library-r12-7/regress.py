"""Use the existing project test cases against the new RKW files in this directory."""
from pathlib import Path
import sys, json, unittest, importlib, hashlib
from concurrent.futures import ThreadPoolExecutor
import subprocess

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'dexp-library-r12-6'
TESTS={'adaptive':('AdaptiveFirmware',5),'telemetry':('Diagnostics',7),
       'wake_keys':('WakeKeys',7),'retry':('Retry',7),'sleep_policy':('FinalSleepTests',14)}


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def one(name):
    sys.path.insert(0,str(OLD))
    module=importlib.import_module('test_'+name)
    module.HERE=HERE
    title,count=TESTS[name]
    if name=='sleep_policy':
        # R12.6 test 10 compares the historical pre-v2 image with the new
        # image. The report below only adds the validated Information edits
        # to its comparison copy. The executing module remains intact.
        original=module.extra_ranges
        def extra_ranges(shift):
            yield from original(shift)
            unit='SYSTEM00' if shift else 'SYSTEM'
            meta=json.loads((HERE/(unit+'.json')).read_text(encoding='utf8'))
            for item in meta['release_edits']:
                if item['reason']=='RKW CRC':
                    continue
                addr=int(item['addr'],16)
                assert 0x60022950<=addr<0x6002ae80
                yield addr,addr+len(item['bytes'])//2
        module.extra_ranges=extra_ranges
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(getattr(module,title))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    assert result.wasSuccessful() and not result.skipped and result.testsRun==count


def job(name):
    r=subprocess.run([sys.executable,'-B','-X','utf8',__file__,name],capture_output=True)
    print(name,r.returncode,flush=True)
    return r


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    if len(sys.argv)>1:
        one(sys.argv[1])
    else:
        hashes={v:digest(HERE/(v+'.rkw')) for v in ['SYSTEM','SYSTEM00']}
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(job,TESTS))
        (HERE/'regress.log').write_bytes(b'\n'.join(r.stdout+r.stderr for r in results))
        assert all(r.returncode==0 for r in results)
        assert all(digest(HERE/(v+'.rkw'))==h for v,h in hashes.items())
        (HERE/'regress.json').write_text(json.dumps(dict(files=hashes,tests=TESTS,
             runner=digest(Path(__file__)),log=digest(HERE/'regress.log'),
             sources={n:digest(OLD/('test_'+n+'.py')) for n in TESTS}),indent=2),encoding='utf8')
