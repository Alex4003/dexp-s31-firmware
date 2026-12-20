"""Data-driven screen renderer in verified, detached touch-handler bodies."""
import re
import struct
from options_firmware import branch
import native_screens as scenes

BIAS=0x6000be54
TOUCH_TAGS={'lists':b'ListWinTouch stautB=', 'information':b'ISetSystemSysInfoTouch',
 'reset':b'ISetSystemSysFactoryTouch','language':b'ISetSystemSysLanguagesTouch',
 'shutdown':b'ISetSystemSysPowerSettingTouch','economy':b'ISetSystemSysSleepSettingTouch',
 'time':b'ISetSystemSysTimeTouch','date':b'ISetSystemSysDateTouch'}
CANON={'information':0x60022308,'reset':0x600229c0,'language':0x600234c0,
 'shutdown':0x60023e68,'economy':0x60024078,'time':0x60024288,'date':0x600247c4,
 'format':0x6002a680,'refresh':0x6002abb0,'lists':0x60029b00}
BG={'information':0x6002235c,'reset':0x60022a30,'language':0x60023534,
 'shutdown':0x60023ed8,'economy':0x600240e8,'time':0x60024308,'date':0x60024834,
 'format':0x6002a6f0,'refresh':0x6002ac68}


def need(ok,message):
    if not ok:raise ValueError(message)


def u32(b,a):return struct.unpack_from('<I',b,a-BIAS)[0]
def target(b,a):
    w=u32(b,a);need(w&0x0e000000==0x0a000000,'Ожидался переход ARM')
    d=w&0xffffff;d=d-(1<<24) if d&0x800000 else d
    return a+8+4*d
def literal(b,a):
    w=u32(b,a);need(w&0x0f7f0000==0x051f0000,'Ожидалась загрузка литерала')
    return u32(b,a+8+((w&4095) if w&0x800000 else -(w&4095)))
def imm(v):
    for r in range(16):
        n=r*2;q=((v<<n)|(v>>(32-n if n else 32)))&0xffffffff
        if q<256:return r<<8|q
    raise ValueError('Не кодируется ARM immediate '+hex(v))


class Asm:
    def __init__(self):self.words=[];self.labels={};self.fix=[];self.pool=[]
    def e(self,*words):self.words.extend(words)
    def mark(self,label):self.labels[label]=len(self.words)*4
    def b(self,label,cond=14,link=False):self.fix.append((len(self.words),'b',label,cond,link));self.e(0)
    def call(self,addr):self.b(addr,link=True)
    def l(self,r,value):
        self.fix.append((len(self.words),'l',r,len(self.pool)));self.pool.append(value);self.e(0)
    def mov(self,r,value,cond=14):self.e(cond<<28|0x03a00000|r<<12|imm(value))
    def mr(self,r,s,cond=14):self.e(cond<<28|0x01a00000|r<<12|s)
    def add(self,r,s,value,cond=14):self.e(cond<<28|0x02800000|s<<16|r<<12|imm(value))
    def sub(self,r,s,value,cond=14):self.e(cond<<28|0x02400000|s<<16|r<<12|imm(value))
    def cmp(self,r,value,cond=14):self.e(cond<<28|0x03500000|r<<16|imm(value))
    def cr(self,r,s):self.e(0xe1500000|r<<16|s)
    def load(self,r,s,off=0,cond=14):self.e(cond<<28|0x05900000|s<<16|r<<12|off)
    def store(self,r,s,off=0,cond=14):self.e(cond<<28|0x05800000|s<<16|r<<12|off)
    def half(self,r,s,off=0,signed=False,cond=14):self.e(cond<<28|0x01d000b0|(0x40 if signed else 0)|s<<16|r<<12|(off&0xf0)<<4|off&15)
    def sh(self,r,s,off=0):self.e(0xe1c000b0|s<<16|r<<12|(off&0xf0)<<4|off&15)
    def byte(self,r,s,off=0):self.e(0xe5d00000|s<<16|r<<12|off)
    def push(self,mask):self.e(0xe92d0000|mask)
    def pop(self,mask):self.e(0xe8bd0000|mask)
    def build(self,start):
        words=self.words.copy();pool_start=start+len(words)*4
        for i,kind,*args in self.fix:
            if kind=='b':
                label,cond,link=args;dest=start+self.labels[label] if isinstance(label,str) else label
                words[i]=branch(start+i*4,dest,condition=cond,link=link)
            else:
                r,j=args;disp=pool_start+j*4-(start+i*4+8)
                need(0<=disp<4096,'Литерал вне ARM-диапазона');words[i]=0xe59f0000|r<<12|disp
        words.extend(self.pool);return struct.pack('<%dI'%len(words),*words)
    def size(self):return (len(self.words)+len(self.pool))*4


