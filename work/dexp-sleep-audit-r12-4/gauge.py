"""Reproduce the battery indicator vs. RTC decision on six released DEXP ARM modules.

Run with python -B work/dexp-sleep-audit-r12-4/gauge.py. Only gauge.json is written.
The ADC and UI experiments are independent. Neither one measures the physical board.
"""
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0, str(WORK / "dexp-sleep-timers-v2"))
from inspect_firmware import fw, literal, target
from test_sleep import VM

RELEASES = {"R11": "dexp-render-r11", "R11.1": "dexp-render-r11-1",
            "R12.4": "dexp-library-r12-4"}
REFERENCE = (WORK / RELEASES["R11"] / "SYSTEM.rkw").read_bytes()
ADC = 0x18016000


def match(raw, address):
    start = address - fw.BIAS
    code = REFERENCE[start:start + 32]
    assert raw.count(code) == 1, hex(address)
    return raw.index(code) + fw.BIAS


class Gauge(VM):
    def __init__(self, raw):
        super().__init__(raw)
        self.callback = 0x60049C48 + self.s
        get_level = target(raw, self.callback + 8)
        self.vbus = target(raw, target(raw, get_level + 8) + 8)
        self.samples = literal(raw, get_level + 0x90)
        self.level = literal(raw, get_level + 0x18)
        self.thresholds = literal(raw, get_level + 0x16C)
        self.icon = literal(raw, self.callback + 12)
        self.raw_adc = self.m["battery"]
        assert literal(raw, get_level + 0x74) == self.raw_adc
        self.tick_service = match(raw, 0x602B44F8)
        self.adc_poll = match(raw, 0x60092F04)
        self.table = literal(raw, self.tick_service + 4)
        self.mask = literal(raw, self.tick_service + 12)
        assert self.rd(self.table + 24) == self.adc_poll
        assert literal(raw, self.adc_poll + 0x10) == self.raw_adc
        read = target(raw, self.adc_poll + 4)
        select = target(raw, self.adc_poll + 0x4C)
        self.delay = target(raw, read + 0x28)
        self.clock_gate = target(raw, select + 0x24)
        self.u.mem_map(ADC, 0x3000)
        self.polls = 0

    def hook(self, u, pc, size, user):
        if pc in (self.vbus, self.delay, self.clock_gate):
            self.ret(0)
            return
        if pc == self.adc_poll:
            self.polls += 1
        super().hook(u, pc, size, user)

    def test_adc(self):
        # Restore the static data values overwritten by VM.reset() fixtures.
        address = self.raw_adc - 2
        offset = address - fw.BIAS
        initial = self.raw[offset:offset + 10]
        assert initial == bytes(10)
        self.u.mem_write(address, initial)
        assert self.rd(self.table + 28) == 0x00020002
        assert self.rd(self.mask, 2) & 8 == 0
        self.wr(self.mask, 0xFFF7, 2)  # Only the ADC callback runs in this test.
        self.wr(ADC + 4, 0)
        trace = []
        for tick in range(1, 11):
            self.wr(ADC, 600 + tick)
            self.call(self.tick_service)
            trace.append(self.rd(self.raw_adc, 2))
        assert trace == [0] + [602] * 8 + [610]
        assert self.polls == 5
        # While the busy bit persists, no channel is updated or advanced.
        self.wr(ADC + 4, 1)
        self.wr(ADC, 550)
        before = bytes(self.u.mem_read(address, 10))
        for _ in range(8):
            self.call(self.tick_service)
        assert self.polls == 9
        assert bytes(self.u.mem_read(address, 10)) == before
        # A ready converter resumes from the pending channel.
        self.wr(ADC + 4, 0)
        for _ in range(8):
            self.call(self.tick_service)
        assert self.rd(self.raw_adc, 2) == 550
        return {"initial_channel_buffer_hex": initial.hex(), "channel_0_per_tick": trace,
                "busy_8_ticks_kept_all_channels_and_index": True,
                "after_ready_8_ticks": self.rd(self.raw_adc, 2)}

    def test_level(self, mean, initial_icon, raw, expected, last):
        self.reset(window=True, manual=True, off=0, battery=raw, sec=37)
        self.u.mem_write(self.samples, struct.pack("<8I", *([mean] * 8)))
        self.u.mem_write(self.level, struct.pack("<4H", initial_icon, mean, 0, 0))
        self.wr(self.icon, initial_icon, 2)
        readings = []
        for n in range(1, 13):
            self.call(self.callback)
            if n in (1, 5, 8, 12):
                readings.append({"call": n, "mean": self.rd(self.level + 2, 2),
                                 "icon": self.rd(self.icon, 2)})
        rtc = self.schedule()
        assert rtc == expected, (rtc, expected)
        assert readings[-1]["icon"] == last, readings
        if mean == 610 and raw <= 560:
            assert all(x["mean"] == 610 and x["icon"] == 4 for x in readings)
        return {"initial_mean": mean, "initial_icon": initial_icon, "held_raw_adc": raw,
                "observed": readings, "rtc": {("countdown_seconds" if rtc[0] == "timer"
                                             else "alarm_minutes"): rtc[1]}}

    def run(self):
        thresholds = [self.rd(self.thresholds + i * 2, 2) for i in range(5)]
        assert thresholds == [557, 574, 585, 595, 627]
        return {
            "sha256": self.m["sha256"],
            "addresses": {k: hex(getattr(self, k)) for k in (
                "callback", "icon", "level", "samples", "raw_adc", "thresholds",
                "tick_service", "table", "adc_poll", "mask")},
            "threshold_table": thresholds,
            "adc_experiment": self.test_adc(),
            "indicator_and_rtc": [
                self.test_level(610, 4, 0, ("timer", 28), 4),
                self.test_level(610, 4, 535, ("timer", 28), 4),
                self.test_level(610, 4, 560, ("timer", 28), 4),
                self.test_level(610, 4, 561, ("alarm", 10), 1),
                self.test_level(610, 4, 612, ("alarm", 300), 4),
                self.test_level(580, 2, 560, ("timer", 28), 1),
            ],
        }


def main():
    report = {
        "cpu": "ARM926EJ-S",
        "physical_device_tested": False,
        "fixtures": ["ADC registers, delays and peripheral clock gate",
                     "other periodic drivers masked in ADC test",
                     "VBUS absent, fixed samples and initial filter in indicator test",
                     "manual sleep with window present, auto-off disabled, RTC 12:34:37",
                     "I2C transport, OS locks and poweroff event per test_sleep.VM"],
        "note": "The two experiments are independent. Synthetic samples do not establish device conditions or current draw.",
        "results": {},
    }
    for release, directory in RELEASES.items():
        report["results"][release] = {}
        for variant in ("SYSTEM", "SYSTEM00"):
            raw = (WORK / directory / (variant + ".rkw")).read_bytes()
            assert fw.check_crc(raw)
            result = Gauge(raw).run()
            report["results"][release][variant] = result
            print(release, variant, "passed")
    (HERE / "gauge.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
