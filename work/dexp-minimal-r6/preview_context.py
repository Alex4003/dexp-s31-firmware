"""Review the actual emitted context-menu and USB paint calls."""
from PIL import Image,ImageDraw
from preview_reader import HERE,BASE,META,API,SKINS,cpu,attach,put_utf,find_sid,WIN,LST,STOP,background


def context(name,canon,title,items,selected):
    im=background();a=cpu(BASE);a.r[0]=WIN
    a.write(WIN+0x1c,0x100000);a.write(WIN+0x2c,find_sid(title),2)
    a.write(LST+0x2c,len(items));a.write(LST+0x24,selected,2);a.write(LST+0x28,selected+1,2)
    for i,text in enumerate(items):
        ptr=0x71030000+i*256;put_utf(a,ptr,text);a.write(0x71020000+i*16+4,ptr)
    a.stubs[API['getitem']]=lambda z:z.r.__setitem__(0,0x71020000+z.r[1]*16)
    attach(a,im)
    entry=next(e['entry'] for e in META['browser']['entry_edits'] if e['canonical']==canon)
    a.run(entry,{STOP});im.save(HERE/('preview-context-'+name+'.png'));return im


def main():
    images=[context('books',0x600f3b0c,'Меню',['Избранное','Поиск','Все файлы','Список','Обложки','Выход'],3),
            context('files',0x60043990,'Опции',['Поиск','Удалить','Память','Карта','Выход'],0),
            context('history',0x60044960,'Меню',['Удалить','Удалить все','Выход'],0)]
    a=cpu(BASE);a.r[0]=WIN;a.write(LST+6,0xa2af,2);a.write(LST,0xb1aa,2)
    im=background();attach(a,im);a.run(META['repairs']['waiting']['entry'],{STOP});im.save(HERE/'preview-reader-bookmark.png')
    images.append(SKINS[0xb1e6])
    a=cpu(BASE);a.r[0]=WIN;im=Image.new('L',(758,1024),255);attach(a,im)
    a.run(META['reader']['usb']['entry'],{STOP});im.save(HERE/'preview-usb-updating.png');images.append(im)
    sheet=Image.new('RGB',(3*379,2*536),'#dddddd');d=ImageDraw.Draw(sheet)
    for i,im in enumerate(images):
        x=i%3*379;y=i//3*536;d.text((x+8,y+5),('books','files','history','power on','USB')[i],fill='black')
        sheet.paste(im.resize((379,512)),(x,y+24))
    sheet.save(HERE/'preview-context-overview.png')
    SKINS[0xb1e6].save(HERE/'preview-power-on.png')


if __name__=='__main__':main()
