"""Opt-in monochrome theme for native reader, browser and common UI widgets.

ARM adapters live only in isolated coordinate-touch handlers of the button-only
S3.1. The optional customization module also bridges native key/font/file paths;
its module loader preserves original handlers on failure. All branches are
checked against the original variant and original event tables stay intact.
"""
from bisect import bisect_right
from functools import lru_cache
import hashlib
import re
import struct
from PIL import Image,ImageDraw
from native_patch import Asm,imm,u32,target,need
from options_firmware import branch

BIAS=0x6000be54
FULL={0x600429b0,0x600c59a0,0x600cb0b4,0x600f01cc,0x600f1940,0x600f480c,
      0x6010254c,0x60105640,0x60106f54}
MODAL={0x60011748,0x6002b43c,0x60043990,0x60044960,0x600ea5b4,
       0x600cc0f0,0x600f3b0c,0x60108488,0x60109378,0x6010bea4,0x6010c270}
OTHER={0x600ea0ac,0x600f25a0,0x6010350c,0x60106718,0x600ed888,0x6010ade8,
       0x600eab90,0x600ed6d0,0x6010e4a4,0x6010cf98,
       0x60095988,0x60095ffc,0x600965bc,0x60096a4c,0x600974a4,
       0x6009816c,0x60099098,0x600994a0,0x60099b40,0x6009a4c4,
       0x6013b680,0x6013dc08,0x6013e100}
BOTTOM_TITLES={0x60011748,0x6002b43c,0x60043990,0x60044960,0x600ea5b4,
               0x600cc0f0,0x60108488,0x60109378}
CORE_KINDS={0x600799fc:('sid',4,8,2),0x60079ad0:('sid_auto',0,4,1),
  0x600796d0:('utf16',8,12,2),0x600798f8:('ascii',4,8,2),
  0x6007b004:('auto',0,4,1),0x6007ace0:('printf',0,4,1)}
# (rid -> logical x/y correction). Frame dimensions replace the underline.
LINE_FOCUS={0xb0c5,0xb0c6,0xb0d4}
LINE_NORMAL={0xb0c4,0xb0d5}
LAST={}

def events(b,message):
    result=[]
    for m in re.finditer(re.escape(struct.pack('<II',message,message)),b):
        if m.start()+12>len(b):continue
        fn=struct.unpack_from('<I',b,m.start()+8)[0]
        if 0x60010000<=fn<0x602b5000:result.append((m.start()+BIAS,fn))
    return result

@lru_cache(maxsize=2)
def mapping(variant):
    import firmware as fw
    canonical=fw.resource_file('SYSTEM/BASE.RKW')
    current=fw.resource_file(variant+'/BASE.RKW')
    a,b=events(canonical,1003),events(current,1003)
    need(len(a)==len(b),'Не совпала таблица экранов варианта')
    mapped={}
    for (_,src),(_,dst) in zip(a,b):
        need(src not in mapped or mapped[src]==dst,'Неоднозначная функция экрана')
        mapped[src]=dst
    return mapped

def function_end(b,start):
    # Native functions use ARM pushes, not Thumb interworking in this range.
    for va in range(start+8,min(start+0x8000,BIAS+len(b)-8),4):
        if u32(b,va)&0xffff0000==0xe92d0000:return va
    raise ValueError('Не найден конец функции '+hex(start))

