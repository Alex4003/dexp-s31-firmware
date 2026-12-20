"""Execute the emitted decoder, including real pixel loops and cleanup paths."""
import struct
from arm_check import Arm
import firmware as fw
from external_screens import W,H,PIXELS,BMP_PIXELS
from verify_refinements import WIN,SP,STOP

class FastArm(Arm):
    # Same interpreter; dense RAM avoids millions of dictionary byte lookups.
    def __init__(self,data):
        super().__init__();self.pages={};self.put(fw.BIAS,data)
        self.r[13]=SP;self.r[14]=STOP
    def put(self,addr,raw):
        while raw:
            key=addr>>20;offset=addr&0xfffff;n=min(len(raw),0x100000-offset)
            page=self.pages.get(key)
            if page is None:page=self.pages[key]=bytearray(0x100000)
            page[offset:offset+n]=raw[:n]
            addr+=n;raw=raw[n:]
    def raw(self,addr,n):
        return bytes(self.pages[addr>>20][addr&0xfffff:(addr&0xfffff)+n]) if (addr&0xfffff)+n<=0x100000 else bytes(self.read(addr+i,1) for i in range(n))
    def read(self,addr,n=4):
        addr&=0xffffffff;p=self.pages.get(addr>>20)
        if p is None:return 0
        off=addr&0xfffff
        if off+n>0x100000:return sum(self.read(addr+i,1)<<(8*i) for i in range(n))
        if n==1:return p[off]
        if n==2:return struct.unpack_from('<H',p,off)[0]
        if n==4:return struct.unpack_from('<I',p,off)[0]
        return int.from_bytes(p[off:off+n],'little')
    def write(self,addr,value,n=4):self.put(addr&0xffffffff,(value&((1<<(8*n))-1)).to_bytes(n,'little'))

def bmp(top=False,dib=40,pad=0,colors=256):
    palette=bytes(v for i in range(colors) for v in ((i*3)%256,(255-i),i,0))
    row=bytes(i%colors for i in range(W))+b'\x11\x22'
    rows=[bytes(((i+y)%colors for i in range(W)))+b'\x11\x22' for y in range(H)]
    pixels=b''.join(rows if top else reversed(rows));offset=14+dib+len(palette)+pad
    header=struct.pack('<2sIHHIIiiHHIIiiII',b'BM',offset+len(pixels),0,0,offset,dib,W,-H if top else H,1,8,0,len(pixels),0,0,colors,0)
    raw=header+bytes(dib-40)+palette+bytes(pad)+pixels
    gray=bytes((29*((i*3)%256)+150*(255-i)+77*i)>>8 for i in range(colors))
    expected=bytes(gray[(i+y)%colors] for y in range(H) for i in range(W))
    return raw,expected

def harness(data,m,raw,fail_alloc=0,short=0,eof=None,drive='E'):
    a=FastArm(data);api=m['api'];state={'opens':[],'closed':0,'alloc':0,'live':set(),'freed':[],'pos':0,'reads':0,'draws':[]}
    def fopen(z):
        path=''.join(chr(z.read(z.r[0]+i*2,2)) for i in range(32)).split('\0')[0]
        assert path[1:] in (':\\Screens\\sleep.bmp',':\\Screens\\poweroff.bmp')
        assert z.string(z.r[1])==b'rb';state['opens'].append(path)
        z.r[0]=0x70001000 if raw is not None and path[0]==drive else 0
        state['pos']=0
    def fread(z):
        assert z.r[1]==1 and z.r[3]==0x70001000
        pos=state['pos'];end=min(len(raw),eof if eof is not None else len(raw));n=min(z.r[2],max(0,end-pos))
        if short:n=min(n,short)
        a.put(z.r[0],raw[pos:pos+n]);state['pos']+=n;state['reads']+=1;z.r[0]=n
    def malloc(z):
        state['alloc']+=1;size=z.r[0];assert size in (2048,PIXELS)
        if state['alloc']==fail_alloc:z.r[0]=0;return
        z.r[0]=0x74000000 if size==2048 else 0x74100000
        assert z.r[0] not in state['live'];state['live'].add(z.r[0])
    def free(z):
        assert z.r[0] in state['live'],('double/invalid free',hex(z.r[0]))
        state['live'].remove(z.r[0]);state['freed'].append(z.r[0])
    def close(z):assert z.r[0]==0x70001000;state['closed']+=1
    def gray(z):
        assert z.r[:2]==[0,0] and [z.read(z.r[3]+i*2,2) for i in range(4)]==[0,0,W,H]
        assert z.r[2] in state['live'];state['draws'].append(z.r[2])
    for key,fn in (('open',fopen),('read',fread),('malloc',malloc),('free',free),('close',close),('gray',gray),('clear',lambda z:None)):a.stubs[api[key]]=fn
    for off,value in ((0x20,0),(0x22,0),(0x24,W),(0x26,H)):a.write(WIN+off,value,2)
    return a,state

