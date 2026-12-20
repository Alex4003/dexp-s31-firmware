"""Offline font policy survey using actual KRLD virtual addresses."""
from pathlib import Path
import json,re,struct,sys

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path[:0]=[str(ROOT/'work/menu-editor'),str(ROOT/'work/toolchain'),str(ROOT/'work/re/lib')]
import firmware as fw,capstone
from native_patch import target,literal
BIAS=fw.BIAS
MD=capstone.Cs(capstone.CS_ARCH_ARM,capstone.CS_MODE_ARM)
BUILDS=ROOT/'work/menu-editor/builds'


def load_build(name):
    folder=BUILDS/name;m=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
    image=(folder/m['image_filename']).read_bytes()
    assert fw.digest(image)==m['output_sha256']
    volume=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=volume.files();out={}
    for variant in fw.VARIANTS:
        _,chain,n=entries[variant+'/BASE.RKW'];out[variant]=volume.read(chain,n)
    return out,m


def word(raw,addr):return struct.unpack_from('<I',raw,addr-BIAS)[0]
def immediate(w):
    v=w&255;n=((w>>8)&15)*2
    return ((v>>n)|(v<<(32-n if n else 32)))&0xffffffff


def xrefs(raw):
    refs={}
    for off in range(0x41ac,len(raw)-8,4):
        w=struct.unpack_from('<I',raw,off)[0];pc=BIAS+off;dest=None
        if w&0x0f7f0000==0x051f0000:
            pool=pc+8+((w&4095) if w&0x800000 else -(w&4095))
            if 0<=pool-BIAS<len(raw)-4:dest=word(raw,pool)
        elif w&0x0fff0000 in (0x028f0000,0x024f0000):
            dest=pc+8+(immediate(w) if w&0x00400000==0 else -immediate(w))
        if dest is not None:refs.setdefault(dest,[]).append(pc)
    return refs


def dis(raw,a,n=64):
    lines=[]
    for i in MD.disasm(raw[a-BIAS:a-BIAS+4*n],a):
        extra=''
        w=int.from_bytes(i.bytes,'little')
        if w&0x0f7f0000==0x051f0000:
            pool=i.address+8+((w&4095) if w&0x800000 else -(w&4095))
            if 0<=pool-BIAS<len(raw)-4:
                value=word(raw,pool);extra=f' ; literal={value:#x}'
                if 0<=value-BIAS<len(raw):extra+=' '+repr(raw[value-BIAS:value-BIAS+80].split(b'\0')[0])
        lines.append(f'{i.address:08x} {i.bytes.hex()} {i.mnemonic:8} {i.op_str}{extra}')
    return '\n'.join(lines)


def calls_to(raw,addr):
    out=[]
    for off in range(0x41ac,len(raw)-8,4):
        w=struct.unpack_from('<I',raw,off)[0]
        if w&0x0e000000==0x0a000000 and target(raw,off+BIAS)==addr:out.append(off+BIAS)
    return out


def main():
    result={}
    for label,build in [('r10','sleep-timers-r10-20261207'),('r10-1-v2','sleep-timers-v2-r10-1-20261207')]:
        files,m=load_build(build);folder=HERE/label;folder.mkdir(exist_ok=True)
        result[label]={'image_sha256':m['output_sha256'],'files':{}}
        for variant,raw in files.items():
            (folder/(variant+'.rkw')).write_bytes(raw)
            refs=xrefs(raw);strings=[]
            for hit in re.finditer(rb'[\x20-\x7e]{5,}',raw):
                value=hit.group().decode('ascii')
                if re.search(r'font\.|antialias|smooth|hinting|embolden',value,re.I):
                    # Packed instruction/literal bytes can be printable immediately
                    # before an ASCIIZ property. Anchor the actual property name.
                    match=re.search(r'(?:crengine\.)?(?:font\.[A-Za-z0-9._]+)|antialiasing|smooth|hinting',value,re.I)
                    trim=match.start() if match else 0;va=hit.start()+trim+BIAS
                    strings.append({'address':hex(va),'value':value[trim:],'xrefs':[hex(x) for x in refs.get(va,[])]})
            result[label]['files'][variant]={'sha256':fw.digest(raw),'strings':strings}
            if label=='r10-1-v2' and variant=='SYSTEM':
                chunks=[]
                for string in strings:
                    if not string['xrefs']:continue
                    for x in string['xrefs']:
                        chunks.append(string['value']+'\n'+dis(raw,int(x,16)-24,40))
                (folder/'property-xrefs.txt').write_text('\n\n'.join(chunks),encoding='utf-8')
                meta=json.loads((ROOT/'work/dexp-customization-r10-1/SYSTEM.json').read_text())
                api=meta['api'];chosen={key:val for key,val in api.items() if key.startswith(('font_','ft_')) or key=='ui_init'}
                (folder/'font-api.json').write_text(json.dumps(chosen,indent=2),encoding='utf-8')
                chunks=[f'{key} {addr:#x}\n'+dis(raw,addr,110) for key,addr in chosen.items() if key not in ('ft_error','ft_face')]
                chunks.extend([f'GUI {addr:#x}\n'+dis(raw,addr,n) for addr,n in [(0x60075c04,52),(0x600790f0,130),(0x6008eb20,105)]])
                (folder/'font-functions.txt').write_text('\n\n'.join(chunks),encoding='utf-8')
    (HERE/'survey.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({label:{v:{'sha256':x['sha256'],'properties':x['strings']} for v,x in row['files'].items()} for label,row in result.items()},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