class CodePool:
    def __init__(self,data,original,extended=False):
        self.data=data;self.allocations=[]
        candidates=[]
        touch_events=events(original,1002)
        # File-browser coordinate-only callbacks provide the additional reserve
        # for the bounded BMP decoder. The same incoming-code/shared-literal
        # checks apply to them, and ordinary key handlers are excluded.
        for fn in sorted({p for _,p in touch_events if (0x60010000<=p<0x60112000 if extended else 0x600c0000<=p<0x60112000 or 0x60041000<=p<0x60045000)}):
            if u32(original,fn)&0xffff0000!=0xe92d0000:continue
            if data[fn-BIAS:fn+8-BIAS]!=original[fn-BIAS:fn+8-BIAS]:continue
            allowed={table+8-BIAS for table,p in touch_events if p==fn}
            refs={m.start() for m in re.finditer(re.escape(struct.pack('<I',fn)),original) if m.start()%4==0}
            if refs-allowed:continue
            end=function_end(original,fn)
            if end-fn>=32:candidates.append((fn,end))
        # A callback also called by ordinary code isn't disposable.
        incoming=set()
        for off in range(0x41ac,min(0x2a9000,len(original)-3),4):
            w=struct.unpack_from('<I',original,off)[0]
            if w&0x0e000000!=0x0a000000 or w>>28>14:continue
            va=off+BIAS;d=w&0xffffff;d=d-(1<<24) if d&0x800000 else d
            dest=va+8+4*d
            if any(a==dest and not a<=va<b for a,b in candidates):incoming.add(dest)
        candidates=[(a,b) for a,b in candidates if a not in incoming]
        need(candidates,'Нет резерва обработчиков координат')
        starts=[a for a,_ in candidates];ends=[b for _,b in candidates]
        limits=ends.copy()
        def member(va):
            i=bisect_right(starts,va)-1
            return i if i>=0 and va<ends[i] else -1
        def protect(src,dst):
            i=member(dst)
            if i>=0 and dst>=starts[i]+8 and member(src)<0:limits[i]=min(limits[i],dst&~3)
        # Literal pools shared by adjacent key handlers and jump tables are
        # excluded even though the touch callback itself is unreachable.
        for off in range(0,len(original)-3,4):
            va=off+BIAS;w=struct.unpack_from('<I',original,off)[0]
            protect(va,w)
            if not 0x41ac<=off<0x2a9000:continue
            if w&0x0e000000==0x0a000000 and w>>28<=14:
                d=w&0xffffff;d=d-(1<<24) if d&0x800000 else d
                protect(va,va+8+4*d)
            if w&0x0f7f0000==0x051f0000:
                protect(va,va+8+((w&4095) if w&0x800000 else -(w&4095)))
        self.spans=[[a+8,limit] for (a,b),limit in zip(candidates,limits) if limit>=a+24]
        self.disabled=[]
        self.disabled_full=[]
        for (fn,end),limit in zip(candidates,limits):
            if limit<fn+24:continue
            need(bytes(data[fn-BIAS:fn+8-BIAS])==original[fn-BIAS:fn+8-BIAS],'Резерв уже занят')
            struct.pack_into('<II',data,fn-BIAS,0xe3a00001,0xe12fff1e)
            self.disabled.append({'entry':fn,'end':limit})
            self.disabled_full.append((fn,end))
    def put(self,raw,name):
        size=(len(raw)+3)&~3
        fits=[(b-a,i) for i,(a,b) in enumerate(self.spans) if b-a>=size]
        need(fits,'Недостаточно проверенного резерва: '+name)
        _,i=min(fits);addr=self.spans[i][0];self.spans[i][0]+=size
        self.data[addr-BIAS:addr-BIAS+len(raw)]=raw
        self.allocations.append({'name':name,'address':addr,'size':size})
        return addr
    def asm(self,a,name):
        addr=self.put(bytes(a.size()),name)
        self.data[addr-BIAS:addr-BIAS+a.size()]=a.build(addr)
        return addr

def bitmap_adapter(draw,rotated=False,list_offset=67):
    a=Asm()
    x,y,ridreg=(1,2,3) if rotated else (0,1,2)
    a.l(12,0xb500);a.cr(ridreg,12);a.b('regular',cond=3)
    a.l(12,0xb513);a.cr(ridreg,12);a.b('regular',cond=8)
    a.sub(y,y,4);a.b(draw)
    a.mark('regular')
    a.l(12,0xb257);a.cr(ridreg,12);a.b('reader_menu',cond=0)
    for rid in (0xb0c4,0xb0c5):a.l(12,rid);a.cr(ridreg,12);a.b('file_row',cond=0)
    for rid in sorted(LINE_FOCUS|LINE_NORMAL):a.l(12,rid);a.cr(ridreg,12);a.b('frame',cond=0)
    a.b(draw)
    a.mark('frame');a.add(x,x,12);a.sub(y,y,54);a.b(draw)
    a.mark('reader_menu');a.add(x,x,20);a.sub(y,y,54);a.b(draw)
    a.mark('file_row');a.add(x,x,4);a.sub(y,y,list_offset-8);a.b(draw)
    return a

