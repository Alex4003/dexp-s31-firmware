"""Probe the PMU / BackLightSet interaction on released DEXP ARM modules.

Run with python -B work/dexp-sleep-audit-r12-4/pmu.py. Only pmu.json is written.
Input PMU masks and the timing of their releases are experimental variables.
The test observes software state and calls made to the boundary of SCU STOP.
"""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0, str(WORK / "dexp-sleep-timers-v2"))
from inspect_firmware import fw, literal, target
from test_sleep import VM, NODE

RELEASES = {
    "R11": ("dexp-render-r11", "render-controls-r11-20261208"),
    "R11.1": ("dexp-render-r11-1", "render-controls-r11-1-20261208"),
    "R12.4": ("dexp-library-r12-4", "library-catalog-r12-4-20261214"),
}


class Power(VM):
    def __init__(self, raw):
        super().__init__(raw)
        self.u.mem_map(0x18018000, 0x2000)
        self.wr(0x18019000, 0xffffffff)  # Synthetic PLL-ready status.
        self.freq = literal(raw, 0x60049398 + self.s)
        self.mask = self.freq - 8
        self.alloc = NODE
        self.ops = []
        self.start_pmu = target(raw, target(raw, 0x60048754 + self.s) + 0x24)
        self.stop_pmu = target(raw, target(raw, 0x60048714 + self.s))
        pm = self.stop_pmu - 0x6005F650
        assert self.start_pmu == 0x6005F784 + pm
        self.set_arm = target(raw, 0x6005F638 + pm)
        self.apply_arm = target(raw, 0x6005F088 + pm)
        assert self.set_arm == 0x6005EEB0 + pm
        assert literal(raw, self.set_arm + 0xac) == self.freq
        self.stop = target(raw, 0x600495B0 + self.s)
        self.malloc = target(raw, 0x6004993C + self.s)
        # OS locks, clock-change notifications, peripheral divisors, delays.
        self.stubs = {target(raw, a + pm) for a in (
            0x6005F6BC, 0x6005F6DC, 0x6005F00C, 0x6005F014, 0x6005F01C,
            0x6005F048, 0x6005F050, 0x6005F058, 0x6005F060, 0x6005F068,
        )}
        self.stubs.update(target(raw, self.apply_arm + offset) for offset in (0x74, 0x9c))
        # Peripheral I/O around PMU, USB absent, suspend/resume pin setup.
        self.stubs.update(target(raw, a + self.s) for a in (
            0x600486E0, 0x600486E8, 0x600486F0, 0x60048708, 0x6004875C,
            0x60048764, 0x60048780, 0x6004879C, 0x60049318, 0x60049580,
            0x60049584, 0x60049598, 0x600495DC, 0x600495E0,
        ))
        self.wr(literal(raw, target(raw, 0x60049308 + self.s)) + 4, 4, 2)  # Audio idle.
        self.wr(literal(raw, 0x600493B8 + self.s), 0, 2)  # Frontlight off.
        self.wr(self.freq + 4, 550)  # DSP already at the requested frequency.
        self.wr(self.freq, 450)
        self.call(0x60049E60 + self.s)  # Register and enable the actual idle nodes.
        self.node = NODE + 0x1c
        assert self.rd(self.node + 12) == self.m["backlight"]
        assert self.rd(self.node + 4) == 1000

    def hook(self, u, pc, size, user):
        if pc == self.malloc:
            p = self.alloc
            self.alloc += self.r(0)
            self.ret(p)
            return
        if pc in self.stubs:
            self.ret()
            return
        if pc == self.stop:
            self.ops.append(["SCU_STOP_requested", self.rd(self.freq)])
            self.ret()
            return
        if pc == self.stop_pmu:
            self.ops.append(["PMUStopAPP", self.r(0)])
        if pc == self.start_pmu:
            self.ops.append(["PMUStartAPP", self.r(0)])
        if pc == self.set_arm:
            self.ops.append(["raw_frequency_request", self.r(0)])
        if pc == self.apply_arm:
            self.ops.append(["switch_ARM", self.r(0)])
        if pc == 0x60049564 + self.s:
            self.ops.append(["frequency_guard", self.rd(self.freq)])
        super().hook(u, pc, size, user)

    def run_case(self, keep=None, release_late=False):
        self.ops = []
        self.reset(window=True, battery=628, off=3600)
        self.wr(self.m["state"] + 0x28, NODE)
        self.wr(self.mask, 0, 8)
        self.wr(self.freq - 16, 0)
        self.wr(self.freq, 450)
        self.wr(self.freq + 12, 2)
        self.wr(self.m["tick"], 1000)
        self.call(0x6004895C + self.s)
        # Model a system leaving a fast operation. App 37 is the native
        # display-related request. Another request may still be outstanding.
        self.call(self.start_pmu, 37)
        if keep is not None:
            self.call(self.start_pmu, keep)
        before = self.rd(self.freq)
        self.ops = []
        self.call(self.m["backlight"])
        stopped = any(op[0] == "SCU_STOP_requested" for op in self.ops)
        armed = bool(self.rd(self.node, 1))
        result = {
            "other_pmu_id": keep, "initial_ARM": before,
            "trace": self.ops, "stop_requested": stopped,
            "timer_enabled_on_return": armed,
        }
        assert before == 450
        assert stopped == armed == (keep is None or keep == 6)
        if release_late:
            assert not stopped
            self.ops = []
            self.call(self.stop_pmu, keep)
            assert self.rd(self.freq) == 24 and not self.rd(self.node, 1)
            self.call(0x60048984 + self.s, self.m["backlight"])
            assert not self.rd(self.node, 1)
            result["late_release"] = {
                "trace": self.ops, "ARM": self.rd(self.freq),
                "timer_enabled_after_reset_tick": bool(self.rd(self.node, 1)),
            }
            # A separate enable-all event can restore the timer. Verify the
            # next attempt is then allowed to reach the STOP request.
            self.ops = []
            self.call(0x6004895C + self.s)
            assert self.rd(self.node, 1)
            self.call(self.m["backlight"])
            assert any(op[0] == "SCU_STOP_requested" for op in self.ops)
            result["after_explicit_enable_all"] = self.ops
        return result


