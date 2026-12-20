"""One fixed sleep-screen setting in the hardware-confirmed R6.1 image.

No executable module, boot hooks, font hooks, INI or new code reserves.
Code is placed only in the unused reserves already detached by R6.1.
"""
from pathlib import Path
import hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent
EDITOR=HERE.parent/'menu-editor'
sys.path.insert(0,str(EDITOR))
import firmware as fw
import native_patch as np
import native_screens as scenes
import minimal_theme as mt
from native_patch import Asm,BIAS,u32,need,literal
from options_firmware import branch
from customization_firmware import match
from external_screens import fragmented

BASE_DIR=EDITOR/'builds/minimal-r6-1-poweroff-usb-20261204'
BASE_HASH='c791a6692d3d57c6af49a3809c8fd8896b011f7844bcbd40000bef85e87e269e'
NAME='sleep-only-r9-20261204'
ROOT=0x2781
CHOICE=0x6a20

def reclaim(data,original,plan,c,variant):
    # Reconstruct both R6 reserve allocators, retaining every occupied byte.
    native=np.patch(bytearray(original),original,variant,c)
    p=np.Pool(bytearray(original),original,np.locate(original),scenes.compilation_plan(c))
    spans=[(a,b) for a,b,_ in p.spans]
    spans += [(d['entry']+8,d['end']) for d in plan['touch_disabled']]
    released=[a for a in plan['allocations'] if a['name'].startswith('external poweroff ') or a['name']=='poweroff window BMP pointer']
    kept=[a for a in plan['allocations'] if a not in released]+native['allocations']
    for allocation in kept:
        lo,hi=allocation['address'],allocation['address']+allocation['size']
        next_spans=[]
        for a,b in spans:
            if hi<=a or lo>=b:next_spans.append((a,b))
            else:
                if a<lo:next_spans.append((a,lo))
                if hi<b:next_spans.append((hi,b))
        spans=next_spans
    # Unexpected edits cannot become free space. Reclaimed shutdown shims are
    # explicitly allowed because all three callers are restored below.
    freed=lambda a:any(x['address']<=a<x['address']+x['size'] for x in released)
    free=[]
    for a,b in spans:
        start=a
        for va in range(a,b,4):
            if not freed(va) and data[va-BIAS:va-BIAS+4]!=original[va-BIAS:va-BIAS+4]:
                if va>start:free.append([start,va])
                start=va+4
        if start<b:free.append([start,b])
    pool=mt.CodePool.__new__(mt.CodePool)
    pool.data=data;pool.spans=free;pool.allocations=[]
    return pool,released,[(a,b) for a,b in free]

def setting_read(api,paths,rb):
    # A two-byte record, S0 (stock) or S1 (disk). Three-byte read rejects tails.
    # No record / malformed record preserves the R6.1 default: disk then stock.
    # r1 returns the selected drive's path for writing back to that same volume.
    a=Asm();a.push(0x4070);a.sub(13,13,8);a.l(4,paths);a.mov(5,2)
    a.mark('open');a.mr(0,4);a.l(1,rb);a.call(api['open']);a.mr(6,0)
    a.cmp(6,0);a.b('opened',cond=1)
    a.add(4,4,28);a.sub(5,5,1);a.cmp(5,0);a.b('open',cond=1)
    a.l(4,paths);a.b('default')
    a.mark('opened');a.mr(0,13);a.mov(1,1);a.mov(2,3);a.mr(3,6);a.call(api['read']);a.mr(5,0)
    a.mr(0,6);a.call(api['close']);a.cmp(5,2);a.b('default',cond=1)
    a.half(0,13);a.l(1,0x3053);a.cr(0,1);a.mov(0,0,cond=0);a.b('return',cond=0)
    a.l(1,0x3153);a.cr(0,1);a.mov(0,1,cond=0);a.b('return',cond=0)
    a.mark('default');a.mov(0,1)
    a.mark('return');a.mr(1,4);a.add(13,13,8);a.pop(0x8070)
    return a

