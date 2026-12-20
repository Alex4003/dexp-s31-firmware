"""Composition, compatibility and bounded ARM execution checks (no device I/O)."""
import base64
import copy
from io import BytesIO
import struct
import unittest

from PIL import Image
import firmware as fw
import graphics_firmware as gfx


def element(kind='rect', **kwargs):
    e=dict(id='one',name='Проверка',screen='main',layer='front',type=kind,
           x=20,y=700,width=100,height=60,visible=True,tone=0,fill=0,stroke=2)
    e.update(kwargs)
    return e


def asset(im):
    buf=BytesIO();im.save(buf,format='PNG')
    return dict(id='asset1',name='test.png',data=base64.b64encode(buf.getvalue()).decode())


def execute_hook(code, start, draw, resume, window, main):
    """ARM subset interpreter. Native renderer is an ABI-clobbering stub."""
    regs=[0x12340000+i for i in range(16)]
    regs[5]=0x10000;regs[7]=0x20000;regs[13]=0x30000;regs[14]=resume;regs[15]=start
    before=regs.copy();memory={}
    for i,b in enumerate(code):memory[start+i]=b
    pointer=regs[7] if main else regs[5]
    memory[pointer+0x28]=window&255;memory[pointer+0x29]=window>>8
    def read(addr,size=4):return sum(memory.get(addr+i,0)<<(8*i) for i in range(size))
    def write(addr,value):
        for i in range(4):memory[addr+i]=(value>>(8*i))&255
    zero=False;calls=[]
    for _ in range(80):
        pc=regs[15]
        if pc==resume:return regs,before,calls
        if pc==draw:
            calls.append((regs[:4],read(regs[13]),regs[13]%8))
            for r in [0,1,2,3,12]:regs[r]=0xf0000000+r
            regs[15]=regs[14];continue
        instruction=read(pc);regs[15]=pc+8
        cond=instruction>>28
        if not (cond==14 or cond==0 and zero or cond==1 and not zero):
            regs[15]=pc+4;continue
        op=instruction&0x0fffffff
        next_pc=pc+4
        if op>>25==5:
            disp=op&0xffffff
            if disp&0x800000:disp-=0x1000000
            if op&(1<<24):regs[14]=pc+4
            next_pc=pc+8+disp*4
        elif op>>25==4:
            numbers=[i for i in range(16) if op&(1<<i)]
            load=bool(op&(1<<20));up=bool(op&(1<<23))
            addr=regs[13] if up else regs[13]-4*len(numbers)
            for r in numbers:
                if load:
                    value=read(addr)
                    if r==15:next_pc=value
                    else:regs[r]=value
                else:write(addr,regs[r])
                addr+=4
            regs[13]+=4*len(numbers)*(1 if up else -1)
        elif op&0x0e000090==0x90 and op&0x60==0x20:
            rn=op>>16&15;rd=op>>12&15;offset=((op>>8&15)<<4)|(op&15)
            regs[rd]=read(regs[rn]+offset,2)
        elif op>>26==1:
            rn=op>>16&15;rd=op>>12&15;addr=regs[rn]+(op&0xfff)
            if op&(1<<20):regs[rd]=read(addr)
            else:write(addr,regs[rd])
        elif op>>26==0:
            rd=op>>12&15;rn=op>>16&15;opcode=op>>21&15
            if op&(1<<25):
                value=op&255;rot=(op>>8&15)*2
                value=((value>>rot)|(value<<(32-rot)))&0xffffffff
            else:
                value=regs[op&15];shift=op>>7&31;kind=op>>5&3
                if shift:value=(value<<shift)&0xffffffff if kind==0 else value>>shift if kind==1 else None
                if value is None:raise AssertionError('unsupported shift')
            if opcode==10:zero=regs[rn]==value
            elif opcode==0:regs[rd]=regs[rn]&value
            elif opcode==2:regs[rd]=regs[rn]-value
            elif opcode==4:regs[rd]=regs[rn]+value
            elif opcode==12:regs[rd]=regs[rn]|value
            elif opcode==13:regs[rd]=value
            else:raise AssertionError(hex(instruction))
        else:raise AssertionError(hex(instruction))
        regs[15]=next_pc
    raise AssertionError('Hook did not return')