def locate(original):
    touch=[];paint=[]
    for msg,out in ((1002,touch),(1003,paint)):
        for m in re.finditer(re.escape(struct.pack('<II',msg,msg)),original):
            if m.start()+16>len(original):continue
            fn=struct.unpack_from('<I',original,m.start()+8)[0]
            if 0x60022000<=fn<0x6002b500:out.append((m.start()+BIAS,fn))
    result={}
    for key,tag in TOUCH_TAGS.items():
        positions=[m.start()+BIAS for m in re.finditer(re.escape(tag),original)]
        need(len(positions)==1,'Не найден обработчик '+key)
        end=positions[0];candidates=[(t,f) for t,f in touch if 0<end-f<2048]
        need(candidates,'Не найдена таблица событий '+key)
        t,start=max(candidates,key=lambda x:x[1])
        painters=[(pt,pf) for pt,pf in paint if 0<t-pt<=80]
        need(painters,'Не найдена функция рисования '+key)
        result[key]={'touch':start,'end':end,'table':t,'paint':max(painters)[1]}
    # The two vendor refresh/format handlers share their debug string.
    refresh_rows=[(t,f) for t,f in touch if f>result['lists']['touch']]
    refresh_paints=[]
    for t,f in refresh_rows:
        p=[(pt,pf) for pt,pf in paint if 0<t-pt<=80]
        if p:refresh_paints.append(max(p)[1])
    vals=sorted(set(refresh_paints))
    need(len(vals)>=2,'Не найдены диалоги форматирования/обновления')
    result['format']={'paint':vals[0]};result['refresh']={'paint':vals[1]}
    return result


class Pool:
    def __init__(self,data,original,locations,screens=()):
        self.data=data;self.spans=[];self.allocations=[];unsafe=set()
        for key,p in locations.items():
            if 'touch' not in p:continue
            a,b=p['touch'],p['end']
            need(u32(original,a)&0xffff0000==0xe92d0000,'Не совпал вход touch '+key)
            # Only event 1002 (touch coordinates) is detached. Key handlers,
            # paint callbacks, constructors and actions keep their pointers.
            self.spans.append([a+8,b,key])
        # These paint bodies are bypassed by an unconditional background shim.
        # Keep their entry, early-return epilogue and every external reference.
        for sid in screens:
            if sid in ('options','power','clock','information','time','date'):continue
            entry=locations[sid]['paint'];bg=entry+BG[sid]-CANON[sid]
            save=u32(original,entry);need(save&0xffff0000==0xe92d0000,'Не найден пролог '+sid)
            pop=0xe8bd0000|((save&0xffff)^0xc000)
            bound=next((va for va in range(bg+4,entry+3000,4) if u32(original,va)&0xffff0000==0xe92d0000),entry+3000)
            end=next((va+4 for va in range(bg+4,bound,4) if u32(original,va)==pop or u32(original,va)>>24==0xea and entry<=target(original,va)<bg),None)
            need(end is not None,'Не найден конец рисования '+sid)
            self.spans.append([bg+4,end,'paint:'+sid])
        # Literal pools are shared with adjacent key handlers. Preserve the tail
        # starting at every externally referenced address; never reuse it.
        original_spans=[p.copy() for p in self.spans]
        for _ in range(12):
            previous=[p.copy() for p in self.spans]
            def protect(source,dest):
                if any(a-(0 if key.startswith('paint:') else 8)<=source<b for a,b,key in self.spans):return
                for p in self.spans:
                    if p[0]<=dest<p[1]:p[1]=dest&~3
            for off in range(0x41ac,min(len(original)-8,0x2b4300),4):
                va=off+BIAS;w=struct.unpack_from('<I',original,off)[0]
                if w&0x0e000000==0x0a000000 and w>>28<=14:
                    d=w&0xffffff;d=d-(1<<24) if d&0x800000 else d
                    protect(va,va+8+4*d)
                if w&0x0f7f0000==0x051f0000:
                    protect(va,va+8+((w&4095) if w&0x800000 else -(w&4095)))
            for off in range(0,len(original)-3,4):
                v=struct.unpack_from('<I',original,off)[0]
                if 0x60022000<=v<=0x6002b500:protect(off+BIAS,v)
            if self.spans==previous:break
        else:raise ValueError('Не удалось изолировать резерв обработчиков координат')
        self.spans=[p for p in self.spans if p[1]-p[0]>=16]
        need(self.spans,'Не найден изолированный резерв для рисования экранов')
        for a,b,key in self.spans:
            if not key.startswith('paint:'):struct.pack_into('<II',data,a-8-BIAS,0xe3a00001,0xe12fff1e)
    def reserve(self,size,name):
        size=(size+3)&~3
        available=[(b-a,i) for i,(a,b,_) in enumerate(self.spans) if b-a>=size]
        need(available,'Не хватает резерва для экрана: '+name)
        _,i=min(available);addr=self.spans[i][0];self.spans[i][0]+=size
        self.allocations.append({'name':name,'address':addr,'size':size});return addr
    def put(self,raw,name):
        addr=self.reserve(len(raw),name);self.data[addr-BIAS:addr-BIAS+len(raw)]=raw;return addr
    def asm(self,a,name):
        addr=self.reserve(a.size(),name);raw=a.build(addr);self.data[addr-BIAS:addr-BIAS+len(raw)]=raw;return addr


