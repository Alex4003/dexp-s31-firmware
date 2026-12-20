"""Release entry point. Use the existing runner for the shared tests.

The list tests need this release's full history because R12.8 changes the
loader constants for the first time since R12.4.
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path
import regress
from native_sleep import HERE, BIAS, fw


def load(path):
    return json.loads(path.read_text(encoding='utf8'))


def test_chain(self):
    import continuous
    work=HERE.parent
    build=work/'menu-editor/builds/library-catalog-r12-3-20261214'
    for v in fw.VARIANTS:
        old=(work/'dexp-library-r12-3'/(v+'.rkw')).read_bytes()
        self.assertEqual(fw.digest(old),load(build/'manifest.json')['files'][v+'/BASE.RKW']['sha256'])
        expected=bytearray(old)
        def edit(addr, word):
            expected[addr-BIAS:addr-BIAS+4]=word.to_bytes(4,'little')
        continuous.apply(expected,fw.resource_file(v+'/BASE.RKW'),v,edit)
        parent=work/'dexp-library-r12-4'
        meta=load(parent/(v+'.json'))
        loader,=[x for x in meta['allocations'] if x['name']=='screens explicit load fragment 0']
        for off,field in [(0,'size'),(4,'size'),(12,'size'),(20,'fnv'),(24,'relocation_offset')]:
            edit(loader['address']+240+off,meta['module'][field])
        before=(parent/(v+'.rkw')).read_bytes()
        self.assertTrue(expected[:-8]==before[:-8] and fw.check_crc(before))
        expected=bytearray(before)
        for revision in range(5,9):
            folder=work/('dexp-library-r12-'+str(revision))
            meta=load(folder/(v+'.json'))
            self.assertEqual(fw.digest(expected),meta['base_sha256'])
            for item in meta['release_edits']:
                i=int(item['file_offset'],16)
                j=i+len(item['bytes'])//2
                self.assertEqual(expected[i:j].hex(),item['before'])
                expected[i:j]=bytes.fromhex(item['bytes'])
            self.assertEqual(fw.digest(expected),meta['output_sha256'])
            self.assertTrue(expected==(folder/(v+'.rkw')).read_bytes() and fw.check_crc(expected))


def lists():
    sys.path[1:1]=[str(regress.PREV),str(regress.OLD)]
    import test_continuous
    assert test_continuous.HERE==HERE
    class Lists(test_continuous.ListTests):
        test_only_list_edits_module_constants_and_crc_changed_in_native_code=test_chain
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Lists)
    original=regress.inputs()
    path=HERE/'continuous-tests.log'
    with path.open('w',encoding='utf8') as stream:
        run=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    assert run.wasSuccessful() and run.testsRun==7 and not run.skipped and original==regress.inputs()
    return dict(passed=True,inputs=original,methods=run.testsRun,log=regress.signature(path),
                source=regress.signature(Path(test_continuous.__file__)),runner=regress.signature(Path(__file__)))


if __name__=='__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    requested=sys.argv[1:] or list(regress.JOBS)
    assert set(requested)<=regress.JOBS.keys()
    regular=[job for job in requested if job!='continuous']
    if regular:
        subprocess.run([sys.executable,'-B','-X','utf8',str(HERE/'regress.py'),*regular],check=True)
    if 'continuous' in requested:
        path=HERE/'regress.json'
        data=load(path) if path.exists() else {}
        data['continuous']=lists()
        path.write_text(json.dumps(data,indent=2)+'\n',encoding='utf8')
        print('7 list checks including all revisions through R12.8 passed')
