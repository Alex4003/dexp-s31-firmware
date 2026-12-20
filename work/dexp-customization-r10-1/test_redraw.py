"""Framebuffer regressions: reproduce R9 and execute the real native R9.1 fill.

ARM painters, mode setter and optional native fill execute as machine code.
Only font/bitmap APIs use the R9 resources through Pillow for repeated paints.
"""
from io import BytesIO
import json,struct,sys,unittest
from PIL import Image,ImageDraw,ImageFont
from native_sleep import HERE,BASE_DIR,fw,BIAS,ROOT,CHOICE,literal,target
from test_picker import H as VM,WIN,CTX
from graphics_firmware import resource_image

W=758;H=1024;FB=0x74000000

class Pixels(VM):
    assets=None
    def __init__(self,v,legacy=False,native_fill=False):
        super().__init__(v)
        if self.assets is None:
            manifest=json.loads((BASE_DIR/'manifest.json').read_text(encoding='utf-8'));image=(BASE_DIR/manifest['image_filename']).read_bytes();vol=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=vol.files()
            def read(path):return vol.read(entries[path][1],entries[path][2])
            bmp=read('RESOURCE/BID/BMP0.BIN');strings=read('RESOURCE/SID/STRINGID.BIN');font=read('FONT/UIFONT.TTF')
            Pixels.assets=(bmp,strings,font)
        self.bm,self.sid,self.ttf=Pixels.assets;self.fonts={};self.paint_order=[]
        self.u.mem_map(FB,0x100000);self.seed()
        raw=(HERE/(v+'.rkw')).read_bytes();fill=self.api['fill'];copy=target(raw,fill+0x128)
        self.width=literal(raw,fill+8);self.height=literal(raw,fill+0x14);self.frameptr=literal(raw,copy+0x18)
        self.bounds={k:literal(raw,fill+o) for k,o in (('top',0xb8),('bottom',0xd4),('left',0xec),('right',0x108))}
        self.wr(self.width,W,2);self.wr(self.height,H,2);self.wr(self.frameptr,FB)
        self.reset_dirty()
        del self.callbacks[self.api['clear']]  # execute actual mode setter
        if native_fill:del self.callbacks[fill]
        if legacy:
            self.u.mem_write(BIAS,(HERE.parent/'dexp-sleep-r9'/(v+'.rkw')).read_bytes())
        self.entry=self.m['hooks'][0]['address']
    def reset_dirty(self):
        for key,value in (('left',W),('top',H),('right',0),('bottom',0)):self.wr(self.bounds[key],value,2)
    def seed(self):self.u.mem_write(FB,bytes([63])*(W*H))
    def frame(self):return bytes(self.u.mem_read(FB,W*H))
    def canvas(self):return Image.frombytes('L',(W,H),self.frame())
    def sid_text(self,sid):
        rus=struct.unpack_from('<I',self.sid,0x28+9*32+8)[0];n,o=struct.unpack_from('<II',self.sid,rus+(sid-0xa000)*8)
        return self.sid[o:o+n].decode('utf-16le').rstrip('\0')
    def hook(self,u,pc,size,user):
        name=self.callbacks.get(pc)
        if name=='fill':
            self.paint_order.append('fill');p,value=self.r(0),self.r(1)
            rect=(0,0,W,H) if p==0 else tuple(self.rd(p+i*2,2) for i in range(4))
            x,y,width,height=rect;canvas=self.canvas();ImageDraw.Draw(canvas).rectangle((x,y,x+width-1,y+height-1),fill=value)
            self.u.mem_write(FB,canvas.tobytes());self.fills.append((rect,value))
            for key,value in (('left',min(self.rd(self.bounds['left'],2),x)),('top',min(self.rd(self.bounds['top'],2),y)),('right',max(self.rd(self.bounds['right'],2),x+width)),('bottom',max(self.rd(self.bounds['bottom'],2),y+height))):self.wr(self.bounds[key],value,2)
            self.ret(1);return
        if name=='bitmap':
            self.paint_order.append('bitmap');a=[self.r(i) for i in range(4)];self.bitmaps.append(a)
            im=self.canvas();sprite=resource_image(self.bm,a[2]);im.paste(sprite.convert('L'),(a[0],a[1]),sprite.getchannel('A'))
            self.u.mem_write(FB,im.tobytes());self.ret(1);return
        if name in ('sid_draw','utf_draw'):
            self.paint_order.append('text');a=[self.r(i) for i in range(4)]+[self.rd(self.r(13)+4*i) for i in range(4)]
            text=self.text(a[4]) if name=='utf_draw' else self.sid_text(a[4]);color=bytes(self.u.mem_read(a[6],8))
            if a[5] not in self.fonts:self.fonts[a[5]]=ImageFont.truetype(BytesIO(self.ttf),a[5])
            font=self.fonts[a[5]];im=self.canvas();draw=ImageDraw.Draw(im);box=draw.textbbox((0,0),text,font=font)
            draw.text((a[1],a[2]-box[1]),text,font=font,fill=color[1]);self.u.mem_write(FB,im.tobytes())
        super().hook(u,pc,size,user)
    def paint(self,wid=ROOT,cursor=0):
        if wid==CHOICE:
            if not self.rd(self.m['module_cache']):self.choice()
            self.wr(CTX+0x40,self.m['paths'])
        self.wr(WIN+0x28,wid,2);self.wr(CTX+0x24,cursor,2)
        self.call(self.entry,WIN,steps=15000000);return self.frame()

