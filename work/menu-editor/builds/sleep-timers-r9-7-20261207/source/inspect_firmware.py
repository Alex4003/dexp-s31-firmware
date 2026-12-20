"""Read the actual KRLD mapping and collect sleep-code evidence, offline."""
from pathlib import Path
import json, struct, sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT/'work/menu-editor'), str(ROOT/'work/toolchain'), str(ROOT/'work/re/lib')]
import firmware as fw
import capstone
from native_patch import target, literal

STOCK = fw.SOURCE/'firmware'
REFERENCE = (STOCK/'SYSTEM/BASE.RKW').read_bytes()
DELTA = 0x17ca8  # Difference between the old report mapping and actual mapping.


def locate(raw):
    marker = REFERENCE[0x60048c28-fw.BIAS:0x60048c28-fw.BIAS+24]
    offset = raw.find(marker)
    assert offset >= 0 and raw.find(marker, offset+1) < 0, 'IdleDetect must be unique'
    shift = offset + fw.BIAS - 0x60048c28
    at = lambda a: a+shift
    result = {'shift':shift, 'idle':at(0x60048c28),
              'state':literal(raw,at(0x60048c48)),
              'settings_ptr':literal(raw,at(0x60048c68)),
              'battery':literal(raw,at(0x60048de8)),
              'rtc_read':target(raw,at(0x60048c44)),
              'debug':target(raw,at(0x60048de0)),
              'divide':target(raw,at(0x60048e48)),
              'rtc_alarm':target(raw,at(0x60049170)),
              'rtc_alarm_enable':target(raw,at(0x6004917c)),
              'rtc_timer':target(raw,at(0x60049134)),
              'rtc_timer_enable':target(raw,at(0x60049138)),
              'rtc_clear':target(raw,at(0x6004884c)),
              'backlight':at(0x600492e4), 'service':at(0x60049898),
              'tick':literal(raw,at(0x600498a4)),
              'sha256':fw.digest(raw), 'crc':fw.check_crc(raw)}
    return result


def disassemble(raw, start, end):
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    return '\n'.join(f'{i.address:08x} {i.bytes.hex()} {i.mnemonic:8} {i.op_str}'
                     for i in md.disasm(raw[start-fw.BIAS:end-fw.BIAS], start))


def main():
    HERE.mkdir(exist_ok=True)
    records = {}
    for variant in fw.VARIANTS:
        raw = (STOCK/variant/'BASE.RKW').read_bytes()
        m = locate(raw);records[variant]=m;s=m['shift']
        ranges=[(0x600487b4,0x60048a44),(0x60048c28,0x60048f20),
                (0x60048f34,0x600493e8),(0x60049518,0x6004960c),
                (0x60049898,0x600499bc),(0x60049e70,0x60049ef0),
                (0x6005446c,0x60054858),(0x600548b8,0x60054980),
                (0x60054b50,0x60054bb4)]
        (HERE/(variant+'-stock-disassembly.txt')).write_text(
            '\n\n'.join(disassemble(raw,a+s,b+s) for a,b in ranges),encoding='utf-8')
    (HERE/'survey.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
    print(json.dumps(records,indent=2))


if __name__ == '__main__':
    main()
