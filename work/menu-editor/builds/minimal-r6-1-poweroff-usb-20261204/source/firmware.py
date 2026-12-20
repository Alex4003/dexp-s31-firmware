"""DEXP S3.1 menu-only builder. No device access; originals are read-only."""
from pathlib import Path
import base64
import binascii
import copy
import hashlib
import json
import re
import struct
from functools import lru_cache
from PIL import Image, ImageDraw
import graphics_firmware as graphics
import native_screens as native
import fonts_firmware as fonts

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'FW_L31&amp;amp;S31_xcd_v21.06.02'
BIAS = 0x6000BE54
MAX_FONT_BYTES = 2 * 1024 * 1024
MAX_PROJECT_BYTES = 4 * ((fonts.MAX_TOTAL_BYTES + graphics.MAX_ASSETS_BYTES + 2) // 3) + 524288
FONT_SLOT = 'FONT/VERDANA.TTF'
VOLUME = 148348
VARIANTS = {
    'SYSTEM': (0x34D7AC, 0x43B0C, '951ab3cd255ca6054f6ca1c87ce61cbe9c8372837848030c6f86ff351d7c2a0d'),
    'SYSTEM00': (0x34DA00, 0x43AF0, '8f9b6092372fd234766241c5cbcdc4ee95b6bc4286ff8fde5f53ca965df05a8a'),
}
BMP_HASH = 'cecf7ebb7fe1c0fa707cd93c39b1da1eb4d98da050c3991b0d82c6d9b3ced29c'
BASELINE_HASH = '02fefbdcc61485fed36a15901e8ded5ca85bfc745dd583de350fe8648138bb70'
LEGACY_LABELS = ['История', 'Книги', 'Поиск книг', 'Файлы', 'Опции']
LABELS = ['История', 'Книги', 'Поиск книг', 'Файлы', 'Фото', 'Игры', 'Календарь', 'Опции']
DEFAULT = {
    'version': 1,
    'theme': None,
    'customization': False,
    'deferred_customization': False,
    'external_refresh': False,
    'usb_transfer_text': False,
    'date_separator': '-',
    'arm_clock_mhz': 0,
    'native_layout_version': 2,
    'options_layout': {},
    'graphics': copy.deepcopy(graphics.EMPTY),
    'fonts': copy.deepcopy(fonts.EMPTY),
    'text': {'width':400, 'spacing':0, 'contrast':'normal', 'font':None},
    'statusbar': {'time_12': {'x':565,'y':28}, 'time_24': {'x':591,'y':28},
                  'date_12': {'x':400,'y':28}, 'date_24': {'x':420,'y':28}, 'battery': {'x':716,'y':30}},
    'rows': [dict(label=label, enabled=True, font_size=32, selected_font_size=0, x=48, y=y, focus_y=f, divider_y=d) for label, y, f, d in
             zip(LEGACY_LABELS, [108,224,340,455,570], [176,291,406,521,637], [184,299,414,529,644])],
    'focus': {'mode': 'underline', 'offset_x': 0, 'offset_y': 0, 'width': 280, 'height': 6, 'border': 2},
    'dividers': {'enabled': True, 'x': 32, 'end': 726, 'dot': 2, 'gap': 2},
    'header': {'x': 16, 'y': 8, 'width': 368, 'height': 54},
}

for _name, _pos in DEFAULT['statusbar'].items():
    if _name != 'battery': _pos.update(font_size=28,width=200)

FIVE_DEFAULT=copy.deepcopy(DEFAULT)
DEFAULT['rows']=[dict(label=label,enabled=True,font_size=32,selected_font_size=0,x=48,y=y,focus_y=f,divider_y=d)
                 for label,y,f,d in zip(LABELS,[108,224,340,455,570,685,800,915],
                                       [176,291,406,521,637,752,867,982],[184,299,414,529,644,759,874,989])]

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()

@lru_cache(maxsize=4)
def resource_file(path):
    raw=(SOURCE/'Dexp_S31_xcd_v21.06.02.img').read_bytes()
    volume=Fat16(memoryview(raw)[VOLUME:-32]);entry=volume.files()[path]
    return volume.read(entry[1],entry[2])

def crc_table():
    out=[]
    for n in range(256):
        v=n << 24
        for _ in range(8):
            v=((v << 1) ^ (0x04C10DB7 if v & 0x80000000 else 0)) & 0xffffffff
        out.append(v)
    return out

CRC_TABLE=crc_table()

def crc(data):
    value=0
    for b in data:
        value=((value << 8) & 0xffffffff) ^ CRC_TABLE[(value >> 24) ^ b]
    return value

def check_crc(data):
    return all(crc(data[a:b]) == struct.unpack_from('<I', data, p)[0]
               for a,b,p in [(0,124,124),(0x41ac,len(data)-8,len(data)-8),(0,len(data)-4,len(data)-4)])

def frame_preset():
    c=copy.deepcopy(DEFAULT)
    c['focus']={'mode':'frame','offset_x':-16,'offset_y':0,'width':680,'height':68,'border':3}
    for r in c['rows']:
        r['focus_y']=r['y']-8
    return c

def decode_font(font):
    require(isinstance(font,dict) and set(font)=={'name','data'}, 'Неверные данные шрифта')
    name,encoded=font['name'],font['data']
    require(isinstance(name,str) and 1<=len(name)<=180 and name.lower().endswith('.ttf'), 'Выберите файл .ttf')
    require(isinstance(encoded,str) and len(encoded)<=4*((MAX_FONT_BYTES+2)//3), 'Шрифт больше 2 МиБ')
    try:
        raw=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error):
        raise ValueError('Не удалось прочитать данные шрифта') from None
    require(12<=len(raw)<=MAX_FONT_BYTES and raw[:4]==b'\x00\x01\x00\x00', 'Нужен обычный TrueType (.ttf) до 2 МиБ')
    count=struct.unpack_from('>H',raw,4)[0]
    directory_end=12+16*count
    require(0<count<=256 and directory_end<=len(raw), 'Повреждена таблица шрифта')
    tags=set()
    for tag,_,offset,size in struct.iter_unpack('>4sIII',raw[12:directory_end]):
        require(tag not in tags and offset>=directory_end and offset+size<=len(raw), 'Повреждена таблица шрифта')
        tags.add(tag)
    required={b'head',b'hhea',b'hmtx',b'maxp',b'cmap',b'loca',b'glyf',b'name',b'post'}
    require(required<=tags and b'fvar' not in tags, 'Нужен статический TrueType с контурами glyf')
    return raw


def validate(config):
    require(isinstance(config,dict) and type(config.get('version')) is int and config.get('version') == 1, 'Неизвестная версия проекта')
    c=copy.deepcopy(config)
    c.setdefault('theme',None)
    c.setdefault('date_separator','-')
    c.setdefault('arm_clock_mhz',0)
    require(type(c['arm_clock_mhz']) is int and c['arm_clock_mhz'] in (0,550),'Частота ARM: 0 (штатная) или 550 МГц')
    require(c['date_separator'] in ('-','.'),'Разделитель даты: дефис или точка')
    require(c['theme'] in (None,'minimal'),'Неизвестная общая тема')
    c.setdefault('customization',False)
    require(type(c['customization']) is bool and (not c['customization'] or c['theme']=='minimal'),'Настройки устройства требуют минимальную тему')
    for flag in ('deferred_customization','external_refresh','usb_transfer_text'):
        c.setdefault(flag,False)
        require(type(c[flag]) is bool and (not c[flag] or c['theme']=='minimal'),'Неверный режим '+flag)
    require(not c['deferred_customization'] or c['customization'],'Отложенный запуск требует модуля настроек')
    c.setdefault('options_layout', {})
    c.setdefault('graphics', copy.deepcopy(graphics.EMPTY))
    graphics.validate_graphics(c['graphics'])
    legacy_layout=c.get('native_layout_version',1)==1
    c.setdefault('native_layout_version',2)
    require(c['native_layout_version'] in (1,2),'Неизвестная версия разметки экранов')
    c['options_layout']=native.validate_layout(c['options_layout'],{a['id'] for a in c['graphics']['assets']},legacy_layout)
    c['native_layout_version']=2
    c.setdefault('statusbar',copy.deepcopy(DEFAULT['statusbar']))
    c.setdefault('text',copy.deepcopy(DEFAULT['text']))
    if isinstance(c['text'],dict):c['text'].setdefault('contrast','normal')
    if isinstance(c['text'],dict):c['text'].setdefault('font',None)
    fonts.migrate(c)
    fonts.validate(c['fonts'],decode_font)
    require(set(c)==set(DEFAULT), 'Неверные поля проекта')
    # Read projects saved before the global Y offset was introduced.
    if isinstance(c.get('focus'),dict):c['focus'].setdefault('offset_y',0)
    def number(obj,key,lo,hi):
        v=obj.get(key)
        require(type(v) is int and lo<=v<=hi, f'{key}: требуется целое число от {lo} до {hi}')
        return v
    require(type(c['rows']) is list and len(c['rows']) in (5,8), 'Требуется восемь пунктов меню')
    if len(c['rows'])==5:
        old=c['rows'];c['rows']=copy.deepcopy(DEFAULT['rows'])
        for i in [4,5,6]:c['rows'][i]['enabled']=False
        for i,source in enumerate([0,1,2,3,7]):c['rows'][source]=old[i]
    for i,r in enumerate(c['rows']):
        require(isinstance(r,dict), 'Неверные поля пункта')
        r.setdefault('label',LABELS[i]);r.setdefault('enabled',True)
        r.setdefault('font_size',32)
        r.setdefault('selected_font_size',0)
        require(isinstance(r,dict) and set(r)==set(DEFAULT['rows'][0]), 'Неверные поля пункта')
        require(type(r['enabled']) is bool, 'enabled пункта должно быть true/false')
        label=r['label']
        require(isinstance(label,str) and 1<=len(label)<=32 and label.strip()==label, 'Название: 1–32 символа, без пробелов по краям')
        require(all(32<=ord(ch)<=126 or '\u0410'<=ch<='\u044f' or ch in 'Ёё' for ch in label), 'Название: русские и латинские буквы, цифры и обычные знаки')
        number(r,'x',48,358);number(r,'y',72,960);number(r,'focus_y',70,1018);number(r,'divider_y',72,1020)
        number(r,'font_size',32,144)
        number(r,'selected_font_size',0,144)
        require(r['selected_font_size']==0 or r['selected_font_size']>=32,'Размер при выделении: 0 (как обычный) или 32–144')
    active=[r for r in c['rows'] if r['enabled']]
    require(active, 'Оставьте включённым хотя бы один пункт')
    if c['theme']=='minimal':
        require(all(r['font_size']<=48 and r['selected_font_size']<=48 for r in active),'Общая тема: размеры списка должны быть не больше 48, чтобы строки не перекрывались')
    renamed=any(r['enabled'] and r['label']!=label for r,label in zip(c['rows'],LABELS))
    dynamic=any(r['selected_font_size'] not in (0,r['font_size']) for r in active)
    if renamed:
        budget=(380 if dynamic else 512)-(260 if c['text'].get('contrast')=='enhanced' else 0)
        require(sum(len(r['label'].encode('utf-16le'))+2 for r in active)<=budget,
                'Суммарная длина названий слишком велика: сократите подписи')
    t=c['text']
    require(isinstance(t,dict) and set(t)==set(DEFAULT['text']), 'Неверные поля текста')
    require(t['contrast'] in ['normal','enhanced'],'Неизвестный контраст текста')
    if t['font'] is not None:decode_font(t['font'])
    number(t,'width',64,708);number(t,'spacing',0,128)
    arm_immediate(t['width'])
    for r in active:require(r['x']+t['width']<=758,'Область текста выходит за правый край')
    for name in ['focus','header','dividers']:
        require(isinstance(c[name],dict) and set(c[name])==set(DEFAULT[name]), 'Неверные поля '+name)
    f=c['focus'];require(f['mode'] in ['underline','frame'], 'Неизвестный тип выделения')
    number(f,'offset_x',-48,64);number(f,'offset_y',-128,128);number(f,'width',16,726);number(f,'height',1,100);number(f,'border',1,8)
    if f['mode']=='frame': require(2*f['border']<min(f['width'],f['height']), 'Рамка слишком толстая')
    for r in c['rows']:
        require(0<=r['x']+f['offset_x'] and r['x']+f['offset_x']+f['width']<=758, 'Выделение выходит за правый край')
        require(0<=r['focus_y']+f['offset_y'] and r['focus_y']+f['offset_y']+f['height']<=1024, 'Выделение выходит за верхний или нижний край')
    for a,b in zip(active,active[1:]):
        require(a['y']+40<=b['y'], 'Между надписями должно быть не менее 40 пикселей')
        require(a['focus_y']+f['height']<=b['focus_y'], 'Области выделения пересекаются')
        require(a['divider_y']<b['divider_y'], 'Разделители должны идти сверху вниз')
    h=c['header'];number(h,'x',0,100);number(h,'y',0,30);number(h,'width',280,400);number(h,'height',32,70)
    require(h['y']+h['height']<=72, 'Плашка заголовка заходит в меню')
    d=c['dividers'];require(type(d['enabled']) is bool,'enabled должно быть true/false')
    number(d,'x',0,740);number(d,'end',1,758);number(d,'dot',1,4);number(d,'gap',1,12)
    require(d['x']<d['end'] and (d['end']-d['x'])>=d['dot'], 'Неверная длина разделителя')
    status=c['statusbar']
    require(isinstance(status,dict) and set(status)==set(DEFAULT['statusbar']), 'Неверные поля строки состояния')
    for name,pos in status.items():
        if isinstance(pos,dict) and name!='battery':
            pos.setdefault('font_size',28)
            pos.setdefault('width',200)
        require(isinstance(pos,dict) and set(pos)==set(DEFAULT['statusbar'][name]), 'Неверные координаты '+name)
        if name!='battery':
            number(pos,'font_size',16,144)
            arm_immediate(number(pos,'width',16,758))
        number(pos,'x',0,726 if name=='battery' else 730)
        number(pos,'y',0,1008 if name=='battery' else 996)
        for axis in ['x','y']:
            if axis=='x' and name.startswith('time'):continue
            arm_immediate(pos[axis])
    # All adapters share one unreachable code cave. Reject conflicting projects
    # before saving or starting an expensive IMG build.
    used=260 if t['contrast']=='enhanced' else 0
    if renamed:
        used+=((60+sum(len(r['label'].encode('utf-16le'))+2 for r in active)+3)//4)*4
    limit=440 if dynamic else 468 if graphics.has_overlay(c) else 572
    require(used<=limit,'Не хватает резерва для совместных правок. Сократите названия, число изменённых надписей «Опций» или отключите усиленный контраст.')
    return c


def arm_immediate(value):
    for rotation in range(16):
        n=2*rotation
        candidate=((value << n) | (value >> (32-n if n else 32))) & 0xffffffff
        if candidate<=255:return (rotation<<8)|candidate
    raise ValueError('Координата '+str(value)+': выше 255 используйте значения, кратные 4')


def background(c):
    im=Image.new('L',(758,1024),255);d=ImageDraw.Draw(im);h=c['header']
    d.rectangle((h['x'],h['y'],h['x']+h['width']-1,h['y']+h['height']-1),fill=0)
    s=c['dividers']
    if s['enabled']:
        for r in c['rows']:
            if not r['enabled']:continue
            for x in range(s['x'],s['end'],s['dot']+s['gap']):
                d.rectangle((x,r['divider_y'],min(x+s['dot'],s['end'])-1,r['divider_y']+s['dot']-1),fill=0)
    return im

def focus_image(c):
    f=c['focus']; im=Image.new('L',(f['width'],f['height']),0 if f['mode']=='underline' else 127)
    if f['mode']=='frame': ImageDraw.Draw(im).rectangle((0,0,im.width-1,im.height-1),outline=0,width=f['border'])
    return im

def bitmap_record(data, index):
    size,off=struct.unpack_from('<II',data,0x800+index*8)
    require(0x1d00<=off and size>=14 and off+size<=len(data)-8,'Ресурс за границей контейнера')
    w,h,bpp,fmt=struct.unpack_from('<4H',data,off)
    require(bpp==8 and fmt==4 and size==14+w*h,'Неподдерживаемая графика')
    return off,size

def patch_bitmap(original,c):
    require(digest(original)==BMP_HASH,'Исходная графика изменена')
    data=bytearray(original);off,size=bitmap_record(data,0x1f8)
    data[off+14:off+size]=background(c).tobytes()
    off,size=bitmap_record(data,0x1fd);im=focus_image(c)
    # Keep the original record byte-for-byte for the baseline preset.
    if im.size==(280,6) and c['focus']['mode']=='underline':
        require(original[off+14:off+size]==im.tobytes(),'Неожиданный исходный маркер')
    else:
        record=struct.pack('<4H',im.width,im.height,8,4)+original[off+8:off+14]+im.tobytes()
        new_off=len(data)-8
        require(data[-8:]==bytes.fromhex('28000000524b5253'),'Неизвестный конец RKR')
        data[new_off:new_off]=record
        struct.pack_into('<II',data,0x800+0x1fd*8,len(record),new_off)
        struct.pack_into('<I',data,0x14,len(data)-8)
        struct.pack_into('<I',data,0x44,len(data)-0x1d00-8)
    require(struct.unpack_from('<I',data,0x14)[0]==len(data)-8,'Неверная длина RKR')
    require(struct.unpack_from('<I',data,0x44)[0]==len(data)-0x1d00-8,'Неверная длина данных RKR')
    require(data[-8:]==original[-8:],'Конечный маркер RKR изменён')
    for i in range(672):
        o,n=bitmap_record(data,i)
        if i not in [0x1f8,0x1fd]:
            oo,nn=bitmap_record(original,i)
            require(data[o:o+n]==original[oo:oo+nn],f'Изменён посторонний ресурс {i:x}')
    base=bytes(data)
    del data,original
    base=graphics.patch_graphics_bitmap(base, c)
    if c.get('theme'):
        from minimal_theme import patch_bitmap as apply_theme
        base=apply_theme(base,c)
    return base

def patch_base(original,directory,c):
    table,count,sha=VARIANTS[directory]
    require(digest(original)==sha and check_crc(original),'Неожиданный BASE.RKW '+directory)
    data=bytearray(original)
    def edit(off,before,after):
        require(data[off:off+len(before)]==before and len(before)==len(after),'Несовпадение патча '+hex(off))
        data[off:off+len(after)]=after
    active=[(source,row) for source,row in enumerate(c['rows']) if row['enabled']]
    dynamic_size=any(row['selected_font_size'] not in (0,row['font_size']) for _,row in active)
    custom_size=dynamic_size or any(row['font_size']!=32 for _,row in active)
    for i,(source,row) in enumerate(active):
        r=bytearray(original[table+source*16:table+(source+1)*16])
        struct.pack_into('<HH',r,4,row['x']-48,row['y'])
        if custom_size:
            size=row['font_size']
            if dynamic_size:size|=(row['selected_font_size'] or row['font_size'])<<16
            struct.pack_into('<I',r,0,size)
        data[table+i*16:table+(i+1)*16]=r
        struct.pack_into('<h',data,table+128+i*2,row['focus_y']+c['focus']['offset_y'])
    edit(count,bytes.fromhex('0820a0e3'),struct.pack('<I',0xe3a02000|len(active)))
    shift=0 if directory=='SYSTEM' else -28
    if custom_size:
        for va in [0x6004ff2c,0x6004ff44]:
            edit(va+shift-BIAS,bytes.fromhex('2010a0e3'),bytes.fromhex('001096e5'))
    edit(0x6004ff54+shift-BIAS,bytes.fromhex('193ea0e3'),struct.pack('<I',0xe3a03000|arm_immediate(c['text']['width'])))
    edit(0x6004ff3c+shift-BIAS,bytes.fromhex('0030a0e3'),struct.pack('<I',0xe3a03000|c['text']['spacing']))
    edit(0x6004ff58+shift-BIAS,bytes.fromhex('5f1080e2'),bytes.fromhex('301080e2'))
    edit(0x6004ff94+shift-BIAS,bytes.fromhex('280080e2'),struct.pack('<I',0xe2800000 | (48+c['focus']['offset_x'])))
    src,dst=0x60050354+shift,0x60050424+shift
    edit(src-BIAS,bytes.fromhex('00005ee3'),struct.pack('<I',0xea000000|(((dst-src-8)//4)&0xffffff)))
    renamed=any(row['enabled'] and row['label']!=label for row,label in zip(c['rows'],LABELS))
    enhanced=c['text']['contrast']=='enhanced'
    overlay=graphics.has_overlay(c)
    cave_end=(0x600503a0 if dynamic_size else 0x600503bc if overlay else 0x60050424)+shift
    options_applied={}
    options_start=0x600501e8+shift+(260 if enhanced else 0)
    if renamed or dynamic_size or len(active)!=5 or enhanced or options_applied or overlay:
        # Button-only S3.1: bypass the obsolete fixed eight-zone coordinate handler.
        # Its body is unreachable and may hold main-menu-only UTF-16 labels.
        src,dst=0x600501e4+shift,0x60050424+shift
        edit(src-BIAS,bytes.fromhex('8e00001a'),struct.pack('<I',0xea000000|(((dst-src-8)//4)&0xffffff)))
    if renamed:
        start=0x600501e8+shift+(260 if c['text']['contrast']=='enhanced' else 0)
        def branch(src,dst):return 0xeb000000|(((dst-src-8)//4)&0xffffff)
        # Adapt SID-draw's four stack arguments to UTF16-draw's five:
        # string, maximum length (0 = unlimited), font size, rectangle, spacing.
        words=[0xe92d4010,0xe24dd018,0xe59dc020,0xe58dc000,
               0xe3a0c000,0xe58dc004,0xe59dc024,0xe58dc008,
               0xe59dc028,0xe58dc00c,0xe59dc02c,0xe58dc010,
               branch(start+48,0x600796d0+shift),0xe28dd018,0xe8bd8010]
        payload=bytearray(struct.pack('<15I',*words))
        for i,(_,row) in enumerate(active):
            struct.pack_into('<I',data,table+i*16+8,start+len(payload))
            payload.extend(row['label'].encode('utf-16le')+b'\0\0')
        require(start+len(payload)<=cave_end,'Названия не помещаются вместе с выбранными правками. Сократите подписи или отключите усиленный контраст.')
        data[start-BIAS:start-BIAS+len(payload)]=payload
        options_start=start+((len(payload)+3)//4)*4
        call=0x6004ff60+shift
        edit(call-BIAS,bytes.fromhex('a5a600eb'),struct.pack('<I',branch(call,start)))
        # Skip the old SID lookup/measurement too: row+8 now holds a pointer.
        # Its return value is discarded at FF38; geometry is already prepared.
        edit(0x6004ff00+shift-BIAS,bytes.fromhex('080096e5'),bytes.fromhex('0c0000ea'))
    if dynamic_size:
        # Same selection comparison as the stock underline renderer at FF64–FF6C.
        # Clobbers only r1 (result), ip and flags; preserves r0/r2/r3 and LR.
        helper=0x600503a0+shift
        words=[0xe1d5c2b8,0xe24cc001,0xe15c0004,0xe5961000,
               0x01a01821,0x120110ff,0xe12fff1e]
        data[helper-BIAS:helper-BIAS+28]=struct.pack('<7I',*words)
        for call in [0x6004ff2c+shift,0x6004ff44+shift]:
            instruction=0xeb000000|(((helper-call-8)//4)&0xffffff)
            edit(call-BIAS,bytes.fromhex('001096e5'),struct.pack('<I',instruction))
    if c['text']['contrast']=='enhanced':
        # Same 260-byte renderer as the device-tested smooth-menu probe.
        cave=0x600501e8+shift; dispatcher=cave+8; clone=dispatcher+16
        glyph=0x60075c04+shift; call=0x60079288+shift
        def jump(src,dst,cond=14,link=False):
            return (cond<<28)|0x0a000000|(int(link)<<24)|(((dst-src-8)//4)&0xffffff)
        require(struct.unpack_from('<I',original,call-BIAS)[0]==jump(call,glyph,link=True),'Неожиданный вызов глифа')
        body=bytearray(original[glyph-BIAS:glyph-BIAS+0xd0])
        require(body[:4]==bytes.fromhex('f0412de9') and body[0x94:0x98]==bytes.fromhex('ff5065e2'),'Неожиданный рендерер')
        helper=clone+len(body)
        struct.pack_into('<I',body,0x94,jump(clone+0x94,helper))
        body.extend(struct.pack('<7I',0xe52d0004,0xe26550ff,0xe2850001,0xe0050590,
                                0xe1a05425,0xe49d0004,jump(helper+24,clone+0x98)))
        payload=bytes.fromhex('ff00e100ffff0800')+struct.pack('<4I',0xe5d3c002,0xe35c00e1,
                    jump(dispatcher+8,clone,cond=0),jump(dispatcher+12,glyph))+body
        require(len(payload)==260,'Неверный размер патча контраста')
        data[cave-BIAS:cave-BIAS+260]=payload
        ptr=0x6004fcd4+shift-BIAS
        oldptr=struct.unpack_from('<I',original,ptr)[0]
        require(original[oldptr-BIAS:oldptr-BIAS+8]==bytes.fromhex('ff000800ffff0800'),'Неожиданные параметры цвета')
        edit(ptr,original[ptr:ptr+4],struct.pack('<I',cave))
        edit(call-BIAS,original[call-BIAS:call-BIAS+4],struct.pack('<I',jump(call,dispatcher,link=True)))
    graphics.patch_overlay(data,original,directory,c)
    edits=[]
    options_shift = 0 if directory == 'SYSTEM' else -12
    for address, before, after in edits:
        edit(address+options_shift-BIAS, struct.pack('<I', before), struct.pack('<I', after))
    # Both 12/24-hour branches reference this main-menu-local printf format.
    edit(0x441cc+shift,b'%02d-%02d-%04d\0',
         ('%02d'+c['date_separator']+'%02d'+c['date_separator']+'%04d\0').encode('ascii'))
    # Font-size stack argument for ASCII clock/date drawing, independent of coordinates.
    for name,va in [('time_12',0x6004fd70),('date_12',0x6004fddc),
                    ('time_24',0x6004fe1c),('date_24',0x6004fe88)]:
        edit(va+shift-BIAS,bytes.fromhex('1c10a0e3'),struct.pack('<I',0xe3a01000|c['statusbar'][name]['font_size']))
    # Width argument in r3 for each status text call.
    for name,va in [('time_12',0x6004fd80),('date_12',0x6004fde8),
                    ('time_24',0x6004fe2c),('date_24',0x6004fe94)]:
        width=arm_immediate(c['statusbar'][name]['width'])
        edit(va+shift-BIAS,bytes.fromhex('c830a0e3'),struct.pack('<I',0xe3a03000|width))
    # Verified main-menu status drawing sites; all offsets are for SYSTEM.
    sites=[('time_12','x',0x441c8,565,None),('time_12','y',0x43f30,28,2),
           ('time_24','x',0x441e8,591,None),('time_24','y',0x43fdc,28,2),
           ('date_12','x',0x43f9c,400,1),('date_12','y',0x43f98,28,2),
           ('date_24','x',0x44048,420,1),('date_24','y',0x44044,28,2),
           ('battery','x',0x43f50,716,1),('battery','y',0x43f4c,30,2),
           ('battery','x',0x43ffc,716,1),('battery','y',0x43ff8,30,2)]
    for name,axis,off,old,reg in sites:
        new=c['statusbar'][name][axis]
        encode=lambda v: v if reg is None else 0xe3a00000 | (reg<<12) | arm_immediate(v)
        edit(off+shift,struct.pack('<I',encode(old)),struct.pack('<I',encode(new)))
    if native.active_screens(c):
        from native_patch import patch as patch_screens
        patch_screens(data,original,directory,c)
    fonts.patch_ui(data,original,c)
    if c.get('theme'):
        from minimal_theme import patch as apply_theme
        apply_theme(data,original,directory,c)
    if c['arm_clock_mhz']:
        from performance_firmware import patch as patch_performance
        patch_performance(data,directory,c['arm_clock_mhz'])
    struct.pack_into('<I',data,len(data)-8,crc(data[0x41ac:-8]))
    struct.pack_into('<I',data,len(data)-4,crc(data[:-4]))
    require(check_crc(data),'Ошибка CRC результата')
    require([struct.unpack_from('<I',data,table+i*16+12)[0] for i in range(len(active))]==
            [struct.unpack_from('<I',original,table+source*16+12)[0] for source,_ in active],'Изменены действия меню')
    return bytes(data)

class Fat16:
    """Bounded FAT reader/writer; explicit additions use validated 8.3 names."""
    def __init__(self,data):
        self.data=bytearray(data);self.allowed=[]
        self.bps=struct.unpack_from('<H',data,11)[0];self.spc=data[13]
        self.res=struct.unpack_from('<H',data,14)[0];self.nfat=data[16]
        self.entries=struct.unpack_from('<H',data,17)[0];self.fs=struct.unpack_from('<H',data,22)[0]
        require(data[510:512]==b'\x55\xaa' and (self.bps,self.spc,self.nfat)==(512,8,2),'Неожиданная FAT16')
        self.block=4096;self.fo=self.res*512;self.fl=self.fs*512
        self.ro=self.fo+self.nfat*self.fl;self.do=self.ro+self.entries*32
        self.limit=(len(data)-self.do)//self.block+2
        require(self.limit*2<=self.fl,'FAT слишком мала')
    def offset(self,c):return self.do+(c-2)*self.block
    def next(self,c):return struct.unpack_from('<H',self.data,self.fo+c*2)[0]
    def chain(self,start):
        out=[];seen=set();c=start
        while c<0xfff8:
            require(2<=c<self.limit and c not in seen,'Повреждена цепочка FAT')
            seen.add(c);out.append(c);c=self.next(c)
        return out
    def read(self,chain,size=None):
        b=b''.join(self.data[self.offset(c):self.offset(c)+self.block] for c in chain)
        require(size is None or size<=len(b),'Файл длиннее цепочки')
        return b if size is None else b[:size]
    def files(self):
        result={};owners=set()
        def visit(raw,positions,prefix):
            for i in range(0,len(raw),32):
                e=raw[i:i+32]
                if e[0]==0:break
                if e[0]==229 or e[11]==15 or e[11]&8 or e[0]==46:continue
                name=e[:8].decode('ascii').rstrip();ext=e[8:11].decode('ascii').rstrip()
                name=prefix+name+('.'+ext if ext else '')
                c=struct.unpack_from('<H',e,26)[0];size=struct.unpack_from('<I',e,28)[0]
                chain=self.chain(c) if c else []
                require(not owners.intersection(chain),'Пересечение файлов FAT')
                owners.update(chain)
                if e[11]&16:
                    visit(self.read(chain),[self.offset(x) for x in chain],name+'/')
                else:
                    absolute=positions[i//self.block]+i%self.block
                    require(size<=len(chain)*self.block,'Неверная длина '+name)
                    result[name]=(absolute,chain,size)
        root=self.data[self.ro:self.do]
        visit(root,list(range(self.ro,self.do,self.block)),'')
        return result
    def directory_positions(self,path):
        positions=list(range(self.ro,self.do,32))
        for component in path.split('/'):
            found=None
            for pos in positions:
                e=self.data[pos:pos+32]
                if e[0]==0:break
                if e[0]==229 or e[11]==15:continue
                if e[:11]==component.encode('ascii').ljust(11,b' '):found=e;break
            require(found is not None and found[11]&16,'Не найден каталог '+path)
            chain=self.chain(struct.unpack_from('<H',found,26)[0])
            positions=[self.offset(c)+i for c in chain for i in range(0,self.block,32)]
        return positions
    def add_file(self,path,payload):
        require(path not in self.files(),'Файл уже существует '+path)
        folder,filename=path.rsplit('/',1);name,ext=filename.split('.')
        require(1<=len(name)<=8 and len(ext)<=3 and filename.isascii() and name.isalnum() and ext.isalnum(),'Требуется имя 8.3')
        positions=self.directory_positions(folder)
        index=next((i for i,pos in enumerate(positions) if self.data[pos] in (0,229)),None)
        require(index is not None,'В каталоге FONT нет места для системного шрифта')
        absolute=positions[index];end_marker=self.data[absolute]==0
        record=bytearray(32);record[:11]=name.encode('ascii').ljust(8,b' ')+ext.encode('ascii').ljust(3,b' ');record[11]=0x20
        self.data[absolute:absolute+32]=record;self.allowed.append((absolute,absolute+32))
        if end_marker and index+1<len(positions):
            next_pos=positions[index+1];self.data[next_pos]=0;self.allowed.append((next_pos,next_pos+1))
        self.write((absolute,[],0),payload)
    def add_ui_font(self,payload):self.add_file(fonts.UI_SLOT,payload)
    def write(self,entry,payload,*,allow_shrink=False):
        absolute,chain,size=entry;chain=chain.copy()
        need=(len(payload)+self.block-1)//self.block
        if need<len(chain):
            require(allow_shrink and need>0,'Уменьшение цепочки не поддерживается')
            for cluster,value in [(chain[need-1],0xffff),*((c,0) for c in chain[need:])]:
                pos=self.fo+cluster*2
                struct.pack_into('<H',self.data,pos,value)
                self.allowed.append((pos,pos+2))
            chain=chain[:need]
        extra=need-len(chain)
        if extra:
            free=[c for c in range(2,self.limit) if self.next(c)==0][:extra]
            require(len(free)==extra,'Недостаточно места в образе')
            links=([chain[-1]] if chain else [])+free
            for a,b in zip(links,links[1:]+[0xffff]):
                for copy_index in range(self.nfat):
                    pos=self.fo+copy_index*self.fl+a*2
                    struct.pack_into('<H',self.data,pos,b);self.allowed.append((pos,pos+2))
            if not chain:
                struct.pack_into('<H',self.data,absolute+26,free[0]);self.allowed.append((absolute+26,absolute+28))
            chain.extend(free)
        for i,c in enumerate(chain):
            chunk=payload[i*self.block:(i+1)*self.block];pos=self.offset(c)
            self.data[pos:pos+len(chunk)]=chunk;self.allowed.append((pos,pos+len(chunk)))
        if len(payload)!=size:
            struct.pack_into('<I',self.data,absolute+28,len(payload));self.allowed.append((absolute+28,absolute+32))
        require(self.read(chain,len(payload))==payload,'Ошибка записи FAT')

def image_filename(build_id):
    version = re.sub(r'[^a-zA-Z0-9_-]+', '-', build_id)[:100].strip('-_')
    return f'DEXP-S31-{version or "build"}.img'


def build(config,out,progress=lambda s:None,*,base_patcher=patch_base,bitmap_patcher=patch_bitmap):
    c=validate(config);out=Path(out)
    require(not out.exists(),'Каталог сборки уже существует')
    progress('Проверяю исходный образ')
    image=(SOURCE/'Dexp_S31_xcd_v21.06.02.img').read_bytes()
    require(image[:4]==b'RKFW' and hashlib.md5(image[:-32]).hexdigest().encode()==image[-32:]==b'523fda67ce031b1f85dcbddf2f1a522d','Исходный IMG изменён')
    require(VOLUME+struct.unpack_from('<I',image,VOLUME+32)[0]*512==len(image)-32,'Неверные границы FAT')
    before=memoryview(image)[VOLUME:-32];volume=Fat16(before);entries=volume.files();replacements={}
    for directory in VARIANTS:
        progress('Готовлю меню '+directory)
        path=directory+'/BASE.RKW';_,chain,size=entries[path]
        replacements[path]=base_patcher(volume.read(chain,size),directory,c)
    progress('Готовлю фон и выделение')
    path='RESOURCE/BID/BMP0.BIN';_,chain,size=entries[path]
    replacements[path]=bitmap_patcher(volume.read(chain,size),c)
    font_files=fonts.payloads(c,volume.read(entries[FONT_SLOT][1],entries[FONT_SLOT][2]),decode_font)
    replacements.update(font_files)
    custom_files={}
    if c.get('customization'):
        import customization_firmware
        custom_files={k:v for k,v in customization_firmware.PAYLOADS.items() if k.split('/')[0] in VARIANTS}
        require(set(custom_files)=={v+'/CUSTM.BIN' for v in VARIANTS},'Не собраны модули настроек')
        replacements.update(custom_files)
    added=set()
    for path,data in replacements.items():
        if path not in entries:
            require(path==fonts.UI_SLOT or path in custom_files,'Нельзя добавлять произвольные файлы')
            progress('Добавляю '+path)
            volume.add_file(path,data);added.add(path)
        else:volume.write(entries[path],data,allow_shrink=path in font_files)
    progress('Проверяю файлы и границы изменений')
    after=volume.data;after_view=memoryview(after);cursor=0
    for start,end in sorted(volume.allowed):
        require(before[cursor:start]==after_view[cursor:start],'Изменены посторонние байты FAT')
        cursor=max(cursor,end)
    require(before[cursor:]==after_view[cursor:],'Изменены посторонние байты в конце FAT')
    final_entries=volume.files()
    require(set(final_entries)==set(entries)|added,'Изменён состав файлов')
    for path,(pos,chain,size) in final_entries.items():
        data=volume.read(chain,size)
        if path in replacements:require(data==replacements[path],'Ошибка повторного извлечения '+path)
        else:
            _,oldchain,oldsize=entries[path]
            expected=b''.join(before[volume.offset(k):volume.offset(k)+4096] for k in oldchain)[:oldsize]
            require(data==expected,'Изменён посторонний файл '+path)
    result=bytearray(image);result[VOLUME:-32]=after
    result[-32:]=hashlib.md5(memoryview(result)[:-32]).hexdigest().encode()
    require(len(result)==len(image) and result[:VOLUME]==image[:VOLUME],'Изменена загрузочная часть')
    sha=digest(result)
    options_applied={key:sorted(value) for key,value in c['options_layout'].items()}
    if base_patcher is patch_base and bitmap_patcher is patch_bitmap and not options_applied and {**c,'options_layout':{}}==validate(FIVE_DEFAULT):
        require(sha==BASELINE_HASH,'Не воспроизведён рабочий тестовый образ')
    progress('Сохраняю и перечитываю образ')
    out.mkdir(parents=True,exist_ok=False)
    path=out/image_filename(out.name);path.write_bytes(result)
    require(digest(path.read_bytes())==sha,'Записанный IMG не совпадает с проверенным')
    (out/'project.json').write_text(json.dumps(c,ensure_ascii=False,indent=2),encoding='utf-8')
    background(c).save(out/'background.png');focus_image(c).save(out/'focus.png')
    for screen in graphics.SCREENS:
        for layer in ('front','back'):
            if any(e['visible'] and e['screen']==screen and e['layer']==layer for e in c['graphics']['elements']):
                graphics.render_layer(c,screen,layer).save(out/f'graphics-{screen}-{layer}.png')
    screen_plan=native.compilation_plan(c)
    (out/'screens.json').write_text(json.dumps(screen_plan,ensure_ascii=False,indent=2),encoding='utf-8')
    manifest={'schema':1,'runtime_tested':False,'theme':c.get('theme'),'date_separator':c['date_separator'],'arm_clock_mhz':c['arm_clock_mhz'],'options_layout_applied':options_applied,'source_sha256':digest(image),'output_sha256':sha,'image_filename':path.name,
              'baseline_byte_exact':sha==BASELINE_HASH,'menu':[r['label'] for r in c['rows'] if r['enabled']],'files':{k:{'size':len(v),'sha256':digest(v)} for k,v in replacements.items()},
              'font':fonts.describe(c),'added_files':sorted(added),
              'native_screens':screen_plan,
              'graphics':{'elements':len(c['graphics']['elements']),'replacements':[f'{r["resource_id"]:04X}' for r in c['graphics']['replacements']],
                          'overlay_hook':graphics.has_overlay(c),'composition':'raster, ordered back to front; mode8 key=127'},
              'checks':{'base_crc':True,'outer_md5':True,'rkr_lengths_and_footer':True,'other_resources_equal':True,
                        'all_other_files_equal':True,'fat_chains_valid':True,'bounded_byte_changes':True,'boot_unchanged':True,'disk_readback':True},
              'notes':['Предпросмотр не воспроизводит метрики штатного шрифта.',
                       'При переименовании/отключении пунктов координатный ввод меню отключён; рассчитано на кнопочную DEXP S3.1.',
                       'Вторая FAT исходного образа нулевая; сохранена, кроме необходимых новых связей.',
                       'Новый размер ресурса выделения требует проверки на устройстве.']}
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    (out/'SHA256SUMS.txt').write_text(sha+'  '+path.name+'\n',encoding='ascii')
    return manifest
