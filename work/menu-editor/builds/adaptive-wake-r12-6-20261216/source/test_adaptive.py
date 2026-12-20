"""Replay the clock-policy audit on the exact bytes of both R12.6 modules.

The existing harness discovers the device ABI from R12.5 opcodes. Initialize
only that fixture, then load *all* changed bytes before starting any scenario.
The experimental assembler and its writable scratch area must stay unused.
"""
import contextlib
from functools import lru_cache
import gc
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "dexp-library-r12-5"
AUDIT = HERE.parent / "dexp-speed-audit" / "adaptive"
sys.path.insert(0, str(AUDIT))
import policy
import check
import experiment
import transitions
import test_sleep
from policy import BURST, branch, fw, target
from native_patch import u32
from unicorn import UC_HOOK_CODE

KEY, TAG_KEY, TAG, IDLE = 0x600213A8, 0x600214C0, 0x600214D4, 0x600214D8
SELECT = 0x6001FE4C
OLD_RAM = policy.SCRATCH
REFS = {
    "results.json": "b60330c1278fb6f9389a40a305d6a8db8999e1519966c697508fc0336e588d2e",
    "transitions.json": "603c07f4c6d40dc75b16cea3750fd9a076ac73c592e9e6205b801da686b517c6",
}
# Digests from the independently relocated, RAM-only version of policy.py.
# This also covers instructions on paths the scenarios may not reach.
HELPERS = ((KEY, 280), (TAG_KEY, 20), (SELECT, 244), (IDLE, 376))
RAM_F = {
    "SYSTEM": [
        "b22499169a5307c6d0aab0d963f5ee020b9fcca9aab12507edc124c11fcd8f1b",
        "2f71ea55c380ddddb0031aa32e42e8e00e530d96c8a23e23429c9a0607a08804",
        "f19156a9b148009334687e257ef1171a644a34ab09006b394f2abfa7e0e9ca08",
        "4259a7bca73b8640a3264f8b7ef20d157cbf6e85d1528b7b851c3ccc2c7f4282",
    ],
    "SYSTEM00": [
        "7ec1b12837baac824c81c20538db6596d77cfd9b89401c950fa6e4961612bbe4",
        "5b74436536082bc4c4b1af9bacface3c1a8b096adf5095d09a11b4dbe7b59295",
        "9af522cd1b04d1cfd95c3f891fa894bbc38627a750917861dbd109f777e5f4c7",
        "03d138529ebe7377ede42b16419936ef0caf2919731e213e636b66793116501a",
    ],
}
MODULES = {}
REPORT = {}


def reference(name):
    data = (AUDIT / name).read_bytes()
    assert fw.digest(data) == REFS[name], name
    return json.loads(data)


def normalize(data):
    return json.loads(json.dumps(data))


def changes(before, after):
    """Include changed instruction words, data, and checksums, wherever located."""
    assert len(before) == len(after)
    start = None
    for pos, (old, new) in enumerate(zip(before, after)):
        if old != new and start is None:
            start = pos
        if old == new and start is not None:
            yield fw.BIAS + start, after[start:pos]
            start = None
    if start is not None:
        yield fw.BIAS + start, after[start:]


def invalid_execution(u, pc, size, user):
    raise AssertionError(f"Executing experimental RAM at {pc:#x}")


