"""R9.6: reading font bindings and low-battery panel; R9.5 UI retained."""
from pathlib import Path
import json,struct,sys,importlib.util
HERE=Path(__file__).resolve().parent;EDITOR=HERE.parent/'menu-editor';sys.path.insert(0,str(EDITOR))
import firmware as fw,native_patch as np,minimal_theme as mt,native_screens as scenes,customization_firmware as custom
from native_patch import Asm,BIAS,need,u32,literal,target
from options_firmware import branch
from customization_firmware import match
from external_screens import fragmented,loader
import module
import render_patch
import catalog_patch
SOURCE_DIR=EDITOR/'builds/sleep-picker-r9-3-20261204'
SOURCE_HASH='e18032848d8c8b4d89a07cdd968bd73f7e8ff51b152a0b9355061dccd8a467fb'
BASE_DIR=EDITOR/'builds/render-controls-r11-1-20261208'
BASE_HASH='025b59051a45273f7f1fa57291a30963745a3916d12c1e25c247983279bfce80'
NAME='library-catalog-r12-4-20261214';ROOT=0x2781;CHOICE=0x6a20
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

def root_paint(api,m,rect,off):
    pitch=96
    # Only the existing Options root is drawn here. The choice window is
    # created only after its module loaded successfully and paints itself.
    a=Asm();a.half(12,0,0x28);a.l(3,ROOT);a.cr(12,3);a.b(m['oldpaint'],cond=1)
    a.push(0x41f0);a.sub(13,13,8);a.mr(4,0);a.load(6,4,0x18)
    a.mov(1,4);a.call(api['clear']);a.mov(0,0);a.mov(1,255);a.call(api['fill'])
    a.mov(0,0);a.mov(1,0);a.l(2,0xb1bf);a.mov(3,0);a.call(api['bitmap'])
    a.mr(0,4);a.l(1,0xa031);a.mov(2,8);a.mov(3,0);a.call(m['draw'])
    a.mov(7,0);a.mov(8,m['count']+1)
    a.mark('row');a.mov(0,pitch);a.e(0xe0020097);a.add(2,2,FIRST_Y);a.half(0,6,0x24);a.cr(7,0);a.b('no_frame',cond=1)
    a.mov(0,FRAME_X);a.sub(1,2,14);a.call(rect)
    a.mark('no_frame');a.cmp(7,m['count']);a.l(1,m['strings']['title']);a.mov(3,1);a.b('text',cond=0)
    a.l(0,m['table']);a.e(0xe0871087,0xe0800101);a.load(1,0,4);a.mov(3,0)
    a.mark('text');a.half(0,6,0x24);a.cr(7,0);a.e(0x03833002)
    a.mov(0,pitch);a.e(0xe0020097);a.add(2,2,FIRST_Y);a.mr(0,4);a.call(m['draw'])
    a.add(7,7,1);a.cr(7,8);a.b('row',cond=3)
    a.mov(0,0);a.sh(0,4,0x2a);a.mov(0,1);a.add(13,13,8);a.pop(0x81f0);return a

def tail(cache,slot,fallback):
    a=Asm();a.l(12,cache);a.load(12,12);a.cmp(12,0);a.b(fallback,cond=0);a.add(12,12,slot);a.e(0xe12fff1c);return a

