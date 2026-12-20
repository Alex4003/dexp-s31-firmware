"""Low battery native dialog lifecycle with native fills and layout pixel checks.
Fonts and raster bitmap are drawn by Pillow fixtures, not a physical E-Ink.
"""
from io import BytesIO
import json,sys,unittest
from PIL import Image,ImageDraw,ImageFont
from test_redraw import Pixels,FB,W,H
from test_picker import HERE,fw,WIN,CTX,match,REGS
from graphics_firmware import resource_image
class Battery(Pixels):
    def __init__(self,v):
        super().__init__(v,native_fill=True);self.bitmap_calls=[];self.original_calls=[]
        for name in ('window_bitmap','window_bitmap90','window_bitmap180','window_bitmap270'):self.callbacks[self.api[name]]=name
        original=fw.resource_file(v+'/BASE.RKW')
        for canon,name in ((0x600944fc,'popup_alloc'),(0x60093010,'noop'),(0x600487ec,'noop')):self.callbacks[match(original,v,canon,16)]=name
    def hook(self,u,pc,size,user):
        name=self.callbacks.get(pc)
        if name=='popup_alloc':self.ret(self.alloc(self.r(0)));return
        if name=='noop':self.ret(0);return
        if name and name.startswith('window_bitmap'):
            angle={'window_bitmap':0,'window_bitmap90':90,'window_bitmap180':180,'window_bitmap270':270}[name];w,x,y,rid=[self.r(i) for i in range(4)];self.bitmap_calls.append((angle,x,y,rid))
            sprite=resource_image(self.bm,rid).convert('L');im=self.canvas()
            if angle==90:x,y=758-y-sprite.height,x;sprite=sprite.transpose(Image.Transpose.ROTATE_270)
            elif angle==180:x,y=758-x-sprite.width,1024-y-sprite.height;sprite=sprite.transpose(Image.Transpose.ROTATE_180)
            elif angle==270:x,y=y,1024-x-sprite.width;sprite=sprite.transpose(Image.Transpose.ROTATE_90)
            im.paste(sprite,(x,y));self.u.mem_write(FB,im.tobytes());self.ret(1);return
        if name=='utf_draw':
            a=[self.r(i) for i in range(4)]+[self.rd(self.r(13)+4*i) for i in range(4)];text=self.text(a[4]);color=bytes(self.u.mem_read(a[6],8));angle=a[7]
            self.draws.append({'text':text,'x':a[1],'y':a[2],'width':a[3],'font':a[5],'color':color,'angle':angle})
            font=ImageFont.truetype(BytesIO(self.ttf),a[5]);bbox=font.getbbox(text);tw=bbox[2]-bbox[0];th=bbox[3]-bbox[1];sprite=Image.new('L',(tw,th),255);ImageDraw.Draw(sprite).text((-bbox[0],-bbox[1]),text,font=font,fill=color[1]);mask=Image.new('L',(tw,th),0);ImageDraw.Draw(mask).text((-bbox[0],-bbox[1]),text,font=font,fill=255);x,y=a[1:3]
            if angle==90:x,y=758-y-th,x;sprite=sprite.transpose(Image.Transpose.ROTATE_270);mask=mask.transpose(Image.Transpose.ROTATE_270)
            elif angle==180:x,y=758-x-tw,1024-y-th;sprite=sprite.transpose(Image.Transpose.ROTATE_180);mask=mask.transpose(Image.Transpose.ROTATE_180)
            elif angle==270:x,y=y,1024-x-tw;sprite=sprite.transpose(Image.Transpose.ROTATE_90);mask=mask.transpose(Image.Transpose.ROTATE_90)
            im=self.canvas();im.paste(sprite,(x,y),mask);self.u.mem_write(FB,im.tobytes());self.ret(1);return
        super().hook(u,pc,size,user)
    def create(self,sid=0xa125,angle=0,module=True):
        if module:self.put_module()
        self.wr(WIN+0x2c,sid,2);self.wr(WIN+0x2e,0xb13c,2);self.wr(WIN+0x34,angle);self.wr(WIN+0x20,127,2);self.wr(WIN+0x22,229,2);self.wr(WIN+0x24,369,2);self.wr(WIN+0x26,346,2)
        self.call(self.m['reading']['entries']['dialog_create'],WIN)
    def paint_low(self):return self.call(self.m['reading']['entries']['battery_paint'],WIN)

