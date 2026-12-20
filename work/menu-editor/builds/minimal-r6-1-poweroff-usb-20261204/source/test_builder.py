"""Boundary and corruption checks; no firmware writes."""
import copy
import struct
import unittest
from firmware import DEFAULT, Fat16, SOURCE, VOLUME, validate, frame_preset, patch_base

class LayoutTests(unittest.TestCase):
    def test_home_date_separator(self):
        from firmware import VARIANTS, BIAS, check_crc
        c=copy.deepcopy(DEFAULT);c['date_separator']='.'
        for directory in VARIANTS:
            original=(SOURCE/'firmware'/directory/'BASE.RKW').read_bytes()
            baseline=patch_base(original,directory,DEFAULT)
            result=patch_base(original,directory,validate(c))
            off=0x441cc+(0 if directory=='SYSTEM' else -28)
            self.assertEqual(result[off:off+15],b'%02d.%02d.%04d\0')
            self.assertEqual(result[off:off+14].decode()%(1,1,2026),'01.01.2026')
            self.assertEqual(result[off:off+14].decode()%(31,12,2026),'31.12.2026')
            # Confirm that both clock modes use the patched main-menu format.
            references=[]
            for site in range(off-0x300,off,4):
                word=struct.unpack_from('<I',original,site)[0]
                if word&0xfffff000!=0xe28f1000:continue
                value=word&255;rotation=((word>>8)&15)*2
                value=((value>>rotation)|(value<<(32-rotation)))&0xffffffff
                if site+8+value==off:references.append(site+BIAS)
            self.assertEqual(len(references),2)
            allowed={off+4,off+9,*range(len(result)-8,len(result))}
            self.assertTrue(all(i in allowed for i,(a,b) in enumerate(zip(baseline,result)) if a!=b))
            self.assertEqual(len(result),len(original))
            self.assertTrue(check_crc(result))
        old=copy.deepcopy(DEFAULT);del old['date_separator']
        self.assertEqual(validate(old),DEFAULT)
        for bad in ['/', '', None, 1, [], {}]:
            invalid=copy.deepcopy(DEFAULT);invalid['date_separator']=bad
            with self.assertRaises(ValueError):validate(invalid)

    def test_status_font_sizes(self):
        from firmware import VARIANTS, BIAS, check_crc
        c=copy.deepcopy(DEFAULT)
        sites=[('time_12',0x6004fd70,16),('date_12',0x6004fddc,32),
               ('time_24',0x6004fe1c,48),('date_24',0x6004fe88,144)]
        for key,_,size in sites:c['statusbar'][key]['font_size']=size
        for directory in VARIANTS:
            original=(SOURCE/'firmware'/directory/'BASE.RKW').read_bytes()
            baseline=patch_base(original,directory,DEFAULT)
            result=patch_base(original,directory,validate(c))
            shift=0 if directory=='SYSTEM' else -28
            allowed=set(range(len(result)-8,len(result)))
            for key,va,size in sites:
                off=va+shift-BIAS;allowed.update(range(off,off+4))
                self.assertEqual(struct.unpack_from('<I',result,off)[0],0xe3a01000|size)
            self.assertTrue(check_crc(result))
            self.assertTrue(all(i in allowed for i,(a,b) in enumerate(zip(baseline,result)) if a!=b))
        old=copy.deepcopy(DEFAULT)
        for key,_,_ in sites:del old['statusbar'][key]['font_size']
        self.assertEqual(validate(old),DEFAULT)
        for bad in [15,145,28.5,True]:
            invalid=copy.deepcopy(DEFAULT);invalid['statusbar']['time_24']['font_size']=bad
            with self.assertRaises(ValueError):validate(invalid)

    def test_presets(self):
        validate(DEFAULT);validate(frame_preset())
    def test_invalid_geometry(self):
        cases=[]
        c=frame_preset();c['rows'][0]['x']=200;cases.append(c)
        c=frame_preset();c['rows'][1]['focus_y']=110;cases.append(c)
        c=copy.deepcopy(DEFAULT);c['rows'][0]['x']=48.5;cases.append(c)
        c=copy.deepcopy(DEFAULT);c['dividers']['gap']=0;cases.append(c)
        c=copy.deepcopy(DEFAULT);c['header']['height']=100;cases.append(c)
        c=copy.deepcopy(DEFAULT);c['rows'][0]['action']=13;cases.append(c)
        c=copy.deepcopy(DEFAULT);c['version']=True;cases.append(c)
        for c in cases:
            with self.subTest(c=c),self.assertRaises(ValueError):validate(c)
    def test_config_not_mutated(self):
        c=copy.deepcopy(DEFAULT);out=validate(c);out['rows'][0]['x']=100
        self.assertEqual(c,DEFAULT)
    def test_wrong_original_rejected(self):
        with self.assertRaises(ValueError):patch_base(b'not original','SYSTEM',DEFAULT)
    def test_old_project_migrates(self):
        c=copy.deepcopy(DEFAULT);del c['focus']['offset_y']
        self.assertEqual(validate(c),DEFAULT)
    def test_old_status_migrates(self):
        c=copy.deepcopy(DEFAULT);del c['statusbar']
        self.assertEqual(validate(c),DEFAULT)
    def test_status_coordinates(self):
        from firmware import VARIANTS,check_crc
        c=copy.deepcopy(DEFAULT)
        for p in c['statusbar'].values():p.update(x=100,y=800)
        for directory in VARIANTS:
            original=(SOURCE/'firmware'/directory/'BASE.RKW').read_bytes()
            baseline=patch_base(original,directory,DEFAULT)
            result=patch_base(original,directory,validate(c))
            shift=0 if directory=='SYSTEM' else -28
            expected={0x441c8:100,0x441e8:100}
            instructions={0x43f30:800,0x43fdc:800,0x43f9c:100,0x43f98:800,
                          0x44048:100,0x44044:800,0x43f50:100,0x43f4c:800,
                          0x43ffc:100,0x43ff8:800}
            allowed=set(range(len(result)-8,len(result)))
            for off,value in {**expected,**instructions}.items():
                off+=shift;allowed.update(range(off,off+4))
                word=struct.unpack_from('<I',result,off)[0]
                if off-shift in instructions:
                    imm=word&255;rot=((word>>8)&15)*2
                    word=((imm>>rot)|(imm<<(32-rot)))&0xffffffff
                self.assertEqual(word,value)
            self.assertTrue(all(i in allowed for i,(a,b) in enumerate(zip(baseline,result)) if a!=b))
            self.assertTrue(check_crc(result))
    def test_status_bad_coordinates(self):
        for value in [257,-1,1024,2.5]:
            c=copy.deepcopy(DEFAULT);c['statusbar']['battery']['y']=value
            with self.assertRaises(ValueError):validate(c)
    def test_y_offset_bounds(self):
        c=frame_preset();c['focus']['offset_y']=-101
        with self.assertRaises(ValueError):validate(c)
    def test_y_offset_changes_selection_only(self):
        from firmware import VARIANTS,check_crc
        c=frame_preset();c['focus']['offset_y']=-10
        for directory,(table,_,_) in VARIANTS.items():
            original=(SOURCE/'firmware'/directory/'BASE.RKW').read_bytes()
            result=patch_base(original,directory,validate(c))
            self.assertEqual(struct.unpack_from('<5h',result,table+128),(90,206,322,437,552))
            self.assertEqual([struct.unpack_from('<H',result,table+i*16+6)[0] for i in range(5)],[108,224,340,455,570])
            self.assertTrue(check_crc(result))


