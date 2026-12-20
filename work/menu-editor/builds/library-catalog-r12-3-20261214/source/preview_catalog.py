"""Layout projections of actual ARM catalogue draw calls using shipped assets."""
from io import BytesIO
import json
from PIL import Image,ImageDraw,ImageFont
from native_sleep import HERE,BASE_DIR,fw
from test_catalog import CatalogH,fb2
from graphics_firmware import resource_image

def main():
    m=json.loads((BASE_DIR/'manifest.json').read_text());image=(BASE_DIR/m['image_filename']).read_bytes();vol=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=vol.files()
    def read(p):return vol.read(entries[p][1],entries[p][2])
    bmp=read('RESOURCE/BID/BMP0.BIN');font=read('FONT/UIFONT.TTF')
    def render(h,w,name):
        h.draws.clear();h.fills.clear();h.bitmaps.clear();h.call('paint',w);im=Image.new('RGBA',(758,1024),'white')
        for x,y,rid,angle in h.bitmaps:im.alpha_composite(resource_image(bmp,rid),(x,y))
        d=ImageDraw.Draw(im)
        for rect,value in h.fills:
            if rect:
                x,y,width,height=rect;d.rectangle((x,y,x+width-1,y+height-1),fill=(value,value,value,255))
        for line in h.draws:
            f=ImageFont.truetype(BytesIO(font),line['font']);s=line['text'];box=d.textbbox((0,0),s,font=f);d.text((line['x'],line['y']-box[1]),s,font=f,fill='white' if line['color'][1] else 'black')
        im.convert('RGB').save(HERE/name);print(name,flush=True)
    h=CatalogH('SYSTEM')
    books=[('Солярис','Станислав Лем','sf_space'),('Пикник на обочине','Братья Стругацкие','sf'),('Капитанская дочка','Александр Пушкин','prose_rus_classic'),('Преступление и наказание','Фёдор Достоевский','prose_rus_classic'),('Двадцать тысяч лье под водой','Жюль Верн','adventure'),('Человек, который смеётся','Виктор Гюго','prose_classic'),('Остров сокровищ','Роберт Стивенсон','adventure'),('Длинное название книги, которое должно помещаться в строку каталога','Лемур','novel_new'),('Рассказы','Антон Чехов','prose_rus_classic')]
    for i,(title,author,genre) in enumerate(books):h.add(f'D:\\Книги\\{author}\\{i}.fb2',fb2(title,(author,),(genre,)))
    for i,code in enumerate(['adv_geo','antique_east','antique_european','child_sf','det_espionage','dystopian','foreign_children']):
        h.add(f'D:\\Книги\\Примеры\\genre{i}.fb2',fb2(f'Пример {i}',('Сборник',),(code,)))
    h.add('E:\\Без метаданных.txt',b'text');r=h.start();h.finish_scan(r)
    for _ in range(1):h.call('key',r,0x16,0)
    assert h.rd(h.rd(r+24)+0x80)==3
    render(h,r,'preview-catalog-root.png')
    for i,name in [(0,'all'),(1,'authors'),(2,'genres'),(3,'folders')]:
        w=h.choose(r,i);render(h,w,'preview-catalog-'+name+'.png');h.call('key',w,6,0)
    h.cleanup()
if __name__=='__main__':main()