def text_adapter(draw,kind,winreg,listreg,full,normal,selected,black,white,title=False):
    _,sizeoff,coloroff,yreg=kind
    a=Asm()
    # Save the original callee-saved registers, without moving native stack
    # arguments when tail-calling its renderer.
    a.mr(12,listreg) if listreg is not None else a.mov(12,0)
    a.push(0x00f0);a.mr(7,winreg) if winreg is not None else a.mov(7,0);a.mr(6,12)
    a.mov(12,18)
    if title:
        # Modal titles use SID+width ABI. Keep their language binding.
        a.half(1,7,0x20,signed=True);a.add(1,1,18)
        a.half(2,7,0x22,signed=True);a.add(2,2,18)
        a.half(3,7,0x24);a.sub(3,3,36)
        a.mov(12,18);a.store(12,13,16+sizeoff)
        a.l(12,white);a.store(12,13,16+coloroff)
        a.b('done')
    if full and winreg is not None:
        # List pagination is separate from the book's status/page renderer.
        a.half(4,7,0x22,signed=True);a.half(5,7,0x26);a.e(0xe0844005)
        a.sub(4,4,40);a.cr(yreg,4);a.b('hidden',cond=10)
    if listreg is not None:
        # +0x24 is global selection; +0x28 is the one-based visible selection.
        # Derive highlight from Y, so repainting either old or new rows works.
        a.half(4,7,0x22,signed=True);a.half(5,6,2);a.e(0xe0844005)
        a.e(0xe0400000|yreg<<16|5<<12|4) # r5 = textY - first-row top
        a.cmp(5,0);a.b('outside',cond=11)
        a.half(4,6,0x1a);a.load(12,6,0x34);a.e(0xe00c0c94);a.cr(5,12);a.b('outside',cond=2)
        a.half(12,6,0x28);a.sub(12,12,1);a.e(0xe00c0c94)
        a.e(0xe045500c);a.mov(12,normal);a.cmp(5,0);a.b('row',cond=11)
        a.cr(5,4);a.mov(12,selected,cond=3)
        a.mark('row')
        if full:
            # Preserve the vendor's distinct title/type/size columns and clips.
            xreg=0 if kind[0] in ('auto','sid_auto','printf') else 1
            a.half(4,7,0x20,signed=True);a.e(0xe0405004|xreg<<16)
            a.half(4,7,0x24);a.e(0xe1a040a4);a.cr(5,4);a.b('metadata',cond=2)
            a.half(xreg,7,0x20,signed=True);a.add(xreg,xreg,36)
            widthreg=2 if xreg==0 else 3
            a.l(4,576);a.mr(widthreg,4);a.b('styled')
            a.mark('metadata');a.mov(12,14);a.add(yreg,yreg,4)
            a.mark('styled')
        a.store(12,13,16+sizeoff);a.l(12,black);a.store(12,13,16+coloroff);a.b('done')
        a.mark('outside');a.mov(12,18)
    # Titles / page counters keep their native colors and geometry.
    a.store(12,13,16+sizeoff)
    a.mark('done');a.pop(0x00f0);a.b(draw)
    if full and winreg is not None:
        a.mark('hidden');a.pop(0x00f0);a.mov(0,1);a.e(0xe12fff1e)
    return a

def goto_title_adapter(draw,white):
    # This vendor dialog positions its panel explicitly rather than using a
    # ListWin object. R6 is panel X; [SP+0x24] is logical panel Y, before rotation.
    a=Asm();a.add(12,6,18);a.sh(12,1)
    a.load(12,13,0x24);a.add(12,12,18);a.sh(12,1,2)
    a.l(12,278);a.sh(12,1,4);a.mov(12,26);a.sh(12,1,6)
    a.mov(3,18);a.l(12,white);a.store(12,13);a.b(draw);return a

