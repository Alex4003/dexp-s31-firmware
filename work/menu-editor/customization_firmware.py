"""Trusted, variant-bound runtime module and guarded native integration."""
from io import BytesIO
from pathlib import Path
import json,struct,sys
from native_patch import Asm,need,u32,target,literal
from options_firmware import branch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'toolchain'))
BIAS=0x6000be54
LAST={};PAYLOADS={}
EXPORTS=('options_paint','options_key','ui_load','reading_descriptor','absolute_font_join','load_screen','customization_reset','reading_label','font_refresh_needed','on_ready')

def match(original,variant,canon,words=12):
    import firmware as fw
    if variant=='SYSTEM':return canon
    source=fw.resource_file('SYSTEM/BASE.RKW')
    def normalized(w):
        if w&0x0e000000==0x0a000000:return w&0xff000000
        if w&0x0f7f0000==0x051f0000:return w&0xff7ff000
        if w&0x0e0f0000==0x020f0000:return w&0xfffff000
        return w
    pattern=[normalized(u32(source,canon+i*4)) for i in range(words)]
    hits=[]
    for a in range(max(0x60010000,canon-0x1000),min(BIAS+len(original)-words*4,canon+0x1000),4):
        if all(normalized(u32(original,a+i*4))==w for i,w in enumerate(pattern)):hits.append(a)
    need(len(hits)==1,'Неоднозначная функция '+hex(canon)+' '+str(hits));return hits[0]

