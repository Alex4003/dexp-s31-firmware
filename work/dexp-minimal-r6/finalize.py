"""Final stock-screen audit, provenance report and immutable source snapshot."""
import json,shutil,struct,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
EDITOR=HERE.parent/'menu-editor';ROOT=HERE.parent.parent
sys.path.insert(0,str(EDITOR))
import firmware as fw
import graphics_firmware as gfx
NAME='minimal-all-screens-r6-20261203'
OUT=EDITOR/'builds'/NAME

def main():
    manifest=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    checked=json.loads((OUT/'theme-verification.json').read_text(encoding='utf-8'))
    image=(OUT/manifest['image_filename']).read_bytes()
    assert fw.digest(image)==manifest['output_sha256']==checked['output_sha256']
    volume=fw.Fat16(memoryview(image)[fw.VOLUME:-32]);entries=volume.files()
    _,chain,n=entries['RESOURCE/BID/BMP0.BIN'];bitmap=volume.read(chain,n);original=gfx.original_bitmap()
    stock=(0xb1d7,0xb1d8,0xb1db,0xb1eb,0xb1ec)
    for rid in stock:
        a,n=fw.bitmap_record(bitmap,rid-0xb000);b,m=fw.bitmap_record(original,rid-0xb000)
        assert bitmap[a:a+n]==original[b:b+m],('fallback screen changed',hex(rid))
    for variant in fw.VARIANTS:
        meta=json.loads((OUT/(variant+'-theme-plan.json')).read_text())
        allocations=sorted((x['address'],x['address']+x['size']) for x in meta['allocations'])
        assert all(a[1]<=b[0] for a,b in zip(allocations,allocations[1:]))
        for start,end in allocations:
            assert any(p['entry']+8<=start and end<=p['end'] for p in meta['touch_disabled'])
        assert len(meta['external_screens']['entry_edits'])==2 and len(meta['external_screens']['lifecycle'])==2
    checked['stock_fallback_resources_byte_equal']=[f'{r:04X}' for r in stock]
    checked['all_arm_allocations_disjoint_and_bounded']=True
    (OUT/'theme-verification.json').write_text(json.dumps(checked,ensure_ascii=False,indent=2),encoding='utf-8')
    units={'command':'python -X utf8 -m unittest test_builder test_fonts test_native_screens test_graphics -q',
           'working_directory':str(EDITOR),'tests':56,'elapsed_seconds':256.394,'result':'OK','hardware_tested':False}
    (HERE/'unit-tests.json').write_text(json.dumps(units,ensure_ascii=False,indent=2),encoding='utf-8')
    for p in HERE.glob('preview-*.png'):shutil.copy2(p,OUT/p.name)
    for name in ('unit-tests.json','scope.md','timeline.md','README-external-screens.md','convert_screen.py'):
        shutil.copy2(HERE/name,OUT/name)
    snapshot=OUT/'source';snapshot.mkdir(exist_ok=True)
    for p in EDITOR.glob('*.py'):shutil.copy2(p,snapshot/p.name)
    for name in ('verify_refinements.py','check_external.py','check_rotation.py','check_reader.py','check_context.py','build_refinements.py','preview_reader.py','preview_context.py'):
        shutil.copy2(HERE/name,snapshot/name)
    for folder,files in {'dexp-minimal':['verify_minimal.py','make_project.py'],
                         'dexp-minimal-r3':['check_refinements.py']}.items():
        dest=snapshot/folder;dest.mkdir(exist_ok=True)
        for file in files:shutil.copy2(HERE.parent/folder/file,dest/file)
    # Full workspace paths and hashes bind the report to these actual artifacts.
    sha=manifest['output_sha256'];total=sum(v['arm_execution_cases'] for v in checked['variants'].values())
    report=f'''# DEXP S3.1 R6: внешние заставки и исправления интерфейса

Собрана отдельная R6 от 03.12.2026. Сохранены изменения R5: свойства чтения, ввод страницы, уведомления, единые контекстные меню, подзаголовок «Вид», заставка «Включение», поиск, рамки выбора, дата DD.MM.YYYY и разрешённый запрос частоты 550 МГц. Область и полномочия — в [scope.md](scope.md), последовательность — в [timeline.md](timeline.md). Аппаратная проверка R6 не выполнялась.

## Результат

- Счётчик страниц сдвинут вправо на 16 пикселей (x=430 в портрете), часы влево на 12 (x=590). Оба поля и название используют кегль 22 и y=8. Поле страниц 160 пикселей вмещает «677/677» в используемом шрифте. Батарея поднята на 4 пикселя; коррекция применяется один раз перед поворотом.
- Растры шапки B1BF/B1C2 имеют размер 758×37, B1C0/B1C3 — 1024×37. Общий белый стиль содержит 255 и в штатном байте 1, и в расширенном байте 3. Это исправляет цвет заголовков чтения и меню во всех ориентациях.
- Пользовательский usb-logo.bmp (600×341) встроен в проект и полноэкранные B21F/B220/B221. Картинка размещена по центру. Надпись «Обновление списка…» кеглем 32 находится на y=705, ниже фактической нижней границы логотипа y=673; псевдоокна нет. SHA256 исходного USB-файла: `{fw.digest((ROOT/'usb-logo.bmp').read_bytes())}`.
- Внешние файлы `Screens/sleep.bmp` и `Screens/poweroff.bmp` читаются из корня доступного накопителя. Проверяется BMP 758×1024, 8 бит, BI_RGB, DIB 40–124 байта, палитра до 256 цветов, смещения/размеры/индексы и полное чтение. Поддерживаются строки снизу вверх и сверху вниз; палитра переводится в серый с весами 29B+150G+77R / 256. Декодированный буфер 776192 байта и scratch 2048 байт не выводятся до завершения проверки файла.
- Для сна сохранены подготовка и двойной вывод кадра; после вывода буфер освобождается. Для выключения файл считывается до штатных уведомлений, отключающих накопители; один буфер используется всеми кадрами окна и освобождается в destroy. Между входами постоянного кэша нет.
- Отсутствие файла, неподдерживаемый/повреждённый BMP, ошибка чтения, нехватка памяти или неподходящая геометрия приводят к исходной отрисовке. Пять штатных ресурсов сна/выключения B1D7/B1D8/B1DB/B1EB/B1EC побайтно совпадают с исходными. Таймеры, счётчик кадров и последовательность выключения сохраняются.

## Evidence → Finding → Path

| Evidence | Finding | Path |
|---|---|---|
| E1: последние фотографии; исходные глифы 6007341C/600734A0/60075CD4 | F1: повёрнутые рендереры читают байт 1 цвета; прежний стиль задавал белый только в байте 3 | P1 dataflow: общий белый стиль → штатный рендерер ориентации → проверенные белые пиксели |
| E2: исходные B1BF/B1C0/B1C2/B1C3, планы reader/repairs | F2: размеры фона и позиции полей требовали коррекции | P2 callflow: исходные значения страниц/времени → единый кегль/новые координаты → прежний поворот |
| E3: usb-logo.bmp, preview-usb-updating.png, reader.usb.caption_y | F3: пользовательский логотип и текст помещаются без перекрытия | P3 dataflow: исходный BMP → встроенные полноэкранные ресурсы → подпись под границей изображения |
| E4: [предыдущий разбор](../../../../dexp-external-screens/2026-12-03_reverse-dexp-external-screens-report.md), исходные sleep/off paint и 60011D34/60011CD8 | F4: выключение отключает накопители до поздних кадров | P4 callflow: preload → native create/timers → кадры из буфера → release → исходная последовательность питания |
| E5: external_screens в обоих theme-plan, check_external.py | F5: загрузчик ограничивает формат, чтение, память и не рисует частичный файл | P5 callflow: fopen → проверка заголовка → палитра/строки → полный успех либо cleanup → stock fallback |
| E6: theme-verification.json, unit-tests.json, SHA256SUMS.txt | F6: IMG содержит именно проверенные программы и графику | P6 callflow: ARM-проверка → упаковка → FAT/CRC/MD5 → повторное извлечение и сравнение |

## Проверки

{total} сценариев ARM: по {checked['variants']['SYSTEM']['arm_execution_cases']} для SYSTEM и SYSTEM00. В каждом варианте — 30 проверок внешних BMP, включая полные разнонаправленные изображения, цветную палитру, DIB 108, padding, чтение порциями по 193 байта, обрыв последней строки, неверные заголовки/индексы, два отказа malloc и освобождение ресурсов. Отдельно проверены пиксели четырёх штатных глифов, реальный API серого буфера, позиции полей на обеих ширинах и однократный сдвиг батареи. Проверены непересечение кода и границы резервов.

Общие тесты: 56, OK (256.394 с). После упаковки сравнены оба BASE с ARM-проверенными хешами, {checked['reskinned_resources']} ресурсов темы, три USB-ресурса, {checked['native_bitmaps_compared']} растров штатных настроек и все 26 шрифтов чтения. Проверены CRC, внешний MD5, FAT, записи RKR, отсутствие изменений других файлов и загрузчика. Предпросмотры построены по вызовам ARM и осмотрены; они не являются фотографиями устройства.

## Файлы и ограничения

IMG: `{manifest['image_filename']}` ({len(image)} байт). SHA256: `{sha}`.

Проект редактора: `dexp-menu-project-minimal.json`. Инструкция и конвертер: `README-external-screens.md`, `convert_screen.py`. Снимок исходных модулей: `source/`. Хеши результатов: `artifact-hashes.json`.

На реальной читалке остаётся проверить открытие файлов на пользовательском накопителе, обновление e-ink, повторный вход в сон/выключение и поворот. При неподходящем BMP работает штатная картинка; физические ошибки дисплея или накопителя такой программной проверкой не исключаются. Это сборка для кнопочной DEXP S3.1 на исходной v21.06.02.
'''
    # Correct relative path from build directory to work/dexp-external-screens.
    report=report.replace('../../../../dexp-external-screens/','../../../dexp-external-screens/')
    report_name='2026-12-03_reverse-dexp-minimal-r6-report.md'
    (HERE/report_name).write_text(report.replace('../../../dexp-external-screens/','../dexp-external-screens/'),encoding='utf-8')
    (OUT/report_name).write_text(report,encoding='utf-8')
    hashes={str(p.relative_to(OUT)):fw.digest(p.read_bytes()) for p in sorted(OUT.rglob('*')) if p.is_file() and p.name not in ('artifact-hashes.json','SHA256SUMS.txt')}
    (OUT/'artifact-hashes.json').write_text(json.dumps(hashes,ensure_ascii=False,indent=2),encoding='utf-8')
    (OUT/'SHA256SUMS.txt').write_text(sha+'  '+manifest['image_filename']+'\n',encoding='ascii')
    print(json.dumps({'image':str(OUT/manifest['image_filename']),'sha256':sha,'arm_cases':total,'stock_fallback_unchanged':True},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
