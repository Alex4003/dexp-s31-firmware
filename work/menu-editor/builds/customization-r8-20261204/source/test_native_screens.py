import copy
import struct
import unittest
from PIL import Image
import firmware as fw
import native_screens as scenes
import native_patch as patch
from arm_check import Arm
from test_graphics import asset,element


class SceneTests(unittest.TestCase):
    def test_focus_relative_offsets_follow_text_on_all_screens(self):
        for sid,p in scenes.definitions().items():
            focus=next(e for e in p['elements'] if e.get('only_selected'))
            owner=next(e for e in p['elements'] if e.get('owner_index')==focus['owner_index'] and e['shape']=='text')
            c=copy.deepcopy(fw.DEFAULT);c['options_layout'][focus['key']]={'focus_mode':'frame','focus_anchor':'text','offset_x':-9,'offset_y':7,'stroke':5,'width':240,'height':60}
            c=fw.validate(c);s=scenes.style(c,focus,0);text=scenes.style(c,owner,0)
            self.assertEqual((s['x'],s['y'],s['width'],s['height'],s['stroke']),(text['x']-15,text['y']+1,240,60,5),sid)
            c['options_layout'][owner['key']]={'x':text['x']+17,'y':text['y']+5}
            moved=scenes.style(fw.validate(c),focus,0)
            self.assertEqual((moved['x']-s['x'],moved['y']-s['y']),(17,5),sid)
            c['options_layout'][focus['key']]['selected']={'offset_x':3,'stroke':4}
            selected=scenes.style(fw.validate(c),focus,0)
            self.assertEqual(selected['x'],text['x']+17-6+3);self.assertEqual(selected['stroke'],4)
        c['options_layout'][focus['key']]['offset_x']=759
        with self.assertRaises(ValueError):fw.validate(c)

    def test_thickness_offsets_and_selected_font_reach_compiled_resources(self):
        import graphics_firmware as gfx
        c=copy.deepcopy(fw.DEFAULT)
        c['options_layout']['options_focus_0']={'focus_mode':'frame','focus_anchor':'text','offset_x':-9,'offset_y':7,'stroke':5,'width':240,'height':60}
        c['options_layout']['options_row_0']={'font_size':24,'selected_font_size':48}
        c=fw.validate(c);bitmap=fw.patch_bitmap(gfx.original_bitmap(),c);p=scenes.compilation_plan(c)['options'];off,n=fw.bitmap_record(bitmap,p['base']);pixels=bitmap[off+14:off+n]
        self.assertEqual(pixels[100*758+132],0);self.assertEqual(pixels[100*758+135],255)
        text=next(e for e in scenes.definitions()['options']['elements'] if e['key']=='options_row_0');pair=patch.label_pair(c,text,scenes.window(c,'options'))
        self.assertEqual(pair[10],24);self.assertEqual(pair[16+10],48)
        c['options_layout']['options_row_0']['selected_font_size']=0
        self.assertEqual(patch.label_pair(c,text,scenes.window(c,'options'))[16+10],24)

    def test_focus_box_modes_on_every_list_and_dialog(self):
        c=copy.deepcopy(fw.DEFAULT)
        for sid,p in scenes.definitions().items():
            for e in p['elements']:
                if not e.get('only_selected'):continue
                for mode in ('frame','fill'):
                    with self.subTest(screen=sid,key=e['key'],mode=mode):
                        c['options_layout'][e['key']]={'focus_mode':mode}
                        c=fw.validate(c);s=scenes.style(c,e,e['owner_index']);win=scenes.window(c,sid)
                        self.assertGreater(s['height'],e['defaults']['height'])
                        self.assertGreaterEqual(s['y'],0);self.assertLessEqual(s['y']+s['height'],win['height'])
                        self.assertEqual(s['fill'],None if mode=='frame' else 224)
                        del c['options_layout'][e['key']]
        c['options_layout']['options_focus_0']={'focus_mode':'triangle'}
        with self.assertRaises(ValueError):fw.validate(c)

    def test_focus_frame_is_hollow_in_firmware_bitmap_and_selected_only(self):
        import graphics_firmware as gfx
        c=copy.deepcopy(fw.DEFAULT);c['options_layout']['options_focus_0']={'focus_mode':'frame'};c=fw.validate(c)
        e=next(e for e in scenes.definitions()['options']['elements'] if e['key']=='options_focus_0');s=scenes.style(c,e,0)
        a=scenes.render(c,'options',0);b=scenes.render(c,'options',1)
        self.assertEqual(a.getpixel((s['x'],s['y'])),(0,0,0,255));self.assertEqual(a.getpixel((400,110)),(255,255,255,255))
        self.assertEqual(b.getpixel((s['x'],s['y'])),(255,255,255,255))
        bitmap=fw.patch_bitmap(gfx.original_bitmap(),c);index=scenes.compilation_plan(c)['options']['base'];off,size=fw.bitmap_record(bitmap,index)
        pixels=bitmap[off+14:off+size]
        self.assertEqual(pixels[s['y']*758+s['x']],0);self.assertEqual(pixels[110*758+400],255)
        c['options_layout']['options_focus_0']['focus_mode']='fill'
        self.assertEqual(scenes.render(c,'options',0).getpixel((400,110)),(224,224,224,255))

    def test_stock_translation_is_runtime_and_custom_caption_is_explicit(self):
        import native_localization as l10n
        c=copy.deepcopy(fw.DEFAULT);e=next(e for e in scenes.definitions()['options']['elements'] if e['key']=='options_row_0')
        self.assertEqual(l10n.text(e['sid'],1),'Refresh mode');self.assertTrue(l10n.is_stock(c,e,0))
        self.assertNotEqual(scenes.preview(c,'options',language=1).tobytes(),scenes.preview(c,'options',language=9).tobytes())
        # Localized pixels are intentionally absent in the compiled base bitmap.
        hidden=copy.deepcopy(c);hidden['options_layout'][e['key']]={'visible':False}
        self.assertEqual(scenes.render(c,'options',1).tobytes(),scenes.render(hidden,'options',1).tobytes())
        c['options_layout'][e['key']]={'text':'CUSTOM'};self.assertFalse(l10n.is_stock(c,e,0))
        c['options_layout'][e['key']]={'selected':{'text':'ONLY SELECTED'}}
        self.assertTrue(l10n.is_stock(c,e,1));self.assertFalse(l10n.is_stock(c,e,0))

    def test_rect_header_has_no_stock_arrow_and_enhanced_covers_every_page(self):
        c=copy.deepcopy(fw.DEFAULT);c['options_layout']['options_plate_0']={'header_shape':'rect'}
        e=next(e for e in scenes.definitions()['options']['elements'] if e['key']=='options_plate_0');s=scenes.style(c,e,0)
        tile=scenes._image(c,e,s,None);self.assertEqual(tile.getcolors(),[(s['width']*s['height'],(0,0,0,255))])
        c['text']['contrast']='enhanced';self.assertEqual(set(scenes.active_screens(c)),set(scenes.PAGES))
        self.assertTrue(all(not p['mask'] for p in scenes.compilation_plan(c).values()))

    def test_all_properties_and_states_are_real_pixels(self):
        c=copy.deepcopy(fw.DEFAULT)
        c['options_layout']={'options_row_0':{'font_size':20,'selected_font_size':48,'tone':80},
                             'options_marker_0':{'resource_id':0xb253,'selected_resource_id':0xb252},
                             'shutdown_choice_0':{'font_size':20,'selected':{'font_size':44,'x':30}},
                             'shutdown_dialog':{'x':180,'y':150,'width':360,'height':430}}
        c['graphics']['elements']=[element('text',id='modal',screen='shutdown',x=20,y=300,text='Новый элемент',font_size=28,width=300)]
        c=fw.validate(c)
        a=scenes.preview(c,'options',0);b=scenes.preview(c,'options',1)
        self.assertNotEqual(a.tobytes(),b.tobytes())
        self.assertEqual(scenes.style(c,scenes.definitions()['shutdown']['elements'][0],0)['x'],180)
        self.assertIn('shutdown',scenes.compilation_plan(c))
        self.assertEqual(scenes.render(c,'shutdown',0).size,(360,430))
        self.assertEqual(scenes.style(c,next(e for e in scenes.definitions()['options']['elements'] if e['key']=='options_marker_0'),0)['resource_id'],0xb252)

    def test_migration_does_not_drop_old_geometry(self):
        c=copy.deepcopy(fw.DEFAULT);del c['native_layout_version']
        c['options_layout']={'lists_icon_offset':{'y':12},'shutdown_window':{'x':240},'shutdown_choice_0':{'x':260,'y':310},'information_value_2':{'font_size':28}}
        out=fw.validate(c)
        self.assertEqual(out['options_layout']['options_icon_0']['y'],86)
        self.assertEqual(out['options_layout']['shutdown_dialog']['x'],240)
        self.assertEqual(out['options_layout']['shutdown_choice_0']['x'],20)
        self.assertEqual(out['options_layout']['shutdown_choice_0']['y'],200)
        self.assertEqual(out['options_layout']['information_value_2_1']['font_size'],28)
        self.assertEqual(fw.validate(out),out)

    def test_foreground_is_above_configured_value_marker(self):
        c=copy.deepcopy(fw.DEFAULT)
        c['graphics']['elements']=[element(screen='shutdown',x=130,y=168,width=35,height=35,tone=80,fill=80)]
        c=fw.validate(c);win=scenes.window(c,'shutdown')
        im=scenes.preview(c,'shutdown',0,checked=0)
        self.assertEqual(im.getpixel((win['x']+140,win['y']+180)),(80,80,80,255))
        self.assertTrue(scenes.compilation_plan(c)['shutdown']['foreground'])


class NativeArmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c=copy.deepcopy(fw.DEFAULT)
        cls.c['options_layout']={v['elements'][0]['key']:{'stroke':2} for v in scenes.definitions().values()}
        cls.c=fw.validate(cls.c);cls.results={}
        for variant in fw.VARIANTS:
            original=(fw.SOURCE/'firmware'/variant/'BASE.RKW').read_bytes();data=bytearray(original)
            meta=patch.patch(data,original,variant,cls.c)
            cls.results[variant]=(original,bytes(data),meta)

    def cpu(self,variant):
        b,data,meta=self.results[variant];vm=Arm();vm.map(fw.BIAS,data);vm.r=[0x11220000+i for i in range(16)];vm.r[13]=0x10000000;vm.r[14]=0x1000
        def sid(cpu):
            for r in (0,1,2,3,12):cpu.r[r]=0xf0000000+r
        vm.stubs[0x600799fc-(28 if variant=='SYSTEM00' else 0)]=sid
        return vm,b,meta
    def address(self,meta,name):return next(r['address'] for r in meta['allocations'] if r['name']==name)

    def test_list_state_dispatch_and_fallback_both_variants(self):
        for variant in fw.VARIANTS:
            vm,b,meta=self.cpu(variant);shift=0 if variant=='SYSTEM' else -12
            start=patch.target(self.results[variant][1],0x60029bc0+shift)
            win=0x20000000;state=0x21000000;vm.r[5]=win;vm.r[4]=state;vm.write(win+0x18,state);vm.write(win+0x28,0x2781,2);vm.write(state+0x28,3,2)
            calls=[];kernel=0x6007882c-(28 if shift else 0)
            vm.stubs[kernel]=lambda cpu:calls.append((cpu.r[:4],cpu.read(cpu.r[13]),cpu.r[13]%8))
            saved=vm.r.copy();vm.run(start,{0x6002a098+shift})
            base=scenes.compilation_plan(self.c)['options']['base']
            self.assertEqual(calls[0],([0,0,0xb000+base+2,0],8,0));self.assertEqual(vm.r[13],saved[13]);self.assertEqual(vm.r[4],state);self.assertEqual(vm.r[1],0)
            vm,b,meta=self.cpu(variant);vm.r[5]=win;vm.write(win+0x28,0x2069,2);saved=vm.r.copy()
            vm.run(start,{0x60029bc4+shift});self.assertEqual(vm.r[3],8);self.assertEqual(vm.r[13],saved[13])

    def test_live_numbers_selected_font_and_stack(self):
        for selected in (0,1,3):
            c=copy.deepcopy(self.c);c['options_layout']['date_value_0']={'font_size':20,'selected_font_size':48,'tone':128}
            elements=[next(e for e in scenes.definitions()['date']['elements'] if e['key']=='date_value_'+str(i)) for i in range(3)]
            data=b''.join(patch.field_pair(c,e,scenes.window(c,'date')) for e in elements)
            vm=Arm();vm.r[13]=0x10000000;vm.r[14]=0x1000;vm.map(0x20000000,b' <05>    <06>    <2017>\0');vm.map(0x21000000,data);vm.write(0x22000004,selected)
            styled=patch.make_ascii(0x22000000,0x600798f8);split=patch.make_split(0x60050000)
            vm.map(0x60050000,styled.build(0x60050000));vm.map(0x60051000,split.build(0x60051000))
            vm.r[0]=0x20000000;vm.r[1]=0x21000000;vm.r[2]=3;calls=[]
            def draw(cpu):calls.append((cpu.string(cpu.read(cpu.r[13])),cpu.read(cpu.r[13]+4),cpu.read(cpu.read(cpu.r[13]+8)+3,1),cpu.r[13]%8))
            vm.stubs[0x600798f8]=draw;vm.run(0x60051000,{0x1000})
            self.assertEqual([x[0] for x in calls],[b'<05>',b'<06>',b'<2017>'])
            self.assertEqual(calls[0][1],48 if selected==0 else 20);self.assertEqual(calls[0][2],128);self.assertTrue(all(x[3]==0 for x in calls));self.assertEqual(vm.r[13],0x10000000)

    def test_live_utf16_argument_replay(self):
        e=next(e for e in scenes.definitions()['information']['elements'] if e['key']=='information_value_2_0')
        pair=patch.field_pair(self.c,e,scenes.window(self.c,'information'));vm=Arm();vm.map(0x21000000,pair);vm.r[12]=0x21000000;vm.r[13]=0x10000000;vm.r[14]=0x1000
        vm.write(vm.r[13],0x23000000);vm.write(vm.r[13]+4,100)
        a=patch.make_utf16(0x22000000,0x600796d0);vm.map(0x60050000,a.build(0x60050000));calls=[]
        vm.stubs[0x600796d0]=lambda cpu:calls.append((cpu.r[:4],[cpu.read(cpu.r[13]+i*4) for i in range(5)],cpu.r[13]%8))
        vm.run(0x60050000,{0x1000});self.assertEqual(calls[0][1][0:2],[0x23000000,100]);self.assertEqual(calls[0][1][2],16);self.assertEqual(calls[0][2],0);self.assertEqual(vm.r[13],0x10000000)

    def test_every_screen_state_checked_format_and_abi(self):
        for variant in fw.VARIANTS:
            _,data,meta=self.results[variant];loc=patch.locate(self.results[variant][0]);shift=loc['time']['paint']-patch.CANON['time']
            shared=patch.literal(self.results[variant][0],0x60024384+shift)
            for sid,p in scenes.compilation_plan(self.c).items():
                for selected in range(p['states']):
                    for fmt in range(p['multiplier']):
                        for phase in ([0,1] if p['mask'] else [0]):
                            vm,_,_=self.cpu(variant);win=0x20000000;state=0x21000000
                            vm.r[0]=win;vm.r[1]=self.address(meta,'descriptor '+sid);vm.r[2]=phase
                            vm.write(win+0x18,state);vm.write(state+0x28,selected+1,2)
                            vm.write(shared+4,selected);vm.write(shared+8,fmt)
                            if p['checked']:
                                def chosen(cpu):cpu.r[0]=scenes.definitions()[sid]['checked_count']-1
                                vm.stubs[self.address(meta,'chosen index '+sid)]=chosen
                            calls=[]
                            def bitmap(cpu):
                                calls.append((cpu.r[:4],cpu.read(cpu.r[13]),cpu.r[13]%8))
                                for r in (0,1,2,3,12):cpu.r[r]=0xf0000000+r
                            vm.stubs[0x6007882c-(28 if variant=='SYSTEM00' else 0)]=bitmap
                            saved=vm.r.copy();vm.run(self.address(meta,'paint screen'),{0x1000})
                            base=p['mask'] if phase else p['base']
                            x,y=p['mask_box'][:2] if phase else (p['window']['x'],p['window']['y'])
                            self.assertEqual(calls[0],([x,y,0xb000+base+selected*p['multiplier']+fmt,0],8,0),(variant,sid,selected,fmt,phase))
                            if p['checked'] and phase==0:
                                chosen=scenes.definitions()[sid]['checked_count']-1
                                self.assertEqual(calls[1][0][2],0xb000+p['checked']+chosen*2+int(chosen==selected))
                                if p['foreground']:self.assertEqual(calls[2][0][2],0xb000+p['foreground']+selected*p['multiplier']+fmt)
                            for r in (4,5,6,7,8,13):self.assertEqual(vm.r[r],saved[r])

    def test_native_tone_glyph_executes(self):
        for variant in fw.VARIANTS:
            for tone in (0,64,128,255):
                vm,b,meta=self.cpu(variant);entry=self.address(meta,'tone glyph clone')
                dst=0x20000000;src=0x21000000;glyph=0x22000000;metadata=0x23000000
                vm.r[0]=dst;vm.r[1]=dst+16;vm.r[2]=glyph;vm.r[3]=metadata;vm.write(vm.r[13],8)
                vm.write(glyph,2);vm.write(glyph+4,3);vm.write(glyph+8,3);vm.write(glyph+0x14,src)
                for i,value in enumerate((0,128,255,255,128,0)):vm.write(src+i,value,1)
                for i,value in enumerate((255,0,0xe3,tone,255,255,8,0)):vm.write(metadata+i,value,1)
                for i in range(16):vm.write(dst+i,255,1)
                saved=vm.r.copy();vm.run(entry,{0x1000})
                self.assertEqual(vm.read(dst+2,1),tone);self.assertEqual(vm.read(dst+1,1),tone+((127*(256-tone))>>8));self.assertEqual(vm.read(dst,1),255)
                self.assertEqual(vm.r[13],saved[13]);self.assertEqual(vm.r[9],saved[9])

    def test_native_glyph_clips_all_four_sides(self):
        for variant in fw.VARIANTS:
            for offset in (0,2,16,18,24,80):
                vm,b,meta=self.cpu(variant);entry=self.address(meta,'tone glyph clone')
                dst=0x20000000;src=0x21000000;glyph=0x22000000;metadata=0x23000000;rect=0x24000000;surface=0x25000000
                vm.r[0]=dst+offset;vm.r[1]=dst+80;vm.r[2]=glyph;vm.r[3]=metadata;vm.r[4]=surface;vm.r[9]=rect;vm.write(vm.r[13],8)
                for off,value in ((8,8),(10,10),(20,0),(22,0)):vm.write(surface+off,value,2)
                vm.map(rect,struct.pack('<4H',3,2,2,3));vm.map(metadata,bytes((255,0,0xe4,64)))
                for off,value in ((0,6),(4,6),(8,6),(20,src)):vm.write(glyph+off,value)
                vm.map(src,bytes([255])*36);vm.map(dst,bytes([255])*80);saved=vm.r.copy();vm.run(entry,{0x1000})
                for y in range(10):
                    for x in range(8):
                        expected=64 if offset<80 and 3<=x<5 and 2<=y<5 and offset//8<=y<offset//8+6 and offset%8<=x<offset%8+6 else 255
                        self.assertEqual(vm.read(dst+y*8+x,1),expected,(variant,offset,x,y))
                for r in (*range(4,12),13):self.assertEqual(vm.r[r],saved[r])

    def test_native_metadata_tone_byte_copied_and_gamma_executes(self):
        for variant in fw.VARIANTS:
            delta=-28 if variant=='SYSTEM00' else 0
            data=self.results[variant][1]
            self.assertEqual(patch.u32(data,0x60079188+delta),0xe3a02004)
            # Execute the real native metadata-copy block with memcpy stubbed.
            vm=Arm();vm.map(fw.BIAS,data);vm.r[13]=0x10000000;src=0x20000000
            vm.write(vm.r[13]+0x7c,src);vm.map(src,bytes((255,0,0xe4,77)))
            vm.write(vm.r[13]+0x48,0x12345678)
            def memcpy(cpu):
                dst,source,size=cpu.r[:3]
                for i in range(size):cpu.write(dst+i,cpu.read(source+i,1),1)
            vm.stubs[patch.target(data,0x60079190+delta)]=memcpy
            vm.run(0x60079184+delta,{0x60079194+delta})
            self.assertEqual(vm.read(vm.r[13]+0x44),0x4de400ff);self.assertEqual(vm.read(vm.r[13]+0x48),0x12345678)
        old=self.results['SYSTEM'][0][0x60075c04-fw.BIAS:0x60075cd4-fw.BIAS]
        a=patch.make_glyph(old,True);vm=Arm();vm.map(0x60050000,a.build(0x60050000));vm.r[13]=0x10000000;vm.r[14]=0x1000
        vm.r[0]=0x20000000;vm.r[1]=0x20000008;vm.r[2]=0x21000000;vm.r[3]=0x22000000;vm.write(vm.r[13],8)
        vm.map(0x22000000,bytes((255,0,0xe3,0)));vm.map(0x23000000,bytes((128,255,0)))
        for off,value in ((0,1),(4,3),(8,3),(20,0x23000000)):vm.write(0x21000000+off,value)
        vm.map(0x20000000,bytes([255])*8);vm.run(0x60050000,{0x1000})
        self.assertEqual(vm.read(0x20000000,1),127*128//256);self.assertEqual(vm.read(0x20000001,1),0);self.assertEqual(vm.read(0x20000002,1),255)

    def test_localized_labels_keep_sid_selected_style_and_abi(self):
        c=copy.deepcopy(self.c);c['options_layout']['options_row_0']={'tone':60,'selected':{'font_size':48,'tone':0}}
        elements=[e for e in scenes.definitions()['options']['elements'] if e.get('sid')]
        table=b''.join(patch.label_pair(c,e,scenes.window(c,'options')) for e in elements)+bytes(4)
        a=patch.make_labels(0x600799fc);vm=Arm();vm.map(0x60050000,a.build(0x60050000));vm.map(0x21000000,table)
        vm.r[13]=0x10000000;vm.r[14]=0x1000;vm.r[0]=0x22000000;vm.r[1]=0x21000000;vm.r[2]=0;vm.r[9]=123;calls=[]
        def draw(cpu):
            sp=cpu.r[13];calls.append((cpu.read(sp),cpu.read(sp+4),cpu.read(cpu.read(sp+8)+3,1),[cpu.read(cpu.r[9]+i*2,2) for i in range(4)],sp%8))
            for r in (0,1,2,3,12):cpu.r[r]=0xf0000000+r
        vm.stubs[0x600799fc]=draw;vm.run(0x60050000,{0x1000})
        row=next(x for x in calls if x[0]==0xa256);self.assertEqual(row[1:3],(48,0));self.assertEqual(row[3],[145,90,400,44]);self.assertTrue(all(x[4]==0 for x in calls));self.assertEqual(vm.r[9],123);self.assertEqual(vm.r[13],0x10000000)

if __name__=='__main__':unittest.main()