def make_painter(shared,draw,labels=0):
    a=Asm();a.push(0x41f0);a.sub(13,13,16);a.mr(4,0);a.mr(5,1);a.mr(6,2)
    a.add(0,5,24);a.e(0xe890000f)
    for r,off in enumerate((0x20,0x22,0x24,0x26)):a.sh(r,4,off)
    a.load(0,5,68);a.cmp(0,1);a.b('global',cond=1)
    a.load(0,4,0x18);a.half(7,0,0x28);a.sub(7,7,1);a.b('index')
    a.mark('global');a.l(0,shared);a.load(7,0,4)
    a.mark('index');a.load(0,5,16);a.cr(7,0);a.mov(7,0,cond=2)
    a.load(0,5,20);a.e(0xe0080790);a.cmp(0,2);a.b('choose',cond=1)
    a.l(1,shared);a.load(1,1,8);a.cmp(1,0);a.add(8,8,1,cond=1)
    a.mark('choose');a.cmp(6,0);a.load(2,5,8,cond=0);a.load(2,5,12,cond=1)
    a.cmp(2,0);a.b('foreground',cond=0);a.e(0xe0822008)
    a.load(0,5,24);a.load(1,5,28);a.cmp(6,0);a.load(0,5,56,cond=1);a.load(1,5,60,cond=1)
    a.mov(3,8);a.store(3,13);a.mov(3,0);a.call(draw)
    a.cmp(6,0);a.b('foreground',cond=1)
    if labels:
        a.load(1,5,4);a.cmp(1,0);a.b('no_labels',cond=0);a.mr(0,4);a.mr(2,7);a.call(labels)
        a.mark('no_labels')
    a.load(2,5,12);a.cmp(2,0);a.b('no_mask',cond=0);a.e(0xe0822008)
    a.load(0,5,56);a.load(1,5,60);a.mov(3,8);a.store(3,13);a.mov(3,0);a.call(draw)
    a.mark('no_mask');a.load(0,5,40);a.cmp(0,0);a.b('foreground',cond=0)
    a.load(3,5,48);a.e(0xe12fff33);a.load(1,5,44);a.cr(0,1);a.b('done',cond=2)
    a.e(0xe1a01080);a.cr(0,7);a.add(1,1,1,cond=0);a.load(2,5,40);a.e(0xe0822001)
    a.load(0,5,24);a.load(1,5,28);a.mov(3,8);a.store(3,13);a.mov(3,0);a.call(draw)
    a.mark('foreground');a.load(2,5,52);a.cmp(2,0);a.b('done',cond=0);a.e(0xe0822008)
    a.load(0,5,24);a.load(1,5,28);a.load(3,5,64);a.e(0xe1a0c803,0xe1a0c82c,0xe080000c,0xe0811823)
    a.mov(3,8);a.store(3,13);a.mov(3,0);a.call(draw)
    a.mark('done');a.mov(0,1);a.add(13,13,16);a.pop(0x81f0);return a

