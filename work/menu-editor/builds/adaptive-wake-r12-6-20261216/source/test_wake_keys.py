"""Trace the first key scan after resume, using actual ARM task and GPIO code.

Run python -B test_wake_keys.py after building both RKWs.
Use --provisional to model the proposed halfword write on R12.4 in memory.
Only runs on the actual R12.6 files produce wake-keys-verification.json.
"""
from pathlib import Path
import json
import sys
import unittest

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0, str(WORK / "dexp-sleep-timers-v2"))
from inspect_firmware import fw, target, literal, locate
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_CPU_ARM_926, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP)

PROVISIONAL = "--provisional" in sys.argv
STACK, STOP = 0x7101F000, 0x7101FF00
QUEUE, FIFO, SLOTS, TEMP = 0x71002000, 0x71002100, 0x71002200, 0x71002A00
RESULTS = {}


class Scan:
    def __init__(self, raw, model=False):
        assert fw.check_crc(raw)
        self.raw, self.model = raw, model
        self.u = u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        u.ctl_set_cpu_model(UC_CPU_ARM_926)
        u.mem_map(0x60000000, 0x1000000)
        u.mem_map(0x71000000, 0x20000)
        u.mem_write(fw.BIAS, raw)
        m = locate(raw)
        self.state, self.s = m["state"], m["shift"]
        self.task = 0x602B44F8 if self.s == 0 else 0x602B473C
        self.table = literal(raw, self.task + 4)
        self.mask = literal(raw, self.task + 12)
        self.wrapper = self.rd(self.table)
        self.gpio = gpio = target(raw, self.wrapper + 4)
        # Bind the scan entry to the actual dispatch table and the key queue.
        send = target(raw, gpio + 0x11C)
        self.delta = delta = send - 0x6007C474
        assert target(raw, gpio + 0x390) == 0x6007C554 + delta
        assert self.rd(self.table + 4) == 0x0009000A
        assert literal(raw, gpio + 0x20) == self.state + 0x18
        self.queue = literal(raw, send + 0x1C)
        self.columns = literal(raw, gpio + 0xCC)
        self.lines = list(u.mem_read(self.columns, 6))
        self.keys = list(u.mem_read(self.columns + 6, 12)) + [9, 11]
        assert len(set(self.keys)) == 14
        self.inhibit = [literal(raw, gpio + i) for i in (0x3C, 0x58, 0x74, 0x84)]
        self.gpio_write = target(raw, gpio + 0xB0)
        self.gpio_read = target(raw, gpio + 0xDC)
        self.delay = target(raw, gpio + 0xC4)
        self.irq = gpio - 0x354
        self.disable_pin = target(raw, self.irq + 0x10)
        assert literal(raw, self.irq + 0x3C) == self.state + 0x48
        self.disabled = []
        self.alloc = target(raw, 0x6007C6EC + delta)
        self.heap = 0x71003000
        self.power_on = literal(raw, 0x60011BA4)
        self.power_state = literal(raw, 0x60011BB4)
        self.hooks = {
            self.gpio_write, self.gpio_read, self.delay, self.alloc, self.disable_pin,
            target(raw, gpio + 0x34),  # debug printer
            target(raw, 0x60011BFC), target(raw, 0x60011C04),  # idle controls on power-off
            target(raw, 0x600498AC + self.s), target(raw, 0x600498E0 + self.s),  # locks
        }
        for address in self.hooks:
            u.hook_add(UC_HOOK_CODE, self.external, begin=address, end=address)
        self.wr(self.mask, 0xFFFE, 2)  # drive only the first OS timer
        self.wr(self.queue, QUEUE)
        self.wr(QUEUE, 2, 1)
        self.wr(QUEUE + 8, FIFO)
        self.wr(FIFO + 4, SLOTS)
        self.wr(FIFO + 8, SLOTS)
        self.wr(FIFO + 12, SLOTS)
        self.wr(FIFO + 16, SLOTS + 128*8)
        self.wr(FIFO + 20, 128, 2)
        self.call(0x6007C6D8 + delta)  # native allocation and key maps
        self.pins = {1: 1, 2: 1}
        self.events, self.reads, self.delays = [], [], []
        self.tick, self.down = 0, None

    def rd(self, addr, n=4):
        return int.from_bytes(self.u.mem_read(addr, n), "little")

    def wr(self, addr, val, n=4):
        self.u.mem_write(addr, int(val).to_bytes(n, "little"))

    def external(self, u, pc, size, data):
        a, b = u.reg_read(UC_ARM_REG_R0), u.reg_read(UC_ARM_REG_R1)
        result = 0
        if pc == self.alloc:
            result = self.heap
            self.heap += (a + 7) & ~7
        elif pc == self.gpio_write:
            self.pins[a] = b
        elif pc == self.gpio_read:
            if a in self.lines:
                bank = {(0, 1): 0, (1, 0): 1}[self.pins[1], self.pins[2]]
                key = self.keys[self.lines.index(a) + 6*bank]
            else:
                key = {0: 9, 0x21: 11}[a]
            self.reads.append((self.tick, key))
            result = int(key != self.down)
        elif pc == self.delay:
            self.delays.append(a)
        elif pc == self.disable_pin:
            self.disabled.append(a)
        u.reg_write(UC_ARM_REG_R0, result)
        u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def call(self, pc, r0=0, r1=0, stop=STOP):
        u = self.u
        u.reg_write(UC_ARM_REG_R0, r0)
        u.reg_write(UC_ARM_REG_R1, r1)
        u.reg_write(UC_ARM_REG_SP, STACK)
        u.reg_write(UC_ARM_REG_LR, STOP)
        u.emu_start(pc, stop, count=100000)
        assert u.reg_read(UC_ARM_REG_PC) == stop and u.reg_read(UC_ARM_REG_SP) == STACK
        return u.reg_read(UC_ARM_REG_R0)

    def resume(self, remaining, window):
        self.tick = 0
        self.events.clear()
        self.reads.clear()
        self.delays.clear()
        self.wr(self.table + 4, remaining, 2)
        self.wr(self.state + 0x18, 1)
        self.wr(self.state + 0x24, 0x71004000 if window else 0)
        regs = {UC_ARM_REG_R4: 0, UC_ARM_REG_R5: self.state, UC_ARM_REG_R6: 0x71000100,
                UC_ARM_REG_R7: 1, UC_ARM_REG_R8: 0x71000200}
        for reg, value in regs.items():
            self.u.reg_write(reg, value)
        before = bytes(self.u.mem_read(self.table, 48))
        self.call(0x600495E8 + self.s, stop=0x60049604 + self.s)
        if self.model and not window:
            self.wr(self.table + 4, 1, 2)
        assert self.rd(self.state + 0x18) == 0
        assert all(self.u.reg_read(r) == val for r, val in regs.items())
        after = bytes(self.u.mem_read(self.table, 48))
        assert before[:4] + before[6:] == after[:4] + after[6:]

    def drain(self):
        # The real ARM producer writes OS messages. A fixture consumes the
        # ring and calls the native key translator and power check in order.
        while self.rd(FIFO + 22, 2):
            slot = self.rd(FIFO + 8)
            msg, param = self.rd(slot, 2), self.rd(slot + 4)
            self.wr(FIFO + 8, SLOTS if slot + 8 == self.rd(FIFO + 16) else slot + 8)
            self.wr(FIFO + 22, self.rd(FIFO + 22, 2) - 1, 2)
            if msg == 0xCA:
                self.wr(TEMP, param >> 16, 2)
                self.wr(TEMP+2, param & 0xFFFF, 2)
                assert self.call(0x6007C644 + self.delta, TEMP, TEMP+4) == 1
                code = self.rd(TEMP + 4)
                self.events.append((self.tick, param >> 16, code))
                self.call(0x60011BA0, code)
            else:
                assert msg == 0xCE
                self.events.append((self.tick, "poweroff", msg))

    def run(self, n, key=None):
        self.down = key
        for _ in range(n):
            self.tick += 1
            self.call(self.task)
            self.drain()

    def scan_times(self):
        return [tick for tick, key in self.reads if key == 11]


class WakeKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pairs = {}
        for v in fw.VARIANTS:
            old = (WORK / "dexp-library-r12-4" / (v + ".rkw")).read_bytes()
            new = old if PROVISIONAL else (HERE / (v + ".rkw")).read_bytes()
            a, z = Scan(old), Scan(new, PROVISIONAL)
            cls.pairs[v] = (a, z)
            RESULTS[v] = {"before_sha256": fw.digest(old), "after_sha256": fw.digest(new),
                          "table": hex(z.table), "wrapper": hex(z.wrapper),
                          "gpio": hex(z.gpio), "scan_codes": z.keys}

    def test_native_initial_and_periodic_scans(self):
        for v, (a, z) in self.pairs.items():
            for vm in (a, z):
                vm.resume(10, True)
                vm.run(37)
                self.assertEqual(vm.scan_times(), [10, 19, 28, 37])
                self.assertEqual(vm.delays, [2, 2] * 4)
                self.assertEqual([k for _, k in vm.reads], vm.keys * 4)
            RESULTS[v]["native_scan_ticks"] = z.scan_times()

    def test_scanner_matches_stock_and_r11(self):
        for v, (old, new) in self.pairs.items():
            ranges = [(old.delta + 0x6007C474, 0x310), (old.irq, 0x700),
                      (old.wrapper - 0x28, 0x38), (old.task, 0x60),
                      (old.table, 0x28), (0x60011BA0, 0x84)]
            images = {"stock": (fw.SOURCE / "firmware" / v / "BASE.RKW").read_bytes(),
                      "R11": (WORK / "dexp-render-r11" / (v + ".rkw")).read_bytes(),
                      "R11.1": (WORK / "dexp-render-r11-1" / (v + ".rkw")).read_bytes(),
                      "R12.4": old.raw, "R12.5": (WORK / "dexp-library-r12-5" / (v + ".rkw")).read_bytes(), "R12.6": new.raw}
            for start, n in ranges:
                pos = start - fw.BIAS
                for version, data in images.items():
                    self.assertEqual(data[pos:pos+n], old.raw[pos:pos+n], (v, version, hex(start)))
            RESULTS[v]["identical_ranges"] = {
                "versions": list(images), "start_and_size": [(hex(a), n) for a, n in ranges]}

    def test_first_key_and_interval_for_all_phases(self):
        for v, (a, z) in self.pairs.items():
            evidence = []
            for remaining in range(1, 10):
                seen = []
                for vm, window in ((a, False), (z, False), (a, True), (z, True)):
                    vm.resume(remaining, window)
                    first = remaining if window or vm is a else 1
                    self.assertEqual(vm.rd(vm.table + 4, 2), first)
                    vm.run(4, 2)  # 4 active dispatcher ticks with OK held
                    vm.run(23)
                    self.assertEqual(vm.scan_times(), [first, first+9, first+18])
                    self.assertEqual(vm.events, [(first, 1, 0x100), (first+9, 0, 0x102)]
                                     if first <= 4 else [])
                    seen.append(bool(vm.events))
                evidence.append(seen)
            RESULTS[v]["four_tick_pulse"] = {
                "rows_remaining_ticks": list(range(1, 10)),
                "columns": ["old_no_window", "new_no_window", "old_wallpaper", "new_wallpaper"],
                "detected": evidence}

    def test_all_gpio_keys_and_no_extra_repeats(self):
        for v, (_, vm) in self.pairs.items():
            for key in vm.keys:
                vm.resume(9, False)
                vm.run(4, key)
                vm.run(21)
                self.assertEqual([(t, kind) for t, kind, _ in vm.events], [(1, 1), (10, 0)])
            RESULTS[v]["all_physical_keys_pairs"] = len(vm.keys)

    def test_irq_alone_does_not_forge_an_event(self):
        for v, pair in self.pairs.items():
            for vm in pair:
                for window in (False, True):
                    vm.disabled.clear()
                    vm.wr(vm.state + 0x18, 1)
                    vm.wr(vm.state + 0x24, 0x71004000 if window else 0)
                    vm.wr(vm.state + 0x48, 0)
                    vm.call(vm.irq)
                    self.assertEqual(vm.disabled, [0, 1, 2] if window else [0, 1, 2, 32])
                    self.assertEqual(vm.rd(vm.state + 0x48), 1)
                    self.assertEqual(vm.rd(FIFO + 22, 2), 0)
                    vm.resume(9, window)
                    vm.run(20)  # pin already released when GPIO is restored
                    self.assertFalse(vm.events)
                    vm.wr(vm.state + 0x48, 0)
            RESULTS[v]["released_before_first_sample_has_no_event"] = True

    def test_stop_mask_and_other_gates_still_suppress_reads(self):
        for v, (_, vm) in self.pairs.items():
            for gate in [vm.state + 0x18] + vm.inhibit + [vm.mask]:
                vm.resume(9, False)
                vm.wr(gate, 0xFF if gate == vm.mask else 1, 1)
                vm.run(12, 8)
                self.assertFalse(vm.reads or vm.events)
                vm.wr(gate, 0 if gate != vm.mask else 0xFE, 1)
            RESULTS[v]["gates_checked"] = 6

    def test_repeat_and_poweroff_timing_from_first_sample(self):
        for v, (a, z) in self.pairs.items():
            for vm in (a, z):
                vm.resume(9, False)
                vm.wr(vm.power_on, 1)
                vm.run(320, 11)
                first = 9 if vm is a else 1
                self.assertEqual([(t-first, code) for t, _, code in vm.events],
                                 [(0, 0x28), (90, 0x29), (153, 0x29), (207, 0x29),
                                  (252, 0x29), (288, 0x29), (288, 0xCE)])
                # Isolate the artificial power-off state from other tests.
                vm.wr(vm.power_on, 0)
                vm.wr(vm.power_state, 0)
                vm.run(10)
                self.assertEqual(vm.events[-1][1:], (3, 0x2B))
            RESULTS[v]["poweroff_ticks_after_detection"] = 288


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(WakeKeys))
    if result.wasSuccessful() and not PROVISIONAL:
        report = {"passed": True, "methods": result.testsRun,
                  "cpu": "ARM926EJ-S", "physical_device_tested": False,
                  "fixtures": ["simulated GPIO states and settling delays",
                               "heap, OS locks, debug, queue consumer and idle calls on power-off",
                               "dispatcher tick input, disabled non-key slots",
                               "resume tail entered after hardware restoration"],
                  "variants": RESULTS}
        (HERE / "wake-keys-verification.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8")
    sys.exit(0 if result.wasSuccessful() else 1)
