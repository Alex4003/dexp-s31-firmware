"""Replay the 17 December button test on both released R12.6 ARM modules.

The host supplies RTC returns and battery samples. The firmware programs
the alarm, counts returns and paints both readings. Only button.json is written.
"""
import json
import struct
from datetime import datetime, timedelta

from night import (HERE, PIN, PREVIOUS, STATS, Gauge, Overnight, base,
                   battery_minutes, contents, decimal, fw, stamp)

START = datetime(2026, 12, 17, 9, 58)
END = START.replace(hour=16, minute=16)
PHOTOS = ['S3 F0 P0 A617 T300 C610 W16:16', 'S3 F0 P0 A617 T300 C608 W16:16']


class Button(Overnight):
    def hook(self, u, pc, size, user):
        if self.peripherals.get(pc) != 0x600495b0:
            return super().hook(u, pc, size, user)
        assert self.rd(self.state + 0x24) and self.rtc[11:13] == b'\x80\x80'
        alarm = self.date.replace(hour=decimal(self.rtc[10]), minute=decimal(self.rtc[9]))
        adc = self.rd(self.m['battery'], 2)
        assert alarm == self.date + timedelta(minutes=battery_minutes(adc))
        enabled = bool(self.rtc[1] & 2)
        assert enabled == (self.mode != 'bus_error')
        wake = min(END, alarm) if self.mode == 'normal' else END
        if wake >= alarm and self.mode != 'bus_error':
            self.rtc[1] |= 8  # external clock fixture
        self.trace.append(dict(stop=stamp(self.date), adc=adc, alarm=stamp(alarm),
                               enabled=enabled, simulated_return=stamp(wake)))
        self.set_clock(wake)
        self.ret()

    def run_button(self, mode='normal', delay=0, later_adc=617, initial_s=2):
        self.mode, self.trace, self.failed_enable = mode, [], 0
        self.start(off=0, adc=617)
        self.u.mem_write(STATS, struct.pack('<4HIBBH', initial_s, 0, 638, 300, 0, 9, 26, 0))
        self.set_clock(START)
        self.rtc[11:13] = b'\x80\x80'
        self.enter(auto=False)
        assert not self.usb and self.stats()[0] == initial_s
        if delay:
            # One simulated non-frequency holdoff, then jump to release.
            self.guard('audio', True)
            self.service(1000)
            assert self.count.get('audio') and not self.trace
            self.set_clock(START + timedelta(minutes=delay))
            self.guard('audio', False)
        tick = 2000 if delay else 1000
        self.service(tick)
        assert self.stats() == (initial_s + 1, 0, 617, 300, 0)
        first_stamp = self.stamp()
        if self.date < END:
            self.wr(self.m['battery'], later_adc, 2)
            self.service(tick + 1000)
        assert self.date == END and self.stamp() == (16, 16) and not self.events
        assert self.failed_enable == int(mode == 'bus_error')
        count = 2 if mode == 'normal' and delay < 78 else 1
        assert len(self.trace) == count
        final_adc = later_adc if count == 2 else 617
        assert self.stats() == (initial_s + count, 0, final_adc, battery_minutes(final_adc), 0)
        labels = []
        for sample in (610, 608):  # attachment order only
            self.wr(self.m['battery'], sample, 2)
            labels.append(self.paint()[0][1])
        assert (labels == PHOTOS) == (initial_s + count == 3 and final_adc == 617)
        return dict(mode=mode, start_s=initial_s, holdoff_minutes=delay, trace=self.trace,
                    first_w='%02d:%02d' % first_stamp, delta_s=count, labels=labels,
                    matches_photos=labels == PHOTOS)


def run():
    if not __debug__:
        raise RuntimeError('Assertions required')
    img = base()
    _, _, get = contents(img)
    elapsed = int((END - START).total_seconds() // 60)
    assert elapsed == 378
    result = dict(start=stamp(START), end=stamp(END), elapsed_min=elapsed, entry='button',
                  photos=PHOTOS, image_sha256=PIN, variants={},
                  limits='Alarm delivery, holdoff, initial S and ADC are inputs. No current measurement.')
    for v in fw.VARIANTS:
        raw = get(v + '/BASE.RKW')
        assert raw == (PREVIOUS / (v + '.rkw')).read_bytes()
        vm = Button(raw)
        cases = [vm.run_button(later_adc=x) for x in (617, 610, 608)]
        cases.extend(vm.run_button(mode=m) for m in ('no_irq', 'bus_error'))
        cases.extend(vm.run_button(delay=d) for d in (77, 78, 79))
        cases.append(vm.run_button(initial_s=1))  # counterexample if the session changed
        assert [x['delta_s'] for x in cases] == [2, 2, 2, 1, 1, 2, 1, 1, 2]
        assert cases[0]['first_w'] == '14:58'
        gauge = Gauge(raw)
        levels = [gauge.test_level(617, 4, x, ('alarm', minutes), 4)
                  for x, minutes in [(617, 300), (611, 300), (610, 120), (608, 120)]]
        result['variants'][v] = dict(sha256=fw.digest(raw), cases=cases, indicator=levels)
    for key in ('cases', 'indicator'):
        assert result['variants']['SYSTEM'][key] == result['variants']['SYSTEM00'][key]
    (HERE / 'button.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf8')
    print(len(cases), 'button cases and', len(levels), 'gauge cases per module passed')
    for c in cases:
        print(c['mode'], c['holdoff_minutes'], c['start_s'], c['first_w'], c['labels'][0])


if __name__ == '__main__':
    run()
