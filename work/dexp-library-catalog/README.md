# Каталог книг DEXP — результаты исследования

Возможность группировки по авторам, папкам и жанрам проработана на основной R11.1. См. [полный отчёт и план реализации](2026-12-14_reverse-dexp-library-catalog-report.md).

Главные результаты: нативные группы авторов уже есть, но сливают некоторые имена по префиксу; в пути старого кэша есть clamp 4096; для книжных жанров нужен новый источник метаданных и индекс. Предложен отдельный каталог с виртуальными группами и штатным открытием исходного файла.

`inspect_catalog.py` читает основной IMG из `work/BASELINE.json`, проверяет hash и формирует survey/дизассемблирование/сведения о локальных карточках. `test_native_authors.py` проверяет фактические ARM grouping routines и ограничение счётчика. `catalog_model.py` и `test_catalog_model.py` — host-прототип metadata и групп на синтетических данных, включая 10 000 записей; это не прошивка для устройства.

Воспроизведение из корня проекта:

```powershell
python -X utf8 work\dexp-library-catalog\inspect_catalog.py
python -X utf8 work\dexp-library-catalog\test_native_authors.py
python -X utf8 work\dexp-library-catalog\test_catalog_model.py
```

Подробные результаты находятся в `survey.json`, `native-authors-verification.json`, `model-verification.json`, `sizing-10000.json` и журналах. Базовый IMG, пользовательские книги и дамп карточек не изменены. Установка и полный GUI/каталог на устройстве в эту исследовательскую задачу не входили.
