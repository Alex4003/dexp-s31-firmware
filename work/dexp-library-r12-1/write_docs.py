"""Write the evidence-based final build report from verified artifacts."""
import json,hashlib
from native_sleep import HERE,BASE_HASH,BASE_DIR

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    suite=json.loads((HERE/'suite-results.json').read_text());assert len(suite)==19 and all(x['exit_code']==0 for x in suite)
    checks={p.name.removesuffix('-verification.json'):json.loads(p.read_text(encoding='utf-8')) for p in HERE.glob('*-verification.json')}
    stress=checks['catalog-stress'];assert stress['passed'];sleep=json.loads((HERE/'sleep-check/sleep-verification.json').read_text());assert sleep['passed']
    methods=sum(c['methods'] for c in checks.values())+sleep['methods'];reg=json.loads((HERE/'regressions.json').read_text());cases=sum(x['arm_cases'] for x in reg.values())
    meta={v:json.loads((HERE/(v+'.json')).read_text()) for v in ('SYSTEM','SYSTEM00')}
    imports=['# Внешние зависимости ARM-модуля R12.1','', 'BASE.RKW — монолитный ARM raw-образ со своими RKW-заголовком/CRC, без PE/ELF import table. `picker.o` — ARM ELF relocatable; `module.py` проверяет и разрешает его релокации. Неопределённые символы приводят к остановке сборки. API ниже связывается по проверенным сигнатурам штатной прошивки; таблицы с точными вариантными адресами сохраняются в SYSTEM/api.h и SYSTEM00/api.h.', '', '| API | SYSTEM | SYSTEM00 |','|---|---|---|']
    names=['normalize','cat_memclear','catalog_original','timer_set','timer_kill','book_new','book_free','book_name','book_dir','book_id','book_info','book_parse','book_info_path','app_launch']
    for n in names:imports.append(f"| {n} | `{meta['SYSTEM']['api'][n]:#x}` | `{meta['SYSTEM00']['api'][n]:#x}` |")
    (HERE/'E-imports.md').write_text('\n'.join(imports)+'\n',encoding='utf-8')
    report=f'''# DEXP S31 R12.1 — исправление кнопок каталога

Дата: 2026-12-14. Тип: локальная модификация ARM-прошивки, flavor=null. Автор: Codex. Основание: [scope.md](scope.md), ход работы: [timeline.md](timeline.md).

Собрана R12.1 с исправлением кнопок каталога после сообщения владельца об ошибке R12. Исходная основная R11.1 имеет SHA-256 `{BASE_HASH}` и сохранена. В R12 владелец подтвердил появление меню и работу ОК, но сообщил о неработающих стрелках. Новая R12.1 аппаратно не проверялась и на устройство агентом не записывалась. Подтверждены {methods} тестовых методов ARM и {cases} проверок прежней раскладки; это программные проверки с явно указанными границами эмуляции. Окончательный IMG, его SHA-256 и состав FAT фиксирует manifest.json рядом с образом.

## Исправление R12.1

В `catalog_key` R12 одиночные шаги распознавались только для 0x20/0x21. Проверенные меню R11.1 поддерживают другие семейства: вверх 0x16/0x19/0x1a/0x1e, вниз 9/10/14/0x21/0x22/0x26/0x35/0x36. Штатный API normalize в вариантах SYSTEM/SYSTEM00 — одна инструкция `bx lr`: он возвращает код без преобразования. Поэтому 0x0e не перемещал выбор с «Все книги», а 0x16 не перемещал его вверх из середины списка. Код ОК 0x102 обрабатывался правильно, что совпадает с наблюдением владельца.

R12.1 использует семейства R11.1; дополнительный прежний alias вверх 0x20 сохранён. Левые кнопки 0x11/0x12 листают назад по восемь строк, правые 0x31/0x32 — вперёд. В R12 код 0x31 ошибочно трактовался как предыдущая страница. Индекс ограничивается границами списка. Парсер, группировка, формат кеша и пределы памяти не менялись; кеш, записанный настоящим модулем R12, успешно прочитан R12.1.

Прежние тесты выбирали нужный пункт прямой записью позиции курсора; это обходило ключевой путь ввода. `test_navigation.py` сначала воспроизводит ошибку на сохранённом ARM-модуле R12, затем проверяет исправление через native GUI dispatcher и реальный API normalize. Для навигационных проверок R12.1 нет записи позиции курсора: обновление, группы, вложенные папки, выбор книги и обе пары страничных кнопок управляются событиями клавиш. Отрисовка рамки проверяется вместе с курсором. Интеграционный тест старого кеша использует прямой выбор только при подготовке старой R12, где стрелки заведомо неисправны.

## Реализация

Вход приложения BookShelf перехвачен через кешированный мост модуля SLEEP.BIN. Остальные старые мосты сохраняют свои номера; новый мост имеет смещение 144. При отсутствии/ошибке загрузки модуля используется штатный вход. Дисковый индекс читается при явном входе в библиотеку, не при загрузке устройства или отрисовке глифа. Пункт штатной библиотеки закрывает новый корень и передаёт управление прежнему входу в том же приложении.

Обновление обходится без рекурсивных C-вызовов: стек до 32 каталогов, диски D/E, до 48 записей каталога и 4 книг за тик. Тик — штатное сообщение 0x401; отмена — кнопка возврата, уничтожение окна или сообщение потери фокуса 0x3fd. Дескрипторы каталогов закрываются при отмене. Запись/проверка готового индекса и построение сортированного представления выполняются синхронно по явному действию; мгновенная отмена внутри этих этапов не заявлена.

FB2-парсер читает ограниченный префикс 128 КиБ и только `FictionBook/description/title-info`. Автор из document-info не используется. Поддержаны UTF-8, Windows-1251, UTF-16LE/BE с BOM, XML entities и namespace prefixes. DTD и внешние сущности не разрешаются. Полное восстановление произвольного повреждённого XML, CDATA внутри поля, ZIP и EPUB OPF в R12 не реализованы. Для отсутствующего автора/названия читается существующая карточка по штатному построителю пути BookInformations. У прочих форматов жанр неизвестен; название без карточки равно имени файла.

Пары «сохранённое имя — книга» и «жанр — книга» строятся из массива записей. Сравнение имён учитывает длину, пробелы и регистр ASCII и русского алфавита, поэтому «Лем» и «Лемур» не объединяются. Пределы полей: название 159, автор 95, жанр 63 UTF-16 единицы; более длинные значения сокращаются, и одинаковые сохранённые начала могут образовать одну группу. Повторы автора/жанра одной книги удаляются. Строки интернируются, представления сортируются heapsort, папки сворачиваются по действительному префиксу пути. Полноценная Unicode NFC и объединение орфографических вариантов имён отсутствуют.

Кеш: 32-байтный заголовок, 32-байтные записи, пул UTF-16 строк/массивов смещений. Проверяются размеры, индексы/границы, строки, число авторов/жанров и FNV-1a полезной нагрузки. Два поколения CAT0/CAT1 позволяют выбирать последнее корректное. Перед заменой рабочего RAM-каталога новая запись закрывается и полностью читается обратно. Старый активный слот не перезаписывается. Книги не перемещаются и не переписываются; штатный движок чтения продолжает вести свои прежние служебные данные. Настройки текста/сна R11.1 сохранены.

Лимиты и пользовательский сценарий подробно перечислены в [README.md](README.md). Предел 16 384 — защитная верхняя граница, не гарантия вместимости любой библиотеки в RAM устройства. При нехватке памяти сохраняется прежний каталог. Измерений потребления тока и времени сканирования карты нет.

## Доказательства

### E-001 — основной образ

- source_ref: `../BASELINE.json`, основной IMG в `{BASE_DIR}`.
- content_hash: `{BASE_HASH}` (SHA-256 IMG).
- repro_command: `Get-FileHash -Algorithm SHA256 -LiteralPath 'work/menu-editor/builds/render-controls-r11-1-20261208/DEXP-S31-render-controls-r11-1-20261208.img'` из корня проекта.

### E-002 — работа каталога в ARM

- source_ref: [catalog-verification.json](catalog-verification.json), [catalog-tests.log](catalog-tests.log).
- content_hash: `{digest(HERE/'catalog-verification.json')}` (SHA-256 JSON).
- repro_command: `python -X utf8 work/dexp-library-r12-1/test_catalog.py` из корня проекта.
- raw_excerpt: {checks['catalog']['methods']} методов; passed={checks['catalog']['passed']}; варианты SYSTEM/SYSTEM00, native GUI dispatcher и BookInfo helpers выполняются на ARM926.

### E-003 — индекс 10 000 книг

- source_ref: [catalog-stress-verification.json](catalog-stress-verification.json).
- content_hash: `{digest(HERE/'catalog-stress-verification.json')}`.
- repro_command: `python -X utf8 work/dexp-library-r12-1/test_catalog_stress.py`.
- raw_excerpt: `{json.dumps(stress['results'],ensure_ascii=False)}`.
- limitation: это синтетический кеш; чтение 10 000 физических книг с карты не проверялось. Время эмулятора не равно времени устройства.

### E-004 — сохранённые шрифты/сон/экраны

- source_ref: [suite-results.json](suite-results.json), mono/render/sleep verification и regressions.json.
- content_hash: `{digest(HERE/'suite-results.json')}`.
- repro_command: `python -X utf8 work/dexp-library-r12-1/verify_all.py`.
- raw_excerpt: 19 программ, все exit_code=0; sleep v2 сравнивается побайтово с R11.1 в apply_sleep.py; MONO проходит полную цепочку глифа во всех четырёх поворотах.
- limitation: OS timers, файловая система/GUI, граница входа штатной библиотеки и конечный запуск движка в новых тестах имеют fixtures; каталог/парсер/сортировка/кеш и перечисленные native helpers выполняются реально. Полный запуск прежнего приложения, поведение физического USB, сна во время сканирования, панели e-ink и энергопотребление ожидают аппаратной проверки.

### E-005 — наблюдение владельца R12

- source_ref: [hardware-observation.md](hardware-observation.md), сообщение владельца в текущем чате.
- content_hash: `{digest(HERE/'hardware-observation.md')}`.
- repro_command: аппаратное наблюдение владельца; устройство не подключено к агенту. Программное воспроизведение: `python -X utf8 work/dexp-library-r12-1/test_navigation.py`.

### E-006 — воспроизведение и исправленная навигация

- source_ref: [navigation-verification.json](navigation-verification.json), [navigation-tests.log](navigation-tests.log).
- content_hash: `{digest(HERE/'navigation-verification.json')}`.
- repro_command: `python -X utf8 work/dexp-library-r12-1/test_navigation.py`.
- raw_excerpt: {checks['navigation']['methods']} методов; passed={checks['navigation']['passed']}; r12_stuck_cursor_reproduced={checks['navigation']['r12_stuck_cursor_reproduced']}; исходная функция normalize выполняется реально.
- limitation: цепочка от GPIO до GUI message и сама панель e-ink не эмулируются. Окончательное подтверждение физическими кнопками ожидается от владельца.

## Выводы

| ID | Вывод | severity | evidence_ids | confidence | location | status |
|---|---|---|---|---|---|---|
| F-001 | Реализованы четыре представления и переход из группы в штатное чтение | n/a_re | E-002 | high в пределах эмуляции | catalog.c, catalog_patch.py | validated |
| F-002 | Индекс и навигация работают с 10 000 синтетических записей без старого ограничения 4096 | n/a_re | E-003 | high в пределах указанного теста | cat_load / cat_rows | validated |
| F-003 | Отмена/ошибка сохранения сохраняет прежний каталог; повреждённое новое поколение отбрасывается | n/a_re | E-002 | high в пределах файловых fixtures | cat_stop / cat_save / cat_load | validated |
| F-004 | Прежние программные проверки текста, сна и раскладки проходят | n/a_re | E-001, E-004 | high в пределах тестов | suite-results.json | validated |
| F-005 | Аппаратная совместимость нового окна, полного сканирования и USB/сна требует проверки владельца | n/a_re | E-004 | medium | CATALOG-TESTING.md | candidate |
| F-006 | Ошибка R12 воспроизведена; R12.1 принимает семейства кодов R11.1 и корректно перемещает выбор/рамку | n/a_re | E-005, E-006 | high в пределах эмуляции | catalog_key | validated |

## Пути вызовов

P-001, path_type=callflow: главное меню → BookShelf entry → проверенный кеш модуля → catalog_open → последнее корректное поколение индекса → выбранное представление → штатные BookInfo constructor/setters/id → book_info/parse → app_launch с прежним ID движка. Связанные доказательства: E-002, F-001.

P-002, path_type=callflow: «Обновить каталог» → таймер окна → порционный обход D/E → ограниченный FB2/.info разбор → новый RAM-массив → неактивный CAT-слот → закрытие/повторное чтение/проверка → замена активного RAM-массива. При отмене/ошибке новый массив освобождается, прежний остаётся. Связанные доказательства: E-002, F-003.

P-003, path_type=callflow: событие кнопки 1023 → native GUI dispatcher → catalog_key → normalize (bx lr) → распознавание семейства → шаг 1/8 с ограничением границ → сохранение курсора → invalidate → catalog_paint с рамкой на новой строке. Связанные доказательства: E-005, E-006, F-006.

## Артефакты и воспроизводимость

Комплект включает исходники .c/.py, вариантные api.h/picker.o/compile.log, JSON с адресами адаптеров и хешами, логи, проекции экранов и manifest. [E-imports.md](E-imports.md) фиксирует внешние ABI. Инструменты: локальный Zig cc ARM926 freestanding EABI, pyelftools, Unicorn ARM926, Capstone, существующие RKW/FAT упаковщики, Pillow. Сеть и установка новых инструментов не использовались. Проекции экранов построены по реальным вызовам рисования ARM с штатными ресурсами; это не фотографии панели.

Следующий шаг на устройстве — [CATALOG-TESTING.md](CATALOG-TESTING.md). До подтверждения владельца основной остаётся R11.1.
'''
    (HERE/'2026-12-14_reverse-dexp-library-r12-1-report.md').write_text(report,encoding='utf-8');print('report',methods,'ARM methods',cases,'layout checks')
if __name__=='__main__':main()
