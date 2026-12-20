"""Can a GUI clock update recover the suspended BackLightSet timer?

Run with python -B work/dexp-sleep-audit-r12-4/gui.py. Writes gui.json.
Inject GUI tick messages while the CPU remains awake after a failed STOP.
The GUI list and delivery order are synthetic. No hardware IRQ is simulated.
"""
import json

from pmu import HERE, WORK, RELEASES, Power, fw, literal, target

SLEEP, MAIN, GROUP = 0x71002000, 0x71003000, 0x71004000


class Gui(Power):
    def __init__(self, raw):
        self.tracking = {}
        self.trace = []
        super().__init__(raw)
        # The GUI functions and the idle functions use different shifts.
        delta = -28 if self.s else 0
        self.gui = 0x600800F8 + delta
        self.main_timer = 0x6005005C + delta
        self.main_table = literal(raw, 0x6004F918 + delta)
        self.cache = literal(raw, 0x60050070 + delta)
        entries = self.rd(self.main_table + 4)
        assert self.rd(entries + 7 * 16 + 4) == 1005
        assert self.rd(entries + 7 * 16 + 12) == self.main_timer
        assert self.rd(0x6004F948 + delta) == 0xE3A01232  # MOV r1, #0x20000003
        assert self.rd(0x60049268 + self.s) == 0xE3A01041  # MOV r1, #0x41
        assert target(raw, 0x60050118 + delta) == 0x6004895C + self.s
        assert target(raw, 0x60050114 + delta) == 0x60048984 + self.s
        self.clear = target(raw, 0x6005012C + delta)
        self.invalidate = target(raw, 0x60050138 + delta)
        self.stubs.update((self.clear, self.invalidate))
        self.stubs.add(target(raw, 0x60049C50 + self.s))  # Healthy battery sample.
        self.tracking = {
            self.gui: "GUI_tick",
            0x600800D8 + delta: "broadcast_105",
            self.main_timer: "main_timer_1005",
            0x600489F4 + self.s: "resume_display_path",
            0x60048984 + self.s: "reset_tick",
            0x6004895C + self.s: "enable_all",
            self.clear: "clear_request",
            self.invalidate: "invalidate_request",
        }
        # Locate both lists actually traversed by the broadcast.
        gui_state = literal(raw, 0x6007FFE0 + delta)
        offset = self.rd(0x6007FFE4 + delta) & 0xFFF
        assert offset in (12, 16)
        self.wr(gui_state + offset, 1)
        self.wr(literal(raw, 0x6007FFF0 + delta) + 4, 0)
        self.wr(literal(raw, 0x6008005C + delta) + 4, GROUP)
        self.wr(GROUP, 0)
        self.wr(MAIN + 0x14, self.main_table)
        self.wr(MAIN + 0x1C, 0x20000003)
        self.wr(SLEEP + 0x1C, 0x41)

    def hook(self, u, pc, size, user):
        if pc in self.tracking:
            self.trace.append(self.tracking[pc])
        super().hook(u, pc, size, user)

    def send(self, minute, seconds, tick):
        self.trace = []
        self.wr(self.m["tick"], tick)
        self.clock(12, minute, seconds)
        self.call(self.gui, 0xCB, 0)
        assert self.rd(self.m["state"] + 0x24) == SLEEP
        return {
            "minute": minute, "seconds": seconds, "trace": self.trace.copy(),
            "enabled": self.rd(self.node, 1), "last_tick": self.rd(self.node + 8),
        }

    def experiment(self, with_main, release):
        # Same transient high frequency as in pmu.py. BackLightSet disables
        # itself before evaluating the frequency. Leave the sleep window open.
        self.run_case(2)
        # Reset the independent off/saver node timestamps between runs.
        self.call(0x60049714 + self.s)
        assert self.rd(self.node, 1) == 0
        assert self.rd(self.m["state"] + 2, 2) & 1
        if release:
            self.call(self.stop_pmu, 2)
        assert self.rd(self.freq) == (24 if release else 450)
        assert self.rd(self.node, 1) == 0
        self.wr(GROUP + 0x18, MAIN if with_main else SLEEP)
        self.wr(GROUP + 0x1C, SLEEP)
        self.wr(GROUP + 0x10, GROUP + (0x1C if with_main else 0x18))
        self.call(self.m["rtc_read"], self.cache)  # Previous timestamp 12:34:37.
        same = self.send(34, 59, 5400)
        changed = self.send(35, 0, 5600)
        assert not same["enabled"]
        assert bool(changed["enabled"]) == with_main
        assert ("enable_all" in changed["trace"]) == with_main
        if with_main:
            assert changed["last_tick"] == 5600
            assert "main_timer_1005" in same["trace"]
            assert "enable_all" not in same["trace"]
        self.ops = []
        # Exercise only the native timer list here. An unrelated busy
        # predicate or new user input could defer an attempt on a real device.
        self.wr(self.m["tick"], 6599)
        self.call(self.m["service"])
        assert not self.ops
        self.wr(self.m["tick"], 6600)
        self.call(self.m["service"])
        assert any(k == "SCU_STOP_requested" for k, _ in self.ops) == (with_main and release)
        assert any(k == "frequency_guard" for k, _ in self.ops) == with_main
        return {
            "main_below_saver": with_main, "PMU_2_released_before_GUI": release,
            "same_minute": same, "changed_minute": changed,
            "after_1000_more_ticks": self.ops.copy(),
        }


def main():
    modules = {}
    cases = None
    for version, (source, build) in RELEASES.items():
        check = WORK / "menu-editor" / "builds" / build / "sleep-verification.json"
        hashes = json.loads(check.read_text(encoding="utf-8"))["files"]
        for variant in fw.VARIANTS:
            raw = (WORK / source / (variant + ".rkw")).read_bytes()
            assert fw.digest(raw) == hashes[variant]["after"]
            gui = Gui(raw)
            results = [gui.experiment(menu, release) for menu, release in (
                (True, True), (True, False), (False, True))]
            if cases is None:
                cases = results
            assert results == cases
            modules[version + "/" + variant] = {
                "sha256": gui.m["sha256"], "GUI_event": hex(gui.gui),
                "main_timer": hex(gui.main_timer), "all_cases_match": True,
            }
    data = {
        "physical_board_tested": False, "modules": modules,
        "assumptions": [
            "Same PMU and peripheral fixtures as pmu.py. CPU awake after STOP was skipped.",
            "The main menu and sleep window flags and event tables come from ARM. The window list is synthetic.",
            "The GUI receives 0xCB,0 at two controlled RTC timestamps. No actual OS queue or IRQ delivery.",
            "Display calls are logged at the API boundary, not a physical refresh.",
            "Post-event dispatch tests the native idle timer list alone without other busy conditions.",
        ],
        "cases_identical_on_all_modules": cases,
    }
    (HERE / "gui.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: {len(modules)} modules, {len(cases)} GUI cases per module")


if __name__ == "__main__":
    main()
