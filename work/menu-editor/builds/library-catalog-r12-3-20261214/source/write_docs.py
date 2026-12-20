"""Write the evidence-based final build report from verified artifacts."""
import json,hashlib
from native_sleep import HERE,BASE_HASH,BASE_DIR

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    import genre_reference
    genre_reference.create()
    suite=json.loads((HERE/'suite-results.json').read_text());assert len(suite)==19 and all(x['exit_code']==0 for x in suite)
    checks={p.name.removesuffix('-verification.json'):json.loads(p.read_text(encoding='utf-8')) for p in HERE.glob('*-verification.json')}
    stress=checks['catalog-stress'];assert stress['passed'];sleep=json.loads((HERE/'sleep-check/sleep-verification.json').read_text());assert sleep['passed']
    methods=sum(c['methods'] for c in checks.values())+sleep['methods'];reg=json.loads((HERE/'regressions.json').read_text());cases=sum(x['arm_cases'] for x in reg.values())
    meta={v:json.loads((HERE/(v+'.json')).read_text()) for v in ('SYSTEM','SYSTEM00')}
    imports=['# Внешние зависимости ARM-модуля R12.3','', 'BASE.RKW — монолитный ARM raw-образ со своими RKW-заголовком/CRC, без PE/ELF import table. `picker.o` — ARM ELF relocatable; `module.py` проверяет и разрешает его релокации. Неопределённые символы приводят к остановке сборки. API ниже связывается по проверенным сигнатурам штатной прошивки; таблицы с точными вариантными адресами сохраняются в SYSTEM/api.h и SYSTEM00/api.h.', '', '| API | SYSTEM | SYSTEM00 |','|---|---|---|']
    names=['normalize','cat_memclear','catalog_original','timer_set','timer_kill','book_new','book_free','book_name','book_dir','book_id','book_info','book_parse','book_info_path','app_launch']
    for n in names:imports.append(f"| {n} | `{meta['SYSTEM']['api'][n]:#x}` | `{meta['SYSTEM00']['api'][n]:#x}` |")
    (HERE/'E-imports.md').write_text('\n'.join(imports)+'\n',encoding='utf-8')
    src=(HERE/'catalog.c').read_text('utf8')
    keys=json.loads('['+src.split('static const char*keys[]={')[1].split('};')[0]+']')
    names=json.loads('['+src.split('static const U16*names[]={')[1].split('};')[0].replace('u"','"')+']')
    standard=set((HERE/'fb2-schema-codes.txt').read_text().splitlines())
    assert len(set(keys))==len(names)==224 and len(standard)==186 and standard<=set(keys)
    table=['# Словарь жанров библиотеки DEXP R12.3','','[Схема FB2](https://github.com/gribuser/fb2/blob/master/FictionBook.xsd) допускает несколько элементов genre. Их значения перечислены в [FictionBookGenres.xsd](https://github.com/gribuser/fb2/blob/master/FictionBookGenres.xsd). Здесь приведены все 186 кодов этой редакции и 38 дополнительных. Русские подписи выбраны для экрана читалки.','','Для быстрого поиска в документе нажмите Ctrl+F и введите код. Если кода нет в таблице, прошивка сохраняет его как название жанра. Книги без жанра доступны в последней группе. После смены прошивки обновите каталог.']
    for official,heading in [(True,'Коды из схемы FB2'),(False,'Дополнительные коды')]:
        table.extend(['','## '+heading,'','| Код | Подпись на читалке |','|---|---|'])
        table.extend('| `'+key+'` | '+name+' |' for key,name in sorted(zip(keys,names)) if (key in standard)==official)
    (HERE/'GENRES.md').write_text('\n'.join(table)+'\n','utf8')
    report=f'''# DEXP S31 R12.3 — навигация, жанры и обновление библиотеки

Тестовая версия на базе R11.1, SHA-256 `{BASE_HASH}`. Устройство не перепрошивалось.

## Наблюдения и выводы

E-001. Владелец передал последовательность 34, 32. В тесте 12 на ARM R12.2 четыре события дают позиции 1, 0, 1, 0. В R12.3 код 32 исключён из списка направлений, как в главном меню. Тест 08 проверяет четыре раздела и корень. Боковые кнопки сохранены. Диагностическая строка убрана.

E-002. Словарь из 224 кодов применяется при сканировании. Тест 09 проверяет семь кодов с фото, неизвестный код, книгу без жанра и переход на вторую страницу. Тест 14 сканирует 224 примера и проверяет весь список из [схемы FB2](https://github.com/gribuser/fb2/blob/master/FictionBookGenres.xsd), включая дополнительные примеры с двух последующих снимков владельца. Ранжирование кириллицы применяется только к группам жанров.

P-001. MediaSortSheduleHandle, сообщение 0x833D → штатный обход → вызов перед финальным уведомлением 1000,1 (SYSTEM 0x6004ce30, SYSTEM00 0x6004ce20) → загрузка или повторное использование модуля → catalog_usb → прежнее уведомление. Автоматическая обработка синхронная. Применяется при запуске этой штатной процедуры, включая отключение USB. Повторная отрисовка не запускает сканирование. При недоступной D обход прерывается. Набор записей открытого списка остаётся действительным до выхода из него. Переход на новое поколение происходит при действии в корне или новом входе. Тесты 09, 10, 13 исполняют переходник и сканер с подменой уведомления, файловой системы и выделения памяти. Проверены холодная загрузка, повторный запуск с картой, отсутствие модуля, недоступная память и отказ записи. Реальные USB, планировщик, запас стека, время ожидания и извлечение карты требуют аппаратной проверки.

P-002. Вторая строка главного меню получает UTF-16 «Библиотека», другие строки используют исходную функцию SID. Тест 11 проверяет передачу аргументов. verify_history.py сверяет точки вызова, разделение истории и переходы по обоим вариантам ARM. В шапке используется list_pages из R11.1.

## Проверки

{methods} методов ARM, {cases} проверок разметки, 19 программ. См. suite-results.json и navigation-verification.json. Обе сборки проверены с индексом на 10 000 книг. Длинные названия проверяются полностью в индексе и с допустимым сокращением на экране. Файловая система, отрисовка, таймеры и запуск движка заменены в тестах. Эскизы отражают команды рисования. Электронная бумага, реальная клавиатура и скорость носителя не эмулируются. Ограничения и план проверки приведены в README.md и CATALOG-TESTING.md.
'''
    (HERE/'2026-12-14_reverse-dexp-library-r12-3-report.md').write_text(report,encoding='utf-8');print('report',methods,'ARM methods',cases,'layout checks')
if __name__=='__main__':main()
