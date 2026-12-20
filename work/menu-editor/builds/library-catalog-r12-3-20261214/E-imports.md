# Внешние зависимости ARM-модуля R12.3

BASE.RKW — монолитный ARM raw-образ со своими RKW-заголовком/CRC, без PE/ELF import table. `picker.o` — ARM ELF relocatable; `module.py` проверяет и разрешает его релокации. Неопределённые символы приводят к остановке сборки. API ниже связывается по проверенным сигнатурам штатной прошивки; таблицы с точными вариантными адресами сохраняются в SYSTEM/api.h и SYSTEM00/api.h.

| API | SYSTEM | SYSTEM00 |
|---|---|---|
| normalize | `0x60090584` | `0x6009062c` |
| cat_memclear | `0x602a548c` | `0x602a56d0` |
| catalog_original | `0x6004961c` | `0x6004960c` |
| timer_set | `0x600a5364` | `0x600a540c` |
| timer_kill | `0x600a54a8` | `0x600a5550` |
| book_new | `0x60156a50` | `0x60156c94` |
| book_free | `0x60156a90` | `0x60156cd4` |
| book_name | `0x601564f8` | `0x6015673c` |
| book_dir | `0x6015654c` | `0x60156790` |
| book_id | `0x601561a0` | `0x601563e4` |
| book_info | `0x600fee78` | `0x600ff0bc` |
| book_parse | `0x60157c1c` | `0x60157e60` |
| book_info_path | `0x601005a0` | `0x601007e4` |
| app_launch | `0x6007fdd4` | `0x6007fdb8` |