class FinalModule:
    def install(self):
        raise AssertionError("Unexpected key prototype installation")

    def install_policy(self):
        raise AssertionError("Unexpected DSP prototype installation")

    def __init__(self, src, variant, requested, mem=2):
        baseline, final, delta = MODULES[variant]
        assert requested == BURST and src is final
        # RELEASE enables neither the frequency revert nor any helper setup.
        super().__init__(baseline, variant, policy.RELEASE, mem)
        assert not self.early and not self.dynamic and not self.restored
        self.u.hook_add(UC_HOOK_CODE, invalid_execution, begin=OLD_RAM, end=OLD_RAM + 0x1FFF)
        for addr, data in delta:
            self.u.mem_write(addr, data)
            assert self.u.mem_read(addr, len(data)) == data
        self.raw = final
        self.policy = BURST
        self.early = self.dynamic = self.hold = self.restored = True
        self.fix_hits = 0
        self.helper_end = TAG_KEY
        self.meta = {"loaded_sha256": fw.digest(final), "key_site": hex(self.keycall),
                     "dsp_site": hex(0x6005F63C + self.d), "idle_site": hex(0x60049370 + self.s)}
        assert self.rd(TAG) == 0
        for start, end in [(SELECT-8, 0x6001FF4C), (KEY-8, 0x60021690)]:
            assert self.u.mem_read(start, end-start) == final[start-fw.BIAS:end-fw.BIAS]


class Reader(FinalModule, policy.Reader):
    pass


class Menu(FinalModule, policy.Menu):
    pass


class Book(FinalModule, policy.Book):
    pass


