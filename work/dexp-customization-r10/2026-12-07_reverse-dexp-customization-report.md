# DEXP S3.1 R10: CSS, Кастомизация, шапки списков и яркость

Дата: 2026-12-07, Europe/Moscow. Офлайн модификация ARM926 v21.06.02, flavor=null. Основание и границы — [scope.md](scope.md), последовательность — [timeline.md](timeline.md).

## Результат

Новая версия объединяет обои/шрифты/CSS в «Опции → Кастомизация», добавляет восемь независимых назначений CSS с диска и счётчик страниц в шапки нужных списков. Одна страница не выводится; поле чтения не меняется. Окно яркости приведено к текстовому стилю с сохранением native key/PWM/save. Добавлены требования к BMP и удалён ненужный footer шрифтов. Проверены ARM-переходники, записи/откат и прежние функции, но запуск R10 и перевёрстка конкретной книги на устройстве ещё не подтверждены.

Базовый IMG — подтверждённая R9.7, SHA256 `ddc3897434aa1b247766c2fb976ef5ecf5833feb93024c23f3904ed6f00a7670`. Как и в предшествующей версии, рецепт BASE воспроизводится из проверенной цепочки начиная с R9.3; упаковка переносит только пару BASE/SLEEP в R9.7. Остальные 357 файлов, встроенные шрифты и графика сохраняются.

## Разобранные узлы