class GraphicsTests(unittest.TestCase):
    def test_old_project_and_invalid_input(self):
        c=copy.deepcopy(fw.DEFAULT);del c['graphics']
        self.assertEqual(fw.validate(c),fw.DEFAULT)
        for changes in [dict(x=758),dict(width=0),dict(screen='unknown'),dict(screen='power',layer='unknown'),dict(stroke=True)]:
            c=copy.deepcopy(fw.DEFAULT);c['graphics']['elements']=[element(**changes)]
            with self.subTest(changes=changes),self.assertRaises(ValueError):fw.validate(c)
        c=copy.deepcopy(fw.DEFAULT);c['graphics']['elements']=[element('image',asset_id='missing')]
        with self.assertRaises(ValueError):fw.validate(c)

    def test_order_clipping_alpha_and_key(self):
        c=copy.deepcopy(fw.DEFAULT)
        c['graphics']['elements']=[element(x=-5,y=20,width=20,height=20),element(id='two',x=0,y=20,width=10,height=10,tone=255,fill=255)]
        c=fw.validate(c);im=gfx.render_layer(c,'main','front')
        self.assertEqual(im.getpixel((4,24)),(255,255,255,255))
        self.assertEqual(im.getpixel((12,24)),(0,0,0,255))
        c['graphics']['elements'].reverse()
        self.assertEqual(gfx.render_layer(c,'main','front').getpixel((4,24)),(0,0,0,255))
        im=Image.new('RGBA',(3,1));im.putdata([(127,127,127,255),(0,0,0,127),(0,0,0,128)])
        self.assertEqual(list(gfx.keyed(im).getdata()),[128,127,0])
        c['graphics']['assets']=[asset(Image.new('RGBA',(2,2),(0,0,0,127)))]
        c['graphics']['elements']=[element(fill=255,tone=255),element('image',id='im',asset_id='asset1')]
        self.assertEqual(gfx.render_layer(c,'main','front').getpixel((30,710)),(255,255,255,255))
        c['graphics']['assets']=[asset(Image.new('RGBA',(2,2),(0,0,0,128)))]
        self.assertEqual(gfx.render_layer(c,'main','front').getpixel((30,710)),(0,0,0,255))

    def test_text_shapes_and_assets(self):
        c=copy.deepcopy(fw.DEFAULT);c['graphics']['assets']=[asset(Image.new('RGBA',(3,3),(90,90,90,255)))]
        c['graphics']['elements']=[element('text',text='Новый\nтекст',font_size=32),element('image',id='im',asset_id='asset1',x=200),
                                  element('resource',id='stock',resource_id=0xb253,x=400)]
        c=fw.validate(c);im=gfx.render_layer(c,'main','front')
        self.assertIsNotNone(im.getbbox());self.assertEqual(im.getpixel((210,710)),(90,90,90,255))
        for kind in ('line','point','triangle','ellipse'):
            c['graphics']['elements']=[element(kind)]
            self.assertIsNotNone(gfx.render_layer(c,'main','front').getbbox())

    def test_both_hook_branches_preserve_abi(self):
        for shift in (0,-28):
            start=0x600503bc+shift;draw=0x6007882c+shift;main_return=0x6004ffb8+shift
            code=gfx.overlay_hook(start,draw,main_return,0x60366e3c)
            for main,window in ((True,0x3ed),(False,0x2781),(False,0x2796),(False,0x2799),
                                (False,0x27ff),(False,0x27ed),(False,0x2881),(False,0x3781)):
                resume=main_return if main else 0x6002a098-(12 if shift else 0)
                after,before,calls=execute_hook(code,start,draw,resume,window,main)
                expected=[] if not main and window>>8!=0x27 else [([0,0,0xb2a0 if main else 0xb300|(window&255),0],8,0)]
                self.assertEqual(calls,expected)
                for r in range(14):
                    expected=0x60366e3c if main and r==0 else 0 if not main and r==1 else before[r]
                    self.assertEqual(after[r],expected,(main,window,r))

    def test_bitmap_index_and_global_replacement(self):
        c=copy.deepcopy(fw.DEFAULT)
        c['graphics']['assets']=[asset(Image.new('RGBA',(20,20),(40,40,40,255)))]
        c['graphics']['replacements']=[dict(resource_id=0xb252,asset_id='asset1')]
        c['graphics']['elements']=[element(),element(id='back',layer='back',y=80)]
        c=fw.validate(c);original=gfx.original_bitmap();out=fw.patch_bitmap(original,c)
        self.assertEqual(struct.unpack_from('<H',out,0x3e)[0],1024)
        self.assertEqual(struct.unpack_from('<I',out,0x14)[0],len(out)-8)
        self.assertEqual(struct.unpack_from('<I',out,0x44)[0],len(out)-8-struct.unpack_from('<I',out,0x34)[0])
        self.assertEqual(gfx.resource_image(out,0xb252).getpixel((20,20)),(40,40,40,255))
        for i in range(672):
            if i in (0x252,0x1f8):continue
            a,n=fw.bitmap_record(original,i);b,m=fw.bitmap_record(out,i)
            self.assertEqual(out[b:b+m],original[a:a+n],hex(i))
        for index in range(672,1024):fw.bitmap_record(out,index)

    def test_patch_combinations_and_crc(self):
        c=copy.deepcopy(fw.DEFAULT);c['graphics']['elements']=[element()]
        c['text']['contrast']='enhanced';c['rows'][0]['selected_font_size']=48
        c['options_layout']={'options_row_0':{'font_size':28}}
        c=fw.validate(c)
        for variant in fw.VARIANTS:
            source=(fw.SOURCE/'firmware'/variant/'BASE.RKW').read_bytes()
            out=fw.patch_base(source,variant,c)
            self.assertTrue(fw.check_crc(out));self.assertEqual(len(source),len(out))
            shift=0 if variant=='SYSTEM' else -28
            start=0x600503bc+shift-fw.BIAS
            self.assertEqual(out[start:start+8],bytes.fromhex('0f502de908d04de2'))
            self.assertNotEqual(out[start-28:start],source[start-28:start])


if __name__=='__main__':unittest.main()
