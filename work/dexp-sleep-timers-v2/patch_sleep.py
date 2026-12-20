"""A 60-byte, window-gated timer policy patch; KRLD size and hardware code stay intact."""
import argparse, json, struct
from inspect_firmware import HERE, STOCK, REFERENCE, fw, locate, disassemble
from native_patch import Asm
from options_firmware import branch


def plan_for(raw, variant):
    m = locate(raw); shift = m['shift']; at = lambda a: a+shift
    original = (STOCK/variant/'BASE.RKW').read_bytes()
    assert locate(original)['shift'] == shift
    assert fw.check_crc(raw), 'Invalid input KRLD CRC'
    helper = at(0x60049018)
    a = Asm()
    # Mode zero is also set by active main-menu/clock focus handlers.
    # Keep its short update until an actual sleep window has been created.
    a.load(1,0,0x24)
    a.cmp(1,0)
    a.b(at(0x60049008),cond=0)
    a.b(at(0x60048df8))
    window_helper=helper+16
    a.mr(8,0)                       # Keep the original state pointer for both paths.
    a.load(1,0,0x24)                # Is the sleep window already open?
    a.cmp(1,0)
    a.b(at(0x60048e58),cond=1)      # Yes: only auto-poweroff + battery candidates.
    a.load(1,0,0x38)                # No: preserve original display-sleep scheduling.
    a.cr(1,4)                       # r4 = 0xffff, invalid deadline sentinel.
    a.b(at(0x60048e58),cond=0)
    a.b(at(0x60048e10))
    helper_bytes = a.build(helper)
    assert len(helper_bytes) == 48
    changes = [
        (at(0x60048df4),struct.pack('<I',branch(at(0x60048df4),helper,condition=0)),
         'Preserve mode-zero active-screen updates; use long sleep policy only with an open sleep window'),
        (at(0x60048e00),struct.pack('<I',branch(at(0x60048e00),window_helper)),
         'Select display deadline only when the sleep window is absent'),
        (at(0x60049014),struct.pack('<I',branch(at(0x60049014),at(0x600490c0))),
         'Skip the no-op diagnostic dispatch; release its dead block for the helper'),
        (helper,helper_bytes,'Active-screen guard and window-aware display-deadline helper in dead diagnostic block'),
    ]
    items=[]
    for addr,after,reason in changes:
        offset=addr-fw.BIAS;before=original[offset:offset+len(after)]
        assert raw[offset:offset+len(after)] == before, f'Unexpected/already patched code at {addr:#x}'
        items.append({'addr':hex(addr),'file_offset':hex(offset),'before':before.hex(),
                      'bytes':after.hex(),'reason':reason})
    return {'database':'offline-'+variant,'variant':variant,'input_sha256':fw.digest(raw),
            'mapping':'VA = file_offset + 0x6000BE54', 'items':items}


def apply(raw, plan):
    assert fw.digest(raw)==plan['input_sha256']
    data=bytearray(raw)
    for item in plan['items']:
        off=int(item['file_offset'],16);before=bytes.fromhex(item['before']);after=bytes.fromhex(item['bytes'])
        assert data[off:off+len(before)]==before and len(before)==len(after)
        data[off:off+len(after)]=after
    struct.pack_into('<I',data,len(data)-8,fw.crc(data[0x41ac:-8]))
    struct.pack_into('<I',data,len(data)-4,fw.crc(data[:-4]))
    assert len(data)==len(raw) and fw.check_crc(data)
    allowed={i for item in plan['items'] for i in range(int(item['file_offset'],16),
             int(item['file_offset'],16)+len(bytes.fromhex(item['bytes'])))}|set(range(len(raw)-8,len(raw)))
    assert all(a==b or i in allowed for i,(a,b) in enumerate(zip(raw,data)))
    assert raw[:0x41ac]==data[:0x41ac]
    return bytes(data)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--apply',action='store_true');args=ap.parse_args()
    for v in fw.VARIANTS:
        raw=(STOCK/v/'BASE.RKW').read_bytes();plan=plan_for(raw,v)
        (HERE/(v+'-patch-plan.json')).write_text(json.dumps(plan,indent=2),encoding='utf-8')
        if args.apply:
            out=apply(raw,plan);(HERE/(v+'-stock-patched.rkw')).write_bytes(out)
            s=locate(raw)['shift']
            (HERE/(v+'-patched-disassembly.txt')).write_text(disassemble(out,0x60048de4+s,0x6004913c+s),encoding='utf-8')
        print(v,plan['input_sha256'],len(plan['items']),'sites; 60 code bytes'+('; applied' if args.apply else '; plan only'))


if __name__=='__main__':main()
