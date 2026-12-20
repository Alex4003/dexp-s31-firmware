"""R9.2: coordinate focus and explicit, postboot BMP file selection."""
from pathlib import Path
import json,struct,sys,importlib.util
HERE=Path(__file__).resolve().parent;EDITOR=HERE.parent/'menu-editor';sys.path.insert(0,str(EDITOR))
import firmware as fw,native_patch as np,minimal_theme as mt,native_screens as scenes,customization_firmware as custom
from native_patch import Asm,BIAS,need,u32,literal,target
from options_firmware import branch
from customization_firmware import match
from external_screens import fragmented,loader
import module
BASE_DIR=EDITOR/'builds/sleep-only-r9-1-20261204'
BASE_HASH='dc9ebb4eb4b84f2b6c6f4998744ee996265ae66384c4c009a9857a7842779de6'
NAME='sleep-picker-r9-2-20261204';ROOT=0x2781;CHOICE=0x6a20
NORMAL=26;SELECTED=29;LEFT=48;FRAME_X=32;FIRST_Y=112;PITCH=96

def small_fragments(pool,a,name):
    # Same relocation rules as the existing fragmenter, with shorter chunks
    # for the final small holes in the already verified R9 reserve.
    chunks=[];start=0
    while start<len(a.words):
        for n in range(min(64,len(a.words)-start),0,-1):
            stop=start+n;lits=[f for f in a.fix if f[1]=='l' and start<=f[0]<stop];size=(n+1+len(lits))*4
            if any(b-x>=size for x,b in pool.spans):break
        else:raise ValueError('ARM reserve exhausted: '+name)
        address=pool.put(bytes(size),name+' fragment '+str(len(chunks)));chunks.append((start,stop,address,lits));start=stop
    def at(i):
        start,stop,address,_=next(c for c in chunks if c[0]<=i<c[1]);return address+(i-start)*4
    for ci,(start,stop,address,lits) in enumerate(chunks):
        words=a.words[start:stop]+[branch(address+(stop-start)*4,chunks[ci+1][2]) if ci+1<len(chunks) else 0xe7f000f0]
        positions={f[0]:(stop-start+1+j) for j,f in enumerate(lits)}
        for i,kind,*args in a.fix:
            if not start<=i<stop:continue
            if kind=='b':
                dest,cond,link=args;dest=at(a.labels[dest]//4) if isinstance(dest,str) else dest;words[i-start]=branch(at(i),dest,condition=cond,link=link)
            else:
                reg,index=args;off=address+positions[i]*4-(at(i)+8);need(0<=off<4096,'small literal');words[i-start]=0xe59f0000|reg<<12|off
        words.extend(a.pool[f[3]] for f in lits);raw=struct.pack('<%dI'%len(words),*words);pool.data[address-BIAS:address-BIAS+len(raw)]=raw
    return chunks[0][2]

def frame(fill):
    a=Asm();a.push(0x4010);a.sub(13,13,8);a.mr(4,1)
    a.mov(0,32);a.sh(0,13);a.sh(4,13,2);a.l(0,680);a.sh(0,13,4);a.mov(0,68);a.sh(0,13,6)
    a.mr(0,13);a.mov(1,0);a.call(fill)
    a.mov(0,35);a.sh(0,13);a.add(0,4,3);a.sh(0,13,2);a.l(0,674);a.sh(0,13,4);a.mov(0,62);a.sh(0,13,6)
    a.mr(0,13);a.mov(1,255);a.call(fill)
    a.mov(0,1);a.add(13,13,8);a.pop(0x8010);return a

def configured(strict,api,rb,pth):
    # R9 sleep passes r0=fixed legacy path, r1=the SLEEP.SET volume path.
    # SLEEP.PTH is a bounded UTF16 record; it is read only on a sleep request.
    a=Asm();a.push(0x47f0);a.sub(13,13,512);a.mr(4,0);a.half(5,1)
    a.l(0,pth);a.mr(1,13)
    a.mark('copy');a.half(2,0);a.sh(2,1);a.add(0,0,2);a.add(1,1,2);a.cmp(2,0);a.b('copy',cond=1)
    a.sh(5,13);a.mr(0,13);a.l(1,rb);a.call(api['open']);a.mr(6,0);a.cmp(6,0);a.b('legacy',cond=0)
    a.mr(0,13);a.mov(1,1);a.mov(2,512);a.mr(3,6);a.call(api['read']);a.mr(7,0);a.mr(0,6);a.call(api['close'])
    a.cmp(7,18);a.b('bad',cond=3);a.load(0,13);a.l(1,0x31504c53);a.cr(0,1);a.b('bad',cond=1)
    a.half(8,13,4);a.cmp(8,4);a.b('bad',cond=3);a.cmp(8,240);a.b('bad',cond=2)
    a.e(0xe1a00088);a.add(0,0,10);a.cr(0,7);a.b('bad',cond=1);a.add(9,13,8)
    a.half(0,9);a.cmp(0,68);a.b('drive',cond=0);a.cmp(0,69);a.b('bad',cond=1)
    a.mark('drive');a.half(0,9,2);a.cmp(0,58);a.b('bad',cond=1);a.half(0,9,4);a.cmp(0,92);a.b('bad',cond=1)
    a.mr(10,9);a.mr(6,8)
    a.mark('char');a.half(0,10);a.cmp(0,32);a.b('bad',cond=3);a.add(10,10,2);a.sub(6,6,1);a.cmp(6,0);a.b('char',cond=1)
    a.half(0,10);a.cmp(0,0);a.b('bad',cond=1);a.mr(0,9);a.call(strict);a.b('done')
    a.mark('legacy');a.mr(0,4);a.call(strict);a.cmp(0,0);a.b('done',cond=1)
    a.mr(0,4);a.mr(1,13)
    a.mark('copy_e');a.half(2,0);a.sh(2,1);a.add(0,0,2);a.add(1,1,2);a.cmp(2,0);a.b('copy_e',cond=1)
    a.mov(0,69);a.sh(0,13);a.mr(0,13);a.call(strict);a.b('done')
    a.mark('bad');a.mov(0,0)
    a.mark('done');a.add(13,13,512);a.pop(0x87f0);return a

def key_entry(old,normalize,boot,offset,invalidate):
    # Only the new third row loads the optional picker. Root menu, normal keys
    # and existing stock/disk selection keep their R9 key handler.
    a=Asm();a.half(12,0,0x28);a.l(3,CHOICE);a.cr(12,3);a.b(old,cond=1)
    a.push(0x403f);a.sub(13,13,4);a.mr(4,0);a.load(5,4,0x18);a.half(0,5,0x24);a.cmp(0,2);a.b('original',cond=1)
    a.e(0xe1b00821);a.b('original',cond=1);a.mr(0,1);a.call(normalize);a.l(1,0x102);a.cr(0,1);a.b('original',cond=1)
    a.call(boot);a.cmp(0,0);a.b('failed',cond=0);a.l(12,offset);a.e(0xe080c00c);a.mr(0,4);a.e(0xe12fff3c);a.cmp(0,0);a.b('ok',cond=1)
    a.mark('failed');a.mov(0,1);a.store(0,5,0x44);a.mr(0,4);a.mov(1,1);a.call(invalidate)
    a.mark('ok');a.add(13,13,4);a.pop(0x403f);a.mov(0,1);a.e(0xe12fff1e)
    a.mark('original');a.add(13,13,4);a.pop(0x403f);a.b(old);return a

def paint92(api,m,pick,bitmap):
    # Derive from the proven R9.1 painter and relocate only its local fixups.
    spec=importlib.util.spec_from_file_location('r91_paint',HERE.parent/'dexp-sleep-r9-1/native_sleep.py');r91=importlib.util.module_from_spec(spec);spec.loader.exec_module(r91)
    a=r91.paint({**api,'bitmap':bitmap},m['oldpaint'],m['strings']['title'],m['strings']['stock'],m['strings']['disk'],m['strings']['error'],m['table'],m['count'],m['draw'])
    # Choice count: MOVNE r8,2 -> 3; third row text branches to same UTF16 draw.
    at=a.words.index(0x13a08002);a.words[at]=0x13a08003
    insert=a.labels['choice']//4;extra=Asm();extra.cmp(7,2);extra.l(1,pick);extra.mov(3,1);extra.b('text',cond=0)
    n=len(extra.words);oldwords=a.words;oldfix=a.fix
    a.words=oldwords[:insert]+extra.words+oldwords[insert:]
    a.labels={k:v+(n*4 if v//4>=insert else 0) for k,v in a.labels.items()}
    # "choice" must enter the new prologue, not jump over it.
    a.labels['choice']=insert*4
    a.fix=[(i+(n if i>=insert else 0),kind,*args) for i,kind,*args in oldfix]
    for i,kind,*args in extra.fix:
        if kind=='l':args[1]+=len(a.pool)
        a.fix.append((insert+i,kind,*args))
    a.pool.extend(extra.pool)
    return a

def prepare_variant(raw,v,m,c):
    original=fw.resource_file(v+'/BASE.RKW');data=bytearray(raw);r6=json.loads((HERE.parent/'dexp-repair-r8/stable'/(v+'.json')).read_text())
    native=np.patch(bytearray(original),original,v,c)
    # Root Options static descriptors cannot be reached: the complete root
    # paint is intercepted by R9 for this ID; power/clock descriptors stay.
    dead_options=[x for x in native['allocations'] if x['name'] in ('descriptor options','localized fields options')]
    bmp=[x for x in r6['allocations'] if x['name'].startswith('external BMP decoder fragment')]
    released=[]
    kept=[x for x in m['allocations'] if x not in released]
    spans=[tuple(s) for s in m['reserves']]+[(x['address'],x['address']+x['size']) for x in dead_options+bmp]
    spans=sorted(spans)
    # Preserve the old decoder entry as a branch to the new configured loader.
    occupied=kept+[{'address':m['oldload'],'size':4}]
    for x in occupied:
        lo,hi=x['address'],x['address']+x['size'];free=[]
        for a,b in spans:
            if hi<=a or lo>=b:free.append((a,b))
            else:
                if a<lo:free.append((a,lo))
                if hi<b:free.append((hi,b))
        spans=free
    merged=[]
    for a,b in sorted(spans):
        if merged and merged[-1][1]==a:merged[-1][1]=b
        else:merged.append([a,b])
    spans=merged
    pool=mt.CodePool.__new__(mt.CodePool);pool.data=data;pool.spans=[list(s) for s in spans];pool.allocations=[]
    safe_spans=[s.copy() for s in pool.spans];api=dict(m['api']);api.update(r6['reader']['api'])
    pick=pool.put('Выбрать файл\0'.encode('utf-16le'),'picker choice label')
    rb=next(x['address'] for x in r6['allocations'] if x['name']=='external BMP read mode');exact=r6['external_screens']['read_exact']
    emit=lambda a,name:small_fragments(pool,a,name)
    strict=emit(loader(api,exact,rb,0,True),'picker strict BMP')
    rect=pool.asm(frame(api['fill']),'coordinate focus frame')
    pth=pool.put('D:\\SLEEP.PTH\0'.encode('utf-16le'),'sleep path record name')
    cfg=emit(configured(strict,api,rb,pth),'configured sleep BMP')
    api.update(frame=rect,decode=strict,mode_write=m['write'],opendir=match(original,v,0x60141748),readdir=match(original,v,0x601418fc),closedir=match(original,v,0x60141968),rename=match(original,v,0x601422b0,24),unlink=match(original,v,0x60141fd8))
    payload,pm=module.build(api,v)
    (HERE/(v+'-SLEEP.BIN')).write_bytes(payload)
    cache=pool.put(bytes(4),'picker module cache');path=pool.put(('C:\\'+v+'\\SLEEP.BIN\0').encode('ascii'),'picker internal module path')
    av=[api['malloc'],api['free'],api['open'],api['close'],api['read']]+[0]*43
    ba=custom.bootstrap(av,{'read_exact':exact},[path],rb,cache,len(payload),pm['relocation_offset'],len(pm['relocations']),custom.fnv(payload),match(original,v,0x602b49f8,8),match(original,v,0x602b4a80,8))
    # Exact expected length plus FNV bind executable bytes. Extra trailing
    # bytes are ignored, never executed; avoid the redundant EOF probe.
    start=next(i for i in range(len(ba.words)-7) if ba.words[i:i+4]==[0xe1a0000d,0xe3a01001,0xe3a02001,0xe1a03005]);end=start+7
    ba.words=ba.words[:start]+ba.words[end:];ba.labels={k:v-28 if v//4>=end else v for k,v in ba.labels.items()}
    ba.fix=[(i-7 if i>=end else i,kind,*args) for i,kind,*args in ba.fix if not start<=i<end]
    boot=emit(ba,'picker explicit load')
    kspec=importlib.util.spec_from_file_location('r9_input',HERE.parent/'dexp-sleep-r9/native_sleep.py');r9=importlib.util.module_from_spec(kspec);kspec.loader.exec_module(r9)
    ka=r9.key(m['api'],m['oldkey'],m['count'],m['create'],m['write'])
    keychunks=sorted([x for x in m['allocations'] if x['name'].startswith('sleep key fragment')],key=lambda x:int(x['name'].rsplit(' ',1)[1]))
    kat=lambda i:keychunks[i//64]['address']+(i%64)*4
    apply_site=kat(ka.labels['apply']//4);done_site=kat(ka.labels['done']//4)
    a=Asm();a.half(0,6,0x24);a.cmp(0,2);a.b('load',cond=0);a.b(apply_site+4)
    a.mark('load');a.call(boot);a.cmp(0,0);a.b('failed',cond=0);a.l(12,pm['exports']['open_picker']);a.e(0xe080c00c);a.mr(0,4);a.e(0xe12fff3c);a.cmp(0,0);a.b(done_site,cond=1)
    a.mark('failed');a.mov(0,1);a.store(0,6,0x44);a.mr(0,4);a.mov(1,1);a.call(api['invalidate']);a.b(done_site)
    enter=emit(a,'picker explicit choice')
    # Preserve the hardware-tested R9.1 painter and change only its frame call,
    # child count, and third-row label. Its old text/layout code stays in place.
    spec=importlib.util.spec_from_file_location('r91_layout',HERE.parent/'dexp-sleep-r9-1/native_sleep.py');r91=importlib.util.module_from_spec(spec);spec.loader.exec_module(r91)
    text=m['strings'];pa=r91.paint(m['api'],m['oldpaint'],text['title'],text['stock'],text['disk'],text['error'],m['table'],m['count'],m['draw'])
    chunks=sorted([x for x in m['allocations'] if x['name'].startswith('sleep paint fragment')],key=lambda x:int(x['name'].rsplit(' ',1)[1]))
    at=lambda i:chunks[i//64]['address']+(i%64)*4
    choice_site=at(pa.labels['choice']//4);text_site=at(pa.labels['text']//4)
    a=Asm();a.cmp(7,2);a.l(1,pick);a.mov(3,1);a.b(text_site,cond=0);a.cmp(7,0);a.b(choice_site+4)
    third=emit(a,'picker third label');painted=m['paint']
    guard=api['opendir']+0x188;need(u32(data,guard)==0xe587a004,'opendir guard mismatch')
    a=Asm();a.cmp(7,0);a.store(10,7,4,cond=1);a.b(guard+4);safe=pool.asm(a,'picker safe opendir')
    edits=[]
    def edit(entry,after):
        before=u32(data,entry);struct.pack_into('<I',data,entry-BIAS,after);edits.append({'address':entry,'before':before,'after':after})
    edit(guard,branch(guard,safe));edit(m['oldload'],branch(m['oldload'],cfg));need(u32(data,apply_site)==0xe1d602b4,'key apply');edit(apply_site,branch(apply_site,enter))
    need(u32(data,choice_site)==0xe3570000,'choice entry');edit(choice_site,branch(choice_site,third))
    count_site=at(pa.words.index(0x13a08002));need(u32(data,count_site)==0x13a08002,'paint choice count');edit(count_site,0x13a08003)
    raster_calls=[i for i,kind,*args in pa.fix if kind=='b' and args[0]==m['api']['bitmap']]
    need(len(raster_calls)==2,'paint raster calls');frame_site=at(raster_calls[1]);need(target(data,frame_site)==m['api']['bitmap'],'frame call');edit(frame_site,branch(frame_site,rect,link=True))
    # The original key code's two-row child wrap becomes three rows. No other
    # R9 navigation or stock/disk commit branch is changed.
    candidates=[]
    for x in m['allocations']:
        if x['name'].startswith('sleep key fragment'):
            for at in range(x['address'],x['address']+x['size'],4):
                if u32(data,at)==0x13a01002:candidates.append(at)
    need(len(candidates)==1,'choice count pattern mismatch');edit(candidates[0],0x13a01003)
    struct.pack_into('<I',data,len(data)-8,fw.crc(data[0x41ac:-8]));struct.pack_into('<I',data,len(data)-4,fw.crc(data[:-4]));need(fw.check_crc(data),'BASE CRC')
    return bytes(data),{**m,'base_sha256':fw.digest(raw),'output_sha256':fw.digest(data),'allocations':kept+pool.allocations,'new_allocations':pool.allocations,'new_reserves':safe_spans,'released_picker_code':bmp,'released_options_data':dead_options,'edits':edits,'paint':painted,'entry_key':m['key'],'picker_apply':enter,'frame':rect,'configured':cfg,'strict':strict,'module_loader':boot,'module_cache':cache,'module':{**pm,'sha256':fw.digest(payload),'fnv':custom.fnv(payload)},'pick_label':pick,'free_bytes':sum(b-a for a,b in pool.spans),'api':api,'no_boot_hooks':True,'picker_loaded_only_on_explicit_input':True}

def prepare():
    manifest=json.loads((BASE_DIR/'manifest.json').read_text(encoding='utf-8'));image=(BASE_DIR/manifest['image_filename']).read_bytes();need(fw.digest(image)==BASE_HASH,'R9.1 hash')
    vol=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=vol.files();c=json.loads((EDITOR/'builds/minimal-r6-1-poweroff-usb-20261204/project.json').read_text(encoding='utf-8'))
    for v in fw.VARIANTS:
        _,chain,size=entries[v+'/BASE.RKW'];raw=vol.read(chain,size);m=json.loads((BASE_DIR/(v+'.json')).read_text())
        result,meta=prepare_variant(raw,v,m,c);(HERE/(v+'.rkw')).write_bytes(result);(HERE/(v+'.json')).write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
        print(v,fw.digest(result),'module',meta['module']['size'],'free',meta['free_bytes'],flush=True)
if __name__=='__main__':prepare()
