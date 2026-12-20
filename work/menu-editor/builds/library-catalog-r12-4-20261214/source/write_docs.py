"""Write the evidence-based final build report from verified artifacts."""
import json,hashlib
from native_sleep import HERE,BASE_HASH,BASE_DIR

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    import genre_reference
    genre_reference.create()
    suite=json.loads((HERE/'suite-results.json').read_text());assert len(suite)==20 and all(x['exit_code']==0 for x in suite)
    checks={p.name.removesuffix('-verification.json'):json.loads(p.read_text(encoding='utf-8')) for p in HERE.glob('*-verification.json')}
    stress=checks['catalog-stress'];assert stress['passed'];sleep=json.loads((HERE/'sleep-check/sleep-verification.json').read_text());assert sleep['passed']
    methods=sum(c['methods'] for c in checks.values())+sleep['methods'];reg=json.loads((HERE/'regressions.json').read_text());cases=sum(x['arm_cases'] for x in reg.values())
    meta={v:json.loads((HERE/(v+'.json')).read_text()) for v in ('SYSTEM','SYSTEM00')}
    imports=['# Внешние зависимости ARM-модуля R12.4','', 'BASE.RKW — монолитный ARM raw-образ со своими RKW-заголовком/CRC, без PE/ELF import table. `picker.o` — ARM ELF relocatable; `module.py` проверяет и разрешает его релокации. Неопределённые символы приводят к остановке сборки. API ниже связывается по проверенным сигнатурам штатной прошивки; таблицы с точными вариантными адресами сохраняются в SYSTEM/api.h и SYSTEM00/api.h.', '', '| API | SYSTEM | SYSTEM00 |','|---|---|---|']
    names=['normalize','cat_memclear','catalog_original','timer_set','timer_kill','book_new','book_free','book_name','book_dir','book_id','book_info','book_parse','book_info_path','app_launch']
    for n in names:imports.append(f"| {n} | `{meta['SYSTEM']['api'][n]:#x}` | `{meta['SYSTEM00']['api'][n]:#x}` |")
    (HERE/'E-imports.md').write_text('\n'.join(imports)+'\n',encoding='utf-8')
    src=(HERE/'catalog.c').read_text('utf8')
    keys=json.loads('['+src.split('static const char*keys[]={')[1].split('};')[0]+']')
    names=json.loads('['+src.split('static const U16*names[]={')[1].split('};')[0].replace('u"','"')+']')
    standard=set((HERE/'fb2-schema-codes.txt').read_text().splitlines())
    assert len(set(keys))==len(names)==224 and len(standard)==186 and standard<=set(keys)
    table=['# Словарь жанров библиотеки DEXP R12.4','','[Схема FB2](https://github.com/gribuser/fb2/blob/master/FictionBook.xsd) допускает несколько элементов genre. Их значения перечислены в [FictionBookGenres.xsd](https://github.com/gribuser/fb2/blob/master/FictionBookGenres.xsd). Здесь приведены все 186 кодов этой редакции и 38 дополнительных. Русские подписи выбраны для экрана читалки.','','Для быстрого поиска в документе нажмите Ctrl+F и введите код. Если кода нет в таблице, прошивка сохраняет его как название жанра. Книги без жанра доступны в последней группе. Индекс R12.3 совместим с R12.4.']
    for official,heading in [(True,'Коды из схемы FB2'),(False,'Дополнительные коды')]:
        table.extend(['','## '+heading,'','| Код | Подпись на читалке |','|---|---|'])
        table.extend('| `'+key+'` | '+name+' |' for key,name in sorted(zip(keys,names)) if (key in standard)==official)
    (HERE/'GENRES.md').write_text('\n'.join(table)+'\n','utf8')
    report=f'''# DEXP S31 R12.4 — сквозная навигация в списках

Тестовая версия на базе R11.1, SHA-256 `{BASE_HASH}`. Устройство не перепрошивалось.

## Наблюдения и выводы

E-001. На устройстве владелец наблюдал возврат к началу той же страницы в «Файлах». Короткая история не позволила проверить такое поведение на устройстве. test_continuous.py воспроизводит возврат на ARM R12.3 для файлов и двух обработчиков BookShelf.

F-001. В «Файлах» хранятся абсолютный номер для каждого уровня папки и индекс строки от нуля. Для перехода через край требуется заново получить записи соседней страницы. В SYSTEM обработчик 0x60041f74 вызывает 0x60047e3c. При пересечении границы новый код вызывает 0x60046d60 и 0x60041258 для повторной загрузки и построения строк. Внутри страницы сохранены штатные сообщения 0x4027. Команды влево и вправо не изменены.

F-002. Штатный список книг и история используют один обработчик. У них абсолютный номер начинается с нуля, а строка на странице с единицы. В обработчиках 0x600f1068 и 0x600f4e00 после шага вычисляется остаток от деления индекса на штатный размер страницы плюс единица. На первом и последнем элементах стрелка за пределы списка не уводит. Режим сетки обложек не изменён. Адреса SYSTEM00 приведены в SYSTEM00.json, catalog.continuous.

P-001. Стрелка → выбор соседнего элемента → при смене страницы загрузка записей папки → выделение → штатное подтверждение. В тестах после переходов проверены номера 16 и 15 в командах открытия. Вывод на экран, доступ к носителям, обработка оконных сообщений и конечный запуск файла подменены. Тесты continuous-verification.json включают пустой список, одну запись, размеры страницы 8, 10 и 12, точное и неполное заполнение, переходы в обе стороны. Эмулятор не подтверждает отклик физической клавиатуры.

P-002. Заголовок корня установлен в «Библиотека». Формат индекса, словарь жанров и логика USB сохранены из R12.3. Смена версии не требует пересборки индекса R12.3.

## Проверки

{methods} методов ARM, {cases} проверок разметки, 20 программ. См. suite-results.json и navigation-verification.json. Обе сборки проверены с индексом на 10 000 книг. Длинные названия проверяются полностью в индексе и с допустимым сокращением на экране. Файловая система, отрисовка, таймеры и запуск движка заменены в тестах. Эскизы отражают команды рисования. Электронная бумага, реальная клавиатура и скорость носителя не эмулируются. Ограничения и план проверки приведены в README.md и CATALOG-TESTING.md.
'''
    (HERE/'2026-12-14_reverse-dexp-library-r12-4-report.md').write_text(report,encoding='utf-8');print('report',methods,'ARM methods',cases,'layout checks')
if __name__=='__main__':main()