class MenuContentTests(unittest.TestCase):
    def test_five_item_migration(self):
        from firmware import FIVE_DEFAULT
        old=copy.deepcopy(FIVE_DEFAULT);old['rows'][4]['label']='Настройки';old['rows'][4]['selected_font_size']=64
        c=validate(old)
        self.assertEqual(len(c['rows']),8)
        self.assertEqual(c['rows'][7],old['rows'][4])
        self.assertEqual([r['enabled'] for r in c['rows']],[True,True,True,True,False,False,False,True])
    def test_eight_long_labels_rejected(self):
        c=copy.deepcopy(DEFAULT)
        for r in c['rows']:r['label']='Я'*32;r['selected_font_size']=48
        with self.assertRaises(ValueError):validate(c)

    def test_legacy_rows(self):
        c=copy.deepcopy(DEFAULT)
        for row in c['rows']:
            del row['label'];del row['enabled']
        self.assertEqual(validate(c),DEFAULT)
    def test_invalid_names_and_empty_menu(self):
        for label in ['', ' ', ' Книги', 'A'*33, 'Книги\n', '😀']:
            c=copy.deepcopy(DEFAULT);c['rows'][0]['label']=label
            with self.assertRaises(ValueError):validate(c)
        c=copy.deepcopy(DEFAULT)
        for row in c['rows']:row['enabled']=False
        with self.assertRaises(ValueError):validate(c)
    def test_every_enabled_subset(self):
        from firmware import VARIANTS
        from unittest.mock import patch
        # CRC is covered with real checks below; this matrix covers all 255 subsets.
        # A recording mock retains 510 multi-megabyte CRC arguments.
        with patch('firmware.check_crc',new=lambda _:True),patch('firmware.crc',new=lambda _:0):
            for directory,(table,count,_) in VARIANTS.items():
                original=(SOURCE/'firmware'/directory/'BASE.RKW').read_bytes()
                for mask in range(1,256):
                    c=copy.deepcopy(DEFAULT)
                    for i,row in enumerate(c['rows']):row['enabled']=bool(mask&(1<<i))
                    result=patch_base(original,directory,validate(c))
                    indices=[i for i in range(8) if mask&(1<<i)]
                    self.assertEqual(result[count],len(indices))
                    self.assertEqual([struct.unpack_from('<I',result,table+j*16+12)[0] for j in range(len(indices))],[[0,1,10,3,2,13,14,5][i] for i in indices])
                    self.assertEqual([struct.unpack_from('<h',result,table+128+j*2)[0] for j in range(len(indices))],[c['rows'][i]['focus_y'] for i in indices])
    def test_private_labels_and_crc(self):
        from firmware import VARIANTS,BIAS,check_crc
        c=copy.deepcopy(DEFAULT)
        for i,row in enumerate(c['rows']):row['label']='Я'*29+str(i)
        for directory,(table,_,_) in VARIANTS.items():
            original=(SOURCE/'firmware'/directory/'BASE.RKW').read_bytes()
            result=patch_base(original,directory,validate(c));shift=0 if directory=='SYSTEM' else -28
            for i,row in enumerate(c['rows']):
                ptr=struct.unpack_from('<I',result,table+i*16+8)[0]
                raw=row['label'].encode('utf-16le')+b'\0\0'
                self.assertEqual(result[ptr-BIAS:ptr-BIAS+len(raw)],raw)
                self.assertTrue(0x600501e8+shift<=ptr<0x60050424+shift)
            self.assertEqual(struct.unpack_from('<I',result,0x600501e4+shift-BIAS)[0],0xea00008e)
            self.assertEqual(struct.unpack_from('<I',result,0x6004ff00+shift-BIAS)[0],0xea00000c)
            self.assertTrue(check_crc(result))