def setting_write(api,paths,wb,read):
    # r0=0/1, r1=path returned by read. Try E only if D cannot be opened.
    # Close and read back before reporting success. Short/corrupt writes remain
    # errors, never a successful menu acknowledgement.
    a=Asm();a.push(0x41f0);a.sub(13,13,8);a.mr(4,0);a.mr(5,1)
    a.l(0,0x3053);a.e(0xe1800404);a.sh(0,13)
    a.mark('open');a.mr(0,5);a.l(1,wb);a.call(api['open']);a.mr(6,0);a.cmp(6,0);a.b('opened',cond=1)
    a.l(0,paths);a.cr(5,0);a.b('fail',cond=1);a.add(5,5,28);a.b('open')
    a.mark('opened');a.mr(0,13);a.mov(1,1);a.mov(2,2);a.mr(3,6);a.call(api['write']);a.mr(7,0)
    a.mr(0,6);a.call(api['close']);a.cmp(0,0);a.b('fail',cond=1);a.cmp(7,2);a.b('fail',cond=1)
    a.call(read);a.cr(0,4);a.b('fail',cond=1);a.cr(1,5);a.b('fail',cond=1);a.mov(0,1);a.b('done')
    a.mark('fail');a.mov(0,0)
    a.mark('done');a.add(13,13,8);a.pop(0x81f0)
    return a

def label(api,black,white):
    # Same centered label / PressStart / native orientation primitives as R6.1.
    # r0=win, r1=SID or UTF16, r2=y, r3=kind (0=SID, 1=UTF16).
    a=Asm();a.push(0x4010);a.sub(13,13,24);a.mov(12,0);a.store(12,13)
    a.store(3,13,4);a.mov(12,22);a.store(12,13,8)
    a.l(12,black);a.cmp(2,8);a.l(4,white);a.mr(12,4,cond=0);a.store(12,13,12)
    a.l(12,758);a.store(12,13,16);a.mr(3,2);a.mov(2,0);a.call(api['label'])
    a.add(13,13,24);a.pop(0x8010);return a

def paint(api,old,title,stock,disk,error,table,count,draw):
    a=Asm();a.half(12,0,0x28);a.l(3,ROOT);a.cr(12,3);a.b('ours',cond=0)
    a.l(3,CHOICE);a.cr(12,3);a.b(old,cond=1)
    a.mark('ours');a.push(0x41f0);a.sub(13,13,8);a.mr(4,0);a.mr(5,12);a.load(6,4,0x18)
    a.mov(1,4);a.call(api['clear']);a.mov(0,0);a.mov(1,0);a.l(2,0xb1bf);a.mov(3,0);a.call(api['bitmap'])
    a.mr(0,4);a.l(1,title);a.l(12,ROOT);a.cr(5,12);a.mov(1,0xa000,cond=0);a.add(1,1,0x31,cond=0)
    a.mov(2,8);a.mov(3,1);a.mov(3,0,cond=0);a.call(draw)
    a.mov(7,0);a.mov(8,count+1);a.l(0,ROOT);a.cr(5,0);a.mov(8,2,cond=1)
    a.mark('row');a.mov(0,92);a.e(0xe0020097);a.add(2,2,96);a.half(0,6,0x24);a.cr(7,0);a.b('no_frame',cond=1)
    a.mov(0,79);a.sub(1,2,12);a.l(2,0xb54b);a.mov(3,0);a.call(api['bitmap'])
    a.mark('no_frame');a.l(0,ROOT);a.cr(5,0);a.b('choice',cond=1)
    a.cmp(7,count);a.l(1,title);a.mov(3,1);a.b('text',cond=0)
    a.l(0,table);a.e(0xe0871087,0xe0800101);a.load(1,0,4);a.mov(3,0);a.b('text')
    a.mark('choice');a.cmp(7,0);a.l(1,stock);a.l(0,disk);a.mr(1,0,cond=1);a.mov(3,1)
    a.mark('text');a.mov(0,92);a.e(0xe0020097);a.add(2,2,96);a.mr(0,4);a.call(draw)
    a.add(7,7,1);a.cr(7,8);a.b('row',cond=3)
    a.l(0,CHOICE);a.cr(5,0);a.b('done',cond=1);a.load(0,6,0x44);a.cmp(0,0);a.b('done',cond=0)
    a.mr(0,4);a.l(1,error);a.l(2,900);a.mov(3,1);a.call(draw)
    a.mark('done');a.mov(0,0);a.sh(0,4,0x2a);a.mov(0,1);a.add(13,13,8);a.pop(0x81f0)
    return a