def main():
    modules = {}
    reference = None
    for version, (source, build) in RELEASES.items():
        check = WORK / "menu-editor" / "builds" / build / "sleep-verification.json"
        hashes = json.loads(check.read_text(encoding="utf-8"))["files"]
        for variant in fw.VARIANTS:
            raw = (WORK / source / (variant + ".rkw")).read_bytes()
            assert fw.digest(raw) == hashes[variant]["after"]
            vm = Power(raw)
            results = [vm.run_case(i, i in (2, 5, 36, 39)) for i in (None, 2, 5, 6, 36, 39)]
            if reference is None:
                reference = results
            assert results == reference
            modules[version + "/" + variant] = {
                "sha256": vm.m["sha256"], "BackLightSet": hex(vm.m["backlight"]),
                "PMUStopAPP": hex(vm.stop_pmu), "PMUStartAPP": hex(vm.start_pmu),
                "PMUSetARMFreq": hex(vm.set_arm), "ARMFreq": hex(vm.freq),
                "SCU_STOP": hex(vm.stop), "all_cases_match": True,
            }
    data = {
        "physical_board_tested": False, "modules": modules,
        "inputs": "Synthetic PMU requests at 450 MHz, sleep window open, light and audio off, USB absent, config BLmode=0",
        "fixtures": "I2C transport, OS locks, allocator, USB presence, peripheral I/O and clock callbacks, PLL-ready MMIO, STOP boundary",
        "scope": "Native timer registration, BackLightSet, PMU masks, ARM frequency decision and cached frequency. No real current or time measurements.",
        "cases_identical_on_all_modules": reference,
    }
    (HERE / "pmu.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: {len(modules)} modules, {len(reference)} PMU cases per module")


if __name__ == "__main__":
    main()
