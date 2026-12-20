"""Execute emitted ARMv5 code; native file/window/drawing APIs are test doubles."""
from pathlib import Path
import hashlib,json,struct,sys,unittest
from native_sleep import HERE,EDITOR,BASE_DIR,fw,BIAS,ROOT,CHOICE,match,NORMAL,SELECTED,LEFT,FRAME_X,FIRST_Y,PITCH
sys.path.insert(0,str(HERE.parent/'toolchain'))
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm_const import *
REGS=[UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11,UC_ARM_REG_R12,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC]
STOP=0x73000000;STACK=0x72ff0000;WIN=0x71000000;CTX=0x71001000
INVOCATIONS=0

class VM:
    def __init__(self,v):
        self.v=v;self.m=json.loads((HERE/(v+'.json')).read_text());self.r6=json.loads((HERE.parent/'dexp-repair-r8/stable'/(v+'.json')).read_text());self.api=self.m['api']
        self.u=Uc(UC_ARCH_ARM,UC_MODE_ARM);self.u.ctl_set_cpu_model(UC_CPU_ARM_926)
        for at,n in ((0x60000000,0x1000000),(0x71000000,0x2000000),(STOP,4096),(0x76000000,0x300000)):self.u.mem_map(at,n)
        self.u.mem_write(BIAS,(HERE/(v+'.rkw')).read_bytes());self.fs={};self.handles={};self.opens=[];self.fail_open=set();self.short_write=False;self.corrupt_write=False;self.fail_close=False
        self.next_handle=0x71300000;self.next_win=0x71200000;self.heap=0x76001000;self.live={};self.created=[];self.closed=[];self.draws=[];self.bitmaps=[];self.selected=[];self.fallback=[];self.invalidated=[];self.fills=[]
        self.callbacks={}
        for name in ('open','close','read','write','malloc','free','create','close_win','invalidate','normalize','select','bitmap','clear','fill'):
            self.callbacks[self.api['original_open'] if name=='open' else self.api[name]]=name
        for name in ('sid_width','utf_width','sid_draw','utf_draw'):self.callbacks[self.r6['reader']['api'][name]]=name
        self.callbacks[self.m['oldpaint']]='oldpaint';self.callbacks[self.m['oldkey']]='oldkey';self.callbacks[self.m['oldload']]='oldload'
        self.directories={};self.hidden_folders=set();self.callbacks[self.api['mkdir']]='mkdir';self.callbacks[self.api['attr_get']]='attr_get';self.callbacks[self.api['attr_set']]='attr_set'
        self.code_hook=self.u.hook_add(UC_HOOK_CODE,self.hook,begin=0x60000000,end=STOP)
        self.wr(WIN+0x18,CTX);self.wr(WIN+0x28,ROOT,2);self.wr(WIN+0x24,758,2);self.wr(WIN+0x26,1024,2)
    def rd(self,p,n=4):return int.from_bytes(self.u.mem_read(p,n),'little')
    def wr(self,p,n,k=4):self.u.mem_write(p,int(n&((1<<(8*k))-1)).to_bytes(k,'little'))
    def r(self,i):return self.u.reg_read(REGS[i])
    def text(self,p):
        raw=bytearray()
        for i in range(256):
            v=self.rd(p+i*2,2)
            if not v:break
            raw.extend(struct.pack('<H',v))
        return raw.decode('utf-16le')
    def mode(self,p):return bytes(self.u.mem_read(p,3)).split(b'\0')[0].decode()
    def ret(self,value=0):
        # Native APIs may clobber caller-saved registers and flags.
        for i in (1,2,3,12):self.u.reg_write(REGS[i],0xdddd0000+i)
        self.u.reg_write(UC_ARM_REG_CPSR,(self.u.reg_read(UC_ARM_REG_CPSR)&0x0fffffff)|0x90000000)
        self.u.reg_write(REGS[0],value);self.u.reg_write(REGS[15],self.r(14))
    def alloc(self,n):
        p=self.heap;self.heap+=(n+15)&~15;self.live[p]=n;self.u.mem_write(p,bytes(n));return p
    def hook(self,u,pc,size,user):
        if pc==STOP:u.emu_stop();return
        name=self.callbacks.get(pc)
        if not name:return
        assert self.r(13)%8==0,(name,hex(self.r(13)))
        a=[self.r(i) for i in range(4)]+[self.rd(self.r(13)+4*i) for i in range(10)]
        if name=='mkdir':
            self.directories.setdefault(self.text(a[0]),[]);self.ret(0)
        elif name=='attr_get':self.u.mem_write(a[1],bytes(20));self.ret(0)
        elif name=='attr_set':self.hidden_folders.add(self.text(a[0]));self.ret(0)
        elif name=='open':
            path,mode=self.text(a[0]),self.mode(a[1]);self.opens.append((path,mode));h=0
            if (path,mode) not in self.fail_open and ('w' in mode or path in self.fs):
                h=self.next_handle;self.next_handle+=16
                if 'w' in mode:self.fs[path]=b''
                self.handles[h]=[path,0,mode]
            self.ret(h)
        elif name=='close':self.handles.pop(a[0]);self.ret(1 if self.fail_close else 0)
        elif name in ('read','write'):
            path,pos,mode=self.handles[a[3]];n=a[1]*a[2]
            if name=='read':
                b=self.fs[path][pos:pos+n];n=len(b)
                if n:self.u.mem_write(a[0],b)
            else:
                if self.short_write:n=1
                b=bytes(self.u.mem_read(a[0],n));b=b'?'*n if self.corrupt_write else b
                self.fs[path]=self.fs[path][:pos]+b+self.fs[path][pos+n:]
            self.handles[a[3]][1]+=n;self.ret(n)
        elif name=='malloc':self.ret(self.alloc(a[0]))
        elif name=='free':self.live.pop(a[0]);self.ret()
        elif name=='create':
            assert a[1]==0x20000441 and a[2]==CHOICE
            assert a[3:9]==[0,0,758,1024,0,0] and a[9:11]==[0,0]
            assert a[11]==self.m['prototype'] and a[12]==0
            self.next_win+=0x100;w=self.next_win;ctx=self.alloc(0x48)
            self.wr(w+0x18,ctx);self.wr(w+0x28,CHOICE,2);self.wr(w+0x24,758,2);self.wr(w+0x26,1024,2)
            self.created.append((w,ctx,a));self.ret(w)
        elif name=='close_win':self.closed.append(a[0]);self.ret(1)
        elif name=='invalidate':self.invalidated.append(a[0]);self.ret(1)
        elif name=='normalize':self.ret(a[0])
        elif name=='select':self.selected.append((a[0],a[1]));self.ret(1)
        elif name=='bitmap':self.bitmaps.append(a[:4]);self.ret(1)
        elif name=='clear':self.ret(1)
        elif name=='fill':self.fills.append(a[:2]);self.ret(1)
        elif name=='utf_width':self.ret(len(self.text(a[0]))*a[1])
        elif name=='sid_width':self.ret(400)
        elif name in ('sid_draw','utf_draw'):
            self.draws.append({'text':self.text(a[4]) if name=='utf_draw' else a[4],'kind':name,'x':a[1],'y':a[2],'width':a[3],'font':a[5],'color':bytes(self.u.mem_read(a[6],8))})
            self.ret(1)
        elif name=='oldload':self.fallback.append(name);self.ret(0x76080000)
        elif name in ('oldpaint','oldkey'):self.fallback.append(name);self.ret(77)
        elif name=='list_alloc':self.ret(self.alloc(a[0]))
        elif name=='list_vm':self.ret(self.alloc(32))
        elif name=='divide':self.ret(a[0]//a[1])
        elif name=='zero':self.ret(0)
        elif name=='create_inner':
            assert a[3:9]==[0,0,758,1024,0,0] and a[9:11]==[0,0]
            assert a[11]==self.m['prototype'] and a[12:14]==[0,0x400]
            self.next_win+=0x100;w=self.next_win;ctx=self.alloc(0x48)
            self.wr(w+0x18,ctx);self.wr(w+0x28,CHOICE,2);self.created.append((w,ctx,a));self.ret(w)
        else:raise AssertionError(name)
    def call(self,fn,*args,steps=100000):
        global INVOCATIONS
        INVOCATIONS+=1
        for i in range(4,12):self.u.reg_write(REGS[i],0x12340000+i)
        for i,x in enumerate(args):self.u.reg_write(REGS[i],x)
        self.u.reg_write(REGS[13],STACK);self.u.reg_write(REGS[14],STOP)
        self.u.emu_start(self.m[fn] if isinstance(fn,str) else fn,STOP,count=steps)
        assert self.r(15)==STOP,('step limit',hex(self.r(15)))
        assert self.r(13)==STACK
        assert [self.r(i) for i in range(4,12)]==[0x12340000+i for i in range(4,12)]
        assert not self.handles,'file handle leak'
        return self.r(0)

class NativeTests(unittest.TestCase):
    def variants(self):return fw.VARIANTS
    def test_records(self):
        for v in self.variants():
            for record,result in ((None,1),(b'S0',0),(b'S1',1),(b'',1),(b'S',1),(b'S2',1),(b'S0x',1),(b'\0\0',1)):
                with self.subTest(v=v,record=record):
                    h=VM(v)
                    if record is not None:h.fs['D:\\SLEEP.SET']=record
                    self.assertEqual(h.call('read'),result)
    def test_read_e_and_preference(self):
        for v in self.variants():
            h=VM(v);h.fs['E:\\SLEEP.SET']=b'S0';self.assertEqual(h.call('read'),0);self.assertEqual(h.text(h.r(1)),'E:\\SLEEP.SET')
            h.fs['D:\\SLEEP.SET']=b'S1';self.assertEqual(h.call('read'),1);self.assertEqual(h.text(h.r(1)),'D:\\SLEEP.SET')
    def test_write_and_cold_read(self):
        for v in self.variants():
            for drive in 'DE':
                for choice in (0,1):
                    with self.subTest(v=v,drive=drive,choice=choice):
                        h=VM(v);h.fs[drive+':\\SLEEP.SET']=b'S1';h.call('read');path=h.r(1)
                        self.assertEqual(h.call('write',choice,path),1)
                        cold=VM(v);cold.fs=dict(h.fs);self.assertEqual(cold.call('read'),choice)
                        self.assertEqual(h.fs[drive+':\\SLEEP.SET'],b'S0' if choice==0 else b'S1')
    def test_write_fallback(self):
        for v in self.variants():
            h=VM(v);h.fail_open.add(('D:\\SLEEP.SET','wb'));self.assertEqual(h.call('write',0,h.m['paths']),1)
            self.assertEqual(h.fs,{'E:\\SLEEP.SET':b'S0'})
    def test_write_errors(self):
        for v in self.variants():
            for failure in ('short_write','corrupt_write','fail_close','both_drives'):
                with self.subTest(v=v,failure=failure):
                    h=VM(v)
                    if failure=='both_drives':h.fail_open.update((d+':\\SLEEP.SET','wb') for d in 'DE')
                    else:setattr(h,failure,True)
                    self.assertEqual(h.call('write',0,h.m['paths']),0)
    def test_open_sleep_point_and_back(self):
        for v in self.variants():
            h=VM(v);h.fs['D:\\SLEEP.SET']=b'S0';h.wr(CTX+0x24,h.m['count'],2)
            self.assertEqual(h.call('key',WIN,0x102,0),1);self.assertEqual(len(h.created),1)
            w,ctx,_=h.created[0];self.assertEqual(h.rd(ctx+0x24,2),0)
            self.assertEqual(h.call('key',w,6,0),1);self.assertEqual(h.closed,[w]);self.assertEqual(h.fs['D:\\SLEEP.SET'],b'S0')
    def test_original_options_dispatch(self):
        for v in self.variants():
            for index in range(VM(v).m['count']):
                h=VM(v);h.wr(CTX+0x24,index,2);h.call('key',WIN,0x102,0)
                self.assertEqual(h.selected,[(WIN,index)]);self.assertFalse(h.created)
    def test_cursor_wrap_and_both_windows(self):
        for v in self.variants():
            for wid in (ROOT,CHOICE):
                h=VM(v);h.wr(WIN+0x28,wid,2);n=h.m['count']+1 if wid==ROOT else 2
                h.call('key',WIN,0x16,0);self.assertEqual(h.rd(CTX+0x24,2),n-1)
                h.call('key',WIN,0x21,0);self.assertEqual(h.rd(CTX+0x24,2),0)
                for i in range(n):h.call('key',WIN,0x21,0);self.assertEqual(h.rd(CTX+0x24,2),(i+1)%n)
                h.call('key',WIN,0x10021,0);self.assertEqual(h.rd(CTX+0x24,2),0)
    def test_apply_and_failure_menu(self):
        for v in self.variants():
            for fail in (False,True):
                h=VM(v);h.call('create',WIN);w,ctx,_=h.created[0];self.assertEqual(h.rd(ctx+0x24,2),1)
                h.call('key',w,0x16,0);self.assertEqual(h.rd(ctx+0x24,2),0)
                h.short_write=fail;h.call('key',w,0x102,0)
                if fail:self.assertFalse(h.closed);self.assertEqual(h.rd(ctx+0x44),1)
                else:self.assertEqual(h.closed,[w]);self.assertEqual(h.fs['D:\\SLEEP.SET'],b'S0')
    def test_paint_root_and_choice(self):
        for v in self.variants():
            for wid in (ROOT,CHOICE):
                h=VM(v);h.wr(WIN+0x28,wid,2);h.wr(CTX+0x24,1,2);h.wr(CTX+0x44,int(wid==CHOICE))
                self.assertEqual(h.call('paint',WIN),1)
                texts=[x['text'] for x in h.draws]
                if wid==ROOT:self.assertEqual(texts,[0xa031]+h.m['sids']+['Картинка сна'])
                else:self.assertEqual(texts,['Картинка сна','Штатная','С диска','Не сохранено'])
                self.assertEqual(h.bitmaps[0],[0,0,0xb1bf,0]);self.assertEqual(h.bitmaps[1],[FRAME_X,FIRST_Y+PITCH-14,0xb0c6,0])
                self.assertEqual(h.fills,[[0,255]])
                self.assertEqual(h.draws[0]['color'][1],255)
                for d in h.draws[1:]:self.assertEqual(d['color'][1],0)
                self.assertEqual(h.draws[0]['font'],NORMAL);self.assertEqual(h.draws[0]['x'],24)
                for index,line in enumerate(h.draws[1:]):
                    self.assertEqual(line['x'],LEFT)
                    self.assertEqual(line['font'],SELECTED if index==1 else NORMAL)
                self.assertFalse(h.opens)
    def test_unrelated_windows_passthrough(self):
        for v in self.variants():
            h=VM(v);h.wr(WIN+0x28,0x2796,2)
            self.assertEqual(h.call('paint',WIN),77);self.assertEqual(h.call('key',WIN,0x21,0),77)
            self.assertEqual(h.fallback,['oldpaint','oldkey']);self.assertFalse(h.opens)
    def test_sleep_routes(self):
        for v in self.variants():
            for record in (b'S0',b'S1',None,b'invalid'):
                h=VM(v)
                if record:h.fs['D:\\SLEEP.SET']=record
                ret=h.call('sleep',0x71005000)
                self.assertEqual(ret,0 if record==b'S0' else 0x76080000)
                self.assertEqual(h.fallback,[] if record==b'S0' else ['oldload'])
    def test_real_sleep_decoder_and_fallback(self):
        width,height=758,1024
        palette=bytes(v for i in range(256) for v in (i,i,i,0))
        rows=[bytes([y%256])*width+b'\x11\x22' for y in range(height)]
        expected=b''.join(r[:width] for r in rows)
        for v in self.variants():
            for top in (False,True):
                h=VM(v);del h.callbacks[h.m['oldload']]
                payload=b''.join(rows if top else reversed(rows));offset=1078
                bmp=struct.pack('<2sIHHIIiiHHIIiiII',b'BM',offset+len(payload),0,0,offset,40,width,-height if top else height,1,8,0,len(payload),0,0,256,0)+palette+payload
                h.fs['D:\\Screens\\sleep.bmp']=bmp
                path=next(x['path'] for x in h.r6['external_screens']['entry_edits'] if x['name']=='sleep')
                pixels=h.call('sleep',path,steps=25000000)
                self.assertEqual(bytes(h.u.mem_read(pixels,width*height)),expected)
                self.assertEqual(h.live,{pixels:width*height})
                # The exact same valid file is bypassed with the stock choice.
                h.fs['D:\\SLEEP.SET']=b'S0';before=len(h.opens);self.assertEqual(h.call('sleep',path),0)
                self.assertTrue(all('sleep.bmp' not in p for p,m in h.opens[before:]))
            for bad in (None,b'bad BMP',bmp[:1078+760*3]):
                h=VM(v);del h.callbacks[h.m['oldload']]
                if bad is not None:h.fs['D:\\Screens\\sleep.bmp']=bad
                self.assertEqual(h.call('sleep',path),0);self.assertFalse(h.live)
    def test_binary_boundaries(self):
        for v in self.variants():
            h=VM(v);data=(HERE/(v+'.rkw')).read_bytes();old=(HERE.parent/'dexp-sleep-r9'/(v+'.rkw')).read_bytes();self.assertEqual(len(data),len(old));self.assertTrue(fw.check_crc(data))
            allowed=[(a['address']-BIAS,a['address']-BIAS+a['size']) for a in h.m['paint_fix_allocations']]
            allowed += [(x['address']-BIAS,x['address']-BIAS+4) for x in h.m['paint_fix_hooks']]
            allowed += [(len(data)-8,len(data))]
            for a,b in allowed:old=old[:a]+data[a:b]+old[b:]
            self.assertEqual(data,old,'unplanned difference from hardware-confirmed R9')
            spans=sorted((x['address'],x['address']+x['size']) for x in h.m['allocations'])
            self.assertTrue(all(b<=c for (a,b),(c,d) in zip(spans,spans[1:])))
            for a,b in spans:self.assertTrue(any(x<=a and b<=y for x,y in h.m['reserves']))
            original=fw.resource_file(v+'/BASE.RKW')
            for x in h.m['restored_shutdown']:self.assertEqual(data[x['address']-BIAS:x['address']-BIAS+4],original[x['address']-BIAS:x['address']-BIAS+4])
            # The functioning toggle, record format, file APIs, key handling,
            # constructor and sleep decoder are byte-identical to R9.
            oldmeta=json.loads((BASE_DIR/(v+'.json')).read_text())
            for name in ('read','write','key','create','sleep','oldload','paths'):
                self.assertEqual(h.m[name],oldmeta[name])
            prior=(HERE.parent/'dexp-sleep-r9'/(v+'.rkw')).read_bytes()
            for alloc in oldmeta['allocations']:
                if alloc['name'].startswith(('sleep paint fragment','sleep label fragment')):continue
                a=alloc['address']-BIAS;b=a+alloc['size'];self.assertEqual(data[a:b],prior[a:b],alloc['name'])

    def test_native_list_dispatch_and_constructor(self):
        for v in self.variants():
            h=VM(v);original=fw.resource_file(v+'/BASE.RKW');m=lambda x:match(original,v,x)
            h.callbacks[m(0x600944fc)]='list_alloc';h.callbacks[m(0x600930c0)]='list_vm';h.callbacks[m(0x602a5a10)]='divide'
            h.callbacks[0x6006b0a0+(0 if v=='SYSTEM' else -28)]='zero'
            h.wr(WIN+0x18,0);h.wr(WIN+0x14,h.m['prototype']);h.wr(WIN+0x28,CHOICE,2);h.wr(WIN+0x1c,0x20000441)
            dispatcher=0x6007ebb0+(0 if v=='SYSTEM' else -28)
            self.assertEqual(h.call(dispatcher,WIN,1001,0,0),1)
            ctx=h.rd(WIN+0x18);self.assertIn(ctx,h.live);self.assertEqual(h.live[ctx],0x48)
            h.call(dispatcher,WIN,1023,0x21,0);self.assertEqual(h.rd(ctx+0x24,2),1)
            h.call(dispatcher,WIN,1003,0,0);self.assertEqual(h.draws[0]['text'],'Картинка сна')
            # Execute vendor CreateWindow's own 13 -> 14 argument wrapper.
            entry=h.api['create'];w=h.rd(entry+0x4c);off=w&0xffffff;off=off-(1<<24) if off&(1<<23) else off
            inner=entry+0x4c+8+off*4;del h.callbacks[entry];h.callbacks[inner]='create_inner'
            h.call('create',WIN);self.assertEqual(len(h.created),1)

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(NativeTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if result.wasSuccessful():
        report={'cpu':'ARM926EJ-S','test_methods':result.testsRun,'arm_invocations':INVOCATIONS,'hardware_tested':False,'native_dispatcher_and_create_wrapper_executed':True,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS}}
        (HERE/'native-verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
