"""Run the 14 sleep-v2 regressions against the actual R12.5 and R12.6 SYSTEM modules.

The old input modules and the published R12.4 checksums are read-only.
Reports, including test 13's reproduction, stay next to this wrapper.
"""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
WORK = HERE.parent
OLD = WORK / "dexp-library-r12-4"
RELEASE = WORK / "menu-editor/builds/library-catalog-r12-4-20261214"
sys.path.insert(0, str(WORK / "dexp-sleep-timers-v2"))
import test_sleep as legacy
from inspect_firmware import fw


def extra_ranges(s):
    """Only R12.5 and R12.6 edits inside the protected ranges of legacy test 10."""
    yield 0x60022360, 0x600224C0  # Information window, same VA in both modules
    yield 0x6001fe44, 0x6001ff40  # coordinate handler and DSP selector
    yield 0x600213a0, 0x60021650  # coordinate handler and key/idle guards
    for pc in (0x60048858, 0x60049370, 0x600493D0, 0x6004952C, 0x60049544, 0x60049574,  # STOP retry
               0x60049560, 0x600495AC, 0x600495B8, 0x600495FC):  # diagnostics and keys
        yield pc + s, pc + s + 4


class FinalSleepTests(legacy.SleepTests):
    @classmethod
    def setUpClass(cls):
        legacy.OUTPUT_DIR = HERE
        legacy.INVOCATIONS = 0
        cls.vms, cls.references, cls.plans = {}, {}, {}
        cls.published = json.loads((RELEASE / "sleep-verification.json").read_text(
            encoding="utf-8"))["files"]
        for v in fw.VARIANTS:
            final = (HERE / f"{v}.rkw").read_bytes()
            before = (OLD / "sleep-check" / f"{v}-input.rkw").read_bytes()
            plan = legacy.plan_for(before, v)
            rebuilt = legacy.apply(before, plan)
            cls.plans[v] = plan
            # Every behavioural test receives the actual final module.
            cls.vms[v] = legacy.VM(before), legacy.VM(final)
            cls.references[v] = rebuilt

    def test_10_patch_guards_and_hardware_paths_unchanged(self):
        reference = legacy.SleepTests(self._testMethodName)
        actual = legacy.SleepTests(self._testMethodName)
        reference.vms, actual.vms = {}, {}
        for v, (before, final) in self.vms.items():
            rebuilt = self.references[v]
            self.assertEqual(fw.digest(before.raw), self.published[v]["before"])
            self.assertEqual(fw.digest(rebuilt), self.published[v]["after"])
            self.assertTrue(rebuilt == (OLD / f"{v}.rkw").read_bytes(), v)
            self.assertEqual(len(rebuilt), len(final.raw))
            self.assertEqual(before.s, final.s)
            reference.vms[v] = before, SimpleNamespace(raw=rebuilt)
            count = 0
            for item in self.plans[v]["items"]:
                off = int(item["file_offset"], 16)
                expected = bytes.fromhex(item["bytes"])
                self.assertEqual(final.raw[off:off+len(expected)], expected, (v, item["addr"]))
                count += len(expected)
            self.assertEqual(count, 60)
            # Test 10 skips the v2 code block. Compare that whole block to
            # R12.4 as well, except for the bypassed retry/diagnostic helpers
            # and the call recording the selected RTC interval at 600490C0.
            for lo, hi in ((0x60048DF4, 0x60049048), (0x600490C4, 0x6004913C)):
                span = slice(lo + before.s - fw.BIAS, hi + before.s - fw.BIAS)
                self.assertEqual(final.raw[span], rebuilt[span], v)
            # Keep the final image intact, including its own CRC and v2 guard.
            # Only the comparison copy gets the other documented R12.5 and R12.6 edits.
            original = bytearray(before.raw)
            for lo, hi in extra_ranges(before.s):
                span = slice(lo - fw.BIAS, hi - fw.BIAS)
                original[span] = final.raw[span]
            actual.vms[v] = SimpleNamespace(raw=bytes(original), s=before.s), final
        reference.test_10_patch_guards_and_hardware_paths_unchanged()
        actual.test_10_patch_guards_and_hardware_paths_unchanged()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so the original ARM and CRC assertions are enabled")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(FinalSleepTests)
    if suite.countTestCases() != 14:
        raise SystemExit("Expected the original 14 sleep regression tests")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.skipped:
        raise SystemExit(1)
    report = {
        "passed": True, "methods": result.testsRun, "arm_invocations": legacy.INVOCATIONS,
        "cpu": "ARM926EJ-S", "physical_device_tested": False,
        "native_rtc_drivers": True, "native_divider": True,
        "native_deadline_checker": True, "native_idle_dispatcher": True,
        "fixtures": ["I2C register transport", "OS locks", "poweroff event delivery",
                     "synthetic 200-tick node and callback capture in test 09",
                     "GUI, GPIO and standby endpoints in test 14"],
        "test_10": {
            "reproduced_published_r12_4": True, "v2_bytes_checked_per_module": 60,
            "other_release_edits_in_protected_ranges": {
                v: [[hex(lo), hex(hi)] for lo, hi in extra_ranges(vm.s)]
                for v, (_, vm) in FinalSleepTests.vms.items()},
            "ranges_end_exclusive": True,
        },
        "files": {v: {"before": fw.digest(old.raw), "after": fw.digest(final.raw),
                      "reference_r12_4": fw.digest(FinalSleepTests.references[v])}
                  for v, (old, final) in FinalSleepTests.vms.items()},
    }
    (HERE / "sleep-verification.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
