"""Execute both native reading backends + native family query/path join.
Manager registration, C++ allocation helpers and FreeType faces are fixtures.
"""
from io import BytesIO
from pathlib import Path
import struct,json,sys,unittest
from PIL import ImageFont
from test_reading import Reader,FONT,HERE,fw,match
from native_patch import literal
class Backend(Reader):
    def __init__(self,v):
        super().__init__(v);self.registered=[];self.families=[];self.strings_live={};self.face_names={};raw=fw.resource_file(v+'/BASE.RKW')
        self.ctor=match(raw,v,0x601ce47c,12);self.dtor=match(raw,v,0x602cfbf8,12);self.callbacks[self.ctor]='cpp_ctor';self.callbacks[self.dtor]='cpp_dtor'
        self.empty_ctor=self.api['string_copy']+24;global_empty=literal(raw,self.empty_ctor);obj=self.obj('');self.empty=self.rd(obj);self.wr(global_empty,self.empty)
        self.engine=0x715b0000;self.manager=0x715b1000;self.vtable_manager=0x715b2000;self.wr(self.manager,self.vtable_manager);base=self.obj('C:\\FONT');self.wr(self.manager+12,self.rd(base));self.wr(self.manager+0x2c,1)
        init=match(raw,v,0x601ca1ac,12);self.wr(literal(raw,init+8),self.manager)
        self.backends=[match(raw,v,x,12) for x in (0x6015b9cc,0x60204638)]
        for entry in self.backends:self.wr(literal(raw,entry+8),self.engine)
        self.wr(self.vtable_manager+8,0x714f0000);self.callbacks[0x714f0000]='register_path'
        self.wr(self.vtable_manager+0x34,match(raw,v,0x602c9e70,12))
        for canon in (0x601d5b24,0x60249df0):self.callbacks[match(raw,v,canon,12)]='set_family'
    def ctor_at(self,dest,text):
        raw=text.encode('utf-8')+b'\0';p=self.alloc(len(raw));self.u.mem_write(p,raw);head=self.alloc(16);self.wr(head,len(raw));self.wr(head+4,len(raw)-1);self.wr(head+8,1);self.wr(head+12,p);self.wr(dest,head);self.strings_live[head]=p
    def cstring(self,p):
        parts=[]
        for offset in range(0,131328,256):
            block=bytes(self.u.mem_read(p+offset,256));end=block.find(b'\0')
            if end>=0:return (b''.join(parts)+block[:end]).decode('utf-8')
            parts.append(block)
        raise AssertionError('unterminated native string fixture')
    def obj_text(self,obj):return self.cstring(self.rd(self.rd(obj)+12))
    def hook(self,u,pc,size,user):
        name=self.callbacks.get(pc)
        if name=='cpp_ctor':dest=self.r(0);text=self.cstring(self.r(1));self.ctor_at(dest,text);self.ret(dest);return
        if name=='cpp_dtor':
            obj=self.r(0);head=self.rd(obj)
            if head:
                count=self.rd(head+8)-1;self.wr(head+8,count)
                if count==0 and head in self.strings_live:self.live.pop(self.strings_live.pop(head));self.live.pop(head)
            self.wr(obj,0);self.ret(0);return
        if name=='register_path':self.registered.append(self.obj_text(self.r(1)));self.ret(1);return
        if name=='set_family':self.families.append(self.obj_text(self.r(1)));self.ret(0);return
        if name=='new_face':
            out=self.r(3);file=self.path(self.r(1));super().hook(u,pc,size,user);face=self.rd(out)
            if face:
                family,style=ImageFont.truetype(BytesIO(self.fs[file]),24).getname();names=[]
                for offset,text in ((0x14,family),(0x18,style)):
                    raw=text.encode()+b'\0';p=self.alloc(len(raw));self.u.mem_write(p,raw);self.wr(face+offset,p);names.append(p)
                self.face_names[face]=names;self.original_faces[face]=(names[0],self.rd(face+12))
            return
        if name=='destroy_face':
            for p in self.face_names.pop(self.r(1),[]):self.live.pop(p)
        super().hook(u,pc,size,user)

class BackendTests(unittest.TestCase):
    def test_native_backends_forward_four_paths_and_actual_family_query(self):
        for v in fw.VARIANTS:
            h=Backend(v);h.select_file(font=Path('C:/Windows/Fonts/times.ttf').read_bytes());d=h.descriptor(0)
            for backend in h.backends:
                h.registered.clear();h.families.clear();self.assertEqual(h.call(backend,d),0);self.assertEqual(h.registered,[f'D:\\Menu.ttf|DXR0{i}.TTF' for i in range(4)]);self.assertEqual(h.families,['DEXP_READ_0'])
                self.assertIn('D:\\Menu.ttf',h.loads)
            h.free_descriptor(d)

class Registration(Backend):
    """Real native registerFont; only C++ container/constructor boundaries fake."""
    def __init__(self,v):
        super().__init__(v);self.definitions=[];raw=fw.resource_file(v+'/BASE.RKW');self.wr(self.manager+0x40,self.empty)
        self.wr(self.vtable_manager+8,match(raw,v,0x602c9a50,16))
        for canon,name in ((0x601cedd4,'find_suffix'),(0x602d0f74,'font_definition'),(0x601cac00,'not_found'),(0x601ca8a4,'noop'),(0x602dd4cc,'noop'),(0x602dd484,'noop'),(0x602d102c,'noop')):self.callbacks[match(raw,v,canon,64)]=name
    def hook(self,u,pc,size,user):
        name=self.callbacks.get(pc)
        if name=='find_suffix':self.ret(self.obj_text(self.r(0)).find(self.obj_text(self.r(1)))&0xffffffff);return
        if name=='font_definition':
            sp=self.r(13);self.definitions.append({'path':self.obj_text(self.r(1)),'weight':self.r(3),'italic':self.rd(sp),'family':self.obj_text(self.rd(sp+8))});self.ret(self.r(0));return
        if name=='not_found':self.ret(0);return
        if name=='new_face':
            out=self.r(3);super().hook(u,pc,size,user)
            if self.rd(out):self.wr(self.rd(out)+8,1) # scalable font, as the real Paratype face
            return
        super().hook(u,pc,size,user)
if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(BackendTests))
    if result.wasSuccessful():(HERE/'backend-verification.json').write_text(json.dumps({'methods':result.testsRun,'native_backends':[hex(x) for x in (0x6015b9cc,0x60204638)],'native_family_query':True,'native_join':True,'registration_vtable_and_freetype_fixtures':True,'files':{v:fw.digest((HERE/(v+'.rkw')).read_bytes()) for v in fw.VARIANTS}},indent=2),encoding='utf-8')
    sys.exit(0 if result.wasSuccessful() else 1)
