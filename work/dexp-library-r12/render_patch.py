"""Bounded native adapters for the shared rendering profiles."""
import re,struct
from native_patch import Asm,BIAS,u32,target,literal,need
from customization_firmware import match
from options_firmware import branch


def diagnostics(original,v):
    debug=match(original,v,0x60093010,16)
    need(u32(original,debug)==0xe12fff1e,'diagnostics must be a bx lr stub')
    refs={};pools=[];branches=[]
    for off in range(0x41ac,len(original)-8,4):
        w=struct.unpack_from('<I',original,off)[0];pc=BIAS+off;dest=None
        if w&0x0f7f0000==0x051f0000:
            pool=pc+8+((w&4095) if w&0x800000 else -(w&4095));pools.append(pool)
            if 0<=pool-BIAS<len(original)-4:dest=u32(original,pool)
        elif w&0x0fff0000 in (0x028f0000,0x024f0000):
            value=w&255;n=((w>>8)&15)*2;value=((value>>n)|(value<<(32-n if n else 32)))&0xffffffff
            dest=pc+8+(value if w&0x00400000==0 else -value)
        if dest is not None:refs.setdefault(dest,[]).append(pc)
        if w&0x0e000000==0x0a000000:branches.append((pc,target(original,pc)))
    spans=[];evidence=[]
    for hit in re.finditer(rb'(?:IdleDetect:|IdleDetec:|BackLightSet:)[\x20-\x7e\r\n]{16,}\x00',original):
        lo=(hit.start()+BIAS+3)&~3;hi=(hit.end()+BIAS)&~3
        # Keep the entire deadline selector, including its constant pools, intact.
        if 0x60048b00<=lo<=0x600493d0 or hi-lo<24:continue
        calls=[];safe=True
        for dest,sites in refs.items():
            if not hit.start()+BIAS<=dest<hit.end()+BIAS:continue
            for site in sites:
                # Only first-argument string addresses immediately consumed by
                # the verified no-op diagnostic endpoint are reusable.
                if (u32(original,site)>>12)&15!=0:safe=False;break
                found=False
                for at in range(site+4,site+28,4):
                    w=u32(original,at)
                    if w&0x0e000000==0x0a000000:
                        found=target(original,at)==debug;break
                if not found:safe=False;break
                calls.append(site)
        if not calls or not safe or any(lo<=p<hi for p in pools):continue
        if any(lo<=dest<hi and not lo<=src<hi for src,dest in branches):continue
        spans.append([lo,hi]);evidence.append({'start':lo,'end':hi,'text':hit.group()[:-1].decode('ascii'),'diagnostic_refs':calls,'debug':debug})
        if sum(b-a for a,b in spans)>=700:break
    need(sum(b-a for a,b in spans)>=420,'insufficient verified diagnostic text reserve')
    return spans,evidence


def prepare(data,original,v,pool,api):
    entries={};tramps={}
    for name,canon,expected in [('update',0x60084438,0xe3a02c02),('aa',0x602c9f50,0xe92d41f0),
                              ('weight',0x6020d900,0xe3500000),('command',0x600ec6d4,0xe92d4070),
                              ('glyph',0x60084730,0xe92d4dff)]:
        entry=match(original,v,canon,16);need(u32(data,entry)==expected,'render prologue '+name)
        a=Asm();a.e(expected);a.b(entry+4);tramps[name]=pool.asm(a,'render original '+name);entries[name]=entry
        api['render_original_'+name]=tramps[name]
    constructor=match(original,v,0x600ec7a8,16)
    api.update(render_ui_state=literal(original,api['ui_init']+12),
               render_manager=literal(original,match(original,v,0x6024aed4,16)),
               render_weight_get=match(original,v,0x6020d928,8),
               render_font_index=match(original,v,0x6010aa14,16),
               render_font_reset=match(original,v,0x600e5114,16))
    api['render_bitmap_convert']=match(original,v,0x6014d2e4,16)
    api['render_bitmap_done']=match(original,v,0x6014d298,16)
    # Keep six faces and the existing reset command at their original indices;
    # insert one settings command immediately before Exit.
    load=constructor+0x98;ptr=literal(original,load);table=original[ptr-BIAS:ptr-BIAS+96]
    need(len(table)==96 and struct.unpack_from('<I',table,7*12+4)[0]==0xa2b1,'native reading font menu')
    new=pool.put(table[:84]+struct.pack('<3I',0,0x6a40,0)+table[84:],'reader rendering menu item')
    w=u32(original,load);lit=load+8+((w&4095) if w&0x800000 else -(w&4095))
    need(u32(data,lit)==ptr,'font menu item pointer');struct.pack_into('<I',data,lit-BIAS,new)
    need(u32(data,constructor+0xa0)==0xe3a02008,'font menu item count');struct.pack_into('<I',data,constructor+0xa0-BIAS,0xe3a02009)
    return {'entries':entries,'trampolines':tramps,'menu':{'constructor':constructor,'table':new,'table_pointer':lit,'count':9,'index':7,'label':0x6a40}}


def finish(data,v,pool,api,meta,cache,pm,emit,edit,tail):
    for name,export in [('update','render_font_update'),('aa','render_reader_aa'),('weight','render_reader_weight'),('glyph','render_font_glyph')]:
        shim=emit(tail(cache,pm['bridges'][export],meta['trampolines'][name]),'render cached '+name)
        edit(meta['entries'][name],branch(meta['entries'][name],shim))
    # Module-unavailable font-menu selection must still leave the extra row
    # harmless; it must never be treated as an eighth font descriptor.
    entry=meta['entries']['command'];a=Asm();a.e(0xe92d4070);a.mr(6,0);a.load(4,6,0x18)
    a.e(0xe1a03801,0xe1a03823);a.l(12,0x141);a.cr(3,12);a.b('stock',cond=1)
    a.half(3,4,0x24);a.cmp(3,7);a.b(entry+0x74,cond=0)
    a.mark('stock');a.b(entry+4)
    fallback=emit(a,'reader render menu unavailable fallback')
    shim=emit(tail(cache,pm['bridges']['render_reader_command'],fallback),'render cached command')
    edit(entry,branch(entry,shim))
    site=0x60079288+(0 if v=='SYSTEM' else -28);old=target(data,site)
    a=Asm();a.l(12,cache);a.load(12,12);a.cmp(12,0);a.b(old,cond=0)
    a.push(0x4230);a.load(5,13,16);a.sub(13,13,16)
    a.store(5,13);a.store(4,13,4);a.store(9,13,8)
    a.add(12,12,pm['bridges']['render_glyph']);a.e(0xe12fff3c);a.add(13,13,16);a.pop(0x8230)
    glyph=emit(a,'render common GUI glyph');edit(site,branch(site,glyph,link=True))
    meta.update({'gui_call':site,'gui_previous':old,'gui_shim':glyph,'command_fallback':fallback,'bridges':{x:pm['bridges'][x] for x in pm['bridges'] if x.startswith('render_')}})
    return meta
