# E-imports — идентификация и границы платформы

- observed_at: 2026-12-07
- source_type: file
- source_ref: исходные SYSTEM/BASE.RKW и SYSTEM00/BASE.RKW; survey.json; SYSTEM-stock-disassembly.txt
- repro_command: `python -X utf8 work/dexp-sleep-timers/inspect_firmware.py`
- content_hash: SHA-256 исходных модулей приведены в survey.json; хеш этого документа и листингов — в artifact-hashes.json.
- artifact_path: survey.json
- linked_workitem: offline sleep timer repair
- supersedes: none

Образ — монолитная прошивка KRLD с ARM-кодом. Обычной таблицы импортов PE/ELF здесь нет. Эквивалентная опора для анализа — прямые BL-вызовы статически скомпонованных API и литералы RAM/MMIO. Метод не доказывает отсутствие иных подсистем во всём образе.

Для SYSTEM установлены:

| Класс | Граница кода | Назначение |
|---|---|---|
| RTC / I2C | 0x6005446C, 0x60054584, 0x60054770, 0x600547BC, 0x60054810 | чтение времени; запись будильника; включение alarm; countdown; включение countdown |
| I2C transport | 0x600556F4, 0x60055730, 0x60055714, 0x6005574C | открытие; чтение; запись; закрытие |
| OS | 0x602B4234 / 0x602B4244 | защита списка idle-записей |
| Выключение | 0x600A3A54, событие 0xCE | отправка штатного события выключения |
| Отладка | 0x60093010 | заглушка `bx lr` |
| SoC power | 0x60055E9C | аппаратный вход в stop mode; не изменяется и не исполняется на ПК |

Файловый ввод-вывод и сетевые API в изменяемой функции IdleDetect не вызываются. Заставки и пользовательские настройки остаются в прежних модулях. SYSTEM00 имеет собственные адреса: их нельзя получать единым смещением для всех подсистем; конкретные адреса извлекаются из BL/literal и сохранены в survey.json.