class TypographyTests(unittest.TestCase):
    def test_old_settings(self):
        c=copy.deepcopy(DEFAULT);del c['text']
        for r in c['rows']:del r['font_size']
        self.assertEqual(validate(c),DEFAULT)
    def test_boundaries(self):
        for key,value in [('width',257),('width',712),('spacing',-1),('spacing',129)]:
            c=copy.deepcopy(DEFAULT);c['text'][key]=value
            with self.assertRaises(ValueError):validate(c)
        for size in [0,31,145,True,64.5]:
            c=copy.deepcopy(DEFAULT);c['rows'][0]['font_size']=size
            with self.assertRaises(ValueError):validate(c)
    def test_mixed_sizes_with_private_names(self):
        from firmware import VARIANTS,BIAS,check_crc
        c=copy.deepcopy(DEFAULT);c['text']={'width':600,'spacing':4}
        for r,size in zip(c['rows'],[32,64,80,96,144]):r['font_size']=size
        c['rows'][0]['label']='Недавние';c['rows'][1]['enabled']=False
        for directory,(table,_,_) in VARIANTS.items():
            original=(SOURCE/'firmware'/directory/'BASE.RKW').read_bytes()
            result=patch_base(original,directory,validate(c));shift=0 if directory=='SYSTEM' else -28
            self.assertEqual([struct.unpack_from('<I',result,table+i*16)[0] for i in range(7)],[32,80,96,144,32,32,32])
            for va in [0x6004ff2c,0x6004ff44]:self.assertEqual(result[va+shift-BIAS:va+shift-BIAS+4],bytes.fromhex('001096e5'))
            word=struct.unpack_from('<I',result,0x6004ff54+shift-BIAS)[0]
            imm=word&255;rot=((word>>8)&15)*2
            self.assertEqual(((imm>>rot)|(imm<<(32-rot)))&0xffffffff,600)
            self.assertEqual(struct.unpack_from('<I',result,0x6004ff3c+shift-BIAS)[0],0xe3a03004)
            self.assertTrue(check_crc(result))


