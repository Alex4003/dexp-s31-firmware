# Сборка прошивки DEXP Symbol S3.1

Запускайте команды в одной сессии PowerShell 7 из корня проекта прошивки, где находятся `work/` и `AGENTS.md`. [Схема устройства образа](ARCHITECTURE.md) описывает внутренние модули и ресурсы. Сборка создаёт IMG на диске. Подключать читалку не нужно.

| Задача | Порядок работы |
| --- | --- |
| Получить готовый IMG | Выполните раздел 1. Для отката выбирайте R11.1. |
| Повторить выпуск R11.1 без изменения его байтов | Выполните разделы 1–3 с историческими входными файлами. |
| Подготовить следующую модификацию | Проверьте R11.1 в разделе 1, подготовьте окружение и следуйте разделу 4. |

## 1. Получить и проверить базу

После установки GitHub CLI и входа через gh auth login команда `python scripts/images.py fetch` загружает три образа из GitHub Releases. Команда `python scripts/images.py verify` сверяет локальные копии. Если нужен только эталон и он уже есть на диске, его можно проверить отдельно.

```powershell
$ErrorActionPreference = 'Stop'
$base = Get-Content -Raw -Encoding utf8 -LiteralPath 'work/BASELINE.json' | ConvertFrom-Json
$expected = '025b59051a45273f7f1fa57291a30963745a3916d12c1e25c247983279bfce80'
$img = Get-Item -LiteralPath $base.image_path
$hash = (Get-FileHash -LiteralPath $img.FullName -Algorithm SHA256).Hash
if ($base.version -ne 'R11.1' -or $base.sha256 -ne $expected -or
    $img.Length -ne $base.size_bytes -or $hash -ne $expected) {
    throw 'База не совпадает с R11.1'
}
Write-Output "$($base.version)  $($img.Length)  $hash"
```

Эталон весит 238 175 132 байта. Владелец подтвердил работу R11.1 и шрифтов 14 декабря 2026 года. Статус берите из [BASELINE.json](../work/BASELINE.json) и [журнала устройства](../work/DEVICE-STATUS.md). Поле `hardware_tested` в историческом манифесте было записано до проверки на читалке.

## 2. Подготовить окружение и входные файлы

Версии рабочего комплекта под Windows x64 — CPython 3.13.7, Pillow 12.0.0, Unicorn 2.1.4, pyelftools 0.32, Capstone 5.0.9 и Zig 0.13.0. Если этих зависимостей нет, в новой виртуальной среде их можно установить так.

```powershell
python -m venv .venv
. .\.venv\Scripts\Activate.ps1
python -m pip install Pillow==12.0.0 unicorn==2.1.4 pyelftools==0.32 capstone==5.0.9
python -m pip install --target work/toolchain ziglang==0.13.0
```

[Компилятор модуля](../work/dexp-render-r11-1/module.py) обращается к `work/toolchain/ziglang/zig.exe` по фиксированному пути. Установленные локально пакеты в `work/toolchain` и `work/re/lib` имеют приоритет. Не включайте `python -O` или `PYTHONOPTIMIZE`, поскольку сборщик проверяет входы через `assert`.

```powershell
python -B -X utf8 -c "import sys; sys.path[:0]=['work/toolchain','work/re/lib']; import PIL, unicorn, capstone, elftools; from importlib.metadata import version; assert __debug__; print(sys.version); print({p:version(p) for p in ['Pillow','unicorn','capstone','pyelftools']})"
if ($LASTEXITCODE -ne 0) { throw 'Проверьте Python и зависимости' }
if (!(Test-Path -LiteralPath 'work/toolchain/ziglang/zig.exe' -PathType Leaf)) { throw 'Отсутствует Zig' }
```

Для повторения R11.1 и R12.8 выполните из корня клона команду ниже. Она проверит три образа, скачает архив входных файлов из релиза R11.1 и восстановит материалы по путям, которые используют исторические скрипты. Выделите 3 ГиБ на входные файлы и дополнительное место для результатов и компилятора. Уже существующие файлы проверяются по SHA-256. При несовпадении программа останавливается без перезаписи.

```powershell
python scripts/images.py inputs
if ($LASTEXITCODE -ne 0) { throw 'Проверьте входные файлы' }
```