def make_labels(draw):
    a=Asm();a.push(0x43f0);a.sub(13,13,36);a.mr(4,0);a.mr(5,1);a.mr(6,2)
    a.mark('next');a.half(0,5);a.cmp(0,0);a.b('done',cond=0);a.mr(7,5)
    a.half(1,5,14,signed=True);a.cr(1,6);a.add(7,7,16,cond=0)
    a.byte(0,7,13);a.cmp(0,0);a.b('skip',cond=0)
    a.half(0,7);a.store(0,13);a.byte(0,7,10);a.store(0,13,4)
    a.l(0,0x00e400ff);a.byte(1,7,12);a.e(0xe1800c01);a.store(0,13,16)
    a.l(0,0x0008ffff);a.store(0,13,20);a.add(0,13,16);a.store(0,13,8)
    a.byte(0,7,11);a.store(0,13,12)
    a.add(9,7,2);a.mr(0,4);a.half(1,7,2,signed=True);a.half(2,7,4,signed=True);a.half(3,7,6);a.call(draw)
    a.mark('skip');a.add(5,5,32);a.b('next')
    a.mark('done');a.add(13,13,36);a.pop(0x83f0);return a

def label_pair(c,e,win):
    import native_localization as l10n
    raw=bytearray()
    for selected in (-1,e.get('owner_index',-2)):
        s=scenes.style(c,e,selected);x=win['x']+s['x'];y=win['y']+s['y']
        visible=s['visible'] and win['visible'] and l10n.is_stock(c,e,selected) and 0<=s['x']<win['width'] and 0<=s['y']<win['height']
        width=max(1,min(s['width'],758-x,win['width']-s['x']))
        height=max(1,min(s['height'],win['height']-s['y']))
        raw.extend(struct.pack('<HhhHHBBBBh',e['sid'],x,y,width,height,s['font_size'],s['spacing'],s['tone'],int(visible),e.get('owner_index',-1)))
    return bytes(raw)


def make_ascii(shared,draw):
    a=Asm();a.push(0x4270);a.sub(13,13,20);a.mr(4,1);a.mr(5,0)
    a.l(0,shared);a.load(0,0,4);a.half(1,4,14,signed=True);a.cr(0,1);a.add(4,4,32,cond=0)
    a.byte(0,4,13);a.cmp(0,0);a.b('done',cond=0)
    a.store(5,13);a.half(0,4,8);a.store(0,13,4);a.add(0,4,16);a.store(0,13,8);a.half(0,4,10);a.store(0,13,12)
    a.mr(9,4);a.mov(0,0);a.half(1,4,0,signed=True);a.half(2,4,2,signed=True);a.half(3,4,4);a.call(draw)
    a.mark('done');a.add(13,13,20);a.pop(0x8270);return a


def make_utf16(shared,draw):
    a=Asm();a.push(0x4270);a.sub(13,13,28);a.mr(4,12);a.mr(5,0)
    a.l(0,shared);a.load(0,0,4);a.half(1,4,14,signed=True);a.cr(0,1);a.add(4,4,32,cond=0)
    a.byte(0,4,13);a.cmp(0,0);a.b('done',cond=0)
    a.load(0,13,48);a.store(0,13);a.load(0,13,52);a.store(0,13,4)
    a.half(0,4,8);a.store(0,13,8);a.add(0,4,16);a.store(0,13,12);a.half(0,4,10);a.store(0,13,16)
    a.mr(9,4);a.mr(0,5);a.half(1,4,0,signed=True);a.half(2,4,2,signed=True);a.half(3,4,4);a.call(draw)
    a.mark('done');a.add(13,13,28);a.pop(0x8270);return a


