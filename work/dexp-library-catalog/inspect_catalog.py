"""Read-only survey of the pinned R11.1 catalogue and native metadata paths."""
from pathlib import Path
import sys,re,json,struct,hashlib,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path[:0]=[str(ROOT/'work/menu-editor'),str(ROOT/'work/re/lib'),str(ROOT/'work/toolchain')]
import firmware as fw
from native_patch import target,u32,literal
from capstone import Cs,CS_ARCH_ARM,CS_MODE_ARM
MD=Cs(CS_ARCH_ARM,CS_MODE_ARM)
def dis(raw,lo,count=70):
    out=[]
    for i in MD.disasm(raw[lo-fw.BIAS:lo-fw.BIAS+count*4],lo):
        extra='';w=int.from_bytes(i.bytes,'little')
        if w&0x0f7f0000==0x051f0000:
            pool=i.address+8+((w&4095) if w&0x800000 else -(w&4095))
            if 0<=pool-fw.BIAS<len(raw)-4:
                value=u32(raw,pool);extra=f' ; literal {value:#x}'
                if 0<=value-fw.BIAS<len(raw):extra+=' '+repr(raw[value-fw.BIAS:value-fw.BIAS+90].split(b'\0')[0])
        elif w&0x0e000000==0x020f0000:
            pass
        out.append(f'{i.address:08x} {i.mnemonic:8} {i.op_str}{extra}')
    return '\n'.join(out)
def refs(raw):
    found={}
    for off in range(0x41ac,len(raw)-8,4):
        w=struct.unpack_from('<I',raw,off)[0];pc=fw.BIAS+off;dest=None
        if w&0x0f7f0000==0x051f0000:
            pool=pc+8+((w&4095) if w&0x800000 else -(w&4095))
            if 0<=pool-fw.BIAS<len(raw)-4:dest=u32(raw,pool)
        elif w&0x0fff0000 in (0x028f0000,0x024f0000):
            v=w&255;n=((w>>8)&15)*2;v=((v>>n)|(v<<(32-n if n else 32)))&0xffffffff
            dest=pc+8+(v if w&0x00400000==0 else -v)
        if dest is not None:found.setdefault(dest,[]).append(pc)
    return found
def main():
    baseline=json.loads((ROOT/'work/BASELINE.json').read_text(encoding='utf-8'));image=(ROOT/baseline['image_path']).read_bytes()
    assert fw.digest(image)==baseline['sha256'];v=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=v.files()
    result={'baseline':baseline,'files':{},'cards':[],'sid_matches':[]}
    keywords=re.compile(rb'author|genre|bk_mdb|bookshelf|BOOKMDB|BookInfo|FILEINFO|FILESORT|Ftree|doc\.props|title-info|book-title|dc:subject|dc:creator|\bsubject\b',re.I)
    for variant in fw.VARIANTS:
        e=entries[variant+'/BASE.RKW'];raw=v.read(e[1],e[2]);(HERE/(variant+'.rkw')).write_bytes(raw);xrefs=refs(raw);strings=[]
        for hit in re.finditer(rb'[\x20-\x7e]{4,}\x00',raw):
            if not keywords.search(hit.group()):continue
            start=hit.start();text=hit.group()[:-1].decode('ascii');r=xrefs.get(fw.BIAS+start,[])
            strings.append({'va':hex(fw.BIAS+start),'text':text,'refs':[hex(x) for x in r]})
        result['files'][variant]={'sha256':fw.digest(raw),'strings':strings}
        chunks=[]
        for s in strings:
            if s['refs'] and re.search(r'bk_mdb|bookshelf|author|genre|BookInfo|BOOKMDB',s['text'],re.I):
                for site in s['refs']:chunks.append(s['text']+'\n'+dis(raw,int(site,16)-24,52))
        (HERE/(variant+'-metadata-xrefs.txt')).write_text('\n\n'.join(chunks),encoding='utf-8')
    e=entries['RESOURCE/SID/STRINGID.BIN'];strings=v.read(e[1],e[2]);rus=struct.unpack_from('<I',strings,0x28+9*32+8)[0]
    for sid in range(0xa000,0xa400):
        at=rus+(sid-0xa000)*8
        if at+8>len(strings):break
        n,o=struct.unpack_from('<II',strings,at)
        if n>10000 or o+n>len(strings):continue
        text=strings[o:o+n].decode('utf-16le',errors='replace').rstrip('\0')
        if re.search(r'автор|жанр|папк|каталог|сорт|алфав|полк|книг|файл|обнов',text,re.I):result['sid_matches'].append({'sid':hex(sid),'text':text})
    for p in (ROOT/'с карты памяти/BookInformations').rglob('*.info'):
        raw=p.read_bytes();doc=ET.fromstring(raw);fields={e.tag.split('}')[-1]:e.text for e in doc.iter() if len(e)==0}
        result['cards'].append({'path':str(p.relative_to(ROOT)),'sha256':fw.digest(raw),'fields':fields})
    (HERE/'survey.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'baseline':baseline['version'],'files':{v:{'sha256':r['sha256'],'matches':len(r['strings'])} for v,r in result['files'].items()},'cards':len(result['cards']),'sid_matches':result['sid_matches']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