BASE.RKW — raw KRDL ARM32 little endian с базой 6000BE54. Обычной PE/ELF-таблицы импортов нет; её эквивалент — API в SYSTEM.json/SYSTEM00.json и source/*/api.h: FS/heap, оконные и текстовые функции, CRengine/C++ строки, FreeType и управление яркостью. Сетевых вызовов не добавлено. Инструменты: radare2 6.2.6, Python, Unicorn 2.1.4 ARM926EJ-S, Zig 0.13 arm-freestanding-eabi, Pillow/pyelftools. IDA по локальному tool-index недоступна.

Ниже — канонические адреса SYSTEM. SYSTEM00 сопоставляется сигнатурами; окончательные адреса/инструкции/выделения находятся в JSON.

| Узел | Адрес | Применение |
|---|---|---|
| Выбор CSS по doc_format | 602040BC | cache-only переход; при отсутствии допустимого внешнего CSS исходная функция |
| Чтение stock CSS в lString8 | 60204004 | исходный путь fallback сохраняется |
| Потребитель CSS | 60206E88 | исходный вызов resolver и дальнейшее применение строки не изменены |
| Названия doc_format | 60243F00 | фактически выполнен в стенде: FB2=1, TXT=2, RTF=3, EPUB=4, HTML=5, CHM=7 |
| PDB / MOBI | ветки 602041FC / 602041B4 | значения 10/11 непосредственно из native resolver; старая функция названий их не знает |
| Строковый constructor | 601CE47C | копирует выбранный UTF-8 CSS в принадлежащий вызывающему объект |
| Счётчик файлов | 60043130 / 600434FC | сохранены native current/total, вместо footer рисуется шапка |
| Книги/обложки/подсписки | 600F0A1C / 600F1D88 / 600F4D08 | собственные расчёты списка/сетки сохранены |
| Альтернативные списки движка | 60103018 / 60105FA4 / 60107658 | те же переходники с правильным window register |
| Поиск | 600C59A0 | после исходного paint счётчик по native ListWin +24/+2C/+34 |
| Яркость | window 2785, paint 6002376C | новый painter только данного ID; остальные окна идут в исходный painter |
| Кнопки яркости | 60027CE8 | исходный код; фактическая функция SYSTEM00 получена из прототипа/таблицы событий |

## CSS и настройки

Форматы меню: RTF, TXT, CHM, EPUB, FB2, HTML, MOBI, PDB. Записи CSS0.CFG … CSS7.CFG — 492 байта: magic CSS1, version=1, UTF16 path[240], FNV-1a. NEW/BAK и проверка readback конечного назначения сохраняют прежнюю RAM-конфигурацию при ошибке записи. Это не атомарная транзакция при внезапном обрыве питания.

Внешний CSS — 4…131072 байта, UTF-8, допустим BOM; путь D/E, печатный ASCII до 239 символов. Проверяются полнота чтения, отсутствие бинарных управляющих байтов, корректность UTF-8, комментарии/кавычки и баланс блоков с ограничением глубины 32. Эта проверка не заменяет CSS parser: неизвестные свойства, каскад EPUB и относительные ресурсы обрабатываются исходным движком. Восемь исходных CSS из FONT используются как пользовательские примеры, не переписываются.

Назначения читаются после первого действия в главном меню. Callback CSS не загружает SLEEP.BIN и не читает CFG при старте: он использует только уже подготовленное состояние. При очередном запросе стиля файл перечитывается/проверяется; недоступный или неподходящий файл приводит в исходный resolver. При успехе строка копируется native constructor, временный буфер освобождается. Изменения относятся к CRengine в BASE; отдельный Adobe ebook.BIN/PDF не изменён. Полный renderer и его кеш требуют аппаратной проверки.

## Счётчики и оформление

Восемь известных list sprintf-callers получают один bounded переходник: буфер footer остаётся пустым, current/total берутся из прежнего расчёта. Изменённый аргумент r1 содержит правильный window register для каждого места. При пустом кеше модуля безопасный fallback только обнуляет footer. Старые форматы чтения и соответствующий участок reader status сравниваются с R9.7 без изменений.

Строка UTF16 «стр. N из M» находится в правой части шапки, размер 18 px, для больших значений — 16/14 px. При total≤1 текста нет; область очищается от прежнего счётчика. Белый цвет задан в обоих представлениях color-структуры, координаты fill преобразуются для углов. Файловые/книжные списки не приобретают footer; фото и прочие разделы не подключаются к новым переходникам.

В «Опциях» остаётся native count 7/8 плюс одна Кастомизация. В SYSTEM00 дополнительная яркость остаётся прежней строкой. Пункт Кастомизации открывает Обои/Шрифты/CSS. У яркости убраны старые графические элементы, показаны состояние и пять штатных уровней с рамкой/увеличением шрифта; проценты не выдумываются из PWM. Paint меняет лишь геометрию/отрисовку окна 2785, исходные hardware/key/save не переписаны.

SLEEP.BIN — 43832 байт на вариант; заголовок 112 байт с четырьмя новыми bridges 96/100/104/108. Резерв нативных переходников дополнен телом координатного callback скрытого селектора игр 60115008…601150B8: первые 8 байт заменены возвратом 1, тело освобождено. До использования проверены внешние переходы, указатели и обращения к literal-данным. Нативного резерва осталось SYSTEM 144 / SYSTEM00 140 байт. Удалять другие файлы игр не понадобилось.

## Evidence

### E-001

- title: исходные пути CSS, форматы и обработчик яркости.
- observed_at: 2026-12-07 Europe/Moscow.
- source_type: file.
- source_ref: css-disassembly.txt, css-reader.txt, format-names.txt; исходные BASE и FONT/*.CSS.
- artifact_path: одноимённые дизассемблерные выгрузки пакета.
- content_hash: artifact-hashes.json.
- repro_command: radare2 с ARM32, mapping 6000BE54, pD по адресам таблицы; тест native format names в test_r10.py.
- raw_excerpt: resolver различает FB2/RTF/MOBI/PDB/CHM и HTML; typed getter подтверждает TXT=2/EPUB=4. Яркость имеет пять native уровней.
- linked_workitem: n/a.
- supersedes: none.

### E-002

- title: реализация и проверяемые native-переходники.
- observed_at: 2026-12-07 Europe/Moscow.
- source_type: file.
- source_ref: source/css.c, source/lists.c, source/light.c, source/picker.c, source/native_sleep.py, SYSTEM.json/SYSTEM00.json.
- artifact_path: source и JSON пакета.
- content_hash: artifact-hashes.json.
- repro_command: `python -X utf8 work/dexp-customization-r10/native_sleep.py` в исходном проекте с локальной toolchain и предшествующими сборками.
- raw_excerpt: guarded prologue/branch edits; cache-only CSS/light/pages; исходные аппаратные handlers не заменены.
- linked_workitem: n/a.
- supersedes: none.

### E-003

- title: выполнение ARM-сценариев и регрессий.
- observed_at: 2026-12-07 Europe/Moscow.
- source_type: log.
- source_ref: r10-tests.log и все *-tests.log / *-verification.json пакета.
- artifact_path: журналы и JSON пакета.
- content_hash: artifact-hashes.json.
- repro_command: команды в README.md, раздел «Проверки и исходники».
- raw_excerpt: 69 методов, включая 11 R10; восемь CSS, cold read/default/missing/bad/write failure, native format getter, native brightness key, счётчики 1/1 и multi-page, неизменность reader status; 2148 legacy-проверок.
- linked_workitem: n/a.
- supersedes: none.

### E-004

- title: компоновка и упаковка.
- observed_at: 2026-12-07 Europe/Moscow.
- source_type: file.
- source_ref: preview-*.png, build.py, manifest.json, SHA256SUMS.txt.
- artifact_path: одноимённые файлы пакета.
- content_hash: artifact-hashes.json; IMG — manifest.json/SHA256SUMS.txt.
- repro_command: `python -X utf8 work/dexp-customization-r10/preview.py`; `python -X utf8 work/dexp-customization-r10/build.py` в новом выходном каталоге.
- raw_excerpt: четыре заменённых системных файла; 357 прочих файлов сохранены; проверяются CRC, внешний MD5 и FAT-цепочки. Превью — проекции выполненных ARM draw-вызовов; header-only preview содержит штатную плашку и новый ARM-текст счётчика.
- linked_workitem: n/a.
- supersedes: none.

## Findings

| F-id | Вывод | severity | evidence_ids | confidence | location | status |
|---|---|---|---|---|---|---|
| F-001 | CSS можно назначать по восьми форматам без изменения пользовательского файла; ошибки файла/записи сохраняют штатный/предыдущий путь | n/a_re | E-001, E-002, E-003 | high в стенде | css.c, 602040BC | validated ARM, renderer/hardware pending |
| F-002 | Счётчик списка использует исходные числа, скрывает одну страницу и не меняет reader counter | n/a_re | E-001, E-002, E-003, E-004 | high для адаптеров | lists.c, list_pages в JSON | validated ARM/preview |
| F-003 | Яркость получает текстовый painter с исходным key/hardware/save | n/a_re | E-001, E-002, E-003, E-004 | high для ARM, medium аппаратно | light.c, window 2785 | validated с hardware fixtures |
| F-004 | Новая иерархия сохраняет прежние настройки и умещает подсказки BMP/строки | n/a_re | E-002, E-003, E-004 | high в стенде | picker.c, root paint | validated ARM/preview |

## Path P-001

- title: CSS с диска в штатный reader.
- path_type: callflow.
- start: Кастомизация → CSS → формат → файл.
- goal: собственная строка CSS или исходный стиль при ошибке.
- steps:
  1. File picker → bounded UTF-8/структурная проверка → CFG/NEW/BAK/readback — E-002/E-003, F-001/F-004.
  2. Очередное открытие → native resolver callback с doc_format → готовое состояние → повторное чтение/проверка файла — E-001/E-002/E-003, F-001.
  3. Native lString8 constructor копирует байты, или trampoline возвращает штатный стиль — E-001/E-002/E-003, F-001.
- residual_risks: строковый constructor/fallback CSS resolver, ОС и FS backend — явные fixtures; полный CRengine layout и его кеш не эмулируются. Собственный CSS документа может иметь больший приоритет.

## Передача

Инструкция — README.md; базовая R9.7 сохранена. Все журналы привязаны к хешам новых BASE. Для legacy-only представления в regression восстанавливаются намеренно изменённые root/same-slot/list/CSS/light/search/game-touch места; новое поведение проверяется отдельно на настоящих R10 BASE. R10 не объявляется аппаратно проверенной: на устройстве предстоят загрузка, несколько страниц списка, заметный CSS, fallback и модель с подсветкой.
