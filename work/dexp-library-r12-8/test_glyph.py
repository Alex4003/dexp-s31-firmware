"""Compare the released R12.7 ARM compositor to actual assembled R12.8 bytes."""
import collections
import json
import random
import struct
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
PREVIOUS = WORK/'dexp-library-r12-7'
sys.path[:0] = [str(WORK/'toolchain'),str(WORK/'menu-editor')]
import firmware as fw
import glyph
from native_patch import BIAS, target, u32
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_BLOCK
from unicorn.arm_const import (UC_CPU_ARM_926, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
    UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11,
    UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC)
from PIL import ImageFont

END,OBJ,FB,GLYPH,SP = 0x61000000,0x71000000,0x71100000,0x71200000,0x71300000
FONT = WORK.parent/'paratype/pt-root-ui_regular.ttf'
TEXT = ('За рекой начиналась лесная тропа. Друзья свернули с дороги и пошли вдоль ручья. '
        'Вечерело, и только ветер шевелил листья на ветвях. «Уже 8 часов!» — напомнил Иван. ')
SAVED = (UC_ARM_REG_R4,UC_ARM_REG_R5,UC_ARM_REG_R6,UC_ARM_REG_R7,UC_ARM_REG_R8,
         UC_ARM_REG_R9,UC_ARM_REG_R10,UC_ARM_REG_R11)
ARGS = (UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_LR,UC_ARM_REG_SP)
REPORT = {}


def _ref(raw,addr):
    word = struct.pack('<I',addr)
    assert raw.count(word)==1
    return raw.index(word)+BIAS


class Compositor:
    def __init__(self,raw):
        ti = _ref(raw,raw.index(b'13LVGrayDrawBuf\0')+BIAS)-4
        self.vtable = _ref(raw,ti)+4
        self.entry = u32(raw,self.vtable+0x50)
        u = self.u = Uc(UC_ARCH_ARM,UC_MODE_ARM)
        u.ctl_set_cpu_model(UC_CPU_ARM_926)
        u.mem_map(0x60000000,0x1000000)
        u.mem_map(OBJ,0x310000)
        u.mem_write(BIAS,raw)  # no emulator-only replacement or redirection
        u.hook_add(UC_HOOK_BLOCK,self._block)

    def _block(self,u,pc,size,user):
        self.insns += size//4

    def run(self,src,w,h,x=2,y=2,clip=(0,0,68,68),color=0,bpp=8,base=None,
            stride=68,src_offset=0,dst_offset=0):
        assert len(src)==w*h and stride>0
        srcp,dstp = GLYPH+src_offset,FB+dst_offset
        u = self.u
        obj = struct.pack('<12I',self.vtable,68,68,stride,*clip,dstp,0xffffff,color,bpp)
        u.mem_write(OBJ,obj)
        mask = b'abcdefgh'+src+b'hgfedcba'
        u.mem_write(srcp-8,mask)
        if base is None:
            base = b'\xff'*(68*stride)
        assert len(base)==68*stride
        u.mem_write(dstp-8,b'12345678'+base+b'87654321')
        u.mem_write(SP,struct.pack('<III',w,h,0))
        for reg,arg in zip(ARGS,(OBJ,x,y,srcp,END,SP)):
            u.reg_write(reg,arg & 0xffffffff)
        for i,reg in enumerate(SAVED):
            u.reg_write(reg,0x76000000+i)
        self.insns = 0
        u.emu_start(self.entry,END,count=2000000)
        assert u.reg_read(UC_ARM_REG_PC)==END and u.reg_read(UC_ARM_REG_SP)==SP
        assert all(u.reg_read(reg)==0x76000000+i for i,reg in enumerate(SAVED))
        assert bytes(u.mem_read(srcp-8,len(mask)))==mask and bytes(u.mem_read(OBJ,len(obj)))==obj
        data = bytes(u.mem_read(dstp-8,len(base)+16))
        assert data[:8]==b'12345678' and data[-8:]==b'87654321'
        return data[8:-8],self.insns


def check_references(raw,entry):
    # In addition to pinning the full source hash, reject any external ARM
    # branch, literal load or aligned pointer into either replaced span.
    for off in range(0,len(raw)-8,4):
        pc = BIAS+off
        if entry <= pc < entry+0x2dc:
            continue
        word = struct.unpack_from('<I',raw,off)[0]
        if word&0x0e000000==0x0a000000:
            dest = target(raw,pc)
        elif word&0x0f7f0000==0x051f0000:
            dest = pc+8+((word&4095) if word&0x800000 else -(word&4095))
        else:
            dest = word
        assert not (entry+0x9c<=dest<entry+0x13c or entry+0x248<=dest<entry+0x2b0), hex(pc)


class GlyphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pairs = {}
        for v in glyph.ENTRIES:
            old = (PREVIOUS/(v+'.rkw')).read_bytes()
            new = (HERE/(v+'.rkw')).read_bytes()
            assert fw.check_crc(old) and fw.check_crc(new)
            a,b = Compositor(old),Compositor(new)
            assert a.vtable==b.vtable==glyph.VTABLES[v]
            assert a.entry==b.entry==glyph.ENTRIES[v]
            cls.pairs[v] = (old,new,a,b)
            REPORT[v] = dict(function=hex(a.entry),vtable=hex(a.vtable),
                             before_sha256=fw.digest(old),after_sha256=fw.digest(new),
                             matched_output_pairs=0)

    def compare(self,v,*args,**kwargs):
        _,_,a,b = self.pairs[v]
        expected,old = a.run(*args,**kwargs)
        result,new = b.run(*args,**kwargs)
        if result!=expected:
            where = next(i for i,(l,r) in enumerate(zip(expected,result)) if l!=r)
            self.fail(f'{v} framebuffer +{where}: {expected[where]} != {result[where]}')
        REPORT[v]['matched_output_pairs'] += 1
        return old,new

    def test_patch_boundaries(self):
        for v,(old,new,a,b) in self.pairs.items():
            trial,edits = glyph.patch(old,v)
            base = a.entry-BIAS
            self.assertEqual(len(edits),2)
            replay = bytearray(old)
            for item,(lo,hi) in zip(edits,((0x9c,0x13c),(0x248,0x2b0))):
                self.assertEqual(int(item['addr'],16),a.entry+lo)
                self.assertEqual(int(item['file_offset'],16),base+lo)
                self.assertEqual(old[base+lo:base+hi].hex(),item['before'])
                self.assertEqual(new[base+lo:base+hi].hex(),item['bytes'])
                replay[base+lo:base+hi] = bytes.fromhex(item['bytes'])
            self.assertTrue(trial==replay)
            self.assertEqual(trial[base:base+0x2dc],new[base:base+0x2dc])
            self.assertEqual(target(old,a.entry+0x130),target(new,b.entry+0xf8))
            self.assertEqual(target(old,a.entry+0x29c),target(new,b.entry+0x2a0))
            with self.assertRaises(ValueError):
                glyph.patch(trial,v)
            check_references(new,a.entry)
            REPORT[v]['edited_bytes'] = sum(len(e['bytes'])//2 for e in edits)

    def test_black_all_65536_pairs(self):
        for v in self.pairs:
            src = bytes(range(256))*16
            for k in range(16):
                base = bytearray(68*68)
                for i in range(4096):
                    base[(2+i//64)*68+2+i%64] = k*16+i//256
                self.compare(v,src,64,64,base=bytes(base))
            REPORT[v]['background_coverage_combinations'] = 65536

    def test_clipping_and_strides(self):
        for v in self.pairs:
            rng = random.Random(44)
            for i in range(120):
                w,h = rng.randrange(1,60),rng.randrange(1,60)
                stride = 68+i%7
                self.compare(v,rng.randbytes(w*h),w,h,rng.randrange(-10,52),rng.randrange(-5,58),
                             clip=(3,5,65,57),stride=stride,base=rng.randbytes(stride*68),
                             src_offset=i%4,dst_offset=i//4%4)
            for w,h in ((0,3),(1,0),(1,1),(3,1),(4,2),(5,5),(21,20)):
                for x,y in ((0,0),(-2,-3),(67,67),(-68,5),(70,8),(3,75)):
                    self.compare(v,rng.randbytes(w*h),w,h,x,y)

    def test_other_colors_and_packed_destinations(self):
        for v in self.pairs:
            rng = random.Random(310)
            for bpp in (1,2,3,4,5,6,7,8):
                stride = {1:9,2:17}.get(bpp,71)
                for color in (0,0x010101,0x808080,0xff6633,0xffffff):
                    for x in range(-1,8):
                        self.compare(v,bytes(range(256))*2,32,16,x,1,bpp=bpp,color=color,
                                     stride=stride,clip=(1,3,63,59),src_offset=1,dst_offset=3,
                                     base=rng.randbytes(68*stride))

    def test_font_workload(self):
        for v in self.pairs:
            rows = []
            for aa in (True,False):
                for size in (18,26,34):
                    font = ImageFont.truetype(str(FONT),size)
                    original = candidate = letters = pixels = 0
                    for ch,n in collections.Counter(TEXT).items():
                        mask = font.getmask(ch,mode='L' if aa else '1')
                        w,h = mask.size
                        if not w*h:
                            continue
                        old,new = self.compare(v,bytes(mask),w,h)
                        original += n*old
                        candidate += n*new
                        letters += n
                        pixels += n*w*h
                    self.assertLess(candidate,original)
                    rows.append(dict(size=size,aa=aa,glyphs=letters,mask_pixels=pixels,
                                     original_arm=original,patched_arm=candidate,
                                     ratio=round(original/candidate,3)))
            REPORT[v]['results'] = rows


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(GlyphTests))
    if result.wasSuccessful():
        files = {v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in REPORT}
        assert files=={v:r['after_sha256'] for v,r in REPORT.items()}
        report = dict(passed=True,methods=result.testsRun,files=files,results=REPORT,
                      hardware_tested=False,font=FONT.name,font_sha256=fw.digest(FONT.read_bytes()),
                      text=TEXT,scope='ARM926 Unicorn basic block bytes / 4, including conditional slots. '
                      'Compositor only. Excludes real timing, layout, font rasterization, GUI and E Ink.')
        (HERE/'glyph-verification.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    raise SystemExit(not result.wasSuccessful())
