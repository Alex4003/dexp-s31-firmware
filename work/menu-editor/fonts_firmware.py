"""Independent UI font routing and explicit reading-font replacements."""
import copy
from io import BytesIO
import struct
from PIL import ImageFont

EMPTY={'system':None,'reading':{}}
UI_SLOT='FONT/UIFONT.TTF'
UI_PATH=b'C:\\FONT\\UIFONT.TTF'
MAX_TOTAL_BYTES=16*1024*1024
READING_SLOTS={
 'ARIAL.TTF':'Arial · обычный','TIMES.TTF':'Times New Roman · обычный',
 'VERDANA.TTF':'Verdana','CONSOLA.TTF':'Consolas','CORBEL.TTF':'Corbel',
 'TAHOMA.TTF':'Tahoma','TREBUC.TTF':'Trebuchet MS',
 'ARIALBD.TTF':'Arial · полужирный','ARIALBI.TTF':'Arial · полужирный курсив','ARIALI.TTF':'Arial · курсив',
 'TIMESBD.TTF':'Times New Roman · полужирный','TIMESBI.TTF':'Times New Roman · полужирный курсив','TIMESI.TTF':'Times New Roman · курсив',
 'COUR.TTF':'Courier New · обычный','COURBD.TTF':'Courier New · полужирный',
 'COURBI.TTF':'Courier New · полужирный курсив','COURI.TTF':'Courier New · курсив',
 'SERIF_~1.TTF':'Serif · вариант 1','SERIF_~2.TTF':'Serif · вариант 2',
 'SERIF_~3.TTF':'Serif · вариант 3','SERIF_~4.TTF':'Serif · вариант 4',
 'FONT.TTF':'Font.ttf · общий резервный',
 'FANGTI_A.TTF':'Fangti A','FANTI.TTF':'Fanti','GKAI00MP.TTF':'GKai',
 'MAIAND~1.TTF':'Maiandra','SCHOOL~1.TTF':'Schoolbook',
}


def catalog():return [{'slot':slot,'label':label} for slot,label in READING_SLOTS.items()]


def validate(value,decode):
    from firmware import require
    require(isinstance(value,dict) and set(value)==set(EMPTY),'Неверные глобальные настройки шрифтов')
    require(isinstance(value['reading'],dict) and set(value['reading'])<=READING_SLOTS.keys(),'Неизвестный слот шрифта чтения')
    total=0
    for font in ([value['system']] if value['system'] is not None else [])+list(value['reading'].values()):
        raw=decode(font);total+=len(raw)
        try:ImageFont.truetype(BytesIO(raw),24)
        except (OSError,ValueError):raise ValueError('Не удалось загрузить TrueType: '+font['name']) from None
    require(total<=MAX_TOTAL_BYTES,'Все загруженные шрифты — до 16 МиБ суммарно')
    return value


def migrate(c):
    from firmware import require
    c.setdefault('fonts',copy.deepcopy(EMPTY))
    legacy=c.get('text',{}).get('font') if isinstance(c.get('text'),dict) else None
    if legacy is not None:
        require(c['fonts']==EMPTY,'Конфликт старого и нового разделов шрифтов')
        # Preserve both effects of the old Verdana replacement.
        c['fonts']={'system':copy.deepcopy(legacy),'reading':{'VERDANA.TTF':copy.deepcopy(legacy)}}
        c['text']['font']=None


def needs_ui_file(c):
    return c['fonts']['system'] is not None or 'VERDANA.TTF' in c['fonts']['reading']


def table_offset(original):
    from firmware import require
    paths=[b'C:\\FONT\\'+name for name in (b'Font.ttf',b'arial.ttf',b'times.ttf',b'verdana.ttf',b'Font.ttf')]
    pattern=b''.join(path.ljust(32,b'\0') for path in paths)
    off=original.find(pattern)
    require(off>=0 and original.find(pattern,off+1)<0,'Не найдена однозначная таблица системного шрифта')
    return off


def patch_ui(data,original,c):
    if not needs_ui_file(c):return
    off=table_offset(original)+3*32
    data[off:off+32]=UI_PATH.ljust(32,b'\0')


def payloads(c,stock_ui,decode):
    result={'FONT/'+slot:decode(font) for slot,font in c['fonts']['reading'].items()}
    if needs_ui_file(c):
        result[UI_SLOT]=decode(c['fonts']['system']) if c['fonts']['system'] is not None else stock_ui
    return result


def describe(c):
    system=c['fonts']['system']
    return {'system':{'name':system['name'] if system else 'Штатная Verdana',
                      'slot':UI_SLOT if needs_ui_file(c) else 'FONT/VERDANA.TTF',
                      'custom':system is not None},
            'reading':[{'slot':'FONT/'+slot,'name':font['name']} for slot,font in c['fonts']['reading'].items()]}