def check(data,original,meta,variant,c,full=True):
    m=meta['external_screens'];sleep,off=m['entry_edits'];cases=0
    path=sleep['path']
    good,expected=bmp();top,exp_top=bmp(True,108,513)
    # Invalid headers fail before image allocation and never touch display.
    invalid=[b'',good[:40]]
    for field,fmt,value in ((0,'2s',b'ZZ'),(14,'I',39),(14,'I',128),(18,'i',W+1),(22,'i',H-1),(26,'H',2),(28,'H',24),(30,'I',1),(34,'I',1),(46,'I',257),(10,'I',53),(10,'I',65537),(2,'I',2**22),(2,'I',100)):
        raw=bytearray(good);struct.pack_into('<'+fmt,raw,field,value);invalid.append(bytes(raw))
    for raw,fail,eof in [(None,0,None),*[(r,0,None) for r in invalid],(good,1,None),(good,2,None),(good,0,54+1023),(good,0,1078+760*2)]:
        a,s=harness(data,m,raw,fail_alloc=fail,eof=eof);a.r[0]=path;before=a.r.copy()
        a.run(m['loader'],{STOP},max_steps=100000)
        assert a.r[0]==0 and not s['live'] and not s['draws']
        assert s['closed']==(0 if raw is None else 1)
        assert a.r[13]==SP and a.r[4:12]==before[4:12];cases+=1
    # Full emitted decoder: both row directions, partial reads, V4 header,
    # file padding, colored palette luminance, and ignored BMP row padding.
    for raw,expected_image,short in (((good,expected,0),(top,exp_top,193)) if full else ()):
        print(variant,'decoding full image; partial read limit',short,flush=True)
        a,s=harness(data,m,raw,short=short);a.r[0]=path;before=a.r.copy()
        a.run(m['loader'],{STOP},max_steps=10000000)
        assert a.r[0]==0x74100000 and s['live']=={0x74100000} and s['closed']==1
        assert a.raw(a.r[0],PIXELS)==expected_image
        assert a.r[13]==SP and a.r[4:12]==before[4:12];cases+=1
    # Index outside a shortened palette and a truncated last row release both.
    small,_=bmp(colors=2);bad=bytearray(small);bad[62]=2
    for raw in ((bytes(bad),good[:-1]) if full else (bytes(bad),)):
        a,s=harness(data,m,raw);a.r[0]=path;a.run(m['loader'],{STOP},max_steps=10000000)
        assert a.r[0]==0 and not s['live'] and s['closed']==1;cases+=1
    # Sleep paints twice and frees immediately, success/fallback/geometry.
    for success in (False,True):
        a,s=harness(data,m,None);a.r[0]=WIN;before=a.r.copy()
        def loaded(z):z.r[0]=0x74100000 if success else 0;s['live'].add(0x74100000) if success else None
        a.stubs[m['loader']]=loaded;a.stubs[sleep['prepare']]=lambda z:None
        stop=STOP if success else sleep['fallback'];a.run(sleep['entry'],{stop})
        assert len(s['draws'])==(2 if success else 0) and not s['live']
        assert a.r[13]==(SP if success else SP-24);cases+=1
    # Preload/release are tail hooks: exact original prologues/stack and args.
    a,s=harness(data,m,None);a.r[:4]=[11,22,33,44];cache=m['poweroff_window_cache']
    def loaded(z):s['live'].add(0x74100000);z.r[0]=0x74100000
    a.stubs[m['loader']]=loaded
    for life in m['lifecycle']:
        a.r[14]=STOP
        before=a.r.copy();a.run(life['entry'],{life['fallback']})
        assert a.r[:12]==before[:12] and a.read(SP-4)==STOP
        assert a.r[13]==SP-(4 if life['role']=='preload' else 8)
        a.r[13]=SP;a.r[14]=STOP
        if life['role']=='preload':
            assert a.read(cache)==0x74100000
            # Native timers may repaint after storage becomes unavailable.
            for frame in range(4):
                a.r[0]=WIN;a.r[14]=STOP;a.run(off['entry'],{STOP})
                assert a.read(cache)==0x74100000 and s['live']=={0x74100000}
            assert len(s['draws'])==4 and not s['opens']
        else:assert a.read(cache)==0 and not s['live']
        cases+=1
    a,s=harness(data,m,None);a.r[0]=WIN;before=a.r.copy();a.run(off['entry'],{off['fallback']})
    assert not s['draws'] and not s['opens'] and a.r[13]==SP-12;cases+=1
    # Event routing, native timers, first/further stock frames and power actions
    # are byte-identical except the guarded entry branch.
    for start,end in ((0x60011cd8,0x60011d34),(0x60011d34,0x60011de8),(0x60011e70,0x60011ed8),(0x60011ed8,0x60012034)):
        lo=start+4 if start in (0x60011cd8,0x60011d34,0x60011ed8) else start
        assert data[lo-fw.BIAS:end-fw.BIAS]==original[lo-fw.BIAS:end-fw.BIAS]
    print(variant,'external BMP cases',cases,flush=True)
    return cases
