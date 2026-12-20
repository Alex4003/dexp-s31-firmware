"""Replay stock and patched search and sleep paths in the ARM926 emulator.

Run directly without --report for an in-memory check if no new RKWs exist.
Use --report search-power-verification.json to require both built RKWs.
"""
import argparse
import json
from pathlib import Path
import struct
import sys
import unittest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'dexp-sleep-audit-r12-4'))
from search import Search, NODE, fw, target
from search_power import apply, BIAS


class Probe(Search):
    def exercise(self, case='success', keep=None):
        """Real callbacks. GUI/file-list binding and asynchronous mailboxes are fixtures."""
        self.reset(window=False, battery=628, off=0)
        self.wr(self.m['state'] + 0x28, NODE)
        self.wr(self.mask, 0, 8)
        self.wr(self.freq - 16, 0)
        self.wr(self.freq, 24)
        self.wr(self.freq + 12, 2)
        self.wr(self.m['tick'], 0)
        self.call(0x6004895C + self.s)
        self.call(self.start_pmu, 37)
        if keep is not None:
            self.call(self.start_pmu, keep)
        original = self.rd(self.mask, 8)
        self.ops, self.sent = [], []
        self.alloc = 0x71008000
        edit, window, obj, query, db, vec = range(0x71002000, 0x71002C00, 0x200)
        self.u.mem_write(edit, bytes(0x1000))
        self.wr(self.context + 0x20, obj)
        self.wr(edit + 0x10, window)
        self.wr(edit + 0x18, query)
        self.wr(window + 0x34, obj)
        self.wr(obj, window)
        self.wr(obj + 0x2C, vec)
        self.wr(obj + 8, window)
        self.wr(window + 0x18, edit)
        self.wr(self.db, db)
        self.wr(db, vec)
        self.u.mem_write(query, 'test\0'.encode('utf-16le'))
        self.call(0x600F0C88 + self.d, edit)
        assert self.sent == [0x8181]
        if case == 'missing_query':
            self.wr(obj + 0x20, 0)
        if case in ('missing_list', 'page_without_list'):
            self.wr(obj + 0x2C, 0)
        if case == 'sentinel':
            self.wr(self.rd(obj + 0x20), 10, 2)
        if case == 'filter_failed':
            self.wr(self.db, 0)
        clone = target(self.raw, 0x600F5290 + self.d)
        if case == 'allocation_failed':
            self.fake[clone] = 0
        event = {'unknown': 0xFFFF, 'page_without_list': 0x8180}.get(case, self.sent[0])
        try:
            self.call(0x600F51A8 + self.d, event)
        finally:
            self.fake.pop(clone, None)
        assert self.r(0) == int(case != 'unknown')
        assert self.rd(self.node, 1) == 1
        assert self.rd(self.mask, 8) == original
        if case == 'success':
            assert self.sent == [0x8181, 0x8183]
            self.call(0x600F537C + self.d, self.sent[1])
            assert self.rd(obj + 0x20) == 0
        else:
            assert self.sent == [0x8181]
        assert self.rd(self.mask, 8) == original
        return [op for op in self.ops if op[0] in ('PMUStartAPP', 'PMUStopAPP')]

    def attempt_sleep(self):
        self.ops = []
        self.wr(self.m['state'] + 0x24, 0x71006000)
        self.wr(self.m['tick'], 1000)
        self.call(self.m['backlight'])
        return self.ops


