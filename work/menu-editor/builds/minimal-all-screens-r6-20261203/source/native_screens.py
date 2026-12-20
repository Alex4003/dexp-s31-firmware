"""One scene model for preview and firmware: lists, dialogs and their states."""
import copy
from functools import lru_cache
from io import BytesIO
import json
import struct
from PIL import Image, ImageDraw
import native_localization as l10n

PAGES = {
 'options': {'title':'Опции','children':['refresh','power','clock','language','format','reset','information'],'window_id':0x2781},
 'power': {'title':'Питание','children':['shutdown','economy'],'window_id':0x2796},
 'clock': {'title':'Время/Дата','children':['time','date'],'window_id':0x2799},
 'refresh': {'title':'Обновление экрана','parent':'options','panel':0xb255,'values':['Каждую страницу','Каждые 3 страницы','Каждые 5 страниц','Выход'],'checked':True},
 'shutdown': {'title':'Автовыключение','parent':'power','panel':0xb267,'columns':2,'values':['Выкл.','1 ч','2 ч','3 ч','4 ч'],'checked':True},
 'economy': {'title':'Экономичный режим','parent':'power','panel':0xb267,'columns':2,'values':['Выкл.','5 мин.','10 мин.','15 мин.','30 мин.','1 ч'],'checked':True},
 'language': {'title':'Язык','parent':'options','panel':0xb251,'columns':2,'values':['Deutsch','English','Italiano','Français','Polski','Español','Português','Nederlands','Svenska','Русский'],'checked':True},
 'format': {'title':'Форматирование','parent':'options','panel':0xb24e,'message':'Все файлы будут удалены!','values':['OK','Отмена']},
 'reset': {'title':'Сброс настроек','parent':'options','panel':0xb245,'message':'Сбросить настройки?','values':['OK','Отмена']},
 'information': {'title':'Информация','parent':'options','panel':0xb247,'values':['Выход'],'information':True},
 'time': {'title':'Настройки времени','parent':'clock','panel':0xb26b,'values':['OK','Отмена'],'fields':['ЧЧ','ММ','Формат'],'live':True},
 'date': {'title':'Настройки даты','parent':'clock','panel':0xb241,'values':['OK','Отмена'],'fields':['ДД','ММ','ГГ'],'live':True},
}
LIST_ICONS = [0xb253,0xb252,0xb23e,0xb24f,0xb24c,0xb243,0xb268]
DEFAULT_CHECKED = {'refresh':1,'shutdown':1,'economy':2,'language':9}
FIRST_RESOURCE = 0x400
NUMBERS = {'x':(-758,757),'y':(-1024,1023),'width':(1,758),'height':(1,1024),
           'offset_x':(-758,758),'offset_y':(-1024,1024),
           'font_size':(8,144),'selected_font_size':(0,144),'spacing':(0,128),'tone':(0,255),
           'stroke':(0,32),'dot':(1,758),'gap':(0,128),'z':(-1000,1000)}


def need(ok,message):
    if not ok: raise ValueError(message)