def make_split(ascii_draw):
    a=Asm();a.push(0x41f0);a.sub(13,13,80);a.mr(4,0);a.mr(5,1);a.mr(6,2)
    a.mark('next');a.cmp(6,0);a.b('done',cond=0)
    a.mark('find');a.e(0xe4d40001);a.cmp(0,0);a.b('done',cond=0);a.cmp(0,60);a.b('find',cond=1)
    a.add(7,13,8);a.mov(8,0)
    a.mark('copy');a.e(0xe4c70001);a.add(8,8,1);a.cmp(0,62);a.b('paint',cond=0);a.cmp(8,63);a.b('paint',cond=2)
    a.e(0xe4d40001);a.cmp(0,0);a.b('copy',cond=1)
    a.mark('paint');a.mov(0,0);a.e(0xe5c70000);a.add(0,13,8);a.mr(1,5);a.call(ascii_draw)
    a.add(5,5,64);a.sub(6,6,1);a.b('next')
    a.mark('done');a.add(13,13,80);a.pop(0x81f0);return a


def field_pair(c,e,win):
    raw=bytearray()
    for selected in (-1,e.get('owner_index',-2)):
        s=scenes.style(c,e,selected);visible=s['visible'] and win['visible']
        x=win['x']+s['x'];y=win['y']+s['y'];width=max(1,min(s['width'],758-max(0,x),win['width']-s['x']))
        need(0<=x<758 and 0<=y<1024,'Живое поле должно находиться на экране: '+e['key'])
        metadata=bytes((255,0,0xe4,s['tone'],255,255,8,0))
        height=max(1,min(s['height'],win['height']-s['y']))
        raw.extend(struct.pack('<hhHHHHBBh8s8x',x,y,width,height,s['font_size'],s['spacing'],s['tone'],int(visible),e.get('owner_index',-1),metadata))
    return bytes(raw)


def make_glyph(old,enhanced=False):
    """Native glyph coverage, tone and per-field clipping. R9 carries a rect."""
    a=Asm();a.push(0x4ff0);a.sub(13,13,12);a.load(8,13,48)
    a.cr(0,1);a.b('done',cond=2)
    a.byte(10,3,2);a.cmp(10,0xe4);a.b('unclipped',cond=1)
    # Native surface origin and framebuffer end define the same coordinates
    # used by the stock text functions. Keep the original bottom bound too.
    a.half(10,4,0xa);a.e(0xe00a089a,0xe041a00a)
    a.half(11,9,2,signed=True);a.half(12,4,0x16);a.e(0xe05bb00c);a.mov(11,0,cond=4)
    a.e(0xe00b089b,0xe08aa00b)
    a.half(11,9,0,signed=True);a.half(12,4,0x14);a.e(0xe05bb00c);a.mov(11,0,cond=4);a.store(11,13,8);a.e(0xe08aa00b)
    a.store(10,13);a.half(11,9,4);a.store(11,13,4)
    a.half(12,9,6);a.sub(12,12,1);a.e(0xe00c089c,0xe08cc00a,0xe08cc00b);a.cr(1,12);a.mr(1,12,cond=8)
    a.load(12,13,8);a.e(0xe04aa00c)
    a.mark('row_back');a.cr(10,0);a.b('row_forward',cond=9);a.e(0xe04aa008);a.b('row_back')
    a.mark('row_forward');a.e(0xe08ac008);a.cr(12,0);a.b('row_found',cond=8);a.mr(10,12);a.b('row_forward')
    a.mark('row_found');a.load(12,13,8);a.e(0xe08aa00c,0xe08ab00b);a.load(12,13);a.cr(10,12);a.mr(10,12,cond=3);a.b('body')
    a.mark('unclipped');a.mov(10,0);a.store(10,13,4);a.e(0xe3e0b000)
    a.mark('body');a.byte(9,3,3);a.e(0xe2699c01)
    for off in range(4,len(old),4):
        a.mark('old_'+str(off));w=struct.unpack_from('<I',old,off)[0]
        if off==4:a.load(8,13,48)
        elif w==0xe8bd81f0:a.b('done')
        elif off==0x94:a.b('tone')
        elif off in (0x40,0x98):a.b('store_'+str(off))
        elif off in (0x5c,0xb4):a.b('row_'+str(off))
        elif w&0x0e000000==0x0a000000:
            d=w&0xffffff;d=d-(1<<24) if d&0x800000 else d;t=off+8+4*d
            need(4<=t<len(old),'Внешний переход в глифе');a.b('old_'+str(t),cond=w>>28,link=bool(w&0x1000000))
        else:a.e(w)
    a.mark('tone');a.e(0xe26550ff)
    if enhanced:a.push(1);a.add(0,5,1);a.e(0xe0050590,0xe1a05425);a.pop(1)
    a.e(0xe0050599,0xe1a05425,0xe0455009,0xe2855c01);a.b('old_152')
    for off in (0x40,0x98):
        a.mark('store_'+str(off));a.cr(4,10);a.b('old_'+str(off+4),cond=3)
        a.cr(4,11);a.b('old_'+str(off+4),cond=2);a.cr(4,1);a.b('old_'+str(off+4),cond=2)
        a.e(0xe5c45000);a.b('old_'+str(off+4))
    for off in (0x5c,0xb4):
        a.mark('row_'+str(off));a.e(0xe0800008);a.load(12,13,4);a.cmp(12,0);a.b('old_'+str(off+4),cond=0)
        a.e(0xe08bb008,0xe04ba00c);a.load(12,13);a.cr(10,12);a.mr(10,12,cond=3);a.b('old_'+str(off+4))
    a.mark('done');a.add(13,13,12);a.pop(0x8ff0);return a


