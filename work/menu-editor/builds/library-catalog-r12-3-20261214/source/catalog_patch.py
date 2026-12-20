"""BookShelf entry adapter; native file browser and book engines are retained."""
from native_patch import Asm,u32,need,literal,target
from customization_firmware import match
from options_firmware import branch

def prepare(data,original,v,pool,api):
    entry=match(original,v,0x600f2e48,16)
    need(u32(data,entry)==0xe92d4070,'BookShelf entry prologue')
    a=Asm();a.e(0xe92d4070);a.b(entry+4)
    tramp=pool.asm(a,'catalog original BookShelf')
    api['catalog_original']=tramp
    for name,va in [('cat_memclear',0x602a548c),('timer_set',0x600a5364),('timer_kill',0x600a54a8),
                    ('book_new',0x60156a50),('book_free',0x60156a90),
                    ('book_name',0x601564f8),('book_dir',0x6015654c),
                    ('book_id',0x601561a0),('book_info',0x600fee78),
                    ('book_parse',0x60157c1c),('book_info_path',0x601005a0),
                    ('app_launch',0x6007fdd4)]:api[name]=match(original,v,va,48 if name=='book_info_path' else 16)
    dispatch=match(original,v,0x6004f548,16)
    flags=literal(original,dispatch+4)
    need(u32(data,dispatch+12)==0xe1ce30b2 and u32(data,dispatch+0x70)==0xe1ce50b2,'history flag stores')
    worker=match(original,v,0x6004cd2c,16)
    progress=match(original,v,0x6004bfac,16)
    site=worker+0x104
    need(target(data,site)==progress and u32(data,site-4)==0xe3a00ffa,'media-sort final progress')
    draw=dispatch+0xa18
    sid=target(data,draw)
    need(sid==0x600799fc+dispatch-0x6004f548,'main label draw')
    utf=sid-0x32c
    need(u32(data,utf)==u32(original,utf),'UTF label target')
    return {'media_site':site,'progress':progress,'label_site':draw,'sid':sid,'utf':utf,'dispatch':dispatch,'flags':flags,'entry':entry,'original':tramp,'bridge':144}

def finish(data,pool,meta,cache,pm,emit,edit,tail,boot):
    shim=emit(tail(cache,pm['bridges']['catalog_open'],meta['original']),'catalog cached entry')
    gate=Asm();gate.l(12,meta['flags']);gate.half(12,12,2);gate.cmp(12,0)
    gate.b(meta['original'],cond=1);gate.b(shim)
    select=emit(gate,'preserve native history mode')
    edit(meta['entry'],branch(meta['entry'],select));meta.update(shim=shim,gate=select,cursor_offset=128)

    a=Asm();a.push(0x4007);a.call(boot);a.cmp(0,0);a.b('resume',cond=0)
    a.add(12,0,pm['bridges']['catalog_usb']);a.e(0xe12fff3c);a.mark('resume');a.pop(0x4007);a.b(meta['progress'])
    media=emit(a,'catalog media completion');site=meta['media_site'];edit(site,branch(site,media,link=True))
    name=pool.put(('Библиотека'+chr(0)*2).encode('utf-16le'),'library menu title')
    a=Asm();a.cmp(4,1);a.b(meta['sid'],cond=1)
    a.push(0x4010);a.sub(13,13,24);a.l(12,name);a.store(12,13);a.mov(12,0);a.store(12,13,4)
    for i in [0,4,8]:a.load(12,13,36+i);a.store(12,13,8+i)
    a.call(meta['utf']);a.add(13,13,24);a.pop(0x8010)
    label=emit(a,'library label adapter');site=meta['label_site'];edit(site,branch(site,label,link=True))
    meta.update(media=media,label=label,name=name)