Перечень файлов и их контрольные суммы записаны в [assets.json](../scripts/assets.json). Архив включает семь промежуточных IMG в виде изменённых блоков относительно R11.1. Они нужны для проверок и воспроизведения истории. Программа восстанавливает их на диске и не обращается к устройству. Файлы PT Root UI для тестов положите отдельно по [списку шрифтов](FONTS.md). В таблице `<V>` означает оба варианта, `SYSTEM` и `SYSTEM00`. Для каталогов выпусков с датой в имени используйте префикс `work/menu-editor/builds/`.

| Что подготовить | Для чего |
| --- | --- |
| `FW_L31&amp;amp;S31_xcd_v21.06.02/Dexp_S31_xcd_v21.06.02.img`, в той же папке `firmware/<V>/BASE.RKW` и `firmware/FONT/*.CSS` | Штатные ресурсы, сравнение инструкций и тесты восьми стилей. Символы `&amp;amp;` входят в имя папки буквально. |
| `sleep-picker-r9-3-20261204/` с IMG, `manifest.json` и `<V>.json` | Исходные модули для [native_sleep.py](../work/dexp-render-r11-1/native_sleep.py). |
| `render-controls-r11-20261208/` с IMG и `manifest.json` | Контейнер R11 для **исторического** выпуска R11.1, эталон команд таймеров v2 и данные для превью. |
| `customization-r10-20261207/` с IMG и `manifest.json` | Сравнение со старым поведением при тестах экранов. |
| `minimal-r6-1-poweroff-usb-20261204/project.json` | Настройки старых экранов для [regression.py](../work/dexp-render-r11-1/regression.py). |
| `work/dexp-repair-r8/stable/<V>.json`, каталоги `work/dexp-sleep-r9`, `work/dexp-sleep-r9-1`, `work/dexp-sleep-r9-2`, `work/dexp-sleep-r9-3` и `work/dexp-paratype-r9-7` с их `<V>.json` и `<V>.rkw` | Метаданные ранних интерфейсов, предыдущие модули и тесты точных границ изменений. |
| `work/dexp-sleep-timers/r10-1/<V>-patched.rkw` | Только данные для теста № 13, воспроизводящего ошибку старых таймеров. В IMG применяется v2. |
| В `paratype/` ровно три шрифта `pt-root-ui_regular.ttf`, `pt-root-ui_medium.ttf`, `pt-root-ui_bold.ttf`. В `C:\Windows\Fonts` нужны `arial.ttf`, `arialbd.ttf`, `ariali.ttf`, `arialbi.ttf`, `cour.ttf` и `times.ttf`. | Проверки шрифтов и чтения. |

SHA-256 штатного IMG — `6d187e5f0dfdc27d7a35308e603d02c68e91afb28fc91215e9615c080e357649`. Оставьте на месте соседние исходники `work/dexp-minimal*`, `work/dexp-repair-r8`, `work/dexp-sleep-timers-v2` и `work/menu-editor`. Исторический снимок `source/` рядом с IMG содержит исходники конкретного выпуска. Самостоятельно он не заменяет эти зависимости.

## 3. Воспроизвести историческую R11.1

Ниже используются [исходники R11.1](../work/dexp-render-r11-1/) и отдельные каталоги для промежуточных файлов и результата. Блоки предполагают, что проверка в разделе 1 завершилась успешно. Для каждого нового прогона создавайте чистую копию, чтобы исключить старые отчёты и промежуточные файлы.

```powershell
$src = 'work/dexp-render-r11-1'
$name = 'repro-r11-1-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$stage = "work/$name"
$out = "work/menu-editor/builds/$name"
if ((Test-Path -LiteralPath $stage) -or (Test-Path -LiteralPath $out)) {
    throw 'Выберите свободное имя'
}
New-Item -ItemType Directory -Path $stage -ErrorAction Stop | Out-Null
Get-ChildItem -LiteralPath $src -File |
    Where-Object { $_.Extension -in '.py','.c','.md' } |
    Copy-Item -Destination $stage -ErrorAction Stop

```

В рабочей копии упаковщика из списка вложений исключена фотография владельца. Снимок исходных скриптов в каталоге `source` сохранён для сравнения. Этапы выполняются по порядку из [отчёта об исправлении MONO](../work/dexp-render-r11-1/2026-12-08_reverse-dexp-mono-fix-report.md).