def creator(api,proto,read):
    a=Asm();a.push(0x4070);a.sub(13,13,40)
    # Native ListWin owns allocation/destruction; no extra mutable global data.
    a.mov(1,0);a.mov(2,1024);a.l(3,758)
    for off,r in ((0,1),(4,3),(8,2),(12,1),(16,1),(20,1),(24,1),(32,1)):a.store(r,13,off)
    a.l(2,proto);a.store(2,13,28);a.l(1,0x20000441);a.l(2,CHOICE);a.mov(3,0);a.call(api['create']);a.mr(4,0)
    a.cmp(4,0);a.b('done',cond=0)
    a.call(read);a.load(5,4,0x18);a.sh(0,5,0x24);a.store(1,5,0x40);a.mov(0,0);a.store(0,5,0x44)
    a.mr(0,4);a.mov(1,1);a.call(api['invalidate'])
    a.mark('done');a.mr(0,4);a.add(13,13,40);a.pop(0x8070);return a

def key(api,old,count,create,write):
    a=Asm();a.half(12,0,0x28);a.l(3,ROOT);a.cr(12,3);a.b('ours',cond=0)
    a.l(3,CHOICE);a.cr(12,3);a.b(old,cond=1)
    a.mark('ours');a.push(0x41f0);a.mr(4,0);a.mr(5,12);a.load(6,4,0x18)
    a.e(0xe1b03821);a.b('done',cond=1);a.mr(0,1);a.call(api['normalize']);a.mr(7,0)
    for k in (2,6,0xff00):a.cmp(7,k);a.b('close',cond=0)
    a.l(0,0x102);a.cr(7,0);a.b('enter',cond=0)
    for k in (0x16,0x19,0x1a,0x1e,0x11,0x12,0x31,0x32):a.cmp(7,k);a.b('up',cond=0)
    for k in (9,10,14,0x21,0x22,0x26,0x35,0x36):a.cmp(7,k);a.b('down',cond=0)
    a.b('done')
    a.mark('up');a.mov(1,1);a.half(0,6,0x24);a.e(0xe0500001);a.b('wrap')
    a.mark('down');a.half(0,6,0x24);a.add(0,0,1)
    a.mark('wrap');a.mov(1,count+1);a.l(2,ROOT);a.cr(5,2);a.mov(1,2,cond=1)
    a.cmp(0,0);a.sub(0,1,1,cond=4);a.cr(0,1);a.mov(0,0,cond=2);a.sh(0,6,0x24)
    a.mov(0,0);a.store(0,6,0x44);a.b('refresh')
    a.mark('enter');a.l(0,ROOT);a.cr(5,0);a.b('apply',cond=1)
    a.half(1,6,0x24);a.mr(0,4);a.cmp(1,count);a.b('open_choice',cond=0);a.call(api['select']);a.b('done')
    a.mark('open_choice');a.call(create);a.b('done')
    a.mark('apply');a.half(0,6,0x24);a.load(1,6,0x40);a.call(write);a.cmp(0,1);a.b('close',cond=0)
    a.mov(0,1);a.store(0,6,0x44)
    a.mark('refresh');a.mr(0,4);a.mov(1,1);a.call(api['invalidate']);a.b('done')
    a.mark('close');a.mr(0,4);a.mov(1,0);a.mov(2,0);a.call(api['close_win'])
    a.mark('done');a.mov(0,1);a.pop(0x81f0);return a