def patch(data,original,variant,c):
    plan=scenes.compilation_plan(c)
    if not plan:return {}
    loc=locate(original);pool=Pool(data,original,loc,plan);ui_delta=loc['time']['paint']-CANON['time']
    core_delta=0 if variant=='SYSTEM' else -28
    draw_bitmap=0x6007882c+core_delta;draw_utf16=0x600796d0+core_delta;draw_ascii=0x600798f8+core_delta
    shared=literal(original,0x60024384+ui_delta)
    # Untouched native data references are decoded from this variant, not guessed.
    syscfg=literal(original,0x60023fc4+ui_delta)
    langptr=literal(original,0x600235c4+ui_delta)
    addresses={sid:p['paint'] for sid,p in loc.items()}
    addresses['format']=loc['format']['paint'];addresses['refresh']=loc['refresh']['paint']
    def site(sid,canonical):return addresses[sid]+canonical-CANON[sid]
    def word(addr,expected,new):
        need(u32(data,addr)==expected,'Не совпал патч экрана '+hex(addr));struct.pack_into('<I',data,addr-BIAS,new)
    def redirect(addr,to):word(addr,u32(original,addr),branch(addr,to,link=True))
    labels=pool.asm(make_labels(0x600799fc+core_delta),'localized labels')
    painter=pool.asm(make_painter(shared,draw_bitmap,labels),'paint screen')
    ascii_styler=pool.asm(make_ascii(shared,draw_ascii),'style ASCII')
    utf_styler=pool.asm(make_utf16(shared,draw_utf16),'style UTF16')
    splitter=pool.asm(make_split(ascii_styler),'split live numbers')
    descs={};pairs={}
    for sid,p in plan.items():
        win=p['window'];p['descriptor']=pool.reserve(72,'descriptor '+sid);descs[sid]=p['descriptor']
        pairs[sid]={}
        localized=[e for e in scenes.definitions()[sid]['elements'] if e.get('sid')]
        field_data=b''.join(label_pair(c,e,win) for e in sorted(localized,key=lambda e:scenes.style(c,e,-1)['z']))+bytes(4)
        fields=pool.put(field_data,'localized fields '+sid) if localized else 0
        for e in scenes.definitions()[sid]['elements']:
            if e.get('live') and sid=='information':
                pairs[sid][e['key']]=pool.put(field_pair(c,e,win),'field '+e['key'])
        getter=0
        if p['checked']:
            a=Asm()
            if sid=='refresh':a.b(target(original,site('refresh',0x6002adb8)))
            elif sid=='language':a.l(0,langptr);a.load(0,0);a.half(0,0,0x26);a.e(0xe12fff1e)
            elif sid=='shutdown':a.l(0,syscfg);a.half(0,0,0x42);a.e(0xe12fff1e)
            else:a.l(0,syscfg);a.load(0,0,0x70);a.e(0xe12fff1e)
            raw_getter=pool.asm(a,'get chosen '+sid)
            if sid=='refresh':mapping=(0,8,16)
            elif sid=='language':mapping=(10,1,3,6,8,7,4,5,14,9)
            elif sid=='shutdown':mapping=(0,3600,7200,10800,14400)
            else:
                pointer=literal(original,0x600241d0+ui_delta)
                mapping=struct.unpack_from('<6H',original,pointer-BIAS)
            a=Asm();a.push(0x4010);a.call(raw_getter);a.mov(1,0)
            for i,value in enumerate(mapping):
                a.l(2,value);a.cr(0,2);a.mov(1,i,cond=0);a.b('got',cond=0)
            a.mov(1,0)
            a.mark('got');a.mr(0,1);a.pop(0x8010);getter=pool.asm(a,'chosen index '+sid)
        values=[scenes.PAGES[sid].get('window_id',0),fields,0xb000+p['base'],0xb000+p['mask'] if p['mask'] else 0,
                p['states'],p['multiplier'],win['x'],win['y'],win['width'],win['height'],
                0xb000+p['checked'] if p['checked'] else 0,scenes.definitions()[sid]['checked_count'],getter,0xb000+p['foreground'] if p['foreground'] else 0,
                p['mask_box'][0],p['mask_box'][1],p['foreground_box'][0]|(p['foreground_box'][1]<<16),int('children' in scenes.PAGES[sid])]
        struct.pack_into('<18I',data,p['descriptor']-BIAS,*values)
    # Global draw-glyph dispatch preserves the existing main-menu contrast hook.
    glyph=0x60075c04+core_delta;callsite=0x60079288+core_delta
    prior=target(data,callsite)
    old=original[glyph-BIAS:glyph-BIAS+0xd0];need(len(old)==0xd0,'Не найден рендерер глифа')
    clone_addr=pool.asm(make_glyph(old,c['text'].get('contrast')=='enhanced'),'tone glyph clone')
    # Byte 3 is unused native padding, but carries the editor's tone. The
    # original memcpy(3) left it uninitialized; 4 still fits the native slot.
    word(0x60079188+core_delta,0xe3a02003,0xe3a02004)
    a=Asm();a.byte(12,3,2);a.cmp(12,0xe3);a.b(clone_addr,cond=0);a.cmp(12,0xe4);a.b(clone_addr,cond=0);a.b(prior)
    dispatcher=pool.asm(a,'glyph dispatcher');struct.pack_into('<I',data,callsite-BIAS,branch(callsite,dispatcher,link=True))
    for sid,p in plan.items():
        if 'children' in scenes.PAGES[sid]:continue
        entry=addresses[sid];bg=site(sid,BG[sid]);dyn=sid in ('time','date','information')
        # Find the native early-return epilogue and final invalidation clear.
        epilogues=[va for va in range(entry,bg,4) if u32(original,va)&0xfffff000==0xe28dd000 and u32(original,va+4)&0xffff8000==0xe8bd8000]
        need(epilogues or dyn,'Не найден выход рисования '+sid);epilogue=epilogues[0] if epilogues else 0
        limit=entry+min(3000, (0x600229c0-CANON[sid]) if sid=='information' else 2000)
        clears=[va for va in range(bg,min(limit,BIAS+len(original)-8),4) if u32(original,va)==0xe3a00000 and u32(original,va+4)==0xe1c402ba]
        need(clears or not dyn,'Не найдено завершение рисования '+sid);clear=clears[0] if clears else 0
        a=Asm()
        if dyn:a.push(0x500f)
        a.mr(0,4);a.l(1,p['descriptor']);a.mov(2,0);a.call(painter)
        if dyn:a.pop(0x900f)
        else:a.mov(0,0);a.sh(0,4,0x2a);a.mov(0,1);a.b(epilogue)
        shim=pool.asm(a,'background '+sid)
        word(bg,u32(original,bg),branch(bg,shim,link=dyn))
        if not dyn:continue
        # Native formatting and data reads continue. Static strings, icons and
        # underlines now come from the compiled state image.
        for va in range(bg+4,clear,4):
            w=u32(original,va)
            if w>>24!=0xeb:continue
            if target(original,va) in (draw_bitmap,0x600799fc+core_delta,draw_utf16):
                word(va,u32(data,va),0xe1a00000)
        a=Asm();a.mr(0,4);a.l(1,p['descriptor']);a.mov(2,1);a.call(painter);a.mov(0,0);a.b(clear+4)
        post=pool.asm(a,'clip and foreground '+sid);word(clear,u32(original,clear),branch(clear,post))
        if sid in ('time','date'):
            keys=[sid+'_value_'+str(i) for i in range(3)]
            raw=b''.join(field_pair(c,next(e for e in scenes.definitions()[sid]['elements'] if e['key']==key),p['window']) for key in keys)
            fields=pool.put(raw,'number fields '+sid)
            a=Asm();a.mr(0,3);a.l(1,fields);a.mov(2,len(keys));a.b(splitter)
            shim=pool.asm(a,'number arguments '+sid)
            va=site(sid,0x60024470 if sid=='time' else 0x600248fc)
            word(va,u32(data,va),branch(va,shim,link=True))
            if sid=='time':
                pair=fields+2*64;a=Asm();a.l(12,pair);a.b(utf_styler)
                shim=pool.asm(a,'time format arguments');va=site(sid,0x600244dc)
                word(va,u32(data,va),branch(va,shim,link=True))
        else:
            # Information has a small variant-specific block in its middle.
            # Bind the four live fields by renderer-call order, not file offset.
            utf_calls=[va for va in range(bg+4,clear,4) if u32(original,va)>>24==0xeb and target(original,va)==draw_utf16]
            ascii_calls=[va for va in range(bg+4,clear,4) if u32(original,va)>>24==0xeb and target(original,va)==0x6007ace0+core_delta]
            need(len(utf_calls)==5 and len(ascii_calls)==7,'Не совпала структура живых полей «Информации»')
            keys=['value_2_0','value_2_1','value_3_0','value_3_1']
            for addr,key in zip(utf_calls[-4:],keys):
                pair=pairs[sid]['information_'+key]
                a=Asm();a.l(12,pair);a.b(utf_styler);shim=pool.asm(a,'live '+key)
                word(addr,u32(data,addr),branch(addr,shim,link=True))
            for addr,key in zip(ascii_calls[-4:],keys):
                a=Asm();a.mr(0,3);a.l(1,pairs[sid]['information_'+key]);a.b(ascii_styler)
                shim=pool.asm(a,'live ASCII '+key);word(addr,u32(data,addr),branch(addr,shim,link=True))
            for addr in ascii_calls[:-4]:struct.pack_into('<I',data,addr-BIAS,0xe1a00000)
    list_desc=[(sid,p) for sid,p in plan.items() if 'children' in scenes.PAGES[sid]]
    if list_desc:
        a=Asm();a.push(0x4010);a.half(0,5,0x28)
        for sid,p in list_desc:
            a.l(1,scenes.PAGES[sid]['window_id']);a.cr(0,1);a.b(sid,cond=0)
        a.pop(0x4010);a.mov(3,8);a.b(site('lists',0x60029bc4))
        for sid,p in list_desc:
            a.mark(sid);a.mr(0,5);a.l(1,p['descriptor']);a.mov(2,0);a.call(painter);a.pop(0x4010);a.mov(1,0);a.b(site('lists',0x6002a098))
        shim=pool.asm(a,'list screen dispatch');va=site('lists',0x60029bc0);word(va,u32(original,va),branch(va,shim))
    return {'screens':list(plan),'allocations':pool.allocations,'touch_disabled':list(TOUCH_TAGS),'states':sum(p['states']*p['multiplier'] for p in plan.values())}
