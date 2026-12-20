"""Stock labels keep their STRINGID binding; only explicit edits become text."""
from functools import lru_cache
import struct

LANGUAGES={1:'English',3:'Français',4:'Português',5:'Nederlands',6:'Italiano',7:'Español',8:'Polski',9:'Русский',10:'Deutsch',14:'Svenska'}
SID={}
for prefix,rows in [('options',[0xa256,0xa2d2,0xa2d6,0xa2d4,0xa321,0xa346,0xa2d3]),('power',[0xa2dd,0xa2de]),('clock',[0xa1df,0xa1e0])]:
    SID[prefix+'_title_0']=0xa031
    for i,value in enumerate(rows):SID[f'{prefix}_row_{i}']=value
SID.update(power_title_1=0xa2d2,clock_title_1=0xa2d6)
for prefix,title,choices in [('refresh',0xa256,[0xa33f,0xa33e,0xa320,0xa15d]),
 ('shutdown',0xa2dd,[0xa1a6,0xa325,0xa326,0xa327,0xa328]),('economy',0xa2de,[0xa0ce,0xa341,0xa342,0xa343,0xa344,0xa345]),
 ('language',0xa2d4,[]),('format',0xa321,[0xa329,0xa32a]),('reset',0xa346,[0xa329,0xa32a]),
 ('information',0xa2d3,[0xa15d]),('time',0xa1df,[0xa329,0xa32a]),('date',0xa1e0,[0xa329,0xa32a])]:
    SID[prefix+'_dialog_title']=title
    for i,value in enumerate(choices):SID[f'{prefix}_choice_{i}']=value
SID.update(format_message=0xa322,reset_message=0xa2d8,information_field_0=0xa1bf,information_field_1=0xa1be,
           information_field_2=0xa1e1,information_field_3=0xa1e2,time_field_0=0xa27f,time_field_1=0xa280,
           date_field_0=0xa282,date_field_1=0xa283,date_field_2=0xa281)

@lru_cache(maxsize=1)
def strings():
    import firmware as fw
    raw=fw.resource_file('RESOURCE/SID/STRINGID.BIN')
    result={}
    for lang in range(21):
        header=0x28+lang*32;index=struct.unpack_from('<I',raw,header+8)[0]
        count=struct.unpack_from('<H',raw,header+22)[0]
        fw.require(count==856 and index+count*8<=len(raw),'Не совпала таблица языков STRINGID')
        result[lang]={}
        for sid in set(SID.values()):
            size,offset=struct.unpack_from('<II',raw,index+(sid-0xa000)*8)
            fw.require(offset+size<=len(raw),'Строка вне STRINGID')
            result[lang][sid]=raw[offset:offset+size].decode('utf-16le').rstrip('\0')
    return result

def text(sid,language=9):return strings()[language][sid]

def is_stock(c,e,selected=-1):
    if not e.get('sid'):return False
    saved=c.get('options_layout',{}).get(e['key'],{})
    return 'text' not in saved and not (e.get('owner_index')==selected and 'text' in saved.get('selected',{}))
