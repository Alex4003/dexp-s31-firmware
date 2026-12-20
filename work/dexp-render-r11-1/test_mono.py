"""Actual ARM native MONO glyph -> FT conversion -> four native GUI rotations.

Only the SBit cache/raster provider and FT memory callbacks are fixtures.
font_glyph, FT_Bitmap_Convert/Done and their allocator wrappers execute natively.
"""
import json,struct,unittest
from test_render import RenderH,cfg,FILE,FB,DESC,COLOR,SURF,RECT
from test_picker import HERE,fw,REGS,match
from native_patch import Asm,target
import base_harness

PIX=0x71880000
class MonoH(RenderH):
    def __init__(self,v):
        super().__init__(v);self.width=13;self.rows=9;self.negative=False;self.mono=True;self.fail_memory=False
        self.memory_calls=[];self.buffers={};self.glyph_done=[]
        self.library=self.alloc(64);self.memory=self.alloc(16);self.wr(self.library,self.memory)
        for off,name in [(4,'mono_alloc'),(8,'mono_free'),(12,'mono_realloc')]:
            at=0x71471000+off;self.wr(self.memory+off,at);self.callbacks[at]=name
    def hook(self,u,pc,size,user):
        name=self.callbacks.get(pc)
        if name in ('mono_alloc','mono_realloc'):
            old=self.r(3) if name=='mono_realloc' else 0;size=self.r(2) if old else self.r(1)
            self.memory_calls.append((name,old,size))
            if self.fail_memory:self.ret(0);return
            p=self.alloc(size);self.buffers[p]=size
            if old:
                previous=self.buffers.pop(old);self.u.mem_write(p,bytes(self.u.mem_read(old,min(previous,size))));self.live.pop(old)
            self.ret(p);return
        if name=='mono_free':
            p=self.r(1)
            if p:self.buffers.pop(p);self.live.pop(p)
            self.ret(0);return
        if name=='mono_owned_done':
            p=self.r(0);self.glyph_done.append(p);self.live.pop(p);self.ret(0);return
        if name=='mono_owned_glyph':
            d=self.r(2);self.u.mem_write(d,struct.pack('<6I',9,13,2,1,2,PIX));self.u.mem_write(PIX,b'\xff'*18)
            self.owned=self.alloc(64);self.wr(self.rd(self.r(13)+12),self.owned);self.ret(0);return
        if name=='sbit_fixture':
            width,rows=self.width,self.rows;mono=self.mono and bool(self.r(2)&0x20000)
            pitch=(width+7)//8 if mono else width;self.coverage=[];data=bytearray()
            for y in range(rows):
                row=[255 if (x+2*y)%5 in (0,1) else 0 for x in range(width)] if mono else [(x*37+y*41)&255 for x in range(width)]
                self.coverage.append(row)
                if mono:
                    packed=bytearray([255]*pitch)
                    for x,a in enumerate(row):
                        if not a:packed[x//8]&=~(128>>(x&7))
                    data.extend(packed)
                else:data.extend(row)
            if self.negative:data=b''.join(bytes(data[y*pitch:(y+1)*pitch]) for y in reversed(range(rows)))
            if data:self.u.mem_write(PIX,bytes(data))
            pointer=PIX+(rows-1)*pitch if self.negative and rows else PIX;sb=0x715d0000;self.u.mem_write(sb,bytes(16))
            for off,value in [(0,width),(1,rows),(2,2),(3,7),(4,1 if mono else 2),(5,1 if mono else 255),(8,17),(9,0)]:self.wr(sb+off,value,1)
            self.wr(sb+6,-pitch if self.negative else pitch,2);self.wr(sb+12,pointer);self.wr(self.rd(self.r(13)),sb);self.source=bytes(data)
            self.ret(0);return
        super().hook(u,pc,size,user)
    def context(self,mono=True):
        c=self.alloc(0x3884);self.wr(c,self.library)
        for off,value in [(0x20,1),(0x2c,28),(0x30,28),(0x34,1),(0x44,1),(0x48,0 if mono else 1),(0x4c,1),(0x58,1)]:self.wr(c+off,value)
        self.call(self.api['font_update'],c);return c
    def glyph(self,c,original=False):
        d=self.alloc(24);fields=[self.alloc(4) for _ in range(5)]
        entry=self.api['render_original_glyph'] if original else self.api['font_glyph']
        rc=self.call_stack(entry,[c,65,d,*fields]);return rc,d,[self.rd(x) for x in fields]
    def pixels(self,d):
        rows,width,pitch,mode,grays,pointer=struct.unpack('<6I',bytes(self.u.mem_read(d,24)))
        if pitch>>31:pitch-=1<<32
        return [list(self.u.mem_read(pointer+y*pitch,width)) for y in range(rows)]
    def blit(self,d,angle=0,white=False):
        stride=128;size=stride*64;start=FB+32*stride+32;self.u.mem_write(FB,bytes([0 if white else 255])*size)
        self.u.mem_write(COLOR,bytes([255,255 if white else 0,0xe3,0,255,255,8,0]));self.wr(SURF+0xa,64,2)
        at=target((HERE/(self.v+'.rkw')).read_bytes(),self.m['render']['gui_call']) if angle==0 else match(self.raw,self.v,{90:0x600734a0,180:0x60075cd4,270:0x6007341c}[angle],128)
        # Keep a different stub from Reader.call_stack: Unicorn caches decoded
        # blocks, so replacing that code without a TB flush replays its ABI.
        stub=0x71190000;a=Asm();a.push(0x43f0);a.sub(13,13,8);a.l(4,SURF);a.l(9,RECT)
        for reg,value in enumerate([start,FB+size if angle==0 else FB,d,COLOR]):a.l(reg,value)
        a.l(12,stride);a.store(12,13);a.l(12,at);a.e(0xe12fff3c);a.add(13,13,8);a.pop(0x83f0)
        self.u.mem_write(stub,a.build(stub));self.call(stub);return bytes(self.u.mem_read(FB,size)),32*stride+32,stride

class MonoTests(unittest.TestCase):
    def test_01_reproduce_unconverted_mono_corruption(self):
        for v in fw.VARIANTS:
            h=MonoH(v);h.ready();c=h.context();rc,d,metrics=h.glyph(c,original=True)
            self.assertEqual(rc,0);self.assertEqual(h.rd(d+12,1),1);self.assertEqual(h.rd(d+8),2)
            actual,start,stride=h.blit(d)
            wanted=[255-a for row in h.coverage for a in row]
            got=[actual[start+y*stride+x] for y in range(h.rows) for x in range(h.width)]
            self.assertNotEqual(got,wanted);self.assertTrue(any(x not in (0,255) for x in got))
    def test_02_native_mono_conversion_padding_signed_pitch_and_metrics(self):
        for v in fw.VARIANTS:
            h=MonoH(v);h.ready();c=h.context();before=len(h.opens)
            for width in (1,7,8,9,13,16,31,255):
                for negative in (False,True):
                    h.width=width;h.negative=negative;rc,d,metrics=h.glyph(c)
                    self.assertEqual(rc,0);self.assertEqual(h.rd(d+12),4);self.assertEqual(h.rd(d+16),256)
                    self.assertEqual(h.pixels(d),h.coverage);self.assertEqual(metrics,[2,7,17,0,0])
                    self.assertEqual(bytes(h.u.mem_read(PIX,len(h.source))),h.source)
            self.assertEqual(len(h.opens),before)
    def test_03_full_binary_glyph_four_rotations_black_and_white(self):
        for v in fw.VARIANTS:
            h=MonoH(v);h.ready();c=h.context();rc,d,_=h.glyph(c);self.assertEqual(rc,0)
            for angle,(dx,dy) in [(0,(1,128)),(90,(128,-1)),(180,(-1,-128)),(270,(-128,1))]:
                for white in (False,True):
                    before=(len(h.opens),len(h.memory_calls));pixels,start,stride=h.blit(d,angle,white)
                    wanted=bytearray([0 if white else 255]*len(pixels))
                    for y,row in enumerate(h.coverage):
                        for x,a in enumerate(row):
                            if a:wanted[start+y*dy+x*dx]=255 if white else 0
                    self.assertEqual(pixels,bytes(wanted),(v,angle,white));self.assertEqual(before,(len(h.opens),len(h.memory_calls)))
    def test_04_saved_off_profile_and_toggle_to_native_gray(self):
        for v in fw.VARIANTS:
            h=MonoH(v);c=h.context(False);h.wr(h.api['render_ui_state']+8,c);h.fs[FILE]=cfg(1,2,3,4);h.ready()
            self.assertEqual(h.rd(c+0x40),0x20200);rc,d,_=h.glyph(c);self.assertEqual(rc,0);self.assertEqual(h.pixels(d),h.coverage)
            for mode,flags in [(2,0x200),(3,0x10200),(0,0x10200),(1,0x20200)]:
                h.choose(0,0,mode);self.assertEqual(h.rd(c+0x40),flags);n=len(h.memory_calls);rc,d,_=h.glyph(c)
                self.assertEqual(rc,0);self.assertEqual(h.pixels(d),h.coverage);self.assertEqual(h.values()[2:],(3,4))
                if mode!=1:self.assertEqual(len(h.memory_calls),n);self.assertEqual(h.rd(d+20),PIX)
    def test_05_conversion_buffer_reused_and_native_done_frees(self):
        for v in fw.VARIANTS:
            h=MonoH(v);h.ready();c=h.context();rc,d,_=h.glyph(c);self.assertEqual(rc,0);p=h.rd(d+20);n=len(h.memory_calls)
            for _ in range(8):rc,d,_=h.glyph(c);self.assertEqual(rc,0);self.assertEqual(h.rd(d+20),p)
            self.assertEqual(len(h.memory_calls),n);self.assertIn(p,h.buffers)
            self.call_done(h,c);self.assertFalse(h.buffers);self.assertEqual(bytes(h.u.mem_read(c+0x386c,24)),bytes(24))
    def call_done(self,h,c):self.assertEqual(h.call(h.api['render_bitmap_done'],h.library,c+0x386c),0)
    def test_06_allocation_failure_restores_old_buffer_and_recovers(self):
        for v in fw.VARIANTS:
            h=MonoH(v);h.ready();c=h.context();rc,d,_=h.glyph(c);self.assertEqual(rc,0);old=bytes(h.u.mem_read(c+0x386c,24))
            h.width=31;h.rows=17;h.fail_memory=True;rc,d,metrics=h.glyph(c)
            self.assertEqual(rc,0x40);self.assertEqual(bytes(h.u.mem_read(d,24)),bytes(24));self.assertEqual(bytes(h.u.mem_read(c+0x386c,24)),old)
            self.assertEqual(h.rd(h.api['ft_error']),0x40);h.fail_memory=False;rc,d,_=h.glyph(c)
            self.assertEqual(rc,0);self.assertEqual(h.pixels(d),h.coverage);self.call_done(h,c);self.assertFalse(h.buffers)
    def test_07_owned_glyph_failure_cleanup_and_empty_space(self):
        for v in fw.VARIANTS:
            h=MonoH(v);h.ready();c=h.context();h.callbacks[h.api['render_original_glyph']]='mono_owned_glyph';h.callbacks[h.api['glyph_done']]='mono_owned_done';h.fail_memory=True
            rc,d,metrics=h.glyph(c);self.assertEqual(rc,0x40);self.assertEqual(metrics[-1],0);self.assertEqual(h.glyph_done,[h.owned]);self.assertNotIn(h.owned,h.live)
            h.callbacks.pop(h.api['render_original_glyph']);h.fail_memory=False;h.rows=0;h.width=0;n=len(h.memory_calls);rc,d,_=h.glyph(c)
            self.assertEqual(rc,0);self.assertEqual(len(h.memory_calls),n)

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(MonoTests))
    evidence={'passed':result.wasSuccessful(),'methods':result.testsRun,'cpu':'ARM926EJ-S','arm_invocations':base_harness.INVOCATIONS,
       'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS},'modules':{v:fw.digest((HERE/(v+'-SLEEP.BIN')).read_bytes()) for v in fw.VARIANTS},
       'native_glyph_function':True,'native_bitmap_convert_and_allocator_wrappers':True,'native_bitmap_done':True,'four_native_gui_rotations':True,
       'legacy_mono_corruption_reproduced':True,'fixtures':['SBit raster/cache provider','FT memory allocation callbacks','GUI lifecycle and filesystem backend'],
       'physical_device_tested':False}
    (HERE/'mono-verification.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8');raise SystemExit(0 if result.wasSuccessful() else 1)
