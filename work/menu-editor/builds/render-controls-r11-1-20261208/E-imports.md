# E-imports — опоры для расширения R10

Объект — монолитная ARM прошивка KRLD. Обычной таблицы импортов PE/ELF нет. Границы API взяты из доказанных ранее прямых BL, литералов и vtable, затем проверяются в исходных байтах обеих версий.

Предшествующая проверка: ../dexp-font-smoothing/2026-12-08_reverse-dexp-font-smoothing-report.md и render-verification.json. Native GUI font_update — SYSTEM 0x60084438; glyph dispatcher — вызов 0x60079288; CRengine AA manager method — 0x602C9F50; weight setter — 0x6020D900; request render — 0x60244EF4. Они различают GUI font contexts, общий CRengine manager, gamma и дополнительный weight.

Для изменения задействованы нативные GUI window/key/paint API, файловые обёртки конфигурации и статические font/CRengine API. Сетевые/криптографические API, реестр Windows и внедрение в процессы в этот путь не входят. FS endpoints заменяются в ARM-стенде, а собственные menu/render/settings функции исполняются из собранного модуля.

Инструменты: существующая локальная Zig ARM926 toolchain, Capstone, Unicorn. Исходные образы не перезаписываются. Структурные планы патчей, байты и хеши сохраняются вместе со сборкой.
# Дополнение R11.1

Монолитная ARM-прошивка, без PE/ELF import table. Дополнительные проверенные boundaries: native font_glyph 0x60084730, FT_Bitmap_Convert 0x6014D2E4, FT_Bitmap_Done 0x6014D298, per-context FT_Bitmap +0x386C. Native allocator wrappers исполняются; FT_Memory callbacks являются fixtures. SYSTEM00 сопоставляется сигнатурами; для похожих rotated blitters используются полные 128 байт.