def prepare_variant(raw,v,m,c):
    original=fw.resource_file(v+'/BASE.RKW');data=bytearray(raw)
    prefixes=('sleep write setting fragment','sleep paint fragment','picker explicit load fragment','picker explicit choice fragment')
    names=('sleep write error','sleep setting wb','picker choice label','sleep default label','sleep create window fragment 0')
    released=[x for x in m['allocations'] if x['name'].startswith(prefixes) or x['name'] in names]
    kept=[x for x in m['allocations'] if x not in released]
    spans=sorted([list(x) for x in m['reserves']+m['new_reserves']]);merged=[]
    for a,b in spans:
        if merged and a<=merged[-1][1]:merged[-1][1]=max(b,merged[-1][1])
        else:merged.append([a,b])
    spans=merged
    for x in kept+[{'address':m['oldload'],'size':4}]:
        lo,hi=x['address'],x['address']+x['size'];free=[]
        for a,b in spans:
            if hi<=a or lo>=b:free.append([a,b])
            else:
                if a<lo:free.append([a,lo])
                if hi<b:free.append([hi,b])
        spans=free
    # The button-only game selector is hidden in this product. Reclaim only
    # its coordinate callback, checking all incoming references first.
    game=match(original,v,0x60115008,16);game_end=match(original,v,0x601150b8,16)
    need(game_end>game+8,'game touch extent')
    for va in range(BIAS,BIAS+len(original)-3,4):
        word=u32(original,va)
        if game<=va<game_end:continue
        need(not game+8<=word<game_end,'shared game pointer')
        if word&0x0e000000==0x0a000000:need(not game+8<=target(original,va)<game_end,'shared game code')
        if word&0x0f7f0000==0x051f0000:
            address=va+8+((word&4095) if word&0x800000 else -(word&4095));need(not game+8<=address<game_end,'shared game literal')
    data[game-BIAS:game-BIAS+8]=struct.pack('<2I',0xe3a00001,0xe12fff1e);spans.append([game+8,game_end]);spans.sort()
    # The obsolete file header ornament at y=58 is disabled below. Reuse its
    # isolated 60-byte adapter; check its complete body and every incoming ref.
    import minimal_refinements as mr
    edge_call=match(original,v,0x60043144,12)+24;edge_old=target(data,edge_call)
    edge_code=mr.header_edge(0x6007882c+(0 if v=='SYSTEM' else -28)).build(edge_old)
    need(bytes(data[edge_old-BIAS:edge_old-BIAS+len(edge_code)])==edge_code,'old header edge body')
    for va in range(BIAS,BIAS+len(data)-8,4):
        if edge_old<=va<edge_old+len(edge_code):continue
        word=u32(data,va)
        need(not edge_old<=word<edge_old+len(edge_code),'shared old edge pointer')
        if va!=edge_call and word&0x0e000000==0x0a000000:need(not edge_old<=target(data,va)<edge_old+len(edge_code),'shared old edge branch')
    spans.append([edge_old,edge_old+len(edge_code)]);spans.sort()
    diagnostic_spans,diagnostic_evidence=render_patch.diagnostics(original,v);spans.extend(diagnostic_spans);spans.sort()
    for lo,hi in diagnostic_spans:need(data[lo-BIAS:hi-BIAS]==original[lo-BIAS:hi-BIAS],'diagnostic text already occupied')
    pool=mt.CodePool.__new__(mt.CodePool);pool.data=data;pool.spans=spans;pool.allocations=[]
    safe_spans=[s.copy() for s in spans];api=dict(m['api']);cache=m['module_cache']
    emit=lambda a,name:small_fragments(pool,a,name)
    # Reserve literal-heavy tails before fragmenting larger ARM blocks.
    creator=pool.put(bytes(56),'poweroff creator dispatch')
    paint=pool.put(bytes(28),'poweroff paint dispatch');destroy=pool.put(bytes(28),'poweroff destroy dispatch')
    resource=pool.put(bytes(52),'poweroff resource dispatch');write=pool.put(bytes(32),'legacy menu writer dispatch')
    originals={};tramp={}
    for name,canon,expected in (('create',0x60011d34,0xe52de004),('paint',0x60011ed8,0xe92d4030),('destroy',0x60011cd8,0xe92d4010),('resource',0x6007579c,0xe92d43f8)):
        entry=match(original,v,canon,16);need(u32(data,entry)==expected,'native off entry '+name);a=Asm();a.e(expected);a.b(entry+4)
        tramp[name]=pool.asm(a,'original poweroff '+name);originals[name]=entry
    r6reader=json.loads((HERE.parent/'dexp-repair-r8/stable'/(v+'.json')).read_text())['reader']
    core=0 if v=='SYSTEM' else -28
    api.update(seek=match(original,v,0x601415e0,16),tell=match(original,v,0x60141690,16),font_make=match(original,v,0x60083eb4,16),font_free=match(original,v,0x60083fa4,16),font_load=match(original,v,0x6008405c,16),ui_init=match(original,v,0x600836c8,16),ft_error=literal(original,match(original,v,0x600840b0,16)),ft_face=literal(original,match(original,v,0x600840c4,16)))
    api.update(original_poweroff_create=tramp['create'],original_poweroff_paint=tramp['paint'],original_poweroff_destroy=tramp['destroy'],window_bitmap=0x600783b4+core,window_bitmap90=0x60073d50+core,window_bitmap180=0x60073070+core,window_bitmap270=0x60072c30+core,bitmap_header=literal(original,0x600757e4+core),mode_write=write)
    extra_entries={};extra_tramps={}
    for name,canon,expected in (('descriptor',0x600e4dd4,0xe92d4008),('join',0x602c9fe0,None),('label',None,0xe92d43f0),('battery_paint',0x60095988,0xe92d40f0),('dialog_create',0x60095e08,0xe92d4070),('ft_new',0x60148dd0,0xe3510000),('ft_destroy',0x60147600,0xe92d41f0),('css',0x602040bc,0xe92d40fe),('light',0x6002376c,0xe92d4df0),('search',0x600c59a0,0xe92d4df0),('open',0x60141e98,0xe92d403e),('sid',0x600799fc,0xe92d4dff)):
        entry=m['draw'] if name=='unused' else r6reader['label'] if name=='label' else match(original,v,canon,6 if name=='descriptor' else 64 if name=='sid' else 16)
        word=u32(data,entry)
        if expected is not None:need(word==expected,'extra prologue '+name)
        a=Asm();a.e(word);a.b(entry+4);extra_tramps[name]=pool.asm(a,'original reading '+name);extra_entries[name]=entry
    strings=fw.resource_file('RESOURCE/SID/STRINGID.BIN');rus=struct.unpack_from('<I',strings,0x28+9*32+8)[0]
    def sid(text):
        for i in range(0x358):
            n,o=struct.unpack_from('<II',strings,rus+i*8)
            if strings[o:o+n].decode('utf-16le').rstrip('\0')==text:return 0xa000+i
        raise ValueError(text)
    sids=pool.put(struct.pack('<6H',*(sid(x) for x in ('Arial','Consola','Corbel','Times New Roman','Trebuc','Verdana'))),'reading label SIDs')
    api.update(original_descriptor=extra_tramps['descriptor'],descriptor_new=match(original,v,0x60158a58,16),descriptor_free=match(original,v,0x60158b6c,16),original_join=extra_tramps['join'],string_copy=match(original,v,0x602cfc14,12),original_label=extra_tramps['label'],original_battery_paint=extra_tramps['battery_paint'],reading_table=literal(original,extra_entries['descriptor']+20),reading_sids=sids)
    api.update(original_ft_new=extra_tramps['ft_new'],original_ft_destroy=extra_tramps['ft_destroy'],ft_done=match(original,v,0x60147958,16),font_face=match(original,v,0x60084374,12),font_update=match(original,v,0x60084438,16),font_cmap=match(original,v,0x600844dc,12),font_glyph=match(original,v,0x60084730,16),glyph_done=match(original,v,0x6015020c,16))
    api.update(original_css=extra_tramps['css'],original_light=extra_tramps['light'],original_search=extra_tramps['search'],string_ctor=match(original,v,0x601ce47c,12),udiv=match(original,v,0x602b2904,16),options_state=literal(original,match(original,v,0x600268a0,16)),light_on=literal(original,match(original,v,0x600237cc,16)))
    api.update(original_open=extra_tramps['open'],original_sid=extra_tramps['sid'],mkdir=match(original,v,0x60142240,16),attr_get=match(original,v,0x6013fd90,16),attr_set=match(original,v,0x6013fb04,16))
    for i,canon in enumerate(sorted(mt.FULL)):
        start=mt.mapping(v)[canon];end=mt.function_end(original,start)
        api['header'+str(i)+'_start']=start;api['header'+str(i)+'_end']=end
    render_meta=render_patch.prepare(data,original,v,pool,api)
    catalog_meta=catalog_patch.prepare(data,original,v,pool,api)
    payload,pm=module.build(api,v);(HERE/(v+'-SLEEP.BIN')).write_bytes(payload)
    rb=next(x['address'] for x in kept if x['name']=='sleep setting rb')
    path=next(x['address'] for x in kept if x['name']=='picker internal module path')
    r6=json.loads((HERE.parent/'dexp-repair-r8/stable'/(v+'.json')).read_text())
    av=[api['malloc'],api['free'],api['open'],api['close'],api['read']]+[0]*43
    ba=custom.bootstrap(av,{'read_exact':r6['external_screens']['read_exact']},[path],rb,cache,len(payload),pm['relocation_offset'],len(pm['relocations']),custom.fnv(payload),match(original,v,0x602b49f8,8),match(original,v,0x602b4a80,8))
    start=next(i for i in range(len(ba.words)-7) if ba.words[i:i+4]==[0xe1a0000d,0xe3a01001,0xe3a02001,0xe1a03005]);end=start+7
    ba.words=ba.words[:start]+ba.words[end:];ba.labels={k:z-28 if z//4>=end else z for k,z in ba.labels.items()};ba.fix=[(i-7 if i>=end else i,kind,*args) for i,kind,*args in ba.fix if not start<=i<end]
    boot=emit(ba,'screens explicit load')
    def fixed(at,size,a):
        code=a.build(at);need(len(code)<=size,'off adapter size');data[at-BIAS:at-BIAS+len(code)]=code
    a=Asm();a.push(0x401f);a.call(boot);a.cmp(0,0);a.b('stock',cond=0);a.add(12,0,32);a.pop(0x401f);a.e(0xe12fff1c)
    a.mark('stock');a.pop(0x401f);a.b(tramp['create']);fixed(creator,56,a)
    fixed(paint,28,tail(cache,36,tramp['paint']));fixed(destroy,28,tail(cache,40,tramp['destroy']))
    a=Asm();a.l(12,0x7ffc);a.e(0xe020c00c,0xe3ccc002);a.cmp(12,0);a.b(tramp['resource'],cond=1)
    a.l(12,cache);a.load(12,12);a.cmp(12,0);a.b(tramp['resource'],cond=0);a.add(12,12,44);a.e(0xe12fff1c);fixed(resource,52,a)
    a=Asm();a.l(12,cache);a.load(12,12);a.cmp(12,0);a.mov(0,0,cond=0);a.e(0x012fff1e);a.add(12,12,56);a.e(0xe12fff1c);fixed(write,32,a)
    # Keep the existing root and sleep key geometry/normalization. A second
    # extra root row is intercepted before the native Options table lookup.
    spec=importlib.util.spec_from_file_location('r9_input',HERE.parent/'dexp-sleep-r9/native_sleep.py');r9=importlib.util.module_from_spec(spec);spec.loader.exec_module(r9)
    prior=json.loads((HERE.parent/'dexp-sleep-r9-1'/(v+'.json')).read_text())
    ka=r9.key(prior['api'],prior['oldkey'],prior['count'],prior['create'],prior['write'])
    chunks=sorted([x for x in kept if x['name'].startswith('sleep key fragment')],key=lambda x:int(x['name'].rsplit(' ',1)[1]));kat=lambda i:chunks[i//64]['address']+(i%64)*4
    done=kat(ka.labels['done']//4);apply_site=kat(ka.labels['apply']//4)
    # Old native ListWin choice is never created; own C windows handle it.
    enter=done
    select=api['select']
    off=0
    title='Кастомизация\0'.encode('utf-16le');data[m['strings']['title']-BIAS:m['strings']['title']-BIAS+len(title)]=title
    painted=emit(root_paint(api,m,m['frame'],off),'screens root paint')
    edits=[]
    def edit(at,after):
        before=u32(data,at);struct.pack_into('<I',data,at-BIAS,after);edits.append({'address':at,'before':before,'after':after})
    for name,to in (('create',creator),('paint',paint),('destroy',destroy),('resource',resource)):edit(originals[name],branch(originals[name],to))
    edit(apply_site,branch(apply_site,enter));edit(kat(ka.labels['wrap']//4),0xe3a01000|(m['count']+1))
    select_site=kat(next(i for i,kind,*args in ka.fix if kind=='b' and args[0]==api['select']));edit(select_site,branch(select_site,select,link=True))
    # Group creator occupies the old 48-byte explicit menu adapter.
    a=Asm();a.push(0x4010);a.mr(4,0);a.call(boot);a.cmp(0,0);a.b('end',cond=0);a.add(12,0,68);a.mr(0,4);a.e(0xe12fff3c);a.mark('end');a.pop(0x8010)
    fixed(m['create'],48,a)
    a=Asm();a.half(12,0,0x28);a.l(3,CHOICE);a.cr(12,3);a.b(painted,cond=1);a.l(12,cache);a.load(12,12);a.cmp(12,0);a.b(painted,cond=0);a.l(3,pm['exports']['paint_choice']);a.e(0xe08cc003);a.e(0xe12fff1c)
    code=a.build(m['paint']);need(len(code)<=64,'choice paint dispatcher')
    for i in range(0,len(code),4):edit(m['paint']+i,struct.unpack_from('<I',code,i)[0])
    # Startup calls remain native. Only a physical main-menu action loads
    # optional settings; only the UI initializer consults the cached path.
    font_tail=emit(tail(cache,60,api['font_load']),'cached UI font dispatch')
    font_sites=[api['ui_init']+x-0x600836c8 for x in (0x60083770,0x6008378c)]
    for at in font_sites:
        need(target(data,at)==api['font_load'],'native UI font caller');edit(at,branch(at,font_tail,link=True))
    main=match(original,v,0x60050434,16);need(u32(data,main)==0xe92d41f0,'main key prologue')
    a=Asm();a.push(0x401f);a.call(boot);a.cmp(0,0);a.b('next',cond=0);a.add(12,0,64);a.e(0xe12fff3c);a.mark('next');a.pop(0x401f);a.e(0xe92d41f0);a.b(main+4)
    main_shim=emit(a,'deferred UI first main input');edit(main,branch(main,main_shim))
    for name,slot in (('descriptor',72),('join',76),('label',80),('battery_paint',84),('ft_new',88),('ft_destroy',92),('css',96),('light',104),('search',108),('open',112),('sid',116)):
        shim=emit(tail(cache,slot,extra_tramps[name]),'reading cached '+name);edit(extra_entries[name],branch(extra_entries[name],shim))
    # Native list sprintf supplies current/total. Replace only known list
    # call sites; the real reading page counter remains byte-for-byte intact.
    a=Asm();a.mov(12,0);a.e(0xe5c0c000);a.e(0xe12fff1e);empty=pool.asm(a,'empty list footer fallback')
    pages=emit(tail(cache,100,empty),'list header counter dispatch');page_edits=[]
    for canon,reg in ((0x60043130,5),(0x600434fc,5),(0x600f0a1c,4),(0x600f1d88,8),(0x600f4d08,4),(0x60103018,4),(0x60105fa4,4),(0x60107658,4)):
        at=match(original,v,canon-20,12)+20;need(target(original,at)==0x602a3a68+(api['string_ctor']-0x601ce47c),'list sprintf target')
        before=next(x for x in range(at-12,at,4) if (u32(original,x)>>12)&15==1 and u32(original,x)&0x0c000000 in (0,0x04000000))
        edit(before,0xe1a01000|reg);edit(at,branch(at,pages,link=True));page_edits.append({'call':at,'window_register':reg,'argument':before})
    edge=match(original,v,0x60043144,12)+24;edit(edge,0xe3a00001)
    need(u32(data,m['read'])==0xe92d4070,'sleep reader prologue')
    a=Asm();a.push(0x401f);a.call(boot);a.pop(0x401f);a.e(0xe92d4070);a.b(m['read']+4)
    sleep_preload=emit(a,'sleep settings explicit preload');edit(m['read'],branch(m['read'],sleep_preload))
    # Generic dialog creation is an explicit lifecycle event. Preload the same
    # optional module here; the paint callback itself never reads the disk.
    a=Asm();a.push(0x401f);a.call(boot);a.pop(0x401f);a.b(extra_tramps['dialog_create'])
    dialog_shim=emit(a,'dialog module preload');edit(extra_entries['dialog_create'],branch(extra_entries['dialog_create'],dialog_shim))
    same=match(original,v,0x600ec6d4,16)+0x38;need(u32(data,same)>>24==0x0a,'same slot compare');edit(same,0xe1a00000)
    render_meta=render_patch.finish(data,v,pool,api,render_meta,cache,pm,emit,edit,tail)
    import continuous
    catalog_meta["continuous"]=continuous.apply(data,original,v,edit)
    catalog_patch.finish(data,pool,catalog_meta,cache,pm,emit,edit,tail,boot)
    struct.pack_into('<I',data,len(data)-8,fw.crc(data[0x41ac:-8]));struct.pack_into('<I',data,len(data)-4,fw.crc(data[:-4]));need(fw.check_crc(data),'BASE CRC')
    result={**m,'base_sha256':fw.digest(raw),'output_sha256':fw.digest(data),'allocations':kept+pool.allocations,'new_allocations':pool.allocations,'new_reserves':safe_spans,'released_r9_3':released,'edits':edits,'write':write,'api':api,'module_loader':boot,'module':{**pm,'sha256':fw.digest(payload),'fnv':custom.fnv(payload)},'ui':{'main_entry':main,'shim':main_shim,'load_sites':font_sites,'load_tail':font_tail,'apply_after_main_input':True},'data_edits':[{'address':m['strings']['title'],'size':len(title)},{'address':m['create'],'size':48},{'address':game,'size':8}],'reading':{'entries':extra_entries,'trampolines':extra_tramps,'same_slot':same,'dialog_preload':dialog_shim},'picker_apply':enter,'native_paint':painted,'free_bytes':sum(b-a for a,b in pool.spans),'sleep_preload':sleep_preload,'root_rows':m['count']+1,'root_pitch':96,'list_pages':page_edits,'game_touch_reserve':[game,game_end],'off':{'entries':originals,'trampolines':tramp,'creator':creator,'paint':paint,'destroy':destroy,'resource':resource,'choice_select':select,'resource_id':0x7ffe,'settings':['POWEROFF.SET','POWEROFF.PTH'],'native_bitmap_pipeline':True}}
    result['catalog']=catalog_meta
    result['render']=render_meta;result['render']['diagnostic_reserves']=diagnostic_evidence
    return bytes(data),result

def prepare():
    manifest=json.loads((SOURCE_DIR/'manifest.json').read_text(encoding='utf-8'));image=(SOURCE_DIR/manifest['image_filename']).read_bytes();need(fw.digest(image)==SOURCE_HASH,'R9.3 hash')
    vol=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=vol.files()
    for v in fw.VARIANTS:
        _,chain,size=entries[v+'/BASE.RKW'];raw=vol.read(chain,size);m=json.loads((SOURCE_DIR/(v+'.json')).read_text())
        result,meta=prepare_variant(raw,v,m,None);(HERE/(v+'.rkw')).write_bytes(result);(HERE/(v+'.json')).write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
        print(v,fw.digest(result),'module',meta['module']['size'],'free',meta['free_bytes'],flush=True)
if __name__=='__main__':prepare()