def link(api,variant):
    from elftools.elf.elffile import ELFFile
    from elftools.elf.relocation import RelocationSection
    raw=(HERE/'customization/runtime.o').read_bytes();elf=ELFFile(BytesIO(raw))
    need(elf['e_machine']=='EM_ARM' and elf.elfclass==32 and elf.little_endian,'Не ARM32 ELF')
    image=bytearray(256);bases={};relocations=[]
    sections=list(elf.iter_sections());symbols=elf.get_section_by_name('.symtab')
    for index,s in enumerate(sections):
        if not s['sh_flags']&2 or s.name.startswith('.ARM.exidx'):continue
        align=max(4,s['sh_addralign']);image.extend(bytes((-len(image))%align));bases[index]=len(image)
        image.extend(bytes(s['sh_size']) if s['sh_type']=='SHT_NOBITS' else s.data())
    image.extend(bytes((-len(image))%4));api_at=len(image);image.extend(struct.pack('<48I',*api))
    def address(symbol):
        if symbol.name=='A':return api_at
        idx=symbol['st_shndx'];need(isinstance(idx,int) and idx in bases,'Не разрешён символ '+symbol.name)
        return bases[idx]+symbol['st_value']
    for s in sections:
        if not isinstance(s,RelocationSection) or s['sh_info'] not in bases:continue
        table=elf.get_section(s['sh_link'])
        for r in s.iter_relocations():
            at=bases[s['sh_info']]+r['r_offset'];kind=r['r_info_type'];w=struct.unpack_from('<I',image,at)[0]
            if kind==40:continue
            to=address(table.get_symbol(r['r_info_sym']))
            if kind==2:struct.pack_into('<I',image,at,(to+w)&0xffffffff);relocations.append(at)
            elif kind in (28,29):
                off=w&0xffffff;off=off-(1<<24) if off&(1<<23) else off
                disp=to+off*4-at;need(disp%4==0 and -(1<<25)<=disp<(1<<25),'ELF branch range')
                struct.pack_into('<I',image,at,(w&0xff000000)|((disp//4)&0xffffff))
            elif kind==3:struct.pack_into('<I',image,at,(to+w-at)&0xffffffff)
            else:raise ValueError('Неподдерживаемая релокация ARM '+str(kind))
    exports={s.name:address(s) for s in symbols.iter_symbols() if s.name and isinstance(s['st_shndx'],int) and s['st_shndx'] in bases}
    for name in EXPORTS:need(name in exports,'Нет экспорта '+name)
    reloc_at=len(image);image.extend(struct.pack('<%dI'%len(relocations),*relocations))
    struct.pack_into('<8I',image,0,0x31554344,1 if variant=='SYSTEM' else 2,len(image),reloc_at,len(relocations),api_at,len(EXPORTS),1)
    struct.pack_into('<%dI'%len(EXPORTS),image,32,*(exports[k] for k in EXPORTS))
    return bytes(image),{'exports':exports,'api':api,'api_offset':api_at,'relocation_offset':reloc_at,'relocations':relocations,'object_sha256':__import__('hashlib').sha256(raw).hexdigest()}

def fnv(raw):
    value=2166136261
    for b in raw:value=((value^b)*16777619)&0xffffffff
    return value

def bootstrap(api,bitmap_api,paths,mode,cache,size,reloc_at,reloc_count,hash_value,clean,invalidate,armed=None):
    a=Asm();a.push(0x4ff0);a.sub(13,13,12);a.l(11,cache);a.load(4,11);a.cmp(4,0);a.b('ready',cond=1)
    if armed:
        a.l(0,armed);a.load(1,0);a.cmp(1,1);a.b('ready',cond=1)
        a.mov(1,3);a.store(1,0)  # loading: nested callbacks use R6 fallbacks
    a.mov(5,0)
    for path in paths:
        a.l(0,path);a.l(1,mode);a.call(api[2]);a.mr(5,0);a.cmp(5,0);a.b('opened',cond=1)
    a.b('failure')
    a.mark('opened');a.l(0,size);a.call(api[0]);a.mr(4,0);a.cmp(4,0);a.b('failure',cond=0)
    a.mr(0,4);a.l(1,size);a.mr(2,5);a.call(bitmap_api['read_exact']);a.cmp(0,0);a.b('failure',cond=0)
    a.mr(0,13);a.mov(1,1);a.mov(2,1);a.mr(3,5);a.call(api[4]);a.cmp(0,0);a.b('failure',cond=1)
    a.mr(0,5);a.call(api[3]);a.mov(5,0)
    a.l(6,2166136261);a.mr(7,4);a.l(8,size);a.l(9,16777619)
    a.mark('hash');a.e(0xe4d70001,0xe0260000,0xe0060990);a.sub(8,8,1);a.cmp(8,0);a.b('hash',cond=1)
    a.l(0,hash_value);a.cr(6,0);a.b('failure',cond=1)
    a.l(0,reloc_at);a.e(0xe0847000);a.l(8,reloc_count)
    a.mark('relocate');a.cmp(8,0);a.b('flush',cond=0);a.e(0xe4970004,0xe0841000);a.load(2,1);a.e(0xe0822004);a.store(2,1);a.sub(8,8,1);a.b('relocate')
    a.mark('flush')
    for i in range(4):a.mov(0,i);a.call(clean)
    a.mov(0,0);a.e(0xee070f9a);a.call(invalidate);a.store(4,11)
    if armed:a.l(0,armed);a.mov(1,1);a.store(1,0)
    a.b('ready')
    a.mark('failure');a.cmp(5,0);a.b('closed',cond=0);a.mr(0,5);a.call(api[3])
    a.mark('closed');a.cmp(4,0);a.b('no_free',cond=0);a.mr(0,4);a.call(api[1])
    a.mark('no_free');a.mov(4,0)
    if armed:a.l(0,armed);a.mov(1,2);a.store(1,0)  # no retry from font/paint paths
    a.mark('ready');a.mr(0,4);a.add(13,13,12);a.pop(0x8ff0);return a

def dispatch(loader,offset,fallback):
    a=Asm();a.push(0x403f);a.sub(13,13,4);a.call(loader);a.cmp(0,0);a.l(12,fallback);a.b('go',cond=0)
    a.l(12,offset);a.e(0xe080c00c)
    a.mark('go');a.add(13,13,4);a.pop(0x403f);a.e(0xe12fff1c);return a

def patch(data,original,variant,c,mp,pool,reader,external):
    if not c.get('customization'):return {}
    core=0 if variant=='SYSTEM' else -28
    def mapped(a,n=12):return match(original,variant,a,24 if a==0x601422b0 else n)
    api=[0]*48;api[:13]=[external['api']['malloc'],external['api']['free'],external['api']['open'],external['api']['close'],external['api']['read'],mapped(0x601415a8),mapped(0x601415e0),mapped(0x60141690),mapped(0x60141748),mapped(0x601418fc),mapped(0x60141968),mapped(0x601422b0),mapped(0x60141fd8)]
    api[13:26]=[mapped(0x60080d44),mapped(0x6007f2e4),mapped(0x6007f100),reader['api']['utf_draw'],reader['api']['sid_draw'],reader['api']['utf_width'],reader['api']['bitmap'],reader['api']['clear'],mapped(0x60090584),mapped(0x600836c8),mapped(0x60083eb4),mapped(0x6008405c),mapped(0x60083fa4)]
    hooks=[]
    def prior(entry,name):
        w=u32(data,entry)
        if w>>24==0xea:return target(data,entry)
        a=Asm();a.e(w);a.b(entry+4);return pool.asm(a,'custom original '+name)
    descriptor=mapped(0x600e4dd4,6);join=mapped(0x602c9fe0);opts=mp[0x60029b00];key=mapped(0x60026a84);select=mapped(0x60026888)
    api[26]=prior(descriptor,'reading descriptor');api[27]=mapped(0x60158a58)
    api[28]=target(data,external['loader']);api[29]=0x6036512c if variant=='SYSTEM' else 0x6036552c
    api[30]=prior(join,'font path');api[31]=mapped(0x602cfc14)
    api[32]=literal(original,api[24]+0x54);api[33]=literal(original,api[24]+0x68)
    api[34]=select;api[35]=prior(opts,'options paint');api[36]=prior(key,'options key');api[37]=external['api']['gray']
    import fonts_firmware
    api[38]=BIAS+fonts_firmware.table_offset(original)+3*32
    # This pointer was changed to UIFONT.TTF by the existing R6 font patch.
    need(bytes(data[api[38]-BIAS:api[38]-BIAS+32]).startswith(b'C:\\FONT\\UIFONT.TTF'),'Не сохранён встроенный PressStart R6')
    api[39]=literal(original,select+4)
    count=7 if variant=='SYSTEM' else 8
    need(all(0xa000<=u32(original,api[39]+i*12+4)<0xa358 for i in range(count)),'Не совпал исходный список Опций');api[40]=count
    raw_gray=external.get('native_gray',api[37]);api[41]=literal(original,raw_gray+0x24)
    api[42]=literal(original,raw_gray+4);api[43]=literal(original,raw_gray+0x14)
    api[45]=prior(reader['label'],'centered label')
    # SIDs are read from the verified reading-font table, without changing SID.
    import native_localization
    api[46]=native_localization.SID.get('reader_font_title',0)
    import firmware as fw
    strings=fw.resource_file('RESOURCE/SID/STRINGID.BIN');rus=struct.unpack_from('<I',strings,0x28+9*32+8)[0]
    def sid(text):
        for i in range(0x358):
            n,o=struct.unpack_from('<II',strings,rus+i*8)
            if strings[o:o+n].decode('utf-16le').rstrip('\0')==text:return 0xa000+i
        raise ValueError('Нет SID '+text)
    api[46]=sid('Тип шрифта');api[47]=pool.put(struct.pack('<6H',*(sid(s) for s in ('Arial','Consola','Corbel','Times New Roman','Trebuc','Verdana'))),'custom reading label SIDs')
    payload,meta=link(api,variant)
    PAYLOADS[variant+'/CUSTM.BIN']=payload
    cache=pool.put(bytes(4),'custom runtime pointer');mode=pool.put(b'rb\0','custom module rb')
    paths=[pool.put((drive+':\\'+variant+'\\CUSTM.BIN\0').encode('ascii'),'custom module '+drive) for drive in ('Z','C')]
    clean=mapped(0x602b49f8,8);invalidate=mapped(0x602b4a80,8)
    deferred=c.get('deferred_customization',False)
    armed=pool.put(bytes(4),'custom runtime postboot gate') if deferred else None
    boot=pool.asm(bootstrap(api,{**external['api'],'read_exact':external['read_exact']},paths,mode,cache,len(payload),meta['relocation_offset'],len(meta['relocations']),fnv(payload),clean,invalidate,armed),'custom runtime bootstrap')
    def redirect(entry,export,fallback=None,link=False):
        fallback=prior(entry,export) if fallback is None else fallback
        shim=pool.asm(dispatch(boot,meta['exports'][export],fallback),'custom '+export)
        before=u32(data,entry);after=branch(entry,shim,link=link);struct.pack_into('<I',data,entry-BIAS,after)
        hooks.append({'entry':entry,'before':before,'after':after,'shim':shim,'export':export,'fallback':fallback})
    redirect(opts,'options_paint',api[35]);redirect(key,'options_key',api[36]);redirect(descriptor,'reading_descriptor',api[26]);redirect(join,'absolute_font_join',api[30]);redirect(external['loader'],'load_screen',api[28]);redirect(reader['label'],'reading_label',api[45])
    for canon in (0x60083770,0x6008378c):
        call=api[22]+canon-0x600836c8;need(target(original,call)==api[24],'Не совпала загрузка UI TTF');redirect(call,'ui_load',api[24],True)
    # Apply once more when the main window is ready (the user volume can mount
    # after the earliest UI initialization). Do not rescan on later paints.
    # R7 initialized/reinitialized UI while the boot/font or paint path was
    # active. R8 opens this gate only on input or a power transition after boot.
    main=mapped(0x60050434,24) if deferred else mapped(0x6004fab4);oldmain=prior(main,'main ready')
    noop=pool.put(struct.pack('<II',0xe3a00000,0xe12fff1e),'custom optional noop')
    ready=pool.asm(dispatch(boot,meta['exports']['on_ready'],noop),'custom ready call')
    a=Asm();a.push(0x400f);a.sub(13,13,4)
    if armed:
        a.l(1,armed);a.load(0,1);a.cmp(0,0);a.mov(0,1,cond=0);a.store(0,1,cond=0)
    a.call(ready);a.add(13,13,4);a.pop(0x400f);a.b(oldmain)
    shim=pool.asm(a,'custom main ready');before=u32(data,main);struct.pack_into('<I',data,main-BIAS,branch(main,shim))
    hooks.append({'entry':main,'before':before,'after':branch(main,shim),'shim':shim,'export':'on_ready','fallback':oldmain})
    if deferred:
        # Also arm for users reaching Options directly or pressing power before
        # any main-menu key. Do not initialize UI from a paint callback.
        for export in ('options_paint','options_key','load_screen'):
            hook=next(x for x in hooks if x['export']==export);oldshim=hook['shim'];a=Asm();a.push(0x4003)
            if export.startswith('options'):
                a.half(1,0,0x28);a.l(0,0x2781);a.cr(1,0);a.b('done',cond=1)
            a.l(1,armed);a.load(0,1);a.cmp(0,0);a.mov(0,1,cond=0);a.store(0,1,cond=0)
            a.mark('done');a.pop(0x4003);a.b(oldshim)
            guard=pool.asm(a,'postboot gate '+export);hook['shim']=guard;hook['after']=branch(hook['entry'],guard);struct.pack_into('<I',data,hook['entry']-BIAS,hook['after'])
    # A same-slot selection must still reload after explicit "reread files".
    site=mapped(0x600ec6d4)+0x38
    need(u32(original,site)>>24==0x0a,'Не совпала проверка текущего слота')
    equal=target(original,site);check=pool.asm(dispatch(boot,meta['exports']['font_refresh_needed'],noop),'custom revision query')
    a=Asm();a.b(site+4,cond=1);a.push(0x400f);a.sub(13,13,4);a.call(check);a.mr(12,0);a.add(13,13,4);a.pop(0x400f);a.cmp(12,0);a.b(equal,cond=0);a.b(site+4)
    shim=pool.asm(a,'custom same slot revision');before=u32(data,site);struct.pack_into('<I',data,site-BIAS,branch(site,shim))
    meta['revision_guard']={'entry':site,'before':before,'after':branch(site,shim),'equal':equal,'changed':site+4,'query':check}
    # The reset handler already writes the embedded UI slot. Add a deliberate
    # reset of the separate configuration at its subsequent UI-init call.
    reset=mapped(0x60027234);calls=[a for a in range(reset,reset+0x200,4) if u32(original,a)>>24==0xeb and target(original,a)==api[22]]
    need(len(calls)==1,'Не найдено применение сброса UI')
    clearcfg=pool.asm(dispatch(boot,meta['exports']['customization_reset'],noop),'custom reset config')
    a=Asm();a.push(0x400f);a.sub(13,13,4);a.call(clearcfg);a.add(13,13,4);a.pop(0x400f);a.b(api[22])
    shim=pool.asm(a,'custom factory reset');site=calls[0];before=u32(data,site);struct.pack_into('<I',data,site-BIAS,branch(site,shim,link=True))
    hooks.append({'entry':site,'before':before,'after':branch(site,shim,link=True),'shim':shim,'export':'customization_reset','fallback':api[22]})
    # Guard the vendor opendir failure path before any user folder probing.
    guard=api[8]+0x188;need(u32(original,guard)==0xe587a004,'Не совпала защита открытия папки')
    a=Asm();a.cmp(7,0);a.store(10,7,4,cond=1);a.b(guard+4)
    shim=pool.asm(a,'custom safe directory failure');struct.pack_into('<I',data,guard-BIAS,branch(guard,shim))
    meta.update(bootstrap=boot,cache=cache,hooks=hooks,options_count=count,module_size=len(payload),module_fnv=fnv(payload),module_sha256=fw.digest(payload),safe_opendir=guard,cache_clean=clean,cache_invalidate=invalidate,postboot_gate=armed,ui_init_from_paint=not deferred)
    LAST[variant]=meta;return meta

def resource_images(c):
    if not c.get('customization'):return {}
    from PIL import Image,ImageDraw
    im=Image.new('L',(72,52),255);ImageDraw.Draw(im).rectangle((0,0,71,51),outline=0,width=3)
    return {0xb560:im}