class SelectedSizeTests(unittest.TestCase):
    def test_legacy_and_invalid(self):
        c=copy.deepcopy(DEFAULT)
        for r in c['rows']:del r['selected_font_size']
        self.assertEqual(validate(c),DEFAULT)
        for size in [-1,1,31,145,48.5,True]:
            c=copy.deepcopy(DEFAULT);c['rows'][0]['selected_font_size']=size
            with self.assertRaises(ValueError):validate(c)
    def test_selection_machine_code(self):
        from firmware import VARIANTS,BIAS,check_crc
        # Execute actual emitted ARM instructions in a bounded instruction interpreter.
        def execute(code,packed,index,selected):
            regs=[0x12340000+i for i in range(16)]
            regs[4]=index;regs[5]=0x1000;regs[6]=0x2000;initial=regs.copy();z=False
            for w in struct.unpack('<7I',code):
                cond=w>>28
                if cond==0 and not z or cond==1 and z:continue
                if w==0xe12fff1e:break
                rd=(w>>12)&15;rn=(w>>16)&15
                if w&0x0ff000f0==0x01d000b0:
                    off=((w>>4)&0xf0)|(w&15)
                    self.assertEqual(regs[rn]+off,0x1028);regs[rd]=selected+1
                elif w&0x0ff00000==0x05900000:
                    self.assertEqual(regs[rn]+(w&4095),0x2000);regs[rd]=packed
                else:
                    op=(w>>21)&15
                    if w&(1<<25):operand=w&255
                    else:
                        operand=regs[w&15];shift=(w>>7)&31
                        if ((w>>5)&3)==1:operand>>=shift
                    if op==2:regs[rd]=(regs[rn]-operand)&0xffffffff
                    elif op==10:z=regs[rn]==operand
                    elif op==13:regs[rd]=operand
                    elif op==0:regs[rd]=regs[rn]&operand
                    else:self.fail('Unexpected opcode')
            for i in [0,2,3,4,5,6,7,8,9,10,11,13,14]:self.assertEqual(regs[i],initial[i])
            return regs[1]
        for renamed in [False,True]:
            c=copy.deepcopy(DEFAULT);c['rows'][1]['enabled']=False
            for i,r in enumerate(c['rows']):
                r['font_size']=32+i*4;r['selected_font_size']=48+i*8
                if renamed:r['label']='Я'*19+str(i)
            active=[r for r in c['rows'] if r['enabled']]
            for directory,(table,_,_) in VARIANTS.items():
                original=(SOURCE/'firmware'/directory/'BASE.RKW').read_bytes()
                result=patch_base(original,directory,validate(c));shift=0 if directory=='SYSTEM' else -28
                helper=0x600503a0+shift;code=result[helper-BIAS:helper-BIAS+28]
                for call in [0x6004ff2c+shift,0x6004ff44+shift]:
                    word=struct.unpack_from('<I',result,call-BIAS)[0]
                    self.assertEqual(word>>24,0xeb)
                    self.assertEqual(call+8+((word&0xffffff)<<2),helper)
                for chosen in range(len(active)):
                    for i,row in enumerate(active):
                        packed=struct.unpack_from('<I',result,table+i*16)[0]
                        self.assertEqual(execute(code,packed,i,chosen),row['selected_font_size'] if i==chosen else row['font_size'])
                if renamed:
                    ptr=struct.unpack_from('<I',result,table+(len(active)-1)*16+8)[0]
                    self.assertLessEqual(ptr+42,helper)
                self.assertTrue(check_crc(result))

class FatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.volume=Fat16((SOURCE/'Dexp_S31_xcd_v21.06.02.img').read_bytes()[VOLUME:-32])
    def test_cycle_rejected(self):
        v=self.volume;entry=next(iter(v.files().values()));c=entry[1][0];old=v.next(c)
        try:
            struct.pack_into('<H',v.data,v.fo+c*2,c)
            with self.assertRaises(ValueError):v.chain(c)
        finally:struct.pack_into('<H',v.data,v.fo+c*2,old)
    def test_bad_cluster_rejected(self):
        for c in [0,1,0xfff7,self.volume.limit]:
            with self.subTest(cluster=c),self.assertRaises(ValueError):self.volume.chain(c)
    def test_oversized_read_rejected(self):
        with self.assertRaises(ValueError):self.volume.read([],1)

if __name__=='__main__':unittest.main()