def patch(raw,variant,plan,c):
    original=fw.resource_file(variant+'/BASE.RKW');data=bytearray(raw);pool,released,reserves=reclaim(data,original,plan,c,variant)
    m=lambda x,n=12:match(original,variant,x,n)
    ext=plan['external_screens'];api=dict(ext['api'])
    api.update(write=m(0x601415a8),create=m(0x60080d44),close_win=m(0x6007f2e4),invalidate=m(0x6007f100),normalize=m(0x60090584),select=m(0x60026888),bitmap=plan['reader']['api']['bitmap'],clear=plan['reader']['api']['clear'],label=plan['reader']['label'])
    table=literal(original,api['select']+4);count=7 if variant=='SYSTEM' else 8
    expected=[u32(original,table+12*i+4) for i in range(count)];need(all(0xa000<=x<0xa358 for x in expected),'Options table mismatch')
    # These three entry words are the complete R6.1 shutdown extension.
    restores=[]
    for entry in [x['entry'] for x in ext['entry_edits'] if x['name']=='poweroff']+[x['entry'] for x in ext['lifecycle']]:
        restores.append({'address':entry,'before':u32(data,entry),'after':u32(original,entry)})
        struct.pack_into('<I',data,entry-BIAS,u32(original,entry))
    def put(s,name):return pool.put((s+'\0').encode('utf-16le'),name)
    paths=pool.put(b''.join((d+':\\SLEEP.SET\0').encode('utf-16le').ljust(28,b'\0') for d in 'DE'),'sleep setting paths')
    rb=pool.put(b'rb\0','sleep setting rb');wb=pool.put(b'wb\0','sleep setting wb')
    title=put('Картинка сна','sleep title');stock=put('Штатная','sleep stock label');disk=put('С диска','sleep disk label');error=put('Не сохранено','sleep write error')
    black=next(a['address'] for a in plan['allocations'] if a['name']=='theme black text')
    white=next(a['address'] for a in plan['allocations'] if a['name']=='theme white text')
    emit=lambda a,name:fragmented(pool,a,'sleep '+name)
    read=emit(setting_read(api,paths,rb),'read setting')
    write=emit(setting_write(api,paths,wb,read),'write setting')
    draw=emit(label(api,black,white),'label')
    opts=m(0x60029b00);keys=m(0x60026a84)
    def prior(entry):
        a=Asm();a.e(u32(data,entry));a.b(entry+4);return pool.asm(a,'sleep native '+hex(entry))
    oldpaint=prior(opts);oldkey=prior(keys)
    proto=literal(original,m(0x60021f5c)+0x88)  # original LDR at 60021fe4
    need(u32(original,proto)==0 and u32(original,proto+8)==0x2ffff,'Native ListWin prototype mismatch')
    create=emit(creator(api,proto,read),'create window')
    painted=emit(paint(api,oldpaint,title,stock,disk,error,table,count,draw),'paint')
    keyed=emit(key(api,oldkey,count,create,write),'key')
    hooks=[]
    def hook(entry,to):
        before=u32(data,entry);after=branch(entry,to);struct.pack_into('<I',data,entry-BIAS,after)
        hooks.append({'address':entry,'before':before,'after':after,'adapter':to})
    hook(opts,painted);hook(keys,keyed)
    # Only the existing fixed sleep loader reaches this adapter; poweroff no
    # longer reaches the shared decoder and boot never consults SLEEP.SET.
    load=ext['loader'];oldload=np.target(data,load)
    a=Asm();a.push(0x4010);a.mr(4,0);a.call(read);a.cmp(0,0);a.b('stock',cond=0)
    a.mr(0,4);a.pop(0x4010);a.b(oldload)
    a.mark('stock');a.mov(0,0);a.pop(0x8010)
    sleep=emit(a,'choose decoder');hook(load,sleep)
    struct.pack_into('<I',data,len(data)-8,fw.crc(data[0x41ac:-8]));struct.pack_into('<I',data,len(data)-4,fw.crc(data[:-4]));need(fw.check_crc(data),'Bad BASE CRC')
    return bytes(data),{'variant':variant,'base_sha256':fw.digest(raw),'output_sha256':fw.digest(data),'allocations':pool.allocations,'reserves':reserves,'released':released,'restored_shutdown':restores,'hooks':hooks,'api':api,'root':ROOT,'choice':CHOICE,'count':count,'sids':expected,'prototype':proto,'table':table,'read':read,'write':write,'paint':painted,'key':keyed,'create':create,'draw':draw,'oldpaint':oldpaint,'oldkey':oldkey,'oldload':oldload,'sleep':sleep,'paths':paths,'strings':dict(title=title,stock=stock,disk=disk,error=error),'file':'SLEEP.SET','format':{'stock':'S0','disk':'S1','default':'disk'},'boot_io':False,'external_poweroff':False,'custom_module':False,'extra_touch_reserves':False,'code_bytes':sum(x['size'] for x in pool.allocations),'free_bytes':sum(b-a for a,b in pool.spans)}

def prepare():
    manifest=json.loads((BASE_DIR/'manifest.json').read_text(encoding='utf-8'));image=(BASE_DIR/manifest['image_filename']).read_bytes();need(fw.digest(image)==BASE_HASH,'R6.1 hash mismatch')
    vol=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=vol.files();c=json.loads((BASE_DIR/'project.json').read_text(encoding='utf-8'))
    for variant in fw.VARIANTS:
        _,chain,size=entries[variant+'/BASE.RKW'];raw=vol.read(chain,size)
        plan=json.loads((BASE_DIR/(variant+'-theme-plan.json')).read_text(encoding='utf-8'))
        result,meta=patch(raw,variant,plan,c)
        (HERE/(variant+'.rkw')).write_bytes(result);(HERE/(variant+'.json')).write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
        print(variant,meta['code_bytes'],'bytes;',meta['free_bytes'],'free;',fw.digest(result),flush=True)

if __name__=='__main__':prepare()
