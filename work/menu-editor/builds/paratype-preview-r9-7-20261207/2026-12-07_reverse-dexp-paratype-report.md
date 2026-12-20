# DEXP S3.1 R9.7: назначение Paratype и образцы

Дата: 2026-12-07, Europe/Moscow. Офлайн анализ и модификация ARM926 прошивки v21.06.02, flavor=null. [Scope](scope.md), [Timeline](timeline.md).

## Результат и причина

R9.6 загружается на устройстве, но её проверка head.macStyle и равенства family name отклоняет ручные назначения. В предоставленном комплекте PT Root UI есть Regular, Medium и Bold; курсивных файлов нет. Medium имеет name ID 1 «PT Root UI Medium», хотя ID 16 содержит «PT Root UI». Поэтому отказ Regular/Medium в поле bold и отказ всех трёх в поле italic объясняются прежней политикой проверки, а не наблюдаемым повреждением файлов. Исправление позволяет назначать любой поддерживаемый TTF в любое поле и сохраняет действительную форму его глифов.

Одного удаления проверки недостаточно: штатный регистратор классифицирует шрифты по family/style из открытого FT_Face. В R9.7 выбранные поля получают отдельные приватные runtime-имена; загружаются исходные файлы, а регистратор видит нужное семейство/роль. Пользовательские TTF и формат CFG не меняются. Добавлены образцы выбранного файла и сравнение четырёх полей. Результат проверен на ARM-стенде; загрузка R9.7 и чтение конкретной книги на физическом устройстве пока не подтверждены.

## Статические данные

| Файл | Размер | head.macStyle | OS/2 weight | Windows family ID 1 / ID 16 |
|---|---:|---:|---:|---|
| pt-root-ui_regular.ttf | 381212 | 0 | 400 | PT Root UI / отсутствует |
| pt-root-ui_medium.ttf | 381380 | 0 | 500 | PT Root UI Medium / PT Root UI |
| pt-root-ui_bold.ttf | 381348 | 1 | 700 | PT Root UI / PT Root UI |

SHA256 исходных TTF записаны в `paratype-verification.json`; их байты проверяются неизменными в сценариях назначения. Перед загрузкой по-прежнему проверяются bounded sfnt/cmap и штатный TTF wrapper; лимит 2 МиБ, ASCII-путь, русские буквы и Ё/ё. Переработка имени для меню предпочитает Windows ID 16, затем ID 1.

