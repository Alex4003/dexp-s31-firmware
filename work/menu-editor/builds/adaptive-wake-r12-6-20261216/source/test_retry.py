"""Verify R12.6 STOP retry in ARM926 Unicorn, including the native PMU.

Run on the actual built modules. Before those exist, or with --provisional,
exercise an in-memory patch of R12.4 without writing a verification artifact.
"""
import argparse
import json
from pathlib import Path
import struct
import sys
import unittest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0, str(WORK / "dexp-sleep-audit-r12-4"))
from audit import Bench
from pmu import Power
from inspect_firmware import fw, target
import sleep_retry as retry

PROVISIONAL = "--provisional" in sys.argv or not any(
    (HERE / f"{v}.rkw").exists() for v in fw.VARIANTS)
EVIDENCE = {}


def sealed(raw):
    data = bytearray(raw)
    struct.pack_into("<I", data, len(data) - 8, fw.crc(data[0x41ac:-8]))
    struct.pack_into("<I", data, len(data) - 4, fw.crc(data[:-4]))
    return bytes(data)


class Retry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pairs = {}
        release = WORK / "menu-editor/builds/library-catalog-r12-4-20261214"
        published = json.loads((release / "sleep-verification.json").read_text(
            encoding="utf-8"))["files"]
        for v in fw.VARIANTS:
            old = (WORK / "dexp-library-r12-4" / f"{v}.rkw").read_bytes()
            assert fw.digest(old) == published[v]["after"], (v, "wrong R12.4 reference")
            # The build runs this pass on R12.4 before installing the adjacent
            # telemetry and key changes. Replay on the same pristine input.
            candidate = bytearray(old)
            plan = retry.apply(candidate, v)
            actual = sealed(candidate) if PROVISIONAL else (HERE / f"{v}.rkw").read_bytes()
            assert fw.check_crc(actual) and fw.check_crc(old)
            assert len(actual) == len(candidate) == len(old)
            # Check every byte of the retry patch on the actual firmware.
            # Other R12.6 differences have a separate release-wide verifier.
            replay = bytearray(old)
            for item in plan["items"]:
                off = int(item["file_offset"], 16)
                expected = bytes.fromhex(item["bytes"])
                assert old[off:off+len(expected)] == bytes.fromhex(item["before"])
                assert actual[off:off+len(expected)] == expected, (v, item["addr"])
                replay[off:off+len(expected)] = expected
            assert candidate == replay and plan["code_bytes"] == 56
            cls.pairs[v] = (Bench(old), Bench(actual))
            EVIDENCE[v] = {"before_sha256": fw.digest(old), "after_sha256": fw.digest(actual),
                           "changed_code_bytes": plan["code_bytes"]}

    def test_patch_guards(self):
        for v, (old, new) in self.pairs.items():
            trial = bytearray(old.raw)
            retry.apply(trial, v)
            with self.assertRaises(ValueError):
                retry.apply(trial, v)
            for a in list(retry.V2) + [retry.HELPER, retry.TAILS["frequency"]]:
                damaged = bytearray(old.raw)
                damaged[a + old.s - fw.BIAS] ^= 1
                before = bytes(damaged)
                with self.assertRaises(ValueError):
                    retry.apply(damaged, v)
                self.assertEqual(bytes(damaged), before)
            for a, code in retry.V2.items():
                off = a + new.s - fw.BIAS
                self.assertEqual(new.raw[off:off+len(code)//2], bytes.fromhex(code))

    def test_all_temporary_vetoes_manual_and_auto(self):
        for v, (old, new) in self.pairs.items():
            for auto in (False, True):
                for reason in retry.TAILS:
                    for vm in (old, new):
                        vm.start(off=0)
                        vm.enter(auto)
                        vm.guard(reason, True)
                        vm.service(vm.origin + 1000)
                        self.assertEqual(vm.count.get(reason), 1, (v, auto, reason))
                        self.assertFalse(vm.stops or vm.writes)
                        self.assertEqual(vm.rd(vm.bl, 1), int(vm is new))
                        vm.guard(reason, False)
                        vm.service(vm.origin + 1999)
                        self.assertFalse(vm.stops)
                        vm.service(vm.origin + 2000)
                        self.assertEqual(vm.stops, [["alarm_min", 300]] if vm is new else [])
                        self.assertEqual(vm.rd(vm.state + 0x24), 0x71006000)
                        self.assertNotIn("SleepWin", vm.count)
            EVIDENCE[v]["manual_and_auto_recovered"] = list(retry.TAILS)
            # Compare successful entries with R12.4 at every battery threshold.
            periods = {}
            for auto in (False, True):
                for adc in (0, 535, 560, 561, 567, 568, 589, 590, 600, 601, 610, 611, 628):
                    for vm in (old, new):
                        vm.start(off=0, adc=adc)
                        vm.enter(auto)
                        vm.service(vm.origin + 1000)
                    self.assertEqual(len(new.stops), 1)
                    self.assertEqual(new.stops, old.stops)
                    self.assertEqual(new.writes, old.writes)
                    periods[adc] = new.stops[0]
            EVIDENCE[v]["unguarded_manual_and_auto_rtc"] = periods

    def test_no_window_or_low_power_does_not_rearm(self):
        for v, (_, vm) in self.pairs.items():
            for reason in retry.TAILS:
                vm.start()
                vm.guard(reason, True)
                vm.service(1000)
                self.assertEqual(vm.count.get(reason), 1, (v, reason))
                self.assertEqual(vm.rd(vm.bl, 1), 0)
                self.assertFalse(vm.stops or vm.writes)
            for offset in (0x20, 0x1C):
                for reason in ("light", "audio", "USB"):
                    vm.start()
                    vm.enter()
                    vm.wr(vm.state + offset, 1)
                    vm.guard(reason, True)
                    vm.service(1000)
                    self.assertEqual(vm.count.get(reason), 1)
                    self.assertEqual(vm.rd(vm.bl, 1), 0)
                    self.assertFalse(vm.stops or vm.writes)
            vm.start()
            vm.enter()
            vm.guard("low_power", True)
            vm.service(1000)
            self.assertEqual(vm.count.get("low_power"), 1)
            self.assertEqual(vm.rd(vm.bl, 1), 0)
            self.assertFalse(vm.stops or vm.writes)

    def test_persistent_frequency_veto_with_auto_poweroff_disabled(self):
        for v, (_, vm) in self.pairs.items():
            vm.start(off=0)
            vm.enter()
            vm.guard("frequency", True)
            off_node = vm.table[0x6004974C + vm.s]
            auto_node = vm.table[0x600489B4 + vm.s]
            # Check every boundary across 65 seconds of simulated active ticks.
            for i in range(1, 14):
                for elapsed in (i * 1000 - 1, i * 1000):
                    vm.service(elapsed)
                    self.assertEqual(vm.count.get("frequency", 0), elapsed // 1000)
                    self.assertEqual(vm.count.get("BackLightSet", 0), elapsed // 1000)
                    self.assertEqual(vm.rd(vm.bl, 1), 1)
                    self.assertEqual(vm.rd(vm.bl + 4), 1000)
                    self.assertEqual(vm.rd(off_node + 8), 0)
                    self.assertEqual(vm.rd(auto_node + 8), 0)
                    self.assertFalse(vm.stops or vm.events or vm.writes)
            EVIDENCE[v]["blocked_13000_ticks"] = dict(vm.count)
            vm.guard("frequency", False)
            vm.service(14000)
            self.assertEqual(vm.stops, [["alarm_min", 300]])

    def test_no_reset_of_active_auto_poweroff_node(self):
        for v, (_, vm) in self.pairs.items():
            vm.start(off=3600)
            vm.enter()
            off = vm.table[0x6004974C + vm.s]
            vm.guard("frequency", True)
            # Sample sparse dispatch points without assuming continuous OS ticks.
            for tick in (1000, 2000, 60000, 120000, 360000, 719999):
                vm.service(tick)
                self.assertEqual(vm.rd(off + 8), 0)
                self.assertFalse(vm.stops or vm.events or vm.writes)
            vm.service(720000)
            self.assertEqual([e[1] for e in vm.events], [0xCE])
            self.assertFalse(vm.stops)
            self.assertEqual(vm.rd(vm.bl, 1), 0)
            EVIDENCE[v]["active_auto_off_tick"] = 720000

    def test_existing_rtc_deadline_does_not_restart(self):
        for v, (_, vm) in self.pairs.items():
            vm.start(off=3600, adc=568)
            vm.enter()
            vm.service(1000)  # Battery wakes after 30 minutes at 13:04.
            self.assertEqual(vm.stops, [["alarm_min", 30]])
            deadline = (vm.rd(vm.state + 0x2C), vm.rd(vm.state + 0x30))
            self.assertEqual(deadline, (13, 34))
            vm.guard("frequency", True)
            vm.service(2000)
            vm.service(3000)
            self.assertEqual(vm.rd(vm.state + 8, 2), 0)
            vm.clock(13, 6, 0)
            vm.guard("frequency", False)
            vm.service(4000)
            self.assertEqual(vm.stops[-1], ["alarm_min", 28])
            self.assertEqual([e[1] for e in vm.events], [0xCE])
            EVIDENCE[v]["established_rtc_deadline"] = {
                "target": "13:34", "after_release_at_13_06": vm.stops[-1],
                "event": "0xce",
            }

    def test_native_pmu_release_does_not_need_gui_enable_all(self):
        for v, (_, built) in self.pairs.items():
            p = Power(built.raw)
            p.stubs.add(target(p.raw, 0x60049C50 + p.s))
            p.call(p.start_pmu, 37)
            p.call(p.start_pmu, 2)
            p.ops = []
            for tick in (1000, 1999, 2000):
                p.wr(p.m["tick"], tick)
                p.call(p.m["service"])
                self.assertEqual(p.rd(p.node, 1), 1)
                self.assertEqual(p.rd(p.freq), 450)
                self.assertEqual(p.rd(p.m["state"] + 2, 2) & 1, 1)
                self.assertEqual(p.ops.count(["frequency_guard", 450]), tick // 1000)
            self.assertEqual(p.ops.count(["PMUStopAPP", 37]), 1)
            p.call(p.stop_pmu, 2)
            self.assertEqual(p.rd(p.freq), 24)
            p.wr(p.m["tick"], 2999)
            p.call(p.m["service"])
            self.assertNotIn(["SCU_STOP_requested", 24], p.ops)
            p.wr(p.m["tick"], 3000)
            p.call(p.m["service"])
            self.assertEqual(p.ops.count(["SCU_STOP_requested", 24]), 1)
            self.assertEqual(p.ops.count(["PMUStartAPP", 37]), 1)
            self.assertEqual(p.rd(p.m["state"] + 2, 2) & 1, 0)
            self.assertEqual(p.rd(p.node, 1), 1)
            EVIDENCE[v]["native_pmu_trace"] = p.ops


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provisional", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.report and PROVISIONAL:
        parser.error("A release report requires both new RKW files")
    print("R12.4 patched in memory" if PROVISIONAL else "R12.6 built modules", flush=True)
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Retry))
    if not PROVISIONAL and result.wasSuccessful():
        out = {"passed": True, "methods": result.testsRun, "physical_device_tested": False,
               "cpu": "ARM926EJ-S", "hardware_tested": False,
               "inputs": "Synthetic clock, guard conditions and PMU requests. SCU STOP intercepted.",
               "files": {v: item["after_sha256"] for v, item in EVIDENCE.items()},
               "traces": EVIDENCE}
        (args.report or HERE / "retry-verification.json").write_text(
            json.dumps(out, indent=2) + "\n", encoding="utf-8")
    raise SystemExit(0 if result.wasSuccessful() else 1)
