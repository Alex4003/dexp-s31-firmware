"""Bounded external BMP loader for sleep/shutdown, with untouched fallbacks."""
import struct
from native_patch import Asm,need,u32,target,literal
from options_firmware import branch

W=758;H=1024;STRIDE=760;PIXELS=W*H;BMP_PIXELS=STRIDE*H
DRIVES='DECFGHIJKLMNOPQRSTUVWXY'


def fragmented(pool,a,name):
    # Touch reserves are individually small. Bridge bounded instruction chunks
    # and keep each chunk's literals local; every source branch is relocated.
    # No extra code reserve or executable file length is introduced.
    width=64;chunks=[]
    for start in range(0,len(a.words),width):
        stop=min(start+width,len(a.words))
        literals=[fix for fix in a.fix if fix[1]=='l' and start<=fix[0]<stop]
        size=(stop-start+1+len(literals))*4
        addr=pool.put(bytes(size),name+' fragment '+str(len(chunks)))
        chunks.append((start,stop,addr,literals))
    def at(index):
        start,stop,addr,_=chunks[index//width]
        need(start<=index<stop,'Метка вне фрагмента BMP')
        return addr+(index-start)*4
    for ci,(start,stop,addr,literals) in enumerate(chunks):
        words=a.words[start:stop]+[branch(addr+(stop-start)*4,chunks[ci+1][2]) if ci+1<len(chunks) else 0xe7f000f0]
        values={fix[0]:(stop-start+1+j) for j,fix in enumerate(literals)}
        for fix in a.fix:
            i,kind,*args=fix
            if not start<=i<stop:continue
            pc=at(i)
            if kind=='b':
                dest,cond,link=args
                if isinstance(dest,str):dest=at(a.labels[dest]//4)
                words[i-start]=branch(pc,dest,condition=cond,link=link)
            else:
                reg,index=args;off=addr+values[i]*4-(pc+8)
                need(0<=off<4096,'Литерал BMP вне диапазона')
                words[i-start]=0xe59f0000|reg<<12|off
        words.extend(a.pool[fix[3]] for fix in literals)
        raw=struct.pack('<%dI'%len(words),*words)
        pool.data[addr-0x6000be54:addr-0x6000be54+len(raw)]=raw
    return chunks[0][2]


def le32(a,r,base,off,tmp=12):
    # BMP DWORDs start at unaligned file offsets. ARMv5 LDR would rotate them.
    a.half(r,base,off);a.half(tmp,base,off+2);a.e(0xe1800800|r<<16|r<<12|tmp)


def read_exact(read):
    # r0=buffer, r1=byte count, r2=FILE*. Return 1 only after a full read.
    a=Asm();a.push(0x4070);a.mr(4,0);a.mr(5,1);a.mr(6,2)
    a.mark('next');a.cmp(5,0);a.b('ok',cond=0)
    a.mr(0,4);a.mov(1,1);a.mr(2,5);a.mr(3,6);a.call(read)
    a.cmp(0,0);a.b('bad',cond=0);a.cr(0,5);a.b('bad',cond=8)
    a.e(0xe0844000,0xe0455000);a.b('next')
    a.mark('ok');a.mov(0,1);a.pop(0x8070)
    a.mark('bad');a.mov(0,0);a.pop(0x8070);return a


def loader(api,read,mode,drives,strict=False):
    # 76 local bytes + 36 saved = 112 (AAPCS aligned). The initial path buffer
    # becomes the 54-byte header once fopen has consumed it.
    a=Asm();a.push(0x4ff0);a.sub(13,13,76)
    if strict:
        # R7 has bounded arbitrary-length paths. fopen consumes the caller's
        # path directly; never copy it into R6's short fixed-path stack area.
        # The configured user volume must not silently change on a read error.
        a.mov(4,0);a.mov(5,0);a.mov(6,0);a.l(1,mode);a.call(api['open']);a.mr(4,0)
        a.cmp(4,0);a.b('bad',cond=0)
    else:
        a.mr(1,13)
        a.mark('copy_path');a.half(2,0);a.sh(2,1);a.add(0,0,2);a.add(1,1,2)
        a.cmp(2,0);a.b('copy_path',cond=1)
        a.mov(4,0);a.mov(5,0);a.mov(6,0);a.l(7,drives)
        a.mark('open');a.byte(0,7);a.cmp(0,0);a.b('bad',cond=0)
        a.sh(0,13);a.mr(0,13);a.l(1,mode);a.call(api['open']);a.mr(4,0)
        a.cmp(4,0);a.b('header',cond=1);a.add(7,7,1);a.b('open')
    a.mark('header');a.mr(0,13);a.mov(1,54);a.mr(2,4);a.call(read)
    a.cmp(0,0);a.b('bad',cond=0)
    a.half(0,13);a.l(1,0x4d42);a.cr(0,1);a.b('bad',cond=1)
    le32(a,0,13,14);a.cmp(0,40);a.b('bad',cond=3);a.cmp(0,124);a.b('bad',cond=8)
    a.e(0xe3100003);a.b('bad',cond=1);a.store(0,13,72)
    le32(a,0,13,18);a.l(1,W);a.cr(0,1);a.b('bad',cond=1)
    le32(a,0,13,22);a.mov(8,1);a.cmp(0,H);a.b('height_ok',cond=0)
    a.l(1,(-H)&0xffffffff);a.cr(0,1);a.b('bad',cond=1);a.mov(8,0)
    a.mark('height_ok');a.half(0,13,26);a.cmp(0,1);a.b('bad',cond=1)
    a.half(0,13,28);a.cmp(0,8);a.b('bad',cond=1)
    le32(a,0,13,30);a.cmp(0,0);a.b('bad',cond=1)
    le32(a,0,13,34);a.cmp(0,0);a.b('image_size_ok',cond=0)
    a.l(1,BMP_PIXELS);a.cr(0,1);a.b('bad',cond=1)
    a.mark('image_size_ok');le32(a,7,13,46);a.cmp(7,0);a.mov(7,256,cond=0)
    a.cmp(7,256);a.b('bad',cond=8);a.store(7,13,68)
    le32(a,9,13,10);a.cmp(9,65536);a.b('bad',cond=8);a.store(9,13,64)
    a.load(1,13,72);a.add(1,1,14);a.e(0xe0811107)  # DIB + palette entries*4
    a.cr(9,1);a.b('bad',cond=3)
    le32(a,0,13,2);a.cmp(0,2*1024*1024);a.b('bad',cond=8)
    a.l(1,BMP_PIXELS);a.e(0xe0891001);a.cr(0,1);a.b('bad',cond=3)
    a.mov(0,2048);a.call(api['malloc']);a.mr(6,0);a.cmp(6,0);a.b('bad',cond=0)
    a.load(1,13,72);a.sub(1,1,40);a.mr(0,6);a.mr(2,4);a.call(read)
    a.cmp(0,0);a.b('bad',cond=0)
    a.mr(0,6);a.e(0xe1a01107);a.mr(2,4);a.call(read)
    a.cmp(0,0);a.b('bad',cond=0)
    a.mov(9,0);a.mr(10,6);a.add(11,6,1024)
    a.mark('palette');a.byte(0,10);a.mov(1,29);a.e(0xe0000190)
    a.byte(2,10,1);a.mov(1,150);a.e(0xe0200192)
    a.byte(2,10,2);a.mov(1,77);a.e(0xe0200192,0xe1a00420,0xe7cb0009)
    a.add(10,10,4);a.add(9,9,1);a.cr(9,7);a.b('palette',cond=3)
    a.load(9,13,64);a.load(0,13,72);a.add(0,0,14);a.e(0xe0800107,0xe0499000)
    a.mark('skip');a.cmp(9,0);a.b('allocate',cond=0)
    a.mr(10,9);a.cmp(10,1024);a.mov(10,1024,cond=8)
    a.mr(0,6);a.mr(1,10);a.mr(2,4);a.call(read)
    a.cmp(0,0);a.b('bad',cond=0);a.e(0xe049900a);a.b('skip')
    a.mark('allocate');a.l(0,PIXELS);a.call(api['malloc']);a.mr(5,0);a.cmp(5,0);a.b('bad',cond=0)
    a.mr(10,5);a.cmp(8,0);a.l(12,PIXELS-W);a.e(0x108aa00c);a.mov(9,H)
    a.mark('row');a.add(0,6,1280);a.l(1,STRIDE);a.mr(2,4);a.call(read)
    a.cmp(0,0);a.b('bad',cond=0)
    a.add(1,6,1024);a.add(2,6,1280);a.mov(11,0);a.l(12,W)
    a.mark('pixel');a.e(0xe7d2000b);a.cr(0,7);a.b('bad',cond=2)
    a.e(0xe7d10000,0xe7ca000b);a.add(11,11,1);a.cr(11,12);a.b('pixel',cond=3)
    a.cmp(8,0);a.e(0x008aa00c,0x104aa00c)
    a.sub(9,9,1);a.cmp(9,0);a.b('row',cond=1)
    a.mr(0,4);a.call(api['close']);a.mov(4,0)
    a.mr(0,6);a.call(api['free']);a.mov(6,0);a.mr(0,5);a.b('return')
    a.mark('bad');a.cmp(5,0);a.b('no_pixels',cond=0);a.mr(0,5);a.call(api['free'])
    a.mark('no_pixels');a.cmp(6,0);a.b('no_scratch',cond=0);a.mr(0,6);a.call(api['free'])
    a.mark('no_scratch');a.cmp(4,0);a.b('closed',cond=0);a.mr(0,4);a.call(api['close'])
    a.mark('closed');a.mov(0,0)
    a.mark('return');a.add(13,13,76);a.pop(0x8ff0);return a


def painter(entry,first,load,path,api,repeats,prepare=None,cache=None):
    # Save original arguments as well: fallback executes the exact old entry.
    a=Asm();a.push(0x40ff);a.sub(13,13,12);a.mr(4,0)
    for off,value in ((0x20,0),(0x22,0),(0x24,W),(0x26,H)):
        a.half(0,4,off);a.l(1,value);a.cr(0,1);a.b('fallback',cond=1)
    if cache:a.l(0,cache);a.load(0,0)
    else:a.l(0,path);a.call(load)
    a.mr(5,0);a.cmp(5,0);a.b('fallback',cond=0)
    if prepare:a.mov(0,0);a.call(prepare)
    a.mr(0,4);a.mov(1,4);a.call(api['clear'])
    a.mov(0,0);a.sh(0,13);a.sh(0,13,2);a.l(0,W);a.sh(0,13,4);a.mov(0,H);a.sh(0,13,6)
    for _ in range(repeats):
        a.mov(0,0);a.mov(1,0);a.mr(2,5);a.mr(3,13);a.call(api['gray'])
    if not cache:a.mr(0,5);a.call(api['free'])
    a.mov(0,0);a.sh(0,4,0x2a);a.mov(0,1)
    a.add(13,13,28);a.pop(0x80f0)
    a.mark('fallback');a.add(13,13,12);a.pop(0x40ff);a.e(first);a.b(entry+4);return a


def lifecycle(entry,first,cache,api,load=None,path=None):
    # Window-lifetime ownership: preload before native shutdown notifications
    # can unmount storage, release before the original destroy/power sequence.
    a=Asm();a.push(0x401f);a.l(4,cache);a.load(0,4);a.cmp(0,0)
    a.b(api['free'],cond=1,link=True);a.mov(0,0);a.store(0,4)
    if load:a.l(0,path);a.call(load);a.store(0,4)
    a.pop(0x401f);a.e(first);a.b(entry+4);return a


def visible_gray(native,width,height,bounds):
    # Raw gray copy does not update the GDI dirty rectangle. In particular a
    # shutdown frame can otherwise disappear without reaching the E-Ink panel.
    a=Asm();a.push(0x4010);a.call(native);a.mr(4,0)
    for address,size in ((bounds['left'],None),(bounds['top'],None),(bounds['right'],width),(bounds['bottom'],height)):
        if size:a.l(1,size);a.half(0,1)
        else:a.mov(0,0)
        a.l(1,address);a.sh(0,1)
    a.mr(0,4);a.pop(0x8010);return a


def patch(data,original,variant,mp,pool,strict=False,repair_refresh=False):
    from minimal_theme import BIAS
    late=mp[0x6010ade8]-0x6010ade8;core=0 if variant=='SYSTEM' else -28
    api={'open':0x60141e98+late,'close':0x60141510+late,
         'malloc':target(original,0x60133ff8+late),'free':target(original,0x601340f8+late),
         'gray':0x60077be0+core,'clear':0x6007fd88+core}
    native_gray=api['gray'];bounds={}
    if repair_refresh:
        bounds={key:literal(original,va+core) for key,va in (('top',0x60078604),('bottom',0x6007861c),('left',0x6007863c),('right',0x60078650))}
        api['gray']=pool.asm(visible_gray(native_gray,literal(original,native_gray+4),literal(original,native_gray+0x14),bounds),'visible external gray and dirty bounds')
    # Locate fread through the verified open-wrapper cluster, not a global shift.
    wrappers=[a for a in range(0x60090000,0x600a8000,4) if u32(original,a)>>24==0xea and target(original,a)==api['open']]
    need(len(wrappers)==1,'Не найдена файловая обёртка внешних экранов')
    base=wrappers[0]-0x48
    need([u32(original,base+i*4) for i in range(3)]==[0xe1a03002,0xe1a02001,0xe3a01001],'Не совпала обёртка fread')
    api['read']=target(original,base+12)
    drive_order='DE' if repair_refresh else DRIVES
    mode=pool.put(b'rb\0','external BMP read mode');drives=pool.put((drive_order+'\0').encode('ascii'),'external BMP drive order')
    read=pool.asm(read_exact(api['read']),'external BMP exact reads')
    load=pool.put(bytes(4),'external BMP decoder entry')
    edits=[];life=[];cache=pool.put(bytes(4),'poweroff window BMP pointer')
    for name,canon,expected,repeats in (('sleep',0x60049b58,0xe92d401f,2),('poweroff',0x60011ed8,0xe92d4030,1)):
        entry=mp[canon];first=u32(original,entry);need(first==expected,'Не совпал вход '+name)
        path=pool.put(('D:\\Screens\\'+name+'.bmp\0').encode('utf-16le'),'external '+name+' BMP path')
        prepare=target(original,entry+0x30) if name=='sleep' else None
        shim=pool.asm(painter(entry,first,load,path,api,repeats,prepare,cache if name=='poweroff' else None),'external '+name+' paint')
        need(u32(data,entry)==first,'Пересечение патчей экрана '+name)
        after=branch(entry,shim);struct.pack_into('<I',data,entry-BIAS,after)
        edits.append({'name':name,'entry':entry,'first':first,'after':after,'adapter':shim,'fallback':entry+4,'path':path,'repeats':repeats,'prepare':prepare})
        if name=='poweroff':
            for role,addr,expected in (('preload',0x60011d34,0xe52de004),('release',0x60011cd8,0xe92d4010)):
                need(u32(original,addr)==expected and u32(data,addr)==expected,'Не совпал '+role+' выключения')
                hook=pool.asm(lifecycle(addr,expected,cache,api,load if role=='preload' else None,path),'external poweroff '+role)
                after=branch(addr,hook);struct.pack_into('<I',data,addr-BIAS,after)
                life.append({'role':role,'entry':addr,'first':expected,'after':after,'adapter':hook,'fallback':addr+4})
    decoded=fragmented(pool,loader(api,read,mode,drives,strict),'external BMP decoder')
    struct.pack_into('<I',data,load-BIAS,branch(load,decoded))
    return {'api':api,'native_gray':native_gray,'dirty_bounds':bounds,'read_exact':read,'loader':load,'drive_order':drive_order,'entry_edits':edits,'lifecycle':life,'poweroff_window_cache':cache,'format':'BMP 758x1024 8-bit BI_RGB','bytes_per_decoded_image':PIXELS,'scratch_bytes':2048,'persistent_cache':False}
