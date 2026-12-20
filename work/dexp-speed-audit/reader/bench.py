"""Instruction count, in-memory only, for CRengine LVGrayDrawBuf glyph masks.
Run python -B -X utf8 work/dexp-speed-audit/reader/bench.py. No IMG output.
"""
from pathlib import Path
import collections, json, struct, random, sys
HERE = Path(__file__).resolve().parent
WORK = HERE.parents[1]
sys.path[:0] = [str(WORK/'toolchain'), str(WORK/'menu-editor')]
from native_patch import Asm, BIAS, u32, target
from options_firmware import branch
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_BLOCK
from unicorn.arm_const import (UC_CPU_ARM_926, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC)
from PIL import ImageFont
import firmware as fw
CODE, END, OBJ, FB, GLYPH, SP = 0x60900000, 0x61000000, 0x71000000, 0x71100000, 0x71200000, 0x71300000
FONT=WORK.parent/'paratype/pt-root-ui_regular.ttf'
TEXT=('За рекой начиналась лесная тропа. Друзья свернули с дороги и пошли вдоль ручья. '
      'Вечерело, и только ветер шевелил листья на ветвях. «Уже 8 часов!» — напомнил Иван. ')

def optimized(entry):
    # This code exists only in the emulator. Keep clipping before this code,
    # fall back to the original path for everything except black and 8 bpp.
    a=Asm()
    a.cmp(0,0)                              # gray from the original converter
    a.b(entry+0x2cc,cond=1)                 # bne original row test
    a.load(1,7,0x2c)
    a.cmp(1,8)
    a.b(entry+0x2cc,cond=1)
    a.load(12,13,16)                        # original glyph stride
    a.load(14,13,8)                         # destination stride (lr saved)
    a.mark('row')
    a.mr(5,11)
    a.mr(4,10)
    a.e(0xe2586004)                         # subs r6,r8,#4
    a.b('tail',cond=3)
    a.mark('group')
    def pixel(i,label):
        a.e(0xe4d50001)                     # ldrb r0,[r5],#1
        a.cmp(0,1)
        a.b(label,cond=9)                   # same 0/1 skip as native
        a.byte(2,4,i)
        a.e(0xe2600c01,0xe0010092)          # rsb r0,r0,#256 ; mul r1,r2,r0
        a.e(0xe1a01421,0xe5c41000+i)        # lsr r1,r1,#8 ; strb r1,[r4,#i]
        a.mark(label)
    for i in range(4):pixel(i,str(i))
    a.add(4,4,4)
    a.e(0xe2566004)
    a.b('group',cond=2)
    a.mark('tail')
    a.e(0xe2966004)                         # adds r6,r6,#4
    a.b('next',cond=0)
    a.mark('last')
    pixel(0,'lastdone')
    a.add(4,4,1)
    a.e(0xe2566001)
    a.b('last',cond=1)
    a.mark('next')
    a.e(0xe08bb00c,0xe08aa00e,0xe2599001)   # next src, next dst, subs height
    a.b('row',cond=1)
    a.b(entry+0x2d4)
    return a.build(CODE)

def ref(raw,p):
    pat = struct.pack('<I',p)
    assert raw.count(pat)==1
    return raw.index(pat)+BIAS

