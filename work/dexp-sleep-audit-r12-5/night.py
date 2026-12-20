"""Replay R12.5 power scheduling and diagnostic text with synthetic RTC returns.

Run python -B work/dexp-sleep-audit-r12-5/night.py. Only night.json is written.
The R12.5 Panel runs the native dispatcher, sleep scheduler, RTC and UI code.
RTC transport, STOP return times and the recipient of event 0xCE are fixtures.
"""
import json
import struct
import sys
from datetime import datetime, timedelta
from pathlib import Path

if not __debug__:
    raise RuntimeError("Run without -O so that image and scenario checks are active.")
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0, str(WORK / "dexp-speed-audit" / "freq"))
from ab import inputs, fw
sys.path.insert(0, str(WORK / "dexp-library-r12-5"))
from test_telemetry import Panel, STATS
from test_sleep import CONFIG, bcd, decimal

START = datetime(2026, 12, 15, 13, 53)
END = datetime(2026, 12, 16, 9, 45)
ADC = 643
BEFORE = "S0 F0 P0 A0 T0"
AFTER = "S1 F0 P0 A643 T55"


def stamp(dt):
    return dt.isoformat(timespec="minutes")


class Night(Panel):
    def set_rtc(self, dt):
        self.when = dt
        self.clock(dt.hour, dt.minute, dt.second)
        self.rtc[5:9] = bytes([bcd(dt.day), dt.isoweekday() % 7, bcd(dt.month), bcd(dt.year % 100)])

    def hook(self, u, pc, size, user):
        if self.peripherals.get(pc) != 0x600495b0:
            return super().hook(u, pc, size, user)
        # Decode the actual alarm programmed by the ARM code, before RTC cleanup.
        assert self.rtc[1] == 2 and self.rtc[11:13] == b"\x80\x80"
        alarm = self.when.replace(hour=decimal(self.rtc[10]), minute=decimal(self.rtc[9]))
        if alarm <= self.when:
            alarm += timedelta(days=1)
        wallpaper = bool(self.rd(self.state + 0x24))
        if wallpaper and self.mode == "immediate":
            wake = self.when
        elif wallpaper and self.mode == "morning":
            wake = END
        else:
            wake = min(alarm, END)
        self.trace.append(dict(wallpaper=wallpaper, start=stamp(self.when),
                               alarm=stamp(alarm), simulated_return=stamp(wake)))
        self.set_rtc(wake)
        self.ret()

    def replay(self, manual, sleep, off, mode, expected_s, expected_t, expect_event):
        self.mode, self.trace = mode, []
        self.start(adc=ADC, off=off * 60)
        self.wr(CONFIG + 0x70, sleep * 60)
        self.u.mem_write(STATS, bytes(12))
        self.set_rtc(START)
        self.rtc[11:13] = b"\x80\x80"  # Assume unused date and weekday alarms.
        assert self.paint()[0][1] == BEFORE
        if manual:
            self.enter()
        # Ticks only invoke dispatcher passes. Simulated wall time changes in hook().
        for n in range(1, 9):
            self.service(1000 * n)
            if self.events or self.when == END or (mode == "immediate" and self.stats()[0]):
                break
        else:
            raise AssertionError(self.trace)
        assert [event[1] for event in self.events] == ([0xce] if expect_event else [])
        assert self.stats() == (expected_s, 0, ADC, expected_t, 0)
        assert sum(t["wallpaper"] for t in self.trace) == expected_s
        assert len(self.trace) == expected_s + int(not manual)
        if not manual:
            assert self.trace[0]["alarm"] == stamp(START + timedelta(minutes=sleep))
        if off:
            due = START + timedelta(minutes=off)
            assert self.trace[-1]["alarm"] == stamp(due)
            assert self.when == (due if expect_event else
                                 START + timedelta(minutes=sleep) if mode == "immediate" else END)
        else:
            assert self.when == END
            first = START + timedelta(minutes=0 if manual else sleep)
            assert [t["alarm"] for t in self.trace if t["wallpaper"]] == [
                stamp(first + timedelta(hours=5 * i)) for i in range(1, 5)]
        text = self.paint()[0][1]
        assert text == f"S{expected_s} F0 P0 A{ADC} T{expected_t}"
        return dict(entry="button" if manual else "auto", sleep_min=sleep, off_min=off,
                    return_model=mode, trace=self.trace, text_at_last_return=text,
                    matches_photo=text == AFTER, requested_poweroff_0xce=bool(self.events))


def main():
    images, mods = inputs()  # Check BASELINE.json, R12.5 pin, manifests, BASE.RKW and SLEEP.BIN.
    minutes = int((END - START).total_seconds() // 60)
    assert minutes == 1192
    data = dict(observation=dict(start=stamp(START), end=stamp(END), minutes=minutes,
                                 before=BEFORE, after=AFTER, battery_icon="unchanged"),
                limits="Simulated RTC and STOP returns. No physical poweroff, reboot or current measurement.",
                images_sha256={path.name: sha for path, sha in images.items()}, kernels={})
    for variant in fw.VARIANTS:
        raw = mods["R12.5", variant]
        pos = raw.index(b"\x8c\x00\x00\x00SystemConfig\x00")
        off = struct.unpack_from("<H", raw, pos + 0x42)[0]
        sleep = struct.unpack_from("<I", raw, pos + 0x70)[0]
        assert (off, sleep) == (3600, 600)
        vm = Night(raw)
        cases = {
            # The first pre-wallpaper return does not contribute to S.
            "auto_5_rtc": vm.replay(False, 5, 60, "rtc", 1, 55, True),
            "auto_5_no_alarm_return_until_morning": vm.replay(False, 5, 60, "morning", 1, 55, False),
            "auto_5_immediate_stop_return": vm.replay(False, 5, 60, "immediate", 1, 55, False),
            "auto_template_timers": vm.replay(False, sleep // 60, off // 60, "rtc", 1, 50, True),
            "button_1h": vm.replay(True, 5, 60, "rtc", 1, 60, True),
            "button_no_off": vm.replay(True, 5, 0, "rtc", 4, 300, False),
            "auto_5_no_off": vm.replay(False, 5, 0, "rtc", 4, 300, False),
        }
        data["kernels"][variant] = dict(sha256=fw.digest(raw), cases=cases,
            embedded_SystemConfig=dict(address=hex(fw.BIAS + pos), sleep_sec=sleep, off_sec=off))
    assert data["kernels"]["SYSTEM"]["cases"] == data["kernels"]["SYSTEM00"]["cases"]
    (HERE / "night.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Passed {len(cases)} scenarios per kernel. SYSTEM and SYSTEM00 agree.")


if __name__ == "__main__":
    main()
