"""Paint emitted ARM API calls into review images; these are not device captures."""
import json,struct,sys
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'menu-editor'));sys.path.append(str(HERE.parent/'dexp-minimal-r4'))
import firmware as fw,graphics_firmware as gfx,minimal_theme as theme
from check_reader import cpu,WIN,LST,KEY,SP,STOP

C=json.loads((HERE.parent/'menu-editor/projects/minimal-all-screens-r6-20261203.json').read_text(encoding='utf-8'))['config']
BASE=(HERE/'SYSTEM-patched.rkw').read_bytes()
META=json.loads((HERE/'SYSTEM-theme-plan.json').read_text(encoding='utf-8'))
API=META['reader']['api']
SKINS=theme.resource_images(C,gfx.original_bitmap())
for r in C["graphics"]["replacements"]:
    asset=next(a for a in C["graphics"]["assets"] if a["id"]==r["asset_id"])
    SKINS[r["resource_id"]]=gfx.asset_image(asset)[0].convert("L")
SIDS=fw.resource_file('RESOURCE/SID/STRINGID.BIN')
SI=struct.unpack_from('<I',SIDS,0x28+9*32+8)[0]


def sid(value):
    n,o=struct.unpack_from('<II',SIDS,SI+(value-0xa000)*8)
    return SIDS[o:o+n].decode('utf-16le').rstrip('\0')


def find_sid(text):
    return next(i for i in range(0xa000,0xa358) if sid(i)==text)


def utf(a,ptr):
    out=[]
    for i in range(256):
        value=a.read(ptr+i*2,2)
        if not value:break
        out.append(chr(value))
    return ''.join(out)


def put_utf(a,ptr,text):
    for i,ch in enumerate((text+'\0').encode('utf-16le')):a.write(ptr+i,ch,1)


def background():
    im=Image.new('L',(758,1024),255);d=ImageDraw.Draw(im)
    font=ImageFont.truetype('C:/Windows/Fonts/times.ttf',25)
    words=('Чтение книги. Текст страницы остаётся под меню. '
           'Выберите подходящий вариант и подтвердите выбор. ').split()
    row='';y=70
    while y<980:
        for word in words:
            if d.textlength(row+' '+word,font=font)>680:
                d.text((32,y),row,font=font,fill=160);y+=36;row=''
                if y>=980:break
            row+=((' ' if row else '')+word)
    status(im)
    return im


def status(im):
    d=ImageDraw.Draw(im);d.rectangle((0,0,757,36),fill=0)
    def clipped(x,y,text,width):
        layer=Image.new('L',(width,29),0);ImageDraw.Draw(layer).text((0,0),text,font=gfx.text_font(C,22),fill=255,anchor='lt');im.paste(layer,(x,y))
    clipped(13,8,'Пример названия книги',384)
    clipped(430,8,'9/677',160);clipped(590,8,'18:01',124)
    im.paste(SKINS[0xb508],(713,8))


def attach(a,im):
    def draw_text(z,kind):
        s=z.r[13];text=utf(z,z.read(s)) if kind else sid(z.read(s))
        width=z.r[3];font=z.read(s+4);tone=z.read(z.read(s+8)+3,1)
        # Native APIs clip labels to their width; same project font is used here.
        layer=Image.new('L',(max(1,width),font+5),255-tone)
        ImageDraw.Draw(layer).text((0,0),text,font=gfx.text_font(C,font),fill=tone,anchor='lt')
        im.paste(layer,(z.r[1],z.r[2]))
    def bitmap(z):
        resource=SKINS.get(z.r[2]) or gfx.resource_image(gfx.original_bitmap(),z.r[2]).convert('L')
        im.paste(resource,(z.r[0],z.r[1]))
    a.stubs[API['bitmap']]=bitmap
    a.stubs[API['clear']]=lambda z:None
    a.stubs[API['sid_draw']]=lambda z:draw_text(z,0)
    a.stubs[API['utf_draw']]=lambda z:draw_text(z,1)
    a.stubs[API['sid_width']]=lambda z:z.r.__setitem__(0,round(gfx.text_font(C,z.r[1]).getlength(sid(z.r[2]))))
    a.stubs[API['utf_width']]=lambda z:z.r.__setitem__(0,round(gfx.text_font(C,z.r[1]).getlength(utf(z,z.r[0]))))


def menu(name,title,items,selected):
    im=background();a=cpu(BASE);a.r[0]=WIN
    a.write(WIN+0x1c,0x100000);a.write(WIN+0x2c,find_sid(title),2)
    a.write(LST+0x2c,len(items));a.write(LST+0x24,selected,2);a.write(LST+0x28,selected+1,2)
    for i,text in enumerate(items):
        ptr=0x71030000+i*256;put_utf(a,ptr,text);a.write(0x71020000+i*16+4,ptr)
    a.stubs[API['getitem']]=lambda z:z.r.__setitem__(0,0x71020000+z.r[1]*16)
    a.stubs[API['angle_get']]=lambda z:z.r.__setitem__(0,0)
    a.stubs[API['format_get']]=lambda z:z.r.__setitem__(0,3)
    attach(a,im);a.run(META['reader']['properties']['entry'],{STOP})
    im.save(HERE/('preview-reader-'+name+'.png'));return im


def main():
    cases=[('size','Размер шрифта',['XXS','XS','S','M','L','XL','XXL','XXXL','Выход'],3),
           ('font','Тип шрифта',['Arial','Consola','Corbel','Times New Roman','Trebuc','Verdana','Сбросить шрифт','Выход'],4),
           ('spacing','Интервалы',['Маленький','Нормальный','Большой','Выход'],1),
           ('margins','Поля',['Маленький','Нормальный','Большой','Выход'],1),
           ('slide','Слайд-шоу',['Выкл.','10 с','20 с','30 с','1 мин.','2 мин.','Выход'],0),
           ('inverse','Инверсный режим',['Выкл.','Вкл.','Выход'],0),
           ('refresh','Обновление экрана',['Каждую страницу','Каждые 3 страницы','Каждые 5 страниц','Выход'],1),
           ('rotate','Поворот экрана',['Повернуть вправо','Повернуть влево','Выход'],1)]
    images=[]
    for name,title,items,selected in cases:images.append(menu(name,title,items,selected))
    im=background();im.save(HERE/'preview-reader-header.png')
    images.append(im)
    sheet=Image.new('RGB',(3*379,3*536),'#dddddd');d=ImageDraw.Draw(sheet)
    for i,im in enumerate(images):
        xx=i%3*379;yy=i//3*536
        d.text((xx+8,yy+5),cases[i][0] if i<len(cases) else 'header',fill='black')
        sheet.paste(im.resize((379,512)),(xx,yy+24))
    sheet.save(HERE/'preview-reader-overview.png')
    a=cpu(BASE);a.r[:2]=[WIN,KEY];put_utf(a,KEY,'123');im=background();attach(a,im)
    a.run(META['reader']['goto']['entry'],{STOP});im.save(HERE/'preview-reader-goto.png')
    # Header strip at native scale makes vertical alignment easy to inspect.
    background().crop((0,0,758,50)).save(HERE/'preview-reader-header-strip.png')


if __name__=='__main__':main()
