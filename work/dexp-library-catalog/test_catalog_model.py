import unittest,json,time
from io import BytesIO
from zipfile import ZipFile
from catalog_model import *
from pathlib import Path
HERE=Path(__file__).resolve().parent
def fb2():
    return '''<?xml version="1.0" encoding="windows-1251"?><FictionBook xmlns="http://www.gribuser.ru/xml/fictionbook/2.0"><description><title-info><genre>sf</genre><genre>adventure</genre><author><first-name>Аркадий</first-name><last-name>Стругацкий</last-name></author><author><first-name>Борис</first-name><last-name>Стругацкий</last-name></author><book-title>Тестовая книга</book-title></title-info><document-info><author><nickname>Оцифровщик</nickname></author></document-info></description><body><section><p>Текст</p></section></body></FictionBook>'''.encode('cp1251')
def epub():
    stream=BytesIO()
    with ZipFile(stream,'w') as z:
        z.writestr('META-INF/container.xml','<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>')
        z.writestr('OEBPS/content.opf','<package xmlns="http://www.idpf.org/2007/opf"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Пример EPUB</dc:title><dc:creator>Автор Один</dc:creator><dc:creator>Автор Два</dc:creator><dc:subject>Фантастика</dc:subject><dc:subject>Приключения</dc:subject></metadata></package>')
    return stream.getvalue()
class Tests(unittest.TestCase):
    def test_fb2_book_authors_genres_and_encoding(self):
        b=fb2_metadata(fb2(),'D:\\Книги\\пример.fb2');self.assertEqual(b.title,'Тестовая книга')
        self.assertEqual(b.authors,('Стругацкий Аркадий','Стругацкий Борис'));self.assertEqual(b.genres,('sf','adventure'));self.assertNotIn('Оцифровщик',str(b.authors))
    def test_epub_multiple_creators_subjects(self):
        b=epub_metadata(epub(),'E:\\Книги\\пример.epub');self.assertEqual(b.authors,('Автор Один','Автор Два'));self.assertEqual(len(b.genres),2)
    def test_full_key_case_whitespace_prefix_and_yo(self):
        books=[Book(str(i),'',authors=(a,)) for i,a in enumerate(('Лемур','Лем',' лем  ','Лём'))]
        gs=groups(books,'authors');self.assertEqual(len(gs),3);self.assertEqual(next(g['book_ids'] for g in gs if key(g['label'])=='лем'),[1,2])
    def test_multiple_memberships_same_book_no_physical_moves(self):
        b=fb2_metadata(fb2(),'D:\\Фантастика\\Книга.fb2');original=b.path
        self.assertEqual([g['book_ids'] for g in groups([b],'authors')],[[0],[0]])
        self.assertEqual([g['book_ids'] for g in groups([b],'genres')],[[0],[0]]);self.assertEqual(b.path,original)
    def test_unknown_and_volumes_are_distinct(self):
        books=[Book('D:\\Книги\\a.txt','a'),Book('E:\\Книги\\a.txt','a')]
        self.assertEqual(groups(books,'authors')[0]['book_ids'],[0,1]);self.assertEqual(groups(books,'genres')[0]['label'],'Без жанра');self.assertEqual(len(groups(books,'folders')),2)
    def test_group_10000_records_and_budget_model(self):
        books=[Book(f'D:\\Книги\\Раздел{i%20}\\book{i:05}.fb2',f'Книга {i}',(f'Автор {i%500}',),(f'Жанр {i%20}',)) for i in range(10000)]
        start=time.perf_counter();a=groups(books,'authors');g=groups(books,'genres');f=groups(books,'folders')
        self.assertEqual((len(a),len(g),len(f)),(500,20,20));self.assertEqual(sum(len(x['book_ids']) for x in a),10000)
        sizing=packed_budget_model(books);sizing['host_model_grouping_seconds']=round(time.perf_counter()-start,6)
        (HERE/'sizing-10000.json').write_text(json.dumps(sizing,ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    (HERE/'model-verification.json').write_text(json.dumps({'passed':r.wasSuccessful(),'methods':r.testsRun,'environment':'host Python; not reader CPU','firmware_modified':False,'fixture_books':'synthetic FB2/EPUB only'},indent=2),encoding='utf-8');raise SystemExit(0 if r.wasSuccessful() else 1)
