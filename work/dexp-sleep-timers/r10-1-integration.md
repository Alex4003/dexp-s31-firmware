# Перенос исправлений сна на R10.1

Дата: 2026-12-07, Europe/Moscow. flavor=null. Основание: текущий запрос владельца и [scope.md](scope.md); порядок: [timeline.md](timeline.md). Полный алгоритм и ограничения — [отчёт](2026-12-07_reverse-dexp-sleep-timers-report.md).

Взята последняя R10.1 с `.dexp-config` и ровными шапками, базовый SHA256 `2eb49c7d7ef6b003a18b183b5e10e6ae831ad4211e2c6b0db0c4c91f2f26ebd3`. Это не утверждение об аппаратной проверке R10.1: в этом чате её запуск отдельно ещё не подтверждён.

## Что перенесено

Тот же патч из исправленного исследования: ручной сон использует обычный выбор auto-poweroff/battery deadline; при уже открытой заставке повторный display-sleep не участвует в выборе. Штатные низкозарядные интервалы, абсолютное время выключения, RTC cleanup, resume, частоты и stop mode сохранены. Новых файлов настроек и пунктов меню нет.

Каждый BASE изменяется только в четырёх проверенных участках: 44 байта кода плюс два CRC (8 байт). Меняются только SYSTEM/BASE.RKW и SYSTEM00/BASE.RKW. Все 359 остальных файлов, включая оба SLEEP.BIN, графику, шрифты, CSS, скрытую папку/миграцию и шапки R10.1, сохраняются побайтно. Загрузочный префикс, FAT, каталог и размеры файлов сохраняются. R10.1 и прочие опубликованные IMG не переписываются.

## Проверки и Evidence

| Evidence | Источник | Наблюдение |
|---|---|---|
| E-10.1-input | preparation.json | Хеш IMG проверен; обе IdleDetect целиком совпадают с исследованным исходным кодом; внешних ссылок на освобождаемый диагностический блок нет |
| E-10.1-plan | SYSTEM/SYSTEM00-patch-plan.json, *-plan-dry-run.log, *-patched-disassembly.txt | Before/after проверяются до записи, ARM-планы проходят offline dry-run; повторный патч отклоняется |
| E-10.1-run | sleep-tests.log, sleep-verification.json | 10 методов / 544 ARM-вызова для SYSTEM/SYSTEM00: пороги батареи, открытая/закрытая заставка, секунды, полночь, автовыключение, cleanup и 1-секундный idle callback |
| E-10.1-img | manifest.json, artifact-hashes.json, SHA256SUMS.txt | Хеш готового IMG, CRC BASE и MD5; извлечение новых BASE, совпадение остальных файлов и служебных структур |

У всех Evidence: observed_at=2026-12-07, source_type=file/log, artifact_path — названные файлы пакета, content_hash=artifact-hashes.json, linked_workitem=R10.1 sleep integration, supersedes=none. Импортообразные границы KRLD, RTC/I2C/OS APIs описаны в E-imports.md и исходном отчёте; новых внешних API здесь не добавлено.

F-10.1: status=validated ARM/byte comparison; confidence=high для переноса, не определена для реального расхода; severity=n/a_re; location=IdleDetect обеих BASE; evidence_ids=E-10.1-input/E-10.1-plan/E-10.1-run/E-10.1-img. Совместимость с UI обоснована побайтной неизменностью его модулей/ресурсов и всех BASE-байтов вне 44-байтового таймерного патча и CRC; 78 UI-методов повторно не запускались.

P-10.1, path_type=callflow: запрос ручного/автоматического сна → прежняя заставка и модуль R10.1 → исправленный выбор ближайшего off/battery срока при открытой заставке → штатные RTC APIs и stop mode → штатный resume/checker. Связь: E-10.1-plan/E-10.1-run → F-10.1. Физические часы, IRQ, SCU и ток потребления на ПК не эмулируются. Уменьшение разряда не объявляется доказанным.

## Повторить сборку

Из корня проекта с прежними образами и локальной toolchain:

```powershell
python -X utf8 work/dexp-sleep-timers/build.py prepare r10-1
python -X utf8 work/dexp-sleep-timers/test_sleep.py --input-dir work/dexp-sleep-timers/r10-1 *> work/dexp-sleep-timers/r10-1/sleep-tests.log
python -X utf8 work/dexp-sleep-timers/build.py package r10-1
```

Пакет публикуется в `work/menu-editor/builds/sleep-timers-r10-1-20261207` и не перезаписывается. Для аппаратной проверки отключите USB, проверьте сон по кнопке, автоматический сон, пробуждение и автовыключение. Для сравнения расхода используйте одинаковые условия со старым и новым IMG; экономия пока не измерена.
