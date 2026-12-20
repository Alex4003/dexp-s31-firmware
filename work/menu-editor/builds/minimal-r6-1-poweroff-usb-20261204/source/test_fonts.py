"""Independent font routing, legacy migration and FAT creation checks."""
import base64
import copy
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch
import firmware as fw
import fonts_firmware as fonts
import graphics_firmware as gfx
from test_graphics_api import request

def font_file(name='pressstart.ttf'):
    raw=(fw.ROOT/'work/flipper-reader-concept'/name).read_bytes()
    return {'name':name,'data':base64.b64encode(raw).decode()}

def tiny_volume():
    data=bytearray(512*3+32*32+4096*32)
    struct.pack_into('<H',data,11,512);data[13]=8;struct.pack_into('<H',data,14,1)
    data[16]=2;struct.pack_into('<H',data,17,32);struct.pack_into('<H',data,22,1);data[510:512]=b'\x55\xaa'
    v=fw.Fat16(data);entry=bytearray(32);entry[:11]=b'FONT       ';entry[11]=0x10;struct.pack_into('<H',entry,26,2)
    v.data[v.ro:v.ro+32]=entry;struct.pack_into('<H',v.data,v.fo+4,0xffff)
    return v

class FontTests(unittest.TestCase):
    def test_legacy_and_stock_defaults(self):
        old=copy.deepcopy(fw.DEFAULT);del old['fonts']
        self.assertEqual(fw.validate(old),fw.DEFAULT)
        old['text']['font']=font_file();c=fw.validate(old)
        self.assertIsNone(c['text']['font']);self.assertEqual(c['fonts']['system'],old['text']['font'])
        self.assertEqual(c['fonts']['reading']['VERDANA.TTF'],old['text']['font'])
        self.assertEqual(fw.validate(c),c)

    def test_every_reading_slot_and_rejection(self):
        c=copy.deepcopy(fw.DEFAULT);font=font_file()
        c['fonts']['reading']={slot:font for slot in fonts.READING_SLOTS}
        self.assertEqual(len(fw.validate(c)['fonts']['reading']),27)
        for bad in ({'system':None,'reading':{'../BASE.RKW':font}}, {'system':None,'reading':{'ARIAL.TTF':None}}, {'system':font,'reading':{},'extra':0}):
            c['fonts']=bad
            with self.assertRaises(ValueError):fw.validate(c)
        with self.assertRaises(ValueError):fw.decode_font(font_file('rubikpixels.ttf'))
        with patch.object(fonts,'MAX_TOTAL_BYTES',1):
            with self.assertRaises(ValueError):fonts.validate({'system':font,'reading':{}},fw.decode_font)

    def test_ui_path_bytes_both_variants_and_crc(self):
        c=copy.deepcopy(fw.DEFAULT);c['fonts']['system']=font_file();c=fw.validate(c)
        for variant in fw.VARIANTS:
            original=(fw.SOURCE/'firmware'/variant/'BASE.RKW').read_bytes();off=fonts.table_offset(original)+96
            baseline=fw.patch_base(original,variant,fw.DEFAULT);out=fw.patch_base(original,variant,c)
            self.assertEqual(out[off:off+32],fonts.UI_PATH.ljust(32,b'\0'));self.assertTrue(fw.check_crc(out))
            self.assertEqual(out[:off],baseline[:off]);self.assertEqual(out[off+32:-8],baseline[off+32:-8])
        self.assertEqual(fonts.table_offset((fw.SOURCE/'firmware/SYSTEM00/BASE.RKW').read_bytes())-fonts.table_offset((fw.SOURCE/'firmware/SYSTEM/BASE.RKW').read_bytes()),0x400)

    def test_reading_verdana_preserves_stock_ui_and_raster(self):
        c=copy.deepcopy(fw.DEFAULT);c['fonts']['reading']['VERDANA.TTF']=font_file();c=fw.validate(c)
        stock=b'stock-ui';payloads=fonts.payloads(c,stock,fw.decode_font)
        self.assertEqual(payloads[fonts.UI_SLOT],stock)
        self.assertEqual(payloads['FONT/VERDANA.TTF'],fw.decode_font(c['fonts']['reading']['VERDANA.TTF']))
        self.assertEqual(gfx.text_font(c,24).getname(),gfx.text_font(fw.DEFAULT,24).getname())
        c['fonts']['system']=font_file()
        self.assertEqual(set(fonts.payloads(c,stock,fw.decode_font)),{fonts.UI_SLOT,'FONT/VERDANA.TTF'})
        c['fonts']['reading'].clear();self.assertEqual(set(fonts.payloads(c,stock,fw.decode_font)),{fonts.UI_SLOT})

    def test_http_catalog_normalize_and_invalid_save(self):
        info=json.loads(request('/api/info').wfile.getvalue())
        self.assertEqual(info['fonts_version'],1);self.assertEqual(len(info['font_slots']),27)
        self.assertIn(b'function fontsInit',request('/fonts.js').wfile.getvalue())
        c=copy.deepcopy(fw.DEFAULT);c['text']['font']=font_file()
        normalized=request('/api/normalize',c);self.assertEqual(normalized.response,200)
        self.assertIsNotNone(json.loads(normalized.wfile.getvalue())['config']['fonts']['system'])
        c['fonts']['reading']['WRONG.TTF']=font_file();self.assertEqual(request('/api/save',c).response,400)

    def test_add_font_extend_shrink_no_directory_corruption(self):
        v=tiny_volume();before=bytes(v.data);v.add_ui_font(b'A'*9000)
        entries=v.files();self.assertEqual(set(entries),{fonts.UI_SLOT})
        self.assertEqual(v.read(entries[fonts.UI_SLOT][1],9000),b'A'*9000)
        for value in (b'B'*17000,b'C'*100):
            v.write(v.files()[fonts.UI_SLOT],value,allow_shrink=True)
            entry=v.files()[fonts.UI_SLOT];self.assertEqual(v.read(entry[1],entry[2]),value)
        self.assertEqual(v.data[v.ro:v.do],before[v.ro:v.do])
        self.assertEqual(v.chain(2),[2])
        with self.assertRaises(ValueError):v.add_ui_font(b'again')

    def test_full_font_directory_is_rejected(self):
        v=tiny_volume()
        for pos in v.directory_positions('FONT'):v.data[pos:pos+32]=b'X'*32
        with patch.object(v,'files',return_value={}):
            with self.assertRaises(ValueError):v.add_ui_font(b'new')

if __name__=='__main__':unittest.main()
