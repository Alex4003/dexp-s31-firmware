"""BookShelf entry adapter; native file browser and book engines are retained."""
from native_patch import Asm,u32,need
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
    return {'entry':entry,'original':tramp,'bridge':144}

def finish(data,pool,meta,cache,pm,emit,edit,tail):
    shim=emit(tail(cache,pm['bridges']['catalog_open'],meta['original']),'catalog cached entry')
    edit(meta['entry'],branch(meta['entry'],shim));meta['shim']=shim
