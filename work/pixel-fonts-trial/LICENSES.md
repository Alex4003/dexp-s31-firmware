# Лицензии

Все семь файлов распространяются по **SIL Open Font License 1.1** (`fsType = 0` —
встраивание в документы и программы разрешено). Полный текст: <https://openfontlicense.org>.

| Файл | Копирайт | Апстрим |
|---|---|---|
| `PressStart2P.ttf` | Copyright 2012 The Press Start 2P Project Authors (cody@zone38.net), with Reserved Font Name "Press Start 2P" | <https://fonts.google.com/specimen/Press+Start+2P> |
| `Handjet.ttf` | Copyright 2018 The Handjet Project Authors | <https://fonts.google.com/specimen/Handjet> |
| `Tiny5.ttf` | Copyright 2026 The Tiny5 Project Authors | <https://fonts.google.com/specimen/Tiny5> |
| `Pixellari.ttf` | ZaccharyDempseyP | <https://github.com/YuRaNnNzZZ/PixellariCyrillic> |
| `MedeoPixel-Square.ttf` | Copyright 2026 The Medeo Project Authors; Copyright 2026 The Geist Project Authors | <https://github.com/DNFDEVS/medeo-font> |
| `MedeoPixel-Circle.ttf` | Copyright 2026 The Medeo Project Authors; Copyright 2026 The Geist Project Authors | <https://github.com/DNFDEVS/medeo-font> |
| `Terminus.ttf` | Copyright (C) 2020 Dimitar Toshkov Zhekov; Copyright (C) 2023 Tilman Blumenbach | <https://files.ax86.net/terminus-ttf/> |

## Урезанные версии

Файлы в `fonts/compact/` — модифицированные версии перечисленных шрифтов (удалены
неиспользуемые глифы и таблицы). По OFL они остаются под той же лицензией.

Для локальной пробы это не создаёт проблем. Если урезанный файл уходит в
публичную прошивку, помните про пункт 3 лицензии: у **Press Start 2P** зарезервировано
имя (Reserved Font Name), поэтому семейство в производной версии нужно переименовать.
У остальных шрифтов зарезервированных имён в копирайте не указано, но переименование
всё равно безопаснее.

## Что не вошло в набор

- **Zpix** — коммерческая лицензия: правка и распространение запрещены без оплаты.
- **Pixelify Sans** — в отдаваемом Google Fonts файле нет глифов `О` и `П` (в тексте
  видны квадраты), для русского не годится.
- **Rubik Pixels** — файл с Google Fonts рендерится с наложением глифов на всех
  кеглях (проверено 8…48 px), использовать нельзя.
- **Silkscreen, VT323, Jersey 10/15/20/25, Micro 5, Doto, Sixtyfour, Workbench,
  Jacquard** — без кириллицы.
