"""Derive consistent, editable native layouts from the supplied project."""
import copy
import json
from pathlib import Path
import sys
from PIL import Image,ImageDraw

HERE=Path(__file__).resolve().parent
EDITOR=HERE.parent/'menu-editor'
sys.path.insert(0,str(EDITOR))
import firmware as fw
import native_screens as scenes
import graphics_firmware as gfx

NAME='minimal-all-screens-20261203'

def project():
    raw=Path(r'%USERPROFILE%\Downloads\dexp-menu-project (4).json').read_bytes()
    (HERE/'user-project.json').write_bytes(raw)
    c=fw.validate(json.loads(raw)['config'])
    c['theme']='minimal'
    c['dividers']['enabled']=False
    c['header'].update(x=0,y=0,width=378,height=64)
    c['focus'].update(mode='frame',offset_x=-16,offset_y=0,width=680,height=68,border=3)
    layout=c['options_layout']={}
    def setp(key,**values):layout.setdefault(key,{}).update(values)
    for sid,p in scenes.definitions().items():
        is_list='children' in p
        for e in p['elements']:
            key=e['key']
            if e['shape']=='divider' or e['shape']=='image' and not e['defaults'].get('header_shape'):
                setp(key,visible=False)
            if e.get('only_selected'):
                setp(key,focus_mode='frame',focus_anchor='text',stroke=2,offset_x=0,offset_y=0)
            if e['shape']=='text':
                setp(key,tone=0,spacing=0,font_size=18 if not is_list else 26)
                if 'owner_index' in e:setp(key,selected_font_size=20 if not is_list else 29)
        if is_list:
            for e in p['elements']:
                if e['defaults'].get('header_shape'):setp(e['key'],visible=False,header_shape='rect')
            setp(sid+'_plate_0',visible=True,x=0,y=0,width=378 if sid=='options' else 758,height=64,header_shape='rect',tone=0)
            setp(sid+'_title_0',visible=sid=='options',x=24,y=16,width=700,height=36,font_size=26,tone=255)
            if sid!='options':setp(sid+'_title_1',visible=True,x=24,y=16,width=700,height=36,font_size=26,tone=255)
            for i in range(len(p['selections'])):
                y=112+i*108
                setp(f'{sid}_row_{i}',x=48,y=y,width=650,height=42)
                setp(f'{sid}_focus_{i}',x=32,y=y-14,width=680,height=68,stroke=3)
            setp(sid+'_counter',visible=False)
            continue
        cols=p.get('columns',1)
        if sid in ('time','date'):height=370
        elif sid=='information':height=456
        elif 'message' in p:height=312
        else:height=120+((len(p['values'])+cols-1)//cols)*64
        width=560
        setp(sid+'_dialog',x=(758-width)//2,y=(1024-height)//2,width=width,height=height,stroke=2,tone=0,fill=255)
        setp(sid+'_dialog_plate',x=2,y=2,width=width-4,height=54,header_shape='rect',tone=0,visible=True)
        setp(sid+'_dialog_title',x=18,y=18,width=width-36,height=30,font_size=18,tone=255)
        if sid in ('time','date'):
            for i in range(3):
                xx=24+i*174
                setp(f'{sid}_field_{i}',x=xx,y=94,width=154,height=26,font_size=16)
                setp(f'{sid}_value_{i}',x=xx,y=134,width=154,height=36,font_size=18,selected_font_size=20)
                setp(f'{sid}_focus_value_{i}',x=xx-6,y=122,width=166,height=58)
            for i in range(2):
                setp(f'{sid}_choice_{i}',x=28,y=224+i*64,width=500,height=34)
                setp(f'{sid}_focus_{i}',x=16,y=212+i*64,width=528,height=54)
        elif sid=='information':
            for i in range(4):
                yy=80+i*70
                setp(f'{sid}_field_{i}',x=24,y=yy,width=512,height=26,font_size=16)
                if i<2:setp(f'{sid}_value_{i}',x=24,y=yy+28,width=512,height=26,font_size=16)
                else:
                    for j in (0,1):setp(f'{sid}_value_{i}_{j}',x=24+j*256,y=yy+28,width=246,height=26,font_size=16)
            setp(sid+'_choice_0',x=28,y=386,width=500,height=34)
            setp(sid+'_focus_0',x=16,y=374,width=528,height=54)
        else:
            message='message' in p
            if message:setp(sid+'_message',x=24,y=92,width=512,height=36,font_size=18)
            for i in range(len(p['values'])):
                xx=28+(i%cols)*270;yy=(170 if message else 96)+(i//cols)*64
                setp(f'{sid}_choice_{i}',x=xx,y=yy,width=242 if cols==2 else 500,height=34)
                setp(f'{sid}_focus_{i}',x=xx-10,y=yy-10,width=260 if cols==2 else 520,height=54)
    return fw.validate(c)

def main_preview(c,selected=1):
    im=fw.background(c).convert('RGBA');d=ImageDraw.Draw(im)
    d.text((24,16),'Меню',font=gfx.text_font(c,26),fill='white')
    d.text((400,20),c['date_separator'].join(('03','12','2026')),font=gfx.text_font(c,28),fill='black')
    d.text((190,93),'13:33',font=gfx.text_font(c,80),fill='black')
    active=[r for r in c['rows'] if r['enabled']]
    for i,r in enumerate(active):
        if i==selected:
            x=r['x']+c['focus']['offset_x'];y=r['focus_y']
            d.rectangle((x,y,x+679,y+67),outline='black',width=3)
        d.text((r['x'],r['y']),r['label'],font=gfx.text_font(c,r['selected_font_size'] if i==selected else r['font_size']),fill='black')
    return im

def main():
    c=project()
    out=EDITOR/'projects'/(NAME+'.json')
    out.write_text(json.dumps({'name':'Минимализм · все разделы','config':c},ensure_ascii=False,indent=2),encoding='utf-8')
    main_preview(c).save(HERE/'preview-main.png')
    for sid in scenes.PAGES:scenes.preview(c,sid).save(HERE/f'preview-{sid}.png')
    print(json.dumps({'project':str(out),'layout_elements':len(c['options_layout']),'screens':len(scenes.PAGES)},ensure_ascii=False))

if __name__=='__main__':main()