class SearchPowerTests(unittest.TestCase):
    pair = [['PMUStartAPP', 32], ['PMUStopAPP', 32]]
    files = {}
    traces = {}

    @classmethod
    def setUpClass(cls):
        if not __debug__:
            raise RuntimeError('ARM checks require Python assertions')
        cls.variants = {}
        outputs = {v: HERE / (v + '.rkw') for v in fw.VARIANTS}
        cls.built = any(p.exists() for p in outputs.values())
        manifest = HERE.parent / 'menu-editor/builds/library-catalog-r12-4-20261214/manifest.json'
        published = json.loads(manifest.read_text(encoding='utf-8'))['files']
        for v, path in outputs.items():
            old = (HERE.parent / 'dexp-library-r12-4' / path.name).read_bytes()
            assert fw.digest(old) == published[v + '/BASE.RKW']['sha256']
            expected = bytearray(old)
            change = apply(expected, v)
            if cls.built:
                new = path.read_bytes()
            else:
                struct.pack_into('<I', expected, len(old) - 8, fw.crc(expected[0x41AC:-8]))
                struct.pack_into('<I', expected, len(old) - 4, fw.crc(expected[:-4]))
                new = bytes(expected)
            cls.files[v] = fw.digest(new)
            cls.variants[v] = Search(old), Probe(new), expected, change

    def test_01_reproduce_previous_missing_release(self):
        for v, (old, _, _, _) in self.variants.items():
            failure = old.run(True)
            self.assertFalse(failure['stop_requested'], v)
            self.assertEqual(failure['post_search_mask'], hex((1 << 37) | (1 << 32)))
            self.assertTrue(old.run(False)['stop_requested'], v)

    def test_02_single_branch_and_native_return_path(self):
        for v, (old, vm, expected, change) in self.variants.items():
            self.assertTrue(vm.m['crc'], v)
            site = change['site']
            self.assertEqual(target(vm.raw, site), 0x600F013C + vm.d)
            self.assertEqual(vm.rd(site), 0xEAFFEB8D)
            start = site - BIAS
            self.assertTrue(expected[:start] == old.raw[:start])
            self.assertTrue(expected[start + 4:-8] == old.raw[start + 4:-8])
            for lo, hi in ((0x600EFFB4, 0x600F015C), (0x600F51A8, 0x600F5318)):
                span = slice(lo + vm.d - BIAS, hi + vm.d - BIAS)
                self.assertEqual(vm.raw[span], expected[span])
                broken = bytearray(old.raw)
                broken[span.start] ^= 1
                with self.assertRaises(ValueError):
                    apply(broken, v)
                self.assertEqual(broken[start:start+4], old.raw[start:start+4])

    def test_03_booksearch_releases_before_first_sleep_attempt(self):
        for v, (_, vm, _, _) in self.variants.items():
            self.assertEqual(vm.exercise(), self.pair)
            self.assertIn(['switch_ARM', 450], vm.ops)
            mask = vm.rd(vm.mask, 8)
            self.assertEqual(mask, 1 << 37)
            operations = vm.ops
            sleep = vm.attempt_sleep()
            self.assertIn(['SCU_STOP_requested', 24], sleep)
            self.traces[v] = dict(handler_ops=operations, post_search_mask=hex(mask),
                                  sleep_ops=sleep, events=[hex(x) for x in vm.sent])

    def test_04_bookshelf_still_balanced(self):
        for v, (_, vm, _, _) in self.variants.items():
            report = vm.run(False)
            self.assertTrue(report['stop_requested'], v)
            self.assertEqual(report['handler_ops'].count(self.pair[1]), 1)

    def test_05_acquired_without_results(self):
        for v, (_, vm, _, _) in self.variants.items():
            for case in ('sentinel', 'filter_failed'):
                with self.subTest(variant=v, case=case):
                    self.assertEqual(vm.exercise(case), self.pair)
                    self.assertIn(['SCU_STOP_requested', 24], vm.attempt_sleep())

    def test_06_early_exits_must_not_release_another_owners_request(self):
        for v, (_, vm, _, _) in self.variants.items():
            for case in ('missing_query', 'missing_list', 'allocation_failed',
                         'page_without_list', 'unknown'):
                with self.subTest(variant=v, case=case):
                    self.assertEqual(vm.exercise(case, keep=32), [])
                    self.assertEqual(vm.rd(vm.mask, 8), (1 << 37) | (1 << 32))

    def test_07_other_pmu_owners_unmodified(self):
        for v, (_, vm, _, _) in self.variants.items():
            self.assertEqual(vm.exercise(keep=5), self.pair, v)
            self.assertEqual(vm.rd(vm.mask, 8), (1 << 37) | (1 << 5))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    if args.report and not all((HERE / (v + '.rkw')).is_file() for v in fw.VARIANTS):
        parser.error('A release report requires both new RKW files')
    if not any((HERE / (v + '.rkw')).exists() for v in fw.VARIANTS):
        print('Dry run on R12.4 copies in memory', file=sys.stderr)
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(SearchPowerTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if args.report:
        report = dict(passed=result.wasSuccessful(), methods=result.testsRun,
                      files=SearchPowerTests.files, traces=SearchPowerTests.traces,
                      hardware_tested=False, cpu='ARM926EJ-S',
                      fixtures=['query and empty index', 'synthetic windows and queue',
                                'GUI and list callbacks', 'locks, I2C and peripheral I/O',
                                'PLL-ready input', 'SCU STOP intercepted'])
        args.report.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    raise SystemExit(not result.wasSuccessful())
