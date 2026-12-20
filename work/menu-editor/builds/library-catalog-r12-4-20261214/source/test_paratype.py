"""Actual user TTF bytes; ARM bindings/alias lifecycle/native glyph wrapper.
OS, FreeType face parsing and glyph cache remain explicit test fixtures.
"""
import json,struct,sys,unittest
from pathlib import Path
from test_reading import Reader,HERE,fw,WIN
from test_backend import Backend,Registration
from test_poweroff import Shutdown,FB

FONTS={p.name:p.read_bytes() for p in (HERE.parent.parent/'paratype').glob('*.ttf')}
REG='pt-root-ui_regular.ttf';MED='pt-root-ui_medium.ttf';BOLD='pt-root-ui_bold.ttf'

class ParatypeTests(unittest.TestCase):
    def test_real_native_registration_keeps_manual_files_and_role_weights(self):
        for v in fw.VARIANTS:
            h=Registration(v);h.select_file(path='D:\\'+MED,font=FONTS[MED]);h.select_file(face=1,path='D:\\'+REG,font=FONTS[REG]);h.select_file(face=2,path='D:\\'+BOLD,font=FONTS[BOLD]);d=h.descriptor(0)
            for backend in h.backends:
                h.definitions.clear();h.families.clear();self.assertEqual(h.call(backend,d),0);self.assertEqual(len(h.definitions),4)
                self.assertEqual([x['path'] for x in h.definitions],h.strings(d)[1:]);self.assertEqual([x['weight'] for x in h.definitions],[400,700,400,700]);self.assertEqual([x['italic'] for x in h.definitions],[0,0,1,1]);self.assertEqual([x['family'] for x in h.definitions],['DEXP_READ_0']*4);self.assertEqual(h.families,['DEXP_READ_0']);self.assertFalse(h.original_faces);self.assertEqual(h.rd(h.export('alias_faces')),0)
            h.free_descriptor(d)
    def test_all_three_actual_files_assign_to_each_of_four_roles(self):
        self.assertEqual(len(FONTS),3)
        for v in fw.VARIANTS:
            h=Reader(v)
            for name in (REG,MED,BOLD):
                for role in range(4):
                    if role==0 or 'D:\\.DEXP-CONFIG\\READ0.CFG' not in h.fs:h.select_file(path='D:\\'+REG,font=FONTS[REG])
                    w,folder=h.select_file(face=role,path='D:\\'+name,font=FONTS[name]);self.assertIn(folder,h.destroyed,(v,name,role))
                    d=h.descriptor(0);self.assertEqual(h.sources(d)[role+1],'D:\\'+name);self.assertTrue(h.strings(d)[role+1].endswith(f'|DXR0{role}.TTF'));h.free_descriptor(d)
                    self.assertEqual(h.fs['D:\\'+name],FONTS[name])
            self.assertEqual(h.init_calls,0)
            self.assertEqual(h.original_faces,{})
    def test_alias_metadata_is_role_specific_and_restored_on_common_destroy(self):
        for v in fw.VARIANTS:
            h=Backend(v);h.ready();entry=h.m['reading']['entries']['ft_new'];destroy=h.m['reading']['entries']['ft_destroy']
            for slot in range(6):
                faces=[]
                for role,name in enumerate((BOLD,MED,REG,BOLD)):
                    path='D:\\'+name;h.fs[path]=FONTS[name];out=h.alloc(4)
                    self.assertEqual(h.call(entry,0,h.obj_path(path+f'|DXR{slot}{role}.TTF'),0,out),0)
                    face=h.rd(out);self.assertEqual(h.path(h.rd(face+0x14)),f'DEXP_READ_{slot}');self.assertEqual(h.rd(face+12)&3,(0,2,1,3)[role]);faces.append(face)
                # Exercise internal library teardown signature, out of order.
                for face in reversed(faces):h.call(destroy,0,face,0)
                self.assertEqual(h.rd(h.export('alias_faces')),0);self.assertFalse(h.original_faces)
            self.assertTrue(all('|DXR' not in p for p in h.loads))
    def test_plain_ui_passthrough_and_alias_allocation_failure(self):
        for v in fw.VARIANTS:
            h=Backend(v);h.ready();h.fs['D:\\Font.ttf']=FONTS[BOLD];out=h.alloc(4);entry=h.m['reading']['entries']['ft_new'];destroy=h.m['reading']['entries']['ft_destroy']
            h.call(entry,0,h.obj_path('D:\\Font.ttf'),0,out);face=h.rd(out);family=h.rd(face+0x14);self.assertEqual(h.path(family),'PT Root UI');self.assertEqual(h.rd(face+12)&3,2);h.call(destroy,0,face,0)
            path=h.obj_path('D:\\Font.ttf|DXR00.TTF');h.fail_alloc=16
            self.assertEqual(h.call(entry,0,path,0,out),0x40);self.assertEqual(h.rd(out),0);self.assertFalse(h.original_faces);self.assertEqual(h.rd(h.export('alias_faces')),0)
    def test_samples_are_actual_shapes_cached_and_release_without_ui_reload(self):
        from PIL import Image
        for v in fw.VARIANTS:
            h=Reader(v,preview=True);h.select_file(path='D:\\'+REG,font=FONTS[REG]);h.select_file(face=1,path='D:\\'+MED,font=FONTS[MED]);h.select_file(face=2,path='D:\\'+BOLD,font=FONTS[BOLD]);h.select_file(face=3,path='D:\\'+REG,font=FONTS[REG])
            root=h.reading_menu();h.call('key',root,0x102,0);slot=h.created[-1][0];h.wr(h.rd(slot+0x18)+0x24,4,2)
            old_face=h.rd(h.api['ft_face']);old_error=h.rd(h.api['ft_error']);h.call('key',slot,0x102,0);w=h.created[-1][0];ctx=h.rd(w+0x18);cache=h.rd(ctx+0x70);pixels=[h.rd(cache+i*4) for i in range(4)]
            self.assertTrue(all(pixels));opens=len(h.opens);loads=len(h.loads);h.sample_draws.clear();h.call('paint',w);self.assertEqual(len(h.sample_draws),4)
            images=[x[1] for x in h.sample_draws];self.assertTrue(all(min(b)<64 and max(b)==255 for b in images));self.assertNotEqual(images[0],images[1]);self.assertNotEqual(images[1],images[2]);self.assertEqual(images[0],images[3])
            if v=='SYSTEM':
                for i,b in enumerate(images):Image.frombytes('L',(650,64),b).save(HERE/f'sample-role-{i}.png')
            for _ in range(3):h.call('paint',w)
            self.assertEqual(len(h.opens),opens);self.assertEqual(len(h.loads),loads);self.assertEqual(h.rd(h.api['ft_face']),old_face);self.assertEqual(h.rd(h.api['ft_error']),old_error);self.assertEqual(h.init_calls,0)
            self.assertFalse(any('семейств' in str(x['text']) for x in h.draws));self.assertEqual(h.rd(h.export('sample_active')),0)
            h.call('key',w,6,0)
            for p in pixels+[cache,ctx]:self.assertNotIn(p,h.live)
    def test_missing_preview_allocation_does_not_undo_saved_font(self):
        for v in fw.VARIANTS:
            h=Reader(v);h.fail_alloc=650*64;w,folder=h.select_file(path='D:\\'+MED,font=FONTS[MED]);self.assertIn(folder,h.destroyed)
            h.draws.clear();h.call('paint',w);self.assertIn('Образец недоступен',[x['text'] for x in h.draws]);self.assertIn('D:\\.DEXP-CONFIG\\READ0.CFG',h.fs);self.assertEqual(h.init_calls,0)
    def test_preview_bitmap_resource_uses_native_damage_pipeline(self):
        for v in fw.VARIANTS:
            h=Shutdown(v);h.put_module();h.call(h.m['module_loader']);p=h.alloc(650*64);h.u.mem_write(p,bytes([42])*(650*64));h.wr(h.export('sample_active'),p)
            Reader.call_stack(h,h.api['window_bitmap'],[WIN,48,184,0x7ffc,0,8])
            # This full-screen window has native flag 0x400: its complete
            # surface is invalidated even for a smaller cached sample.
            self.assertEqual(tuple(h.rd(h.damage+32+2*i,2) for i in range(4)),(0,0,758,1024))
            self.assertEqual(bytes(h.u.mem_read(FB+184*758+48,650)),bytes([42])*650)

def obj_path(self,s):
    p=self.alloc(len(s)+1);self.u.mem_write(p,s.encode()+b'\0');return p
Backend.obj_path=obj_path

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ParatypeTests))
    if result.wasSuccessful():(HERE/'paratype-verification.json').write_text(json.dumps({'methods':result.testsRun,'assignment_combinations_per_variant':12,'native_alias_and_glyph_wrapper_executed':True,'native_bitmap_damage_executed':True,'face_parser_and_glyph_cache_fixtures':True,'hardware_tested':False,'user_fonts':{n:{'size':len(b),'sha256':fw.digest(b)} for n,b in FONTS.items()},'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS}},indent=2),encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