class VM:
    def __init__(self,raw,fast):
        ti=ref(raw,raw.index(b'13LVGrayDrawBuf\0')+BIAS)-4
        self.vtable=ref(raw,ti)+4
        self.entry=u32(raw,self.vtable+0x50)
        e=self.entry
        assert target(raw,e+0x138)==e+0x2cc
        assert u32(raw,e+0x2d4)==0xe28dd014
        u=self.u=Uc(UC_ARCH_ARM,UC_MODE_ARM)
        u.ctl_set_cpu_model(UC_CPU_ARM_926)
        u.mem_map(0x60000000,0x1000000)
        u.mem_map(OBJ,0x310000)
        u.mem_write(BIAS,raw)
        self.fast=fast
        if fast:
            u.mem_write(CODE,optimized(e))
            u.mem_write(e+0x138,struct.pack('<I',branch(e+0x138,CODE)))
        u.hook_add(UC_HOOK_BLOCK,self.block)
    def block(self,u,pc,size,user):
        self.insns+=size//4
    def run(self,src,w,h,x=2,y=2,clip=None,color=0,bpp=8,base=None):
        width,height=68,68
        clip=clip or (0,0,width,height)
        assert len(src)==w*h
        u=self.u
        u.mem_write(OBJ,struct.pack('<12I',self.vtable,width,height,width,*clip,FB,0xffffff,color,bpp))
        u.mem_write(GLYPH,src)
        u.mem_write(FB-8,b'12345678'+(base or b'\xff'*(width*height))+b'87654321')
        u.mem_write(SP,struct.pack('<III',w,h,0))
        for reg,arg in [(UC_ARM_REG_R0,OBJ),(UC_ARM_REG_R1,x),(UC_ARM_REG_R2,y),(UC_ARM_REG_R3,GLYPH),(UC_ARM_REG_LR,END),(UC_ARM_REG_SP,SP)]:
            u.reg_write(reg,arg & 0xffffffff)
        self.insns=0
        u.emu_start(self.entry,END,count=2000000)
        assert u.reg_read(UC_ARM_REG_PC)==END and u.reg_read(UC_ARM_REG_SP)==SP
        data=bytes(u.mem_read(FB-8,width*height+16))
        assert data[:8]==b'12345678' and data[-8:]==b'87654321'
        return data[8:-8],self.insns

def check(v):
    raw=(WORK/'dexp-library-r12-5'/(v+'.rkw')).read_bytes()
    base=(WORK/'dexp-library-r12-4'/(v+'.rkw')).read_bytes()
    old,new=VM(raw,False),VM(raw,True)
    p=old.entry-BIAS
    assert raw[p-0x115c:p+0x3b4]==base[p-0x115c:p+0x3b4]
    trials=0
    def both(*args,**kwargs):
        nonlocal trials
        a,ai=old.run(*args,**kwargs)
        b,bi=new.run(*args,**kwargs)
        assert a==b, (v,kwargs,[(i,x,y) for i,(x,y) in enumerate(zip(a,b)) if x!=y][:3])
        trials+=1
        return ai,bi
    rng=random.Random(44)
    for k in range(16):
        # Exhaustive combination of all 256 gray backgrounds and 256 coverages.
        bg=bytearray(68*68)
        src=bytearray(64*64)
        for i in range(4096):
            bg[(2+i//64)*68+2+i%64]=k*16+i//256
            src[i]=i%256
        both(bytes(src),64,64,base=bytes(bg))
    for k in range(100):
        w,h=rng.randrange(1,60),rng.randrange(1,60)
        both(rng.randbytes(w*h),w,h,rng.randrange(-10,52),rng.randrange(-5,58),
             clip=(3,5,65,57),base=rng.randbytes(68*68))
    for bpp in (1,2,4,8):
        for color in (0x010101,0x808080,0xffffff,0):
            both(rng.randbytes(45*25),45,25,bpp=bpp,color=color)
    results=[]
    for aa in [True,False]:
        for size in (18,26,34):
            font=ImageFont.truetype(str(FONT),size)
            orig=fast=glyphs=pixels=0
            for char,n in collections.Counter(TEXT).items():
                mask=font.getmask(char,mode='L' if aa else '1')
                w,h=mask.size
                if not w*h:continue
                a,b=both(bytes(mask),w,h)
                orig+=a*n;fast+=b*n;glyphs+=n;pixels+=w*h*n
            results.append(dict(size=size,aa=aa,glyphs=glyphs,mask_pixels=pixels,
                                original_arm=orig,trial_arm=fast,ratio=round(orig/fast,3)))
    return dict(module_sha256=fw.digest(raw),vtable=hex(old.vtable),function=hex(old.entry),
                original_bytes_identical_to_r12_4=[hex(old.entry-0x115c),hex(old.entry+0x3b4)],
                trial_arm_bytes=len(optimized(old.entry)),matched_output_pairs=trials,results=results)

if __name__=='__main__':
    report=dict(method='Unicorn ARM926 executed basic block bytes / 4. Includes fetched conditional instructions, excludes timing, memory wait, actual book layout, rasterization, panel and GUI.',
                font=FONT.name,font_sha256=fw.digest(FONT.read_bytes()),text=TEXT,files={v:check(v) for v in fw.VARIANTS})
    print(json.dumps(report,indent=2,ensure_ascii=False))
    (HERE/'bench.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