class RedrawTests(unittest.TestCase):
    def test_r9_bug_reproduced_and_r9_1_erases_old_screen(self):
        for v in fw.VARIANTS:
            for legacy in (True,False):
                h=Pixels(v,legacy=legacy);h.paint()
                self.assertEqual(h.rd(FB+W*H-1,1),63 if legacy else 255)
                if not legacy:self.assertEqual(h.paint_order[0],'fill')
    def test_move_wrap_and_nested_menu_have_no_previous_pixels(self):
        for v in fw.VARIANTS:
            h=Pixels(v);fresh=Pixels(v);count=h.m['root_rows']
            h.paint()
            # Compare entire frames, including old focus locations and rows
            # whose selected font must shrink when selection moves away.
            for i in range(count):
                h.call('key',WIN,0x21,0);selected=(i+1)%count
                actual=h.paint(ROOT,selected);expected=fresh.paint(ROOT,selected)
                self.assertEqual(actual,expected,(v,selected))
                self.assertEqual([x['font'] for x in h.draws[-count:]].count(29),1)
            for choice in (0,1,0):
                self.assertEqual(h.paint(CHOICE,choice),fresh.paint(CHOICE,choice))
            self.assertEqual(h.paint(ROOT,count-1),fresh.paint(ROOT,count-1))
    def test_native_fill_really_updates_pixels_and_dirty_bounds(self):
        for v in fw.VARIANTS:
            h=Pixels(v,native_fill=True);h.paint(CHOICE,1)
            self.assertEqual(h.rd(FB+W*H-1,1),255)
            self.assertEqual({k:h.rd(p,2) for k,p in h.bounds.items()},{'left':0,'top':0,'right':W,'bottom':H})
            # This flag comes from the actual vendor mode setter, not a stub.
            self.assertEqual(h.rd(WIN+0x1c)&0x3000,0x2000)
            # The actual native rectangle filler, not the bitmap API, draws
            # the frame exactly around the selected row's text coordinates.
            y=112+96-14
            self.assertEqual(h.rd(FB+y*W+32,1),0)
            self.assertEqual(h.rd(FB+(y+67)*W+711,1),0)
            self.assertEqual(h.rd(FB+(y+3)*W+35,1),255)
            self.assertEqual(h.rd(FB+(y-1)*W+32,1),255)
    def test_warning_is_erased_after_cursor_move(self):
        for v in fw.VARIANTS:
            h=Pixels(v);fresh=Pixels(v);h.wr(CTX+0x44,1);h.paint(CHOICE,0)
            h.call('key',WIN,0x21,0);self.assertEqual(h.rd(CTX+0x44),0)
            self.assertEqual(h.paint(CHOICE,1),fresh.paint(CHOICE,1))

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(RedrawTests))
    if result.wasSuccessful():
        report={'cpu':'ARM926EJ-S','methods':result.testsRun,'r9_failure_reproduced':True,'native_fill_and_dirty_bounds_executed':True,'full_frame_comparisons':True,'bitmap_source':'R9','font_source':'R9 PressStart','physical_eink_tested':False,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS}}
        (HERE/'redraw-verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