def patch(data,original,variant,c):
    if c.get('theme')!='minimal':return {}
    mp=mapping(variant);core=0 if variant=='SYSTEM' else -28
    pool=CodePool(data,original,extended=c.get('customization',False));changes=[];wrappers={};screen_meta=[];adapter_meta=[];special=[]
    black=pool.put(bytes((255,0,0xe3,0,255,255,8,0)),'theme black text')
    # Native rotated glyphs use byte 1 (255 = white), while the editor's
    # normal-angle clone also understands byte 3. Supply both representations.
    white=pool.put(bytes((255,255,0xe3,255,255,255,8,0)),'theme white text')
    def replace(va,to):
        before=u32(original,va)
        need(u32(data,va)==before,'Пересечение патчей темы '+hex(va))
        after=branch(va,to,condition=before>>28,link=True)
        struct.pack_into('<I',data,va-BIAS,after)
        changes.append({'address':va,'before':before,'after':after,'adapter':to})
    # Reader orientation wrappers share the same stack ABI as native UTF16,
    # ASCII and SID drawing, and are located relative to a matched callback.
    rd=mp[0x6010ade8]-0x6010ade8
    kinds={a+core:k for a,k in CORE_KINDS.items()}
    kinds.update({0x6010ac20+rd:('utf16',4,8,2),0x6010ab58+rd:('ascii',4,8,2),0x6010ad10+rd:('sid',4,8,2)})
    normal=min(r['font_size'] for r in c['rows'] if r['enabled'])
    selected=max(r['selected_font_size'] or r['font_size'] for r in c['rows'] if r['enabled'])
    for canon in sorted(FULL|MODAL|OTHER):
        start=mp[canon];end=function_end(original,start)
        winreg=listreg=None
        for va in range(start,min(start+192,end),4):
            w=u32(original,va)
            if w&0xffff0fff==0xe1a00000 and (w>>12)&15 in range(4,12):winreg=(w>>12)&15
            if w&0xfff00fff==0xe5900018 and (w>>16)&15==winreg:
                listreg=(w>>12)&15;break
        calls=[]
        for va in range(start,end,4):
            w=u32(original,va)
            if w&0x0f000000==0x0b000000 and target(original,va) in kinds:calls.append((va,target(original,va)))
        sid_calls=[va for va,t in calls if kinds[t][0]=='sid']
        title_site=sid_calls[-1] if canon in BOTTOM_TITLES and sid_calls else None
        count=0
        for va,t in calls:
            kind=kinds[t];title=va==title_site
            if canon in (0x600ea5b4,0x600ea0ac,0x60043990,0x60044960,0x600cc0f0,0x600f3b0c,0x60108488,0x60109378):continue
            if canon==0x6010e4a4 and t==0x6010ac20+rd:continue
            # printf is variadic: leave its call-specific stack arguments intact.
            if kind[0]=='printf' and canon not in FULL:continue
            if canon==0x6010e4a4 and kind[0]=='ascii':continue
            # This two-column widget has a different selection ABI.
            if canon==0x6010c270 and va==0x6010c4d4+rd:continue
            if canon==0x600429b0 and va==0x6004315c+(start-canon):continue
            use_list=listreg if canon in FULL|MODAL else None
            n,s=(22,22) if canon in FULL else (18,20)
            key=(t,winreg,use_list,canon in FULL,n,s,title)
            if key not in wrappers:
                wrappers[key]=pool.asm(text_adapter(t,kind,winreg,use_list,canon in FULL,n,s,black,white,title),'text '+hex(canon)+' '+kind[0]+(' title' if title else ''))
                adapter_meta.append({'address':wrappers[key],'target':t,'kind':kind,'win_register':winreg,'list_register':use_list,'full':canon in FULL,'title':title,'normal':n,'selected':s,'black':black,'white':white})
            replace(va,wrappers[key]);count+=1
        screen_meta.append({'canonical':canon,'entry':start,'end':end,'win_register':winreg,'list_register':listreg,'text_calls':count,'class':'list' if canon in FULL else 'dialog'})
    # Line-frame corrections run before each orientation primitive. Other RIDs
    # are passed through byte-for-byte; document images aren't modified here.
    bitmap_targets={0x6007882c+core,0x60078858+core,0x600788b0+core,0x60073070+core}
    file_delta=mp[0x600429b0]-0x600429b0;search_delta=mp[0x600c59a0]-0x600c59a0
    bitmap_meta=[]
    for t in sorted(bitmap_targets):
        rotated=t==0x60073070+core
        frames={}
        for va in range(0x60010000,0x60112000,4):
            # Restrict to reader/browser UI and common widgets. Main/options
            # already use their separate, tested raster compilers.
            if not (0x60041000<=va<0x60045000 or 0x600c0000<=va<0x60112000):continue
            if any(a<=va<b for a,b in pool.disabled_full):continue
            w=u32(original,va)
            if w&0x0f000000==0x0b000000 and target(original,va)==t:
                offset=59 if (0x60041000+file_delta<=va<0x60045000+file_delta or 0x600c5500+search_delta<=va<0x600c6600+search_delta) else 67
                if offset not in frames:
                    frames[offset]=pool.asm(bitmap_adapter(t,rotated,offset),'list raster '+hex(t)+' '+str(offset))
                    bitmap_meta.append({'address':frames[offset],'target':t,'rotated':rotated,'list_offset':offset})
                replace(va,frames[offset])
    import minimal_repairs
    import reader_dialogs
    reader=reader_dialogs.patch(data,original,variant,mp,pool,replace,black,white,c)
    import browser_dialogs
    browser=browser_dialogs.patch(data,original,mp,pool,reader,black,white)
    import external_screens
    repairs=minimal_repairs.patch(data,original,variant,mp,pool,replace,black,white,reader['notice']['address'])
    import minimal_refinements
    refinements=minimal_refinements.patch(data,original,variant,mp,pool,replace,black,white)
    # Allocate the fixed-size paint shims first; the BMP decoder can bridge
    # smaller remaining reserves without consuming those contiguous spans.
    external=external_screens.patch(data,original,variant,mp,pool,strict=c.get('customization',False),repair_refresh=c.get('external_refresh',False))
    import customization_firmware
    custom=customization_firmware.patch(data,original,variant,c,mp,pool,reader,external)
    result={'screens':screen_meta,'patches':changes,'allocations':pool.allocations,'adapters':adapter_meta,'special_adapters':special,'touch_disabled':pool.disabled,
            'normal_font_size':22,'selected_font_size':22,'dialog_font_size':18,'bitmap_adapters':bitmap_meta,'repairs':repairs,'reader':reader,'browser':browser,'external_screens':external,'customization':custom,'refinements':refinements,'runtime_tested':False}
    LAST[variant]=result
    return result