1. `native_sleep.py` берёт из R9.3 оба `BASE.RKW`, подготавливает таблицы вызовов и через `module.py` компилирует `picker.c` с подключёнными файлами C для ARM926EJ-S. Получаются `<V>.rkw`, `<V>-SLEEP.BIN` и `<V>.json`.
2. `apply_sleep.py` один раз применяет таймеры v2 к свежим модулям, сохраняет входы в `sleep-check/` и сверяет изменённые инструкции с R11.
3. `verify_all.py` запускает 16 заданий. Проверьте `suite-results.json` и журналы `*-tests.log`. Затем `preview_render.py` выводит в PNG проекции экранов по вызовам рисования.
4. [build.py](../work/dexp-render-r11-1/build.py) сверяет хеши модулей с результатами тестов, меняет в FAT16 два `BASE.RKW` и два `SLEEP.BIN`, проверяет CRC, остальные 357 файлов и загрузочную часть, обновляет MD5 контейнера и перечитывает записанный IMG.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
foreach ($step in 'native_sleep.py','apply_sleep.py','verify_all.py','preview_render.py') {
    python -B -X utf8 "$stage/$step"
    if ($LASTEXITCODE -ne 0) { throw "Сбой на этапе $step" }
}

# Меняется только имя результата. build.py проверяет, свободен ли каталог.
python -B -X utf8 -c "import sys; sys.path.insert(0,sys.argv[1]); import build; build.NAME=sys.argv[2]; build.build()" $stage $name
if ($LASTEXITCODE -ne 0) { throw 'Ошибка упаковки' }

$result = Get-Content -Raw -Encoding utf8 -LiteralPath "$out/manifest.json" | ConvertFrom-Json
$newImg = Get-Item -LiteralPath (Join-Path $out $result.image_filename)
$newHash = (Get-FileHash -LiteralPath $newImg.FullName -Algorithm SHA256).Hash
if ($newHash -ne $expected -or $result.output_sha256 -ne $expected -or
    $newImg.Length -ne $base.size_bytes) { throw 'IMG отличается от эталона R11.1' }
Write-Output "$($newImg.FullName)  $newHash"
```

Эталонный прогон R11.1 зафиксировал 114 методов проверки ARM и 2 148 сценариев старых экранов. В `$out` сравните `manifest.json`, `SHA256SUMS.txt`, `mono-verification.json` и `sleep-verification.json`. Инвентарь `artifact-hashes.json` относится к конкретному комплекту. Журналы, пути, имя и вложения могут отличаться при одинаковых байтах IMG.

## 4. Подготовить новую модификацию на R11.1

1. Сохраните комплект для отката по пути `$base.image_path`. Создайте новый каталог `work/<выпуск>` и задайте уникальное `NAME` для упаковщика. Пример выбора R11.1 как `BASE_DIR` и `BASE_HASH` есть в [исходниках первого каталога R12](../work/dexp-library-r12/native_sleep.py). Используйте значения `$base.build_manifest_path` и `$base.sha256`. Историческая переменная `SOURCE_DIR` указывает на исходные модули R9.3 и служит другой цели.
2. Укажите фактическую базу в новом манифесте и адаптируйте список вложений, преобразования и тесты к составу выпуска. При изменении интерфейса сохраняйте преобразование MONO в байтовую маску перед выводом и таймеры v2. Не включайте старый код R11 без исправления. Для новых выпусков в «Опции → Информация → Версия ПО» после штатной строки добавляйте ` - R<номер>`. Заголовок библиотеки — «Библиотека».
3. Повторите проверки обоих вариантов, добавьте тест изменённой функции и сверьте перечень изменённых ресурсов. Сравните SHA-256 результата с **новым** манифестом и проверьте, что эталон R11.1 остался неизменным. Измерения на читалке фиксируйте отдельно в `work/DEVICE-STATUS.md`. Для отката используйте проверенный IMG из раздела 1.

Файлы и команды [тестовой R12.8](../work/dexp-library-r12-8/BUILD.md) относятся к отдельной цепочке R12.4 → R12.5 → R12.6 → R12.7 → R12.8. Параметр `development_base` в `BASELINE.json` фиксирует выбор для R12.5. Правила текущей разработки изложены в [AGENTS.md](../AGENTS.md).