BASE.RKW — raw KRDL ARM32 little endian, адресная база 6000BE54; обычной PE/ELF-таблицы импортов нет. Эквивалент зависимостей — адресные API в SYSTEM.json/SYSTEM00.json и source/*/api.h: FS, heap, оконный диспетчер, FreeType, C++ descriptor/строки, bitmap/damage. Сетевых зависимостей не добавлено. IDA в локальном tool-index недоступна; использованы radare2 6.2.6, локальные ARM-дизассемблеры и Unicorn 2.1.4 ARM926EJ-S. Компиляция — Zig 0.13 arm-freestanding-eabi, Python/Pillow/pyelftools.

## Интеграция со штатным движком

Адреса канонические для SYSTEM; SYSTEM00 разрешается по нормализованным сигнатурам. Фактические адреса, проверяемые инструкции и выделенный резерв находятся в JSON.

| Узел | Адрес | Поведение R9.7 |
|---|---|---|
| FT_New_Face | 60148DD0 | cache-only адаптер; обычные имена идут в исходную функцию; приватный суффикс снимается до открытия файла |
| Общий destroy_face | 60147600 | восстановление family pointer/style_flags перед исходным уничтожением, включая внутреннее освобождение библиотеки |
| registerFont | 602C9A50 | исходная функция; получает независимые виртуальные пути и классифицирует четыре роли |
| font definition constructor | 602D0F74 | штатный вызов с weight 400/700 и italic 0/1 по выбранному полю |
| FontDescriptor | 600E4DD4 | прежний resolver; четыре пути с приватными суффиксами, stock fallback при невалидном файле |
| font_make/load/face/update | 60083EB4 / 6008405C / 60084374 / 60084438 | отдельный контекст для образца, без смены интерфейсного шрифта |
| cmap / glyph | 600844DC / 60084730 | Unicode и штатное получение bitmap/метрик глифов |

Пример runtime-пути: `D:\Fonts\Reading\paratype\pt-root-ui_medium.ttf|DXR01.TTF`. Номер слота 0–5 и поле 0–3 дают отдельное имя для native-кеша. В CFG остаётся настоящий путь без суффикса. В FT_New_Face загружается настоящий файл; в успешном FT_Face временно заменяются family_name на `DEXP_READ_0` … `DEXP_READ_5` и младшие два style_flags по роли. Перед освобождением исходные значения восстанавливаются и служебная запись удаляется. Глифы, font data и пользовательские файлы не переписываются; это ручное сопоставление ролей, а не искусственный Bold/Italic.

При отказе выделить служебную запись face освобождается, результат обнуляется, возвращается ошибка. Пустой кеш модуля не запускает загрузку модуля из FT-адаптеров. Начальная загрузка прошивки/UIFont остаётся на прежнем пути, конфигурация по-прежнему читается после первого действия в главном меню.

Модуль — 32520 байт в обоих вариантах. Для адаптеров использован прежний резерв; освобождён уже не используемый native choice-enter, поскольку окна настроек имеют собственные таблицы событий. Заголовок модуля 96 байт сохранён; два свободных bridge-слота 88/92 отданы FT new/destroy.

## Образцы и интерфейс

Надпись «TTF одного семейства» удалена. Экран начертания показывает выбранный путь и образец. Экран гарнитуры содержит пункт «Образцы», открывающий четыре подписи, имена файлов и образцы. Строка образца — «Аа Ёё ABC abc 0123», размер 28 px, кеш 650×64 байт на поле. Один экран сравнения использует до 166400 байт растров плюс небольшой служебный контекст.

Образцы готовятся при создании окна или после выбора, освобождаются при его уничтожении. Paint не читает TTF и не создаёт шрифтовые контексты. Сохраняются/восстанавливаются глобальные ft_error/ft_face. Отдельный контекст не заменяет глобальный контекст UI. Нехватка памяти образца не отменяет успешно записанное назначение.

Растр выводится штатным window_bitmap с частным RID 7FFC через ресурсный адаптер. Штатный pipeline отмечает повреждение поверхности; power-off RID 7FFE сохраняет прежнее назначение. Превью PNG получены из фактически выполненных ARM draw-вызовов и кешей, с явно стендовыми face/glyph-cache данными Pillow.

## Evidence

### E-001

- title: исходные TTF и прежняя причина отказов.
- observed_at: 2026-12-07 Europe/Moscow.
- source_type: file.
- source_ref: локальная папка paratype, исходники R9.6, paratype-verification.json.
- artifact_path: paratype-verification.json.
- content_hash: значение в artifact-hashes.json; исходные TTF — user_fonts в JSON.
- repro_command: `python -X utf8 work/dexp-paratype-r9-7/test_paratype.py` в исходном проекте с локальной папкой paratype.
- raw_excerpt: Regular/Medium macStyle=0; Bold=1; legacy family Medium отличается.
- linked_workitem: n/a.
- supersedes: none.

### E-002

- title: native-классификация и новые адаптеры.
- observed_at: 2026-12-07 Europe/Moscow.
- source_type: file.
- source_ref: aliases.c, reading.c, samples.c, native_sleep.py, module.py, registration-disassembly.txt, SYSTEM.json/SYSTEM00.json.
- artifact_path: одноимённые файлы пакета и source.
- content_hash: artifact-hashes.json.
- repro_command: `python -X utf8 work/dexp-paratype-r9-7/native_sleep.py`; canonical disassembly командой radare2 из исходной toolchain по адресам таблицы выше.
- raw_excerpt: registerFont читает FT_Face.style_flags для weight 400/700 и italic, family_from_face читает FT_Face.family_name.
- linked_workitem: n/a.
- supersedes: none.

### E-003

- title: выполнение ARM-сценариев.
- observed_at: 2026-12-07 Europe/Moscow.
- source_type: log.
- source_ref: paratype-tests.log, reading-tests.log, backend-tests.log, font-tests.log и журналы прежних функций.
- artifact_path: журналы и verification JSON пакета.
- content_hash: artifact-hashes.json.
- repro_command: полный список в README.md, раздел «Проверки и исходники».
- raw_excerpt: 58 методов; 12 назначений на вариант; исходные native registerFont и оба backend; роли 400/700 и italic 0/1; восстановление метаданных перед destructor; native bitmap/damage; отдельные 2148 legacy-проверок.
- linked_workitem: n/a.
- supersedes: none.

### E-004

- title: компоновка и целостность нового IMG.
- observed_at: 2026-12-07 Europe/Moscow.
- source_type: file.
- source_ref: preview-paratype-medium.png, preview-paratype-samples.png, build.py, manifest.json, SHA256SUMS.txt.
- artifact_path: одноимённые файлы пакета.
- content_hash: artifact-hashes.json; IMG — manifest.json и SHA256SUMS.txt.
- repro_command: `python -X utf8 work/dexp-paratype-r9-7/preview.py`; `python -X utf8 work/dexp-paratype-r9-7/build.py` в новом выходном каталоге.
- raw_excerpt: четыре заменённых системных файла; 357 прочих файлов, загрузочный префикс и встроенные TTF/графика сохраняются; проверяются CRC, внешний MD5 и FAT-цепочки.
- linked_workitem: n/a.
- supersedes: none.

## Findings

| F-id | Вывод | severity | evidence_ids | confidence | location | status |
|---|---|---|---|---|---|---|
| F-001 | Прежний отказ связан с политикой семейства/начертания; три TTF принимаются при свободном назначении | n/a_re | E-001, E-002, E-003 | high в стенде | reading_save_file | validated ARM, hardware pending |
| F-002 | Приватные пути/family/style позволяют native-регистратору различить четыре роли без изменения TTF | n/a_re | E-002, E-003 | high для проверенной цепочки | aliases.c, 602C9A50 | validated с явными FT/C++ fixtures |
| F-003 | Общий destructor восстанавливает оригинальные указатели/флаги; UI без приватного суффикса проходит исходный путь | n/a_re | E-002, E-003 | high для ARM-адаптера | 60147600, 60148DD0 | validated; полный FT engine pending |
| F-004 | Образцы кешируются и выводятся с native damage без смены UIFont | n/a_re | E-002, E-003, E-004 | high для компоновки, medium аппаратно | samples.c, reading.c | validated ARM/preview, E-Ink pending |

## Path P-001

- title: ручное назначение TTF роли чтения.
- path_type: callflow.
- start: подтверждение файла в просмотрщике.
- goal: native-регистрация исходного файла в выбранном поле и отображение образца.
- steps:
  1. Проверка читаемости/sfnt/native wrapper → прежняя CFG и readback; без сравнения family/macStyle — E-001/E-003, F-001.
  2. Создание образца в отдельном контексте → cached bitmap → native window/damage — E-002/E-003/E-004, F-004.
  3. Открытие/выбор гарнитуры → resolver → четыре virtual names → native registerFont — E-002/E-003, F-002.
  4. FT_New_Face снимает суффикс, загружает исходный TTF, сопоставляет family/style роли; destroy_face возвращает оригиналы — E-002/E-003, F-002/F-003.
- residual_risks: FT parser/SelectCharmap/glyph cache, C++ containers/constructors и ОС/FS backend в стенде заменены; полный FB2/TXT renderer и физическая панель не исполняются. Native-кеш при замене содержимого TTF под тем же путём может потребовать перезапуск.

## Передача и ограничения

Пакет оставляет прежнюю R9.6 без изменений. Формат CFG, UIFont/обои, рамки/увеличение выбранного пункта и батарея сохраняются. Полная инструкция и воспроизводимые команды — README.md; хеши — manifest.json, SHA256SUMS.txt, artifact-hashes.json. Журналы успешных проверок относятся к хешам обеих упакованных BASE.

На устройстве следует подтвердить запуск, назначение Regular/Medium/Bold, рисунок четырёх образцов, реальное оформление FB2/TXT после повторного открытия и прежние сон/выключение. Проверка не заявляет поддержку CFF/variable/TTC, синтез начертаний или PDF со встроенной фиксированной типографикой.
