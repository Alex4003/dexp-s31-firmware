"""Two isolated font probes based on the device-tested selected-size image."""
from pathlib import Path
import hashlib
import json
import struct
import argparse
import firmware as fw

HERE = Path(__file__).resolve().parent
BASE = HERE / 'builds/selected-size-20261130-220501'
EXPECTED = 'e6977b72ffe533bf2ae9641f1e98a370d330638f049f31fae414285c1259166f'
BIAS = fw.BIAS

def word(data, va):
    return struct.unpack_from('<I', data, va-BIAS)[0]

def branch(src, dst, cond=14, link=False):
    assert (dst-src-8) % 4 == 0 and abs(dst-src-8) < 0x2000000
    return (cond<<28) | 0x0a000000 | (int(link)<<24) | (((dst-src-8)//4)&0xffffff)

def target(src, instruction):
    n=instruction & 0xffffff
    if n & 0x800000: n-=0x1000000
    return src+8+n*4

def locate(reference, other, va, length):
    signature=reference[va-BIAS:va-BIAS+length]
    off=other.find(signature)
    assert off>=0 and other.find(signature,off+1)<0, hex(va)
    return off+BIAS

def patch(data, original, reference, variant, kind):
    assert kind in ('arial','black-menu','smooth-menu')
    result=bytearray(data); changes=[]
    def put(va, payload, expected=None):
        off=va-BIAS
        if expected is not None: assert result[off:off+len(payload)]==expected, hex(va)
        changes.append({'va':hex(va),'before':result[off:off+len(payload)].hex(),'after':payload.hex()})
        result[off:off+len(payload)]=payload
    def putword(va, value, expected=None):
        put(va,struct.pack('<I',value),None if expected is None else struct.pack('<I',expected))
    if kind=='arial':
        for va,length,old,new in [(0x6008eb34,16,0xe3a00003,0xe3a00001),
                                  (0x600272d0,12,0xe3a08003,0xe3a08001)]:
            site=locate(reference,original,va,length)
            putword(site,new,old)
    else:
        shift=0 if variant=='SYSTEM' else -28
        cave=0x600501e8+shift
        assert word(result,0x600501e4+shift)==branch(0x600501e4+shift,0x60050424+shift)
        # This baseline has no renamed labels; cave is unused except selected-size helper at 503A0.
        assert result[cave-BIAS:0x60050354+shift-BIAS]==original[cave-BIAS:0x60050354+shift-BIAS]
        glyph=locate(reference,original,0x60075c04,0xd0)
        call=locate(reference,original,0x60079278,20)+16
        assert target(call,word(result,call))==glyph
        dispatcher=cave+8; clone=dispatcher+16
        payload=bytearray(bytes.fromhex('ff00e100ffff0800'))
        words=[0xe5d3c002,0xe35c00e1,branch(dispatcher+8,clone,cond=0),branch(dispatcher+12,glyph)]
        payload.extend(struct.pack('<4I',*words))
        body=bytearray(original[glyph-BIAS:glyph-BIAS+0xd0])
        # Include the terminal branch at +0xCC; source function ends at +0xD0.
        assert len(body)==0xd0 and word(original,glyph)==0xe92d41f0
        assert struct.unpack_from('<I',body,0x94)[0]==0xe26550ff
        if kind=='black-menu':
            struct.pack_into('<I',body,0x94,0xe3a05000)  # coverage >10 -> black
        for off in range(0,len(body),4):
            w=struct.unpack_from('<I',body,off)[0]
            if w & 0x0e000000==0x0a000000:
                old_target=target(glyph+off,w)
                assert glyph<=old_target<glyph+len(body)
                assert target(clone+off,w)==clone+(old_target-glyph)
        if kind=='smooth-menu':
            helper=clone+len(body)
            struct.pack_into('<I',body,0x94,branch(clone+0x94,helper))
            # Preserve r0 and LR; r5 becomes g*(g+1)//256, where g=255-coverage.
            # No flags changed, no calls, and the original pixel-store path is retained.
            tone=[0xe52d0004,0xe26550ff,0xe2850001,0xe0050590,
                  0xe1a05425,0xe49d0004,branch(helper+24,clone+0x98)]
            assert target(clone+0x94,struct.unpack_from('<I',body,0x94)[0])==helper
            body.extend(struct.pack('<7I',*tone))
        payload.extend(body)
        assert cave+len(payload)<=0x600503a0+shift
        put(cave,payload)
        ptrsite=0x6004fcd4+shift
        oldptr=word(result,ptrsite)
        assert result[oldptr-BIAS:oldptr-BIAS+8]==bytes.fromhex('ff000800ffff0800')
        putword(ptrsite,cave,oldptr)
        putword(call,branch(call,dispatcher,link=True),word(original,call))
        assert target(call,word(result,call))==dispatcher
        # Preserve the already device-tested helper exactly.
        h=0x600503a0+shift-BIAS
        assert result[h:h+28]==data[h:h+28]
    for pos,start,end in [(len(result)-8,0x41ac,len(result)-8),(len(result)-4,0,len(result)-4)]:
        putword(pos+BIAS,fw.crc(result[start:end]))
    assert fw.check_crc(result)
    allowed=bytearray(len(data))
    for c in changes:
        off=int(c['va'],16)-BIAS; allowed[off:off+len(bytes.fromhex(c['after']))]=b'\1'*len(bytes.fromhex(c['after']))
    assert all(a==b or allowed[i] for i,(a,b) in enumerate(zip(data,result)))
    return bytes(result),changes

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--kind',choices=['arial','black-menu','smooth-menu'])
    args=parser.parse_args()
    image=(BASE/'firmware.img').read_bytes()
    assert fw.digest(image)==EXPECTED and hashlib.md5(image[:-32]).hexdigest().encode()==image[-32:]
    reference=(fw.SOURCE/'firmware/SYSTEM/BASE.RKW').read_bytes()
    for kind in ([args.kind] if args.kind else ['arial','black-menu']):
        out=HERE/'builds'/('font-probe-20261201-'+kind)
        assert not out.exists(),str(out)
        print('Building '+kind,flush=True)
        before=image[fw.VOLUME:-32]; volume=fw.Fat16(before); entries=volume.files(); replacements={}; patches={}
        for variant in fw.VARIANTS:
            name=variant+'/BASE.RKW'; _,chain,size=entries[name]
            old=volume.read(chain,size)
            original=(fw.SOURCE/'firmware'/variant/'BASE.RKW').read_bytes()
            assert fw.digest(original)==fw.VARIANTS[variant][2]
            replacements[name],patches[name]=patch(old,original,reference,variant,kind)
            volume.write(entries[name],replacements[name])
        cursor=0
        for start,end in sorted(volume.allowed):
            assert before[cursor:start]==volume.data[cursor:start]
            cursor=max(cursor,end)
        assert before[cursor:]==volume.data[cursor:]
        final_entries=volume.files(); assert final_entries==entries
        for name,(_,chain,size) in entries.items():
            expected=replacements.get(name)
            if expected is None: expected=b''.join(before[volume.offset(k):volume.offset(k)+4096] for k in chain)[:size]
            assert volume.read(chain,size)==expected,name
        result=bytearray(image);result[fw.VOLUME:-32]=volume.data
        result[-32:]=hashlib.md5(result[:-32]).hexdigest().encode()
        assert result[:fw.VOLUME]==image[:fw.VOLUME] and len(result)==len(image)
        sha=fw.digest(result)
        out.mkdir()
        image_path=out/fw.image_filename(out.name)
        image_path.write_bytes(result)
        assert fw.digest(image_path.read_bytes())==sha
        (out/'project.json').write_bytes((BASE/'project.json').read_bytes())
        manifest={'experiment':kind,'runtime_tested':False,'baseline_sha256':EXPECTED,'sha256':sha,'patches':patches,'image_filename':image_path.name,
                  'checks':{'rkw_crc':True,'outer_md5':True,'other_files_unchanged':True,'fat_layout_unchanged':True,'bounded_changes':True,'boot_unchanged':True,'disk_readback':True},
                  'note':'project.json describes menu geometry only; reproduce font probe using build_font_probes.py.'}
        (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
        (out/'SHA256SUMS.txt').write_text(sha+'  '+image_path.name+'\n',encoding='ascii')
        print(kind+' '+sha,flush=True)

if __name__=='__main__':main()