@lru_cache(maxsize=1)
def definitions():
    import graphics_firmware as gfx
    result={}
    for sid,p in PAGES.items():
        elements=[]
        def add(name,title,kind,x,y,w,h,**props):
            style=dict(x=x,y=y,width=w,height=h,visible=True,tone=0,stroke=0 if kind in ('text','image') else 1,z=10)
            style.update(props)
            e={'key':sid+'_'+name,'title':title,'shape':kind,'defaults':style}
            elements.append(e);return e
        def text(name,title,content,x,y,w,h=40,owner=None,**props):
            settings=dict(text=content,font_size=24,spacing=0);settings.update(props)
            e=add(name,title,'text',x,y,w,h,**settings)
            if e['key'] in l10n.SID:e['sid']=l10n.SID[e['key']]
            if owner is not None:e['owner_index']=owner
            return e
        def image(name,title,rid,x,y,w,h,crop=None,owner=None,**props):
            e=add(name,title,'image',x,y,w,h,resource_id=rid,**props)
            if crop:e['crop']=list(crop)
            if owner is not None:e['owner_index']=owner
            return e
        if 'children' in p:
            win=add('window','Экран','window',0,0,758,1024,fill=255,z=-1000)
            rid=0xb23c if sid=='options' else 0xb23b
            image('plate_0','Плашка заголовка',rid,16,8,368 if sid=='options' else 300,54,crop=None if sid=='options' else (0,0,300,60),header_shape='stock',z=0)
            if sid!='options':image('plate_1','Плашка · '+p['title'],rid,316,8,300,54,crop=(300,0,600,60),header_shape='stock',z=0)
            text('title_0','Заголовок · Опции','Опции',30,21,290,36,tone=255,z=20)
            if sid!='options':text('title_1','Заголовок · '+p['title'],p['title'],340,21,300,36,tone=255,z=20)
            for i,child in enumerate(p['children']):
                top=65+i*90
                icon=LIST_ICONS[i] if sid=='options' else (0xb264,0xb265)[i] if sid=='power' else (0xb26c,0xb242)[i]
                image('icon_'+str(i),'Значок · '+PAGES[child]['title'],icon,21,top+9,55,55,owner=i)
                text('row_'+str(i),'Надпись · '+PAGES[child]['title'],PAGES[child]['title'],145,top+25,400,44,owner=i,z=30)
                e=image('marker_'+str(i),'Кружок · '+PAGES[child]['title'],0xb258,682,top+16,24,24,owner=i,z=20)
                e['defaults']['selected_resource_id']=0xb259
                e=add('focus_'+str(i),'Выделение · '+PAGES[child]['title'],'rect',21,top+78,698,6,fill=0,z=5)
                e.update(owner_index=i,only_selected=True)
                add('line_'+str(i),'Разделитель '+str(i+1),'divider',21,top+85,718,2,dot=718,gap=0,z=4)
            text('counter','Счётчик страниц','1/1',361,994,100,30,font_size=24)
            choices=[PAGES[c]['title'] for c in p['children']]
            result[sid]={**p,'elements':elements,'selections':choices,'checked_count':0}
            continue
        panel=gfx.resource_image(gfx.original_bitmap(),p['panel'])
        w,h=panel.size;x,y=219,110
        add('dialog','Окно','window',x,y,w,h,fill=255,z=-1000,resource_id=p['panel'])
        bottom=sid in ('format','reset','information')
        bar_y={'format':262,'reset':267,'information':413,'language':117}.get(sid,0)
        image('dialog_plate','Плашка заголовка',p['panel'],0,bar_y,w,42,crop=(0,bar_y,w,bar_y+42),header_shape='stock',z=5)
        text('dialog_title','Заголовок окна',p['title'],52,bar_y+10,w-60,32,font_size=24,tone=255,z=30)
        # Isolate the symbol, excluding the panel's full-width rules and labels.
        search=(100,310,220,410) if sid=='information' else (100,180,220,260) if bottom else (90,20,230,110) if sid=='language' else (100,50,220,137)
        gray=panel.convert('L').crop(search);mask=gray.point(lambda v:255 if v<180 else 0)
        bbox=mask.getbbox()
        if bbox:
            box=(bbox[0]+search[0],bbox[1]+search[1],bbox[2]+search[0],bbox[3]+search[1])
            image('dialog_icon','Картинка окна',p['panel'],box[0],box[1],box[2]-box[0],box[3]-box[1],crop=box,z=10)
        choices=[]
        if sid=='information':
            for i,(label,value) in enumerate([('Версия ПО:','21.06.02'),('Модель:','Dexp S3.1 Symbol'),('Память',''),('Карта','')]):
                top=4 if i==0 else 76 if i==1 else 126 if i==2 else 178
                text('field_'+str(i),'Подпись · '+label,label,12,top,w-24,28,font_size=20)
                if i<2:text('value_'+str(i),'Значение · '+label,value,30,top+26,w-45,25,font_size=18)
                else:
                    for j,part in enumerate(('Занято','Всего')):
                        e=text('value_'+str(i)+'_'+str(j),label+' · '+part,'0.007(Занято)' if j==0 else '3.588(Всего)',20+j*150,top+25,148,25,font_size=16)
                        e['live']=True
            text('choice_0','Выход','Выход',100,238,180,40,owner=0)
            e=add('focus_0','Выделение · Выход','rect',4,276,w-8,3,fill=0,z=5);e.update(owner_index=0,only_selected=True)
            choices=['Выход']
        elif 'fields' in p:
            for i,label in enumerate(p['fields']):
                text('field_'+str(i),'Подпись · '+label,'' if sid=='time' and i==2 else label,18+i*98,137,94,30,font_size=22)
                default=('<11>','<46>','<24ч>')[i] if sid=='time' else ('<05>','<06>','<2017>')[i]
                e=text('value_'+str(i),'Значение · '+label,default,12+i*98,182,98,40,owner=i)
                e['live']=True
                choices.append(label)
                e=add('focus_value_'+str(i),'Выделение · '+label,'rect',12+i*98,219,94,3,fill=0,z=5);e.update(owner_index=i,only_selected=True)
            for i,value in enumerate(p['values']):
                owner=i+3;top=253+i*78
                text('choice_'+str(i),value,value,100,top,180,40,owner=owner)
                e=add('focus_'+str(i),'Выделение · '+value,'rect',4,top+42,w-8,3,fill=0,z=5);e.update(owner_index=owner,only_selected=True)
                choices.append(value)
            for i,yy in enumerate((174,244,322)):
                add('line_'+str(i),'Разделитель '+str(i+1),'divider',1,yy,w-2,1,dot=w-2,gap=0,z=2)
        else:
            cols=p.get('columns',1)
            start=28 if bottom else 188 if sid=='language' else 174
            step=74 if cols==2 and sid!='language' else 64 if sid=='language' else 80 if bottom else 74
            for i,value in enumerate(p['values']):
                xx=(i%cols)*(w//cols)+12;yy=start+(i//cols)*step
                text('choice_'+str(i),value,value,xx,yy,w//cols-22,42,owner=i)
                e=add('focus_'+str(i),'Выделение · '+value,'rect',xx-8,yy+40,w//cols-8,4,fill=0,z=5);e.update(owner_index=i,only_selected=True)
                if p.get('checked') and (sid!='refresh' or i<3):
                    e=image('checked_'+str(i),'Отметка выбранного значения · '+value,0xb0be if sid in ('language','refresh') else 0xb197,
                            xx+w//cols-40,yy-5,22,22,owner=i,z=40)
                    e.update(only_checked=True)
            if 'message' in p:text('message','Сообщение',p['message'],12,155,w-24,45,font_size=20)
            for i in range((len(p['values'])+cols-1)//cols):
                yy=start-16+i*step
                if yy>0:add('line_'+str(i),'Разделитель '+str(i+1),'divider',1,yy,w-2,1,dot=w-2,gap=0,z=2)
            choices=p['values']
        result[sid]={**p,'elements':elements,'selections':choices,'checked_count':(3 if sid=='refresh' else len(choices)) if p.get('checked') else 0}
    for p in result.values():
        for e in p['elements']:
            if e.get('only_selected') and e['shape']=='rect':e['defaults'].update(focus_mode='underline',focus_anchor='row',offset_x=0,offset_y=0)
    return result


def element_map():
    return {e['key']:(sid,e) for sid,p in definitions().items() for e in p['elements']}


def migrate_layout(layout):
    """Keep old edits, including the former separate geometry section."""
    layout=copy.deepcopy(layout);defs=definitions()
    for key,prefix,part in [('lists_icon_offset','', 'icon_'),('lists_marker_offset','','marker_'),
                            ('lists_divider_offset','','line_'),('lists_focus_offset','','focus_')]:
        offset=layout.pop(key,{}).get('y',0)
        if offset:
            for sid in ('options','power','clock'):
                for e in defs[sid]['elements']:
                    if e['key'].startswith(sid+'_'+part):layout.setdefault(e['key'],{}).setdefault('y',e['defaults']['y']+offset)
    counter=layout.pop('lists_counter',{})
    for sid in ('options','power','clock'):
        if counter:layout.setdefault(sid+'_counter',{}).update(counter)
    for sid in ('shutdown','economy'):
        win=layout.pop(sid+'_window',{})
        if win:layout.setdefault(sid+'_dialog',{}).update(win)
    for sid in PAGES:
        old=layout.pop(sid+'_focus',{})
        if old:
            for e in defs[sid]['elements']:
                if e['key'].startswith(sid+'_focus_'):
                    # The former focus item followed the chosen row. Preserve
                    # its appearance and use its position as a common offset.
                    layout.setdefault(e['key'],{}).update(old)
    return layout


def validate_layout(layout,asset_ids,legacy=False):
    need(isinstance(layout,dict) and len(layout)<=512,'Неверная разметка экранов')
    layout=migrate_layout(layout);known=element_map()
    for i in (2,3):
        old=layout.pop('information_value_'+str(i),None)
        if old is not None:
            for j in (0,1):
                value=copy.deepcopy(old)
                if 'x' in value:value['x']+=150*j
                if 'width' in value:value['width']=max(1,value['width']//2)
                layout.setdefault(f'information_value_{i}_{j}',{}).update(value)
    if legacy:
        for key,value in layout.items():
            if key not in known:continue
            sid,e=known[key]
            if 'children' in PAGES[sid] or e['shape']=='window':continue
            win={**definitions()[sid]['elements'][0]['defaults'],**layout.get(sid+'_dialog',{})}
            if 'x' in value:value['x']-=win['x']
            if 'y' in value:value['y']-=win['y']
    def props(obj,key,nested=False):
        sid,e=known[key];shape=e['shape']
        allowed={'x','y','width','height','tone','visible'}
        if not e.get('live') and shape!='window' and not e.get('only_checked'):allowed.add('z')
        if shape in ('window','rect','image'):allowed.add('stroke')
        if shape in ('window','rect'):allowed.add('fill')
        if shape=='divider':allowed.update(('dot','gap'))
        if shape=='text':
            allowed.update(('font_size','spacing'))
            if not e.get('live'):allowed.add('text')
        if shape=='image' or shape=='window' and e['defaults'].get('resource_id'):
            allowed.update(('resource_id','asset_id'))
            if 'owner_index' in e and not nested:allowed.update(('selected_resource_id','selected_asset_id'))
        if e['defaults'].get('header_shape'):allowed.add('header_shape')
        if e.get('only_selected') and shape=='rect':allowed.update(('focus_mode','focus_anchor','offset_x','offset_y'))
        if 'owner_index' in e and not nested:
            allowed.add('selected')
            if shape=='text':allowed.add('selected_font_size')
        need(isinstance(obj,dict) and set(obj)<=allowed,'Неподдерживаемые свойства элемента '+key)
        for field,value in obj.items():
            if field in NUMBERS:
                lo,hi=NUMBERS[field];need(type(value) is int and lo<=value<=hi,'Неверное значение '+key+' / '+field)
                if field=='selected_font_size':need(value==0 or value>=8,'Размер при выделении: 0 или 8–144')
            elif field=='selected':props(value,key,True)
            elif field=='header_shape':need(value in ('rect','stock'),'Форма плашки: прямоугольник или штатная картинка')
            elif field=='focus_mode':need(value in ('underline','frame','fill'),'Выделение: подчёркивание, рамка или заливка')
            elif field=='focus_anchor':need(value in ('row','text'),'Привязка выделения: строка или надпись')
            elif field=='visible':need(type(value) is bool,'Неверная видимость '+key)
            elif field=='fill':need(value is None or type(value) is int and 0<=value<=255,'Неверная заливка '+key)
            elif field=='text':need(isinstance(value,str) and len(value)<=512 and '\0' not in value,'Неверный текст '+key)
            elif 'resource_id' in field:need(value is None or type(value) is int and 0xb000<=value<=0xb29f,'Ресурс: B000–B29F')
            elif 'asset_id' in field:need(value is None or value in asset_ids,'Картинка элемента не найдена: '+key)
    for key,values in layout.items():
        need(key in known,'Неизвестный элемент экрана: '+str(key))
        props(values,key)
    for sid,p in definitions().items():
        e=p['elements'][0];w={**e['defaults'],**layout.get(e['key'],{})}
        need(0<=w['x'] and 0<=w['y'] and w['x']+w['width']<=758 and w['y']+w['height']<=1024,'Окно должно находиться на экране: '+p['title'])
        for field in p['elements']:
            if not field.get('live'):continue
            for selected in (-1,field.get('owner_index',-2)):
                s=style({'options_layout':layout},field,selected)
                need(0<=s['x']<w['width'] and 0<=s['y']<w['height'],'Начало живого поля должно находиться внутри окна: '+field['key'])
    return layout


def active_screens(c):
    active={key.split('_',1)[0] for key in c.get('options_layout',{}) if key.split('_',1)[0] in PAGES}
    active.update(e['screen'] for e in c['graphics']['elements'] if e['screen'] in PAGES)
    if c.get('text',{}).get('contrast')=='enhanced':active.update(PAGES)
    if c.get('theme')=='minimal':active.update(PAGES)
    for sid in list(active):
        while PAGES[sid].get('parent'):
            sid=PAGES[sid]['parent'];active.add(sid)
    return [sid for sid in PAGES if sid in active]


def focus_geometry(c,e,mode,selected=-1):
    """Use the row's content bounds when turning its underline into a box."""
    sid=e['key'].split('_',1)[0];p=definitions()[sid];base=e['defaults']
    saved=c.get('options_layout',{}).get(e['key'],{});settings={**base,**saved}
    if e.get('owner_index')==selected:settings.update(saved.get('selected',{}))
    owner=e['owner_index'];items=[v for v in p['elements'] if v.get('owner_index')==owner and not v.get('only_selected') and not v.get('only_checked')]
    if settings.get('focus_anchor')=='text':
        item=next((v for v in items if v['shape']=='text'),None)
        if item:
            s=style(c,item,selected)
            if mode=='underline':return dict(x=s['x'],y=s['y']+s['height']+2,width=s['width'],height=base['height'])
            return dict(x=s['x']-6,y=s['y']-6,width=s['width']+12,height=s['height']+12)
    if mode=='underline':return {k:base[k] for k in ('x','y','width','height')}
    bounds=[style(c,v,selected) for v in items if v['shape']=='text' or 'children' in p]
    top=min((v['y'] for v in bounds),default=base['y']-40)-6
    bottom=max((v['y']+v['height'] for v in bounds),default=base['y'])+6
    root=p['elements'][0];win={**root['defaults'],**c.get('options_layout',{}).get(root['key'],{})}
    left=max(0,min(base['x'],min((v['x']-6 for v in bounds),default=base['x'])))
    right=min(win['width'],max(base['x']+base['width'],max((v['x']+v['width']+6 for v in bounds),default=base['x']+base['width'])))
    y=max(0,min(win['height']-1,top));height=max(1,min(win['height'],bottom)-y)
    return dict(x=left,y=y,width=max(1,right-left),height=height)


def style(c,e,selected):
    saved=c['options_layout'].get(e['key'],{});out={**e['defaults'],**saved}
    if e.get('only_selected') and e['shape']=='rect':
        mode=(saved.get('selected',{}).get('focus_mode',out['focus_mode']) if e.get('owner_index')==selected else out['focus_mode'])
        out={**out,**focus_geometry(c,e,mode,selected),**saved}
    if e.get('owner_index')==selected:
        out.update(out.get('selected',{}))
        if out.get('selected_font_size'):out['font_size']=out['selected_font_size']
        if out.get('selected_resource_id') is not None:
            out['resource_id']=out['selected_resource_id'];out.pop('asset_id',None)
        if out.get('selected_asset_id') is not None:out['asset_id']=out['selected_asset_id']
    if out.get('header_shape') and 'header_shape' not in c['options_layout'].get(e['key'],{}):
        if out.get('asset_id') or out.get('resource_id')!=e['defaults'].get('resource_id') or any(r['resource_id']==out.get('resource_id') for r in c.get('graphics',{}).get('replacements',[])):out['header_shape']='stock'
    if out.get('focus_mode')=='frame':
        out['fill']=None
        if 'stroke' not in saved and 'stroke' not in (saved.get('selected',{}) if e.get('owner_index')==selected else {}):out['stroke']=2
    elif out.get('focus_mode')=='fill':
        if 'fill' not in saved and 'fill' not in (saved.get('selected',{}) if e.get('owner_index')==selected else {}):out['fill']=224
    if out.get('focus_mode'):
        out['x']+=out.get('offset_x',0);out['y']+=out.get('offset_y',0)
    return out


def window(c,sid):
    e=definitions()[sid]['elements'][0]
    s=style(c,e,-1)
    return {k:s[k] for k in ('x','y','width','height','visible','fill','tone','stroke')}


def model(c,sid,selected=0):
    p=definitions()[sid];win=window(c,sid);items=[]
    for e in p['elements']:
        s=style(c,e,selected);absolute=s.copy()
        if e['shape']!='window':absolute.update(x=s['x']+win['x'],y=s['y']+win['y'])
        items.append({**e,'style':absolute,'local_style':s})
    return {**p,'elements':items,'window':win}


def _image(c,e,s,bitmap):
    import graphics_firmware as gfx
    assets={a['id']:a for a in c['graphics']['assets']}
    if s.get('header_shape')=='rect':return Image.new('RGBA',(s['width'],s['height']),(s['tone'],)*3+(255,))
    if s.get('asset_id'):
        im=gfx.asset_image(assets[s['asset_id']])[0]
    elif s.get('resource_id'):
        rid=s['resource_id'];replacement=next((r for r in c['graphics']['replacements'] if r['resource_id']==rid),None)
        im=gfx.asset_image(assets[replacement['asset_id']])[0] if replacement else gfx.resource_image(bitmap,rid)
        if replacement:im=im.resize(gfx.resource_image(bitmap,rid).size,Image.Resampling.LANCZOS)
        if e.get('crop') and rid==e['defaults'].get('resource_id'):im=im.crop(tuple(e['crop']))
    else:return Image.new('RGBA',(s['width'],s['height']))
    im=im.resize((s['width'],s['height']),Image.Resampling.LANCZOS)
    if s.get('tone'):
        gray=im.convert('L').point(lambda v:s['tone']+v*(255-s['tone'])//255)
        alpha=im.getchannel('A');im=gray.convert('RGBA');im.putalpha(alpha)
    im.putalpha(im.getchannel('A').point(lambda a:255 if a>=128 else 0));return im


def draw_element(canvas,c,e,s,bitmap):
    import graphics_firmware as gfx
    w,h=s['width'],s['height'];tile=Image.new('RGBA',(w,h));d=ImageDraw.Draw(tile)
    tone=(s['tone'],)*3+(255,);fill=s.get('fill');fill=None if fill is None else (fill,)*3+(255,)
    if e['shape']=='image':
        tile=_image(c,e,s,bitmap)
        if s['stroke']:ImageDraw.Draw(tile).rectangle((0,0,w-1,h-1),outline=tone,width=s['stroke'])
    elif e['shape']=='text':
        font=gfx.text_font(c,s['font_size'])
        for row,line in enumerate(s['text'].split('\n')):
            x=0
            for ch in line:
                d.text((x,row*(s['font_size']+4)),ch,font=font,fill=tone,anchor='lt');x+=font.getlength(ch)+s['spacing']
        if c['text'].get('contrast')=='enhanced':tile.putalpha(tile.getchannel('A').point(lambda a:255-((255-a)*(256-a)//256)))
    elif e['shape']=='divider':
        for x in range(0,w,s['dot']+s['gap']):d.rectangle((x,0,min(w-1,x+s['dot']-1),h-1),fill=tone)
    else:d.rectangle((0,0,w-1,h-1),fill=fill,outline=tone,width=s['stroke'])
    tile.putalpha(tile.getchannel('A').point(lambda a:255 if a>=128 else 0))
    canvas.alpha_composite(tile,(s['x'],s['y']))


def render(c,sid,selected=0,checked=None,*,samples=False,phase='base',bitmap=None,time_format=1,language=9):
    import graphics_firmware as gfx
    bitmap=gfx.original_bitmap() if bitmap is None else bitmap
    p=definitions()[sid];win=window(c,sid);w,h=win['width'],win['height']
    can=Image.new('RGBA',(w,h))
    if not win['visible']:return can
    checked=DEFAULT_CHECKED.get(sid,0) if checked is None else checked
    if phase=='foreground':
        threshold=min([40] if p['checked_count'] else [style(c,e,selected)['z'] for e in p['elements'] if l10n.is_stock(c,e,selected)]+[1000])
        for e in sorted(p['elements'][1:],key=lambda e:style(c,e,selected)['z']):
            s=style(c,e,selected)
            if e.get('only_checked') or e.get('live') or l10n.is_stock(c,e,selected) or not s['visible'] or s['z']<=threshold:continue
            if e.get('only_selected') and e['owner_index']!=selected:continue
            draw_element(can,c,e,s,bitmap)
        can.alpha_composite(gfx.render_layer(c,sid,'front',bitmap).crop((0,0,w,h)))
        return can
    # Window geometry is global; children use coordinates relative to it.
    ws=copy.deepcopy(win);ws.update(x=0,y=0)
    draw_element(can,c,p['elements'][0],ws,bitmap)
    root=style(c,p['elements'][0],selected);root_rid=root.get('resource_id')
    replacement=next((r for r in c['graphics']['replacements'] if r['resource_id']==root_rid),None)
    if root.get('asset_id') or replacement or root_rid and root_rid!=p['elements'][0]['defaults'].get('resource_id'):
        entry={**p['elements'][0],'shape':'image'}
        bgstyle={**root,'x':0,'y':0,'stroke':0}
        can.alpha_composite(_image(c,entry,bgstyle,bitmap))
        for child in p['elements'][1:]:
            if child.get('crop') and child['defaults'].get('resource_id')==root_rid:
                s=child['defaults'];ImageDraw.Draw(can).rectangle((s['x'],s['y'],s['x']+s['width']-1,s['y']+s['height']-1),fill=(255,255,255,255))
    back=gfx.render_layer(c,sid,'back',bitmap).crop((0,0,w,h));can.alpha_composite(back)
    live=[]
    for e in sorted(p['elements'][1:],key=lambda e:style(c,e,selected)['z']):
        s=style(c,e,selected)
        if not s['visible'] or e.get('only_selected') and e['owner_index']!=selected:continue
        if e.get('only_checked'):
            if phase!='checked':continue
            if e['owner_index']!=checked:continue
        elif phase=='checked':continue
        if e.get('live') or l10n.is_stock(c,e,selected):
            live.append((e,s))
            if not samples:continue
            if l10n.is_stock(c,e,selected):s={**s,'text':l10n.text(e['sid'],language)}
            elif sid=='time' and e['key'].endswith('value_2'):s={**s,'text':('<24' if time_format else '<12')+('ч>' if language==9 else 'h>')}
        draw_element(can,c,e,s,bitmap)
    if phase=='checked':
        # Redraw on transparency: only the configured-value indicator belongs
        # to this independent layer, never the window background.
        only=Image.new('RGBA',(w,h))
        for e in p['elements']:
            s=style(c,e,selected)
            if e.get('only_checked') and e['owner_index']==checked and s['visible']:draw_element(only,c,e,s,bitmap)
        return only
    if phase=='mask':
        for e,s in live:
            ImageDraw.Draw(can).rectangle((s['x'],s['y'],s['x']+s['width']-1,s['y']+s['height']-1),fill=(0,0,0,0))
        # Static items above live fields and explicit foreground graphics remain
        # above them in the final mask as well.
        for e in p['elements'][1:]:
            s=style(c,e,selected)
            if e.get('live') or l10n.is_stock(c,e,selected) or e.get('only_checked') or not s['visible']:continue
            if e.get('only_selected') and e['owner_index']!=selected:continue
            if any(s['z']>ls['z'] for _,ls in live):draw_element(can,c,e,s,bitmap)
    if samples:
        front=gfx.render_layer(c,sid,'front',bitmap).crop((0,0,w,h));can.alpha_composite(front)
    return can


def preview(c,sid,selected=0,checked=None,time_format=1,language=9):
    p=PAGES[sid];canvas=Image.new('RGBA',(758,1024),(255,255,255,255))
    if p.get('parent'):
        parent=p['parent'];index=PAGES[parent]['children'].index(sid)
        canvas=preview(c,parent,index,language=language)
    win=window(c,sid);canvas.alpha_composite(render(c,sid,selected,checked,samples=True,time_format=time_format,language=language),(win['x'],win['y']))
    if p.get('checked'):canvas.alpha_composite(render(c,sid,selected,checked,phase='checked'),(win['x'],win['y']))
    if p.get('checked'):canvas.alpha_composite(render(c,sid,selected,checked,phase='foreground'),(win['x'],win['y']))
    return canvas

def foreground_box(c,sid):
    p=definitions()[sid];win=window(c,sid);boxes=[]
    for selected in range(len(p['selections'])):
        threshold=min([40] if p['checked_count'] else [style(c,e,selected)['z'] for e in p['elements'] if l10n.is_stock(c,e,selected)]+[1000])
        for e in p['elements'][1:]:
            s=style(c,e,selected)
            if not e.get('only_checked') and not e.get('live') and not l10n.is_stock(c,e,selected) and s['visible'] and s['z']>threshold:boxes.append((s['x'],s['y'],s['x']+s['width'],s['y']+s['height']))
    for e in c['graphics']['elements']:
        if e['screen']==sid and e['layer']=='front' and e['visible']:boxes.append((e['x'],e['y'],e['x']+e['width'],e['y']+e['height']))
    return bounded_box(boxes,win['width'],win['height']) if boxes else None

def bounded_box(boxes,w,h):
    if not boxes:return (0,0,1,1)
    x=max(0,min(b[0] for b in boxes));y=max(0,min(b[1] for b in boxes))
    return (min(x,w-1),min(y,h-1),max(min(w,max(b[2] for b in boxes)),min(x,w-1)+1),max(min(h,max(b[3] for b in boxes)),min(y,h-1)+1))


def compilation_plan(c):
    result={};cursor=FIRST_RESOURCE
    for sid in active_screens(c):
        p=definitions()[sid];win=window(c,sid);n=len(p['selections']);mult=2 if sid=='time' else 1
        mx=max(0,win['x']-8);my=max(0,win['y']-8)
        box=(mx,my,min(758,win['x']+win['width']+8),min(1024,win['y']+win['height']+320))
        fgbox=foreground_box(c,sid)
        result[sid]={'screen':sid,'window':win,'states':n,'multiplier':mult,'base':cursor,'checked':0,'foreground':0,'foreground_box':fgbox or (0,0,1,1),'mask':0,'mask_box':box}
        cursor+=n*mult
        if p['checked_count']:
            result[sid]['checked']=cursor;cursor+=p['checked_count']*2
        if fgbox is not None:result[sid]['foreground']=cursor;cursor+=n*mult
    need(cursor<=4096,'Слишком много графических состояний')
    return result


def bitmap_records(c,bitmap):
    import graphics_firmware as gfx
    for sid,p in compilation_plan(c).items():
        for state in range(p['states']):
            for fmt in range(p['multiplier']):
                yield p['base']+state*p['multiplier']+fmt,gfx.keyed(render(c,sid,state,bitmap=bitmap,time_format=fmt))
                if p['foreground']:
                    yield p['foreground']+state*p['multiplier']+fmt,gfx.keyed(render(c,sid,state,phase='foreground',bitmap=bitmap).crop(p['foreground_box']))
                if p['mask']:
                    parent=PAGES[sid].get('parent');idx=PAGES[parent]['children'].index(sid) if parent else 0
                    full=preview(c,parent,idx) if parent else Image.new('RGBA',(758,1024),(255,255,255,255))
                    full.paste(render(c,sid,state,phase='mask',bitmap=bitmap,time_format=fmt),(p['window']['x'],p['window']['y']))
                    yield p['mask']+state*p['multiplier']+fmt,gfx.keyed(full.crop(p['mask_box']))
        if p['checked']:
            for checked in range(definitions()[sid]['checked_count']):
                for selected in range(2):
                    yield p['checked']+checked*2+selected,gfx.keyed(render(c,sid,checked if selected else -1,checked,phase='checked',bitmap=bitmap))