class BatteryTests(unittest.TestCase):
    def test_native_creation_preloads_without_font_or_cfg_reads(self):
        for v in fw.VARIANTS:
            h=Battery(v);h.create();self.assertTrue(h.rd(h.m['module_cache']));c=h.rd(WIN+0x18);self.assertEqual(h.rd(c+6,2),0xa125)
            self.assertTrue(all('SLEEP.BIN' in p for p,m in h.opens));self.assertEqual(h.rd(h.export('ui_seen'),1),0)
            n=len(h.opens);h.paint_low();self.assertEqual(len(h.opens),n);self.assertEqual(h.draws[0]['text'],'Низкий заряд')
    def test_panel_border_header_text_and_all_orientations(self):
        for v in fw.VARIANTS:
            for angle in (0,90,180,270):
                h=Battery(v);h.create(angle=angle);self.assertEqual(h.paint_low(),1);logical_width=1024 if angle in (90,270) else 758;logical_height=758 if angle in (90,270) else 1024;x=(logical_width-640)//2;y=(logical_height-258)//2
                self.assertEqual(h.bitmap_calls,[(angle,x,y,0xb543)]);self.assertEqual(h.rd(WIN+0x24,2),640);self.assertEqual(h.rd(WIN+0x26,2),258)
                self.assertEqual([x['text'] for x in h.draws],['Низкий заряд','Низкий заряд батареи','Подключите зарядку'])
                for line in h.draws:
                    font=ImageFont.truetype(BytesIO(h.ttf),line['font']);self.assertLessEqual(font.getlength(line['text']),line['width']);self.assertLess(line['y']+line['font'],y+258);self.assertEqual(line['angle'],angle)
                self.assertEqual(h.draws[0]['color'][1],255);self.assertTrue(all(d['color'][1]==0 for d in h.draws[1:]))
                px,py,pw,ph=(x,y,640,258) if angle==0 else (758-y-258,x,258,640) if angle==90 else (758-x-640,1024-y-258,640,258) if angle==180 else (y,1024-x-640,258,640)
                self.assertEqual(h.rd(FB+py*758+px,1),0);self.assertEqual(h.rd(FB+(py+ph-1)*758+px+pw-1,1),0);self.assertEqual(h.rd(FB+(py+ph//2)*758+px+pw//2,1),255)
    def test_repeated_paint_and_critical_text(self):
        for v in fw.VARIANTS:
            h=Battery(v);h.create(sid=0xa269);h.paint_low();expected=h.frame();h.seed();h.draws.clear();h.paint_low();self.assertEqual(h.frame(),expected);self.assertEqual(h.draws[1]['text'],'Батарея разряжена')
    def test_unrelated_warning_callbacks_and_power_actions_unchanged(self):
        for v in fw.VARIANTS:
            h=Battery(v);original=fw.resource_file(v+'/BASE.RKW');tested=(HERE/(v+'.rkw')).read_bytes()
            for lo,hi in ((0x60095918,0x60095988),(0x60095b6c,0x60095e08),(0x60095eb0,0x60095f2c),(0x60049c90,0x60049db4)):
                start=(h.m['reading']['entries']['battery_paint']+lo-0x60095988) if lo>=0x60095000 else match(original,v,lo,8);end=start+hi-lo;self.assertEqual(tested[start-fw.BIAS:end-fw.BIAS],original[start-fw.BIAS:end-fw.BIAS])
            # Unrelated SIDs fall back to the original prologue/trampoline.
            h.put_module();h.call(h.m['module_loader']);h.wr(CTX+6,0xa200,2);h.wr(WIN+0x18,CTX)
            entry=h.m['reading']['entries']['battery_paint']+4
            def original_continue(u,pc,size,user):
                if pc!=entry:return
                h.original_calls.append('paint');sp=h.r(13);lr=h.rd(sp+16)
                for i,r in enumerate(range(4,8)):h.u.reg_write(REGS[r],h.rd(sp+i*4))
                h.u.reg_write(REGS[13],sp+20);h.u.reg_write(REGS[14],lr);h.ret(77)
            from unicorn import UC_HOOK_CODE
            h.u.hook_add(UC_HOOK_CODE,original_continue);self.assertEqual(h.paint_low(),77);self.assertEqual(h.original_calls,['paint']);h.wr(CTX+6,0xa125,2);h.wr(WIN+0x1c,0x10000);self.assertEqual(h.paint_low(),77);self.assertEqual(h.original_calls,['paint','paint'])

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(BatteryTests))
    if result.wasSuccessful():(HERE/'battery-verification.json').write_text(json.dumps({'methods':result.testsRun,'cpu':'ARM926EJ-S','native_dialog_create_and_fill':True,'raster_and_font_fixtures':True,'four_orientations':True,'no_io_during_paint':True,'power_logic_unchanged':True,'physical_device_tested':False,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS}},indent=2),encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
