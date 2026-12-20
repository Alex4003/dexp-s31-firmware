"""Run the actual ARM payload against bounded native-ABI test doubles.

This verifies emitted code and error paths, not the physical reader/FreeType.
"""
from pathlib import Path
import sys,struct,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'toolchain'))
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE,UC_HOOK_MEM_INVALID
from unicorn.arm_const import *
REGS=[UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11,UC_ARM_REG_R12,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC]
BASE=0x75000000;STOP=0x73000000;STACK=0x72ff0000

class Harness:
    def __init__(self,variant='SYSTEM'):
        self.variant=variant;self.plan=json.loads((HERE/(variant+'.json')).read_text(encoding='utf-8'));self.meta=self.plan['customization'];self.api=self.meta['api'];self.sym=self.meta['exports']
        self.uc=Uc(UC_ARCH_ARM,UC_MODE_ARM)
        self.uc.ctl_set_cpu_model(UC_CPU_ARM_926)
        for at,n in ((0x60000000,0x01000000),(0x71000000,0x02000000),(STOP,4096),(BASE,0x00100000),(0x76000000,0x04000000)):self.uc.mem_map(at,n)
        self.uc.mem_write(0x6000be54,(HERE/(variant+'.rkw')).read_bytes())
        payload=bytearray((HERE/(variant+'-CUSTM.BIN')).read_bytes())
        for at in self.meta['relocations']:struct.pack_into('<I',payload,at,(struct.unpack_from('<I',payload,at)[0]+BASE)&0xffffffff)
        self.uc.mem_write(BASE,bytes(payload));self.heap=0x76001000;self.live={};self.fs={};self.handles={};self.directories={};self.dirs={};self.next_handle=0x71400000;self.windows={};self.window_seq=0x71200000;self.last_window=0
        self.calls=[];self.opens=[];self.draws=[];self.created=[];self.closed=[];self.descriptors=[];self.fault=None;self.read_chunk=0xffffffff;self.write_chunk=0xffffffff;self.fail_open=set();self.fail_rename=set();self.corrupt_write=False;self.fail_alloc_after=None;self.native_font_fail=set();self.font_context_fail=False
        self.stubs={a:(lambda i=i:self.native(i)) for i,a in enumerate(self.api) if a and i not in (28,29,32,33,38,39,40,41,46,47)}
        self.hooked=set();self.uc.hook_add(UC_HOOK_CODE,self.hook,begin=STOP,end=STOP)
        self.uc.hook_add(UC_HOOK_MEM_INVALID,self.invalid)
    def r(self,i):return self.uc.reg_read(REGS[i])
    def w(self,i,x):self.uc.reg_write(REGS[i],x&0xffffffff)
    def rd(self,p,n=4):return int.from_bytes(self.uc.mem_read(p,n),'little')
    def wr(self,p,x,n=4):self.uc.mem_write(p,int(x).to_bytes(n,'little'))
    def alloc(self,n):
        if self.fail_alloc_after is not None:
            if self.fail_alloc_after==0:return 0
            self.fail_alloc_after-=1
        p=self.heap;n=max(n,4);self.heap+=(n+15)&~15
        assert self.heap<0x79f00000
        self.live[p]=n;self.uc.mem_write(p,bytes(n));return p
    def blob(self,b):p=self.alloc(len(b));self.uc.mem_write(p,b);return p
    def cstr(self,p,wide=False):
        if not p:return ''
        out=bytearray();step=2 if wide else 1
        for i in range(4096):
            b=bytes(self.uc.mem_read(p+i*step,step))
            if not any(b):return out.decode('utf-16le' if wide else 'utf-8')
            out.extend(b)
        raise AssertionError('unterminated native string')
    def path(self,p):return self.cstr(p,self.rd(p+1,1)==0).replace('/','\\').upper()
    def string(self,s):return self.blob(s.encode('utf-8')+b'\0')
    def wide(self,s):return self.blob(s.encode('utf-16le')+b'\0\0')
    def args(self,n):return [self.r(i) if i<4 else self.rd(self.r(13)+(i-4)*4) for i in range(n)]
    def ret(self,x=0):self.w(0,x);self.w(15,self.r(14))
    def invalid(self,uc,access,address,size,value,user):self.fault=(access,hex(address),size,hex(self.r(15)));return False
    def hook(self,uc,address,size,user):
        if address==STOP:uc.emu_stop();return
        fn=self.stubs.get(address)
        if fn:fn()
    def call(self,name,*args,steps=25000000):
        for at in self.stubs.keys()-self.hooked:
            self.uc.hook_add(UC_HOOK_CODE,self.hook,begin=at,end=at);self.hooked.add(at)
        address=BASE+self.sym[name] if isinstance(name,str) else name
        before=[0x12340000+i for i in range(4,12)]
        for i,v in enumerate(before,4):self.w(i,v)
        self.w(13,STACK);self.w(14,STOP);self.w(12,0)
        for i,x in enumerate(args):
            if i<4:self.w(i,x)
            else:self.wr(STACK+(i-4)*4,x)
        self.fault=None
        self.uc.emu_start(address,STOP+4,count=steps)
        assert self.r(15)==STOP,('instruction limit',hex(self.r(15)),name)
        assert self.r(13)==STACK,('stack imbalance',name,hex(self.r(13)))
        assert [self.r(i) for i in range(4,12)]==before,('callee saved registers',name)
        return self.r(0)
    def cfg(self,text):
        p=self.alloc(6000);b=text.encode('utf-8') if isinstance(text,str) else text
        return p,self.call('parse',p,self.blob(b+b'\0'),len(b))
    def config_bytes(self,p):
        out=self.alloc(8193);n=self.call('serialize',p,out,8193)
        assert n
        return bytes(self.uc.mem_read(out,n))
    def put(self,path,data):self.fs[path.replace('/','\\').upper()]=bytes(data)
    def state(self):return self.call('state')
    def native(self,i):
        a=self.args(13);self.calls.append((i,a[:4]))
        if i==0:self.ret(self.alloc(a[0]));return
        if i==1:
            if a[0]:assert a[0] in self.live,('invalid/double free',hex(a[0]));del self.live[a[0]]
            self.ret();return
        if i==2:
            path=self.path(a[0]);mode=self.cstr(a[1]);handle=0
            self.opens.append(path)
            if path not in self.fail_open and ('w' in mode or path in self.fs):
                handle=self.next_handle;self.next_handle+=16
                if 'w' in mode:self.fs[path]=b''
                self.handles[handle]=[path,0,mode]
            self.ret(handle);return
        if i==3:self.handles.pop(a[0]);self.ret();return
        if i in (4,5):
            p,pos,mode=self.handles[a[3]];n=a[1]*a[2]
            if i==4:
                b=self.fs[p][pos:pos+min(n,self.read_chunk)];self.uc.mem_write(a[0],b);n=len(b)
            else:
                n=min(n,self.write_chunk);b=bytes(self.uc.mem_read(a[0],n));b=b'?'*n if self.corrupt_write else b
                self.fs[p]=self.fs[p][:pos]+b+self.fs[p][pos+n:]
            self.handles[a[3]][1]+=n;self.ret(n//a[1] if a[1] else 0);return
        if i==6:
            h=self.handles[a[0]];off=a[1]-(1<<32) if a[1]&0x80000000 else a[1];h[1]=(0 if a[2]==0 else h[1] if a[2]==1 else len(self.fs[h[0]]))+off;self.ret();return
        if i==7:self.ret(self.handles[a[0]][1]);return
        if i==8:
            path=self.path(a[0]);handle=0
            if path in self.directories:handle=self.next_handle;self.next_handle+=16;self.dirs[handle]=iter(self.directories[path])
            self.ret(handle);return
        if i==9:
            item=next(self.dirs[a[0]],None)
            if item is None:self.ret(1)
            else:
                name,dir=item;self.uc.mem_write(a[1],bytes(576));self.uc.mem_write(a[1]+8,name.encode('utf-16le')+b'\0\0');self.wr(a[1]+0x210,3 if dir else 5,1);self.ret()
            return
        if i==10:self.dirs.pop(a[0]);self.ret();return
        if i==11:
            src,dst=self.path(a[0]),self.path(a[1]);ok=(src,dst) not in self.fail_rename and src in self.fs and dst not in self.fs
            if ok:self.fs[dst]=self.fs.pop(src)
            self.ret(0 if ok else 255);return
        if i==12:
            path=self.path(a[0]);ok=path in self.fs
            if ok:del self.fs[path]
            self.ret(0 if ok else 255);return
        if i==13:
            assert a[7]==0 and a[8]==0 and a[10]==0
            m=a[9];proto=a[11];assert self.rd(proto+8,2)==65535
            self.window_seq+=0x100;win=self.window_seq;self.uc.mem_write(win,bytes(0x100));self.wr(win+0x18,m);self.wr(win+0x28,a[2],2);self.wr(win+0x24,a[5],2);self.wr(win+0x26,a[6],2);self.wr(win+0x14,proto)
            assert 0x6a11<=a[2]<=0x6a19
            self.windows[win]=m;self.last_window=win;self.created.append((win,a));self.ret(win);return
        if i==14:
            win=a[0];self.closed.append(win)
            # Destruction callback is executed by close() below, outside hook.
            self.ret(1);return
        if i in (15,20,22):self.ret(1);return
        if i in (16,17):
            s=self.cstr(a[4],True) if i==16 else 'SID:'+hex(a[4]);self.draws.append((s,a[1],a[2],a[5],bytes(self.uc.mem_read(a[6],8))))
            self.ret(1);return
        if i==18:self.ret(len(self.cstr(a[0],True))*a[1]//2);return
        if i==19:self.draws.append(('BMP:'+hex(a[2]),a[0],a[1],0,b''));self.ret(1);return
        if i==21:self.ret(a[0]);return
        if i==23:self.ret(0 if self.font_context_fail else self.alloc(0x3884));return
        if i==24:
            path=self.path(a[1]);ok=path in self.fs and path not in self.native_font_fail
            self.wr(a[0]+0x18,1 if ok else 0);self.wr(self.api[32],123);self.wr(self.api[33],456);self.ret(0 if ok else 1);return
        if i==25:
            assert a[0] in self.live;del self.live[a[0]];self.ret();return
        if i==26:self.descriptors.append(('stock',a[0]));self.ret(0x711f0000+a[0]*32);return
        if i==27:
            names=[self.cstr(p) for p in a[:5]];self.descriptors.append(names);p=self.alloc(20);self.ret(p);return
        if i in (30,31,34,35,36,37,45):self.ret(1);return
        raise AssertionError(('unhandled API',i))
    def menu(self,kind,parent=0x71100000,slot=0,face=0):return self.call('open_menu',parent,kind,slot,face)
    def key(self,win,key):
        result=self.call('menu_key',win,key,0)
        while self.closed:
            w=self.closed.pop(0)
            if w in self.windows:self.call('destroy_window',w);self.windows.pop(w)
        return result
    def paint(self,win):self.draws.clear();self.call('menu_paint',win);return list(self.draws)

if __name__=='__main__':
    h=Harness();p,ok=h.cfg('[meta]\nversion=1\n');print(ok,h.config_bytes(p).decode())