class AdaptiveFirmware(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not __debug__:
            raise RuntimeError("Run without -O")
        cls.reference = reference("results.json")["variants"]
        cls.transition_reference = reference("transitions.json")
        assert set(fw.VARIANTS) == {"SYSTEM", "SYSTEM00"}
        for variant in fw.VARIANTS:
            baseline = (BASE / (variant + ".rkw")).read_bytes()
            final = (HERE / (variant + ".rkw")).read_bytes()
            assert fw.digest(baseline) == cls.reference[variant]["module_sha256"]
            delta = list(changes(baseline, final))
            MODULES[variant] = baseline, final, delta
            REPORT[variant] = {"changed_bytes": sum(len(blob) for _, blob in delta)}
        # Redirect observation points only. No replacement instruction is assembled.
        patches = contextlib.ExitStack()
        cls.addClassCleanup(patches.close)
        for module, values in [
            (check, dict(Reader=Reader, Menu=Menu, Book=Book, TAG=TAG)),
            (transitions, dict(TAG=TAG)),
            (experiment, dict(SCRATCH=KEY)),
            (policy, dict(IDLE=IDLE, TAG=TAG)),
        ]:
            patches.enter_context(patch.multiple(module, **values))
        locate = lru_cache(maxsize=2)(test_sleep.locate)
        patches.enter_context(patch.object(test_sleep, "locate", lambda data: locate(data).copy()))

    def test_01_linked_sites_and_touch_entries(self):
        for v, (_, data, _) in MODULES.items():
            alt = v == "SYSTEM00"
            hashes = {hex(addr): fw.digest(data[addr-fw.BIAS:addr-fw.BIAS+size])
                      for addr, size in HELPERS}
            self.assertEqual(list(hashes.values()), RAM_F[v])
            REPORT[v]["relocated_helper_sha256"] = hashes
            key = 0x60080718 if alt else 0x60080584
            dsp = 0x6005F63C - (28 if alt else 0)
            idle = 0x60049370 - (16 if alt else 0)
            for site, dest, link in [(key, KEY, True), (dsp, SELECT, False), (idle, IDLE, False)]:
                self.assertEqual(u32(data, site), branch(site, dest, link=link))
            self.assertEqual(u32(data, TAG), 0)
            self.assertEqual(u32(data, SELECT), 0xE1A00006)  # factory mov r0,r6
            self.assertEqual(target(data, TAG_KEY+12), 0x6005EE94 if alt else 0x6005EEB0)
            calls = [pc for pc in range(KEY, TAG_KEY, 4)
                     if u32(data, pc) == branch(pc, TAG_KEY, link=True)]
            self.assertEqual(len(calls), 1)
            vm = Reader(data, v, BURST)
            for entry in (SELECT-8, KEY-8):
                self.assertEqual(data.count(struct.pack("<3I", 1002, 1002, entry)), 1)
                vm.call(entry, 0, 3, 0)
                self.assertEqual(vm.r(0), 1)
            self.assertEqual(vm.rd(TAG), 0)
            REPORT[v]["sites"] = vm.meta

    @staticmethod
    @lru_cache(maxsize=2)
    def runs(v):
        data = MODULES[v][1]
        print(f"{v} executing embedded clock policy", flush=True)
        result = normalize(check.tests(data, v, BURST))
        gc.collect()
        return result

    def compare_groups(self, v, names):
        matrix = self.runs(v)
        expected = self.reference[v][BURST]
        for name in names:
            with self.subTest(variant=v, group=name):
                self.assertEqual(matrix[name], expected[name])
                REPORT[v].setdefault("matching_groups", []).append(name)

    def test_02_menu_and_page_frames(self):
        for v in MODULES:
            self.compare_groups(v, ("frames", "summary", "no_irq"))
            r = self.runs(v)
            self.assertEqual(len(r["frames"]), 6)
            self.assertEqual(r["no_irq"]["ticks"], 82)
            for name, summary in r["summary"].items():
                self.assertEqual((summary["arm"], summary["dsp"], summary["wfi"]), (450, 550, 24))
                self.assertEqual(r["frames"][name]["ticks"], 12)
            REPORT[v]["frames"] = r["summary"]

    def test_03_idle_and_power_owners(self):
        for v in MODULES:
            self.compare_groups(v, ("mode_tests", "late_busy_41", "busy", "veto", "memory", "other_pmu"))
            r = self.runs(v)
            self.assertEqual(set(map(int, r["busy"])), {2, 6, 32, 33, 39, 41, 43})
            self.assertEqual(len(r["other_pmu"]), 41)
            REPORT[v]["late_mode"] = r["mode_tests"]["late_frame"]["states"]
            REPORT[v]["tested_vetoes"] = list(r["veto"])
            REPORT[v]["busy_owners"] = list(r["busy"])

    def test_04_controls_repeated_idle_and_wallpaper(self):
        for v in MODULES:
            self.compare_groups(v, ("controls", "series", "cycles", "wallpaper"))
            r = self.runs(v)
            self.assertEqual(len(r["controls"]), 14)
            self.assertEqual(r["cycles"]["boosts"], 12)
            self.assertEqual(r["cycles"]["stops"], 12)
            self.assertEqual(len(r["wallpaper"]["button"]), 4)
            self.assertEqual(len(r["wallpaper"]["auto"]), 4)
            check.verify({**self.reference[v], BURST: r})
            REPORT[v].update(controls=list(r["controls"]), cycles=r["cycles"], series=r["series"],
                             wallpaper=r["wallpaper"])

    def test_05_boot_and_late_mode_with_and_without_irq(self):
        for v, (_, data, _) in MODULES.items():
            out = {}
            for fn in (transitions.boot, transitions.late):
                for irq in (True, False):
                    name = fn.__name__ + ("_irq" if irq else "_no_irq")
                    out[name] = normalize(fn(Reader(data, v, BURST), irq))
                    self.assertEqual(out[name], self.transition_reference[v][BURST][name])
            REPORT[v]["transitions"] = out
            gc.collect()


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(AdaptiveFirmware))
    if not result.wasSuccessful():
        raise SystemExit(1)
    files = {v: fw.digest(final) for v, (_, final, _) in MODULES.items()}
    for v, digest in files.items():
        assert fw.digest((HERE / (v + ".rkw")).read_bytes()) == digest
    (HERE / "adaptive-verification.json").write_text(json.dumps(dict(
        passed=True, methods=result.testsRun, files=files, hardware_tested=False,
        scope="ARM926 Unicorn. Display, PLL status, RTC and WFI boundaries simulated.",
        reference_sha256=REFS, observations=REPORT), indent=2) + "\n", encoding="utf-8")
    print("OK", flush=True)