def resource_images(c,base):
    import graphics_firmware as gfx
    result={}
    def size(rid):return gfx.resource_image(base,rid).size
    def blank(rid,transparent=False):result[rid]=Image.new('L',size(rid),127 if transparent else 255)
    def frame(rid,newsize=None):
        im=Image.new('L',newsize or size(rid),255);ImageDraw.Draw(im).rectangle((0,0,im.width-1,im.height-1),outline=0,width=2);result[rid]=im
    def panel(rid,header=54):
        frame(rid);im=result[rid];ImageDraw.Draw(im).rectangle((1,1,im.width-2,min(header,im.height-2)),fill=0)
    def text_button(rid,text):
        im=Image.new('L',size(rid),255);d=ImageDraw.Draw(im)
        lines=text.split('\n');font_size=min(16,max(8,(im.width-8)//max(map(len,lines))))
        font=gfx.text_font(c,font_size)
        for i,line in enumerate(lines):
            width=d.textlength(line,font=font);d.text(((im.width-width)/2,(im.height-len(lines)*(font_size+5))/2+i*(font_size+5)),line,fill=0,font=font)
        result[rid]=im
    # File-type symbols, sort/status decorations, old underline separators.
    hidden=set(range(0xb0be,0xb0c1))|set(range(0xb0ce,0xb0d4))|{0xb0c2,0xb0c3,0xb0c5,0xb0d5,0xb0eb,0xb0ee,
      0xb127,0xb128,0xb133,0xb134,0xb135,0xb13a,0xb13b,0xb177,0xb18a,0xb188,0xb189,
      0xb196,0xb197,0xb1a5,0xb1a6,0xb1c4,0xb1c5,0xb1c6,0xb21d,0xb21e,
      0xb238,0xb239,0xb23d,0xb23e,0xb242,0xb243,0xb248,0xb24a,0xb24c,0xb24f,
      0xb252,0xb253,0xb256,0xb257,0xb258,0xb259,0xb25a,0xb260,0xb261,0xb262,0xb263,
      0xb264,0xb265,0xb268,0xb26c,0xb26d,0xb26e,0xb270,0xb271,0xb272,0xb273}
    for rid in hidden:blank(rid,True)
    # Native two-column reader menu: its old underline was 42px below text.
    frame(0xb257,(350,54));ImageDraw.Draw(result[0xb257]).rectangle((0,0,349,53),outline=0,width=3)
    # Standard and reader menus: normal rows are clean; selected rows are frames.
    for rid in (0xb0d6,0xb0d8,0xb0db,0xb0de,0xb0e2,0xb0e3,0xb0e4,0xb0e5,0xb0e6,0xb0e7,0xb1b3):blank(rid)
    for rid in (0xb0d7,0xb0d9,0xb0da,0xb0df,0xb0e0,0xb0e1,0xb1b4,0xb1bb,0xb1bc,0xb1bd,0xb129,0xb13d):frame(rid)
    for rid in LINE_FOCUS:
        frame(rid,(680,68));ImageDraw.Draw(result[rid]).rectangle((0,0,679,67),outline=0,width=c['focus']['border'])
    for rid in LINE_NORMAL:result[rid]=Image.new('L',(680,68),255)
    for rid in (0xb0c4,0xb0c5):
        result[rid]=Image.new('L',(600,50),255)
    ImageDraw.Draw(result[0xb0c5]).rectangle((0,0,599,49),outline=0,width=3)
    for rid in (*range(0xb0c7,0xb0ce),0xb0e8,0xb1b9,0xb1be,0xb120,0xb13c,0xb13e,
                *range(0xb12c,0xb133),*range(0xb23f,0xb242),*range(0xb244,0xb248),0xb249,0xb24b,0xb24d,0xb24e,0xb250,0xb251,0xb254,0xb255,0xb267,0xb269,0xb26a,0xb26b,0xb26f):panel(rid)
    # Header resources have the same box and placement, without arrows/dots.
    for rid in (0xb0dc,0xb0dd,0xb0ec,0xb1bf,0xb1c0,0xb1c2,0xb1c3,0xb23a,0xb23b,0xb23c):result[rid]=Image.new('L',size(rid),0)
    for rid,width in ((0xb1bf,758),(0xb1c2,758),(0xb1c0,1024),(0xb1c3,1024)):
        result[rid]=Image.new('L',(width,37),0)
    # Icon-only reader commands become short text controls in the same hit boxes.
    buttons={0xb198:'Удалить',0xb199:'Удалить',0xb19a:'Удалить',0xb19c:'Список',0xb19d:'Список',0xb19e:'Список',
      0xb19f:'Поиск',0xb1a0:'Поиск',0xb1a1:'Поиск',0xb1a2:'Размер',0xb1a3:'Размер',0xb1a4:'Размер',
      0xb1a8:'Слайд-шоу',0xb1a9:'О книге',0xb1aa:'Закладка',0xb1ab:'Добавлено',0xb1ac:'Инверсия',0xb1ad:'Размер',
      0xb1ae:'Шрифт',0xb1af:'Обновление',0xb1b0:'Перейти к',0xb1b1:'Сведения',0xb1b2:'Поля',0xb1b6:'Удалено',0xb1b7:'Поворот',0xb1b8:'Интервалы',
      0xb21d:'Память',0xb21e:'Карта',0xb13f:'?',0xb140:'Внимание'}
    for rid,text in buttons.items():text_button(rid,text)
    # Keyboard bitmaps carry their legends, independently of the system TTF.
    # Keep every original key box and its layout/state, replacing only art.
    for rid in range(0xb28b,0xb297):
        im=Image.new('L',size(rid),255);d=ImageDraw.Draw(im)
        lower=rid in (0xb28c,0xb28e,0xb290,0xb292,0xb294,0xb296)
        russian=rid>=0xb293
        def key(x,y,w,label):
            d.rectangle((x,y,x+w-1,y+43),outline=0,width=1)
            fs=16 if len(label)==1 else 10
            font=gfx.text_font(c,fs);tw=d.textlength(label,font=font)
            d.text((x+(w-tw)/2,y+(44-fs)/2-2),label,font=font,fill=0)
        for i,ch in enumerate('1234567890'):key(8+i*47,7,40,ch)
        for y,letters,x in ((59,'ЙЦУКЕНГШЩЗ' if russian else 'QWERTYUIOP',8),
                             (108,'ФЫВАПРОЛД' if russian else 'ASDFGHJKL',31),
                             (157,'ЯЧСМИТЬ' if russian else 'ZXCVBNM',79)):
            for i,ch in enumerate(letters):key(x+i*47,y,40,ch.lower() if lower else ch)
        key(8,157,65,'SHIFT');key(409,157,63,'DEL')
        if russian:
            for i,ch in enumerate('ХЪЖЭБЮЁ'):key(8+i*47,207,40,ch.lower() if lower else ch)
            key(337,207,65,'SPACE');key(409,207,63,'RU')
        else:
            key(8,207,300,'SPACE');key(314,207,88,'OK');key(409,207,63,'EN')
        result[rid]=im
    for rid in (0xb297,0xb298):
        im=Image.new('L',size(rid),255);d=ImageDraw.Draw(im)
        d.rectangle((2,18,376,57),outline=0,width=2)
        d.rectangle((396,18,466,57),outline=0,width=2)
        d.text((406,30),'ПОИСК',font=gfx.text_font(c,10),fill=0)
        result[rid]=im
    import minimal_repairs
    result.update(minimal_repairs.resource_images(c,base))
    import minimal_refinements
    result.update(minimal_refinements.resource_images(c,base))
    import reader_dialogs
    result.update(reader_dialogs.resource_images(c,base))
    import browser_dialogs
    result.update(browser_dialogs.resource_images(c,base))
    import customization_firmware
    result.update(customization_firmware.resource_images(c))
    return result

def patch_bitmap(base,c):
    if c.get('theme')!='minimal':return base
    import firmware as fw
    new=resource_images(c,base);stored={}
    old_count=struct.unpack_from('<H',base,0x3e)[0]
    count=max(old_count,((max(new)-0xb000+256)//256)*256)
    old_start=struct.unpack_from('<I',base,0x34)[0]
    data_start=max(old_start,((0x800+count*8+0x7ff)//0x800)*0x800)
    padding=data_start-old_start
    data=bytearray(base[:old_start])+bytearray(padding)+bytearray(base[old_start:])
    for i in range(old_count):
        off,n=fw.bitmap_record(base,i);struct.pack_into('<II',data,0x800+i*8,n,off+padding)
    # Every unused index has a valid transparent record.
    blank=len(data)-8;data[blank:blank]=struct.pack('<4H6B',1,1,8,4,0,0,0,0,0,0)+bytes([127])
    for i in range(old_count,count):struct.pack_into('<II',data,0x800+i*8,15,blank)
    struct.pack_into('<I',data,0x34,data_start);struct.pack_into('<H',data,0x3e,count)
    for rid,im in sorted(new.items()):
        off,n=fw.bitmap_record(base,min(rid-0xb000,0x1a7))
        pixels=im.tobytes();key=(im.size,pixels)
        if key not in stored:
            record=struct.pack('<4H',im.width,im.height,8,4)+base[off+8:off+14]+pixels
            where=len(data)-8;data[where:where]=record;stored[key]=(len(record),where)
        struct.pack_into('<II',data,0x800+(rid-0xb000)*8,*stored[key])
    struct.pack_into('<I',data,0x14,len(data)-8)
    struct.pack_into('<I',data,0x44,len(data)-data_start-8)
    need(data[-8:]==base[-8:],'Изменён конец ресурсов')
    need(0x800+count*8<=data_start,'Индекс пересекает данные ресурсов')
    for i in range(count):
        if i+0xb000 in new or i>=old_count:continue
        a,n=fw.bitmap_record(data,i);b,m=fw.bitmap_record(base,i)
        need(data[a:a+n]==base[b:b+m],'Изменён ресурс вне темы')
    # Appending preserves simple resource edits, but keeps orphaned originals.
    # Repack only the indexed records; all RIDs retain their exact record bytes.
    compact=bytearray(data[:data_start]);unique={}
    for i in range(count):
        off,n=fw.bitmap_record(data,i);raw=bytes(data[off:off+n]);key=(n,hashlib.sha256(raw).digest())
        if key not in unique:
            unique[key]=len(compact);compact.extend(raw)
        else:need(compact[unique[key]:unique[key]+n]==raw,'Коллизия графических данных')
        struct.pack_into('<II',compact,0x800+i*8,n,unique[key])
    compact.extend(data[-8:]);struct.pack_into('<I',compact,0x14,len(compact)-8)
    struct.pack_into('<I',compact,0x44,len(compact)-data_start-8)
    for i in range(count):
        a,n=fw.bitmap_record(compact,i);b,m=fw.bitmap_record(data,i)
        need(compact[a:a+n]==data[b:b+m],'Уплотнение изменило ресурс '+hex(i))
    return bytes(compact)
