"""Write the evidence-based final build report from verified artifacts."""
import json,hashlib
from native_sleep import HERE,BASE_HASH,BASE_DIR

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    suite=json.loads((HERE/'suite-results.json').read_text());assert len(suite)==19 and all(x['exit_code']==0 for x in suite)
    checks={p.name.removesuffix('-verification.json'):json.loads(p.read_text(encoding='utf-8')) for p in HERE.glob('*-verification.json')}
    stress=checks['catalog-stress'];assert stress['passed'];sleep=json.loads((HERE/'sleep-check/sleep-verification.json').read_text());assert sleep['passed']
    methods=sum(c['methods'] for c in checks.values())+sleep['methods'];reg=json.loads((HERE/'regressions.json').read_text());cases=sum(x['arm_cases'] for x in reg.values())
    meta={v:json.loads((HERE/(v+'.json')).read_text()) for v in ('SYSTEM','SYSTEM00')}
    imports=['# Внешние зависимости ARM-модуля R12.2','', 'BASE.RKW — монолитный ARM raw-образ со своими RKW-заголовком/CRC, без PE/ELF import table. `picker.o` — ARM ELF relocatable; `module.py` проверяет и разрешает его релокации. Неопределённые символы приводят к остановке сборки. API ниже связывается по проверенным сигнатурам штатной прошивки; таблицы с точными вариантными адресами сохраняются в SYSTEM/api.h и SYSTEM00/api.h.', '', '| API | SYSTEM | SYSTEM00 |','|---|---|---|']
    names=['normalize','cat_memclear','catalog_original','timer_set','timer_kill','book_new','book_free','book_name','book_dir','book_id','book_info','book_parse','book_info_path','app_launch']
    for n in names:imports.append(f"| {n} | `{meta['SYSTEM']['api'][n]:#x}` | `{meta['SYSTEM00']['api'][n]:#x}` |")
    (HERE/'E-imports.md').write_text('\n'.join(imports)+'\n',encoding='utf-8')
    report=f'''# DEXP S31 R12.2 — история, управление и страницы

Тестовая версия на базе R11.1, SHA-256 `{BASE_HASH}`. Устройство не перепрошивалось.

## Наблюдения и выводы

E-001. См. hardware-observation.md. Ограничение двумя строками на R12.1 не воспроизводится в обычном потоке одиночных событий в эмуляторе. Его аппаратная причина не установлена.

E-002. Для SYSTEM диспетчер {meta['SYSTEM']['catalog']['dispatch']:#x}, для SYSTEM00 {meta['SYSTEM00']['catalog']['dispatch']:#x}. Команды 0 и 1 обе запускают 0x08230001. Общий код обнуляет поле +2, только команда 0 устанавливает 1. Адреса полей {meta['SYSTEM']['catalog']['flags']+2:#x} и {meta['SYSTEM00']['catalog']['flags']+2:#x}. Код отрисовки истории загружает это же поле и выбирает SID 0xA23D (SYSTEM 0x600f0888, SYSTEM00 0x600f0acc). verify_history.py сверяет переходы и байты с R11.1. F-001. R12.1 перехватывала оба режима. Теперь проверка выполняется до обращения к модулю.

P-001. Главное меню → команда «История» → исходное начало BookShelf через трамплин. «Книги» → модуль каталога, при недоступности модуля срабатывает штатный вход. Тест 05 исполняет диспетчер и вход ARM, подменяет запуск приложения и границу штатного обработчика. Создание окна истории на устройстве требует проверки.

E-003. В главном меню ARM используются 16-битные поля +0x24 и +0x26 для выбора и предыдущей позиции. В R12.1 там находился 32-битный курсор. Запись именно в окно каталога на устройстве не доказана. F-002. В R12.2 весь контекст каталога вынесен за первые 128 байт. Тест 06 меняет старое поле между нажатиями и проверяет рамку после каждого шага. Добавлены коды 0x15, 0x1d, 0x25 из главного меню. Корень использует циклический выбор, боковые кнопки дают ещё один способ перехода. Код и счётчик событий видны только на этом экране.

P-002. Событие 1023 → обработчик окна → изменение позиции → перерисовка. В списках остаётся шаг восемь для боковых кнопок, границы ограничены первой и последней записью. Повторно используется list_pages из R11.1. Тест 07 проверяет правый край x=746, y=9, смену страницы, отсутствие нижнего номера и скрытие номера для короткого списка.

## Проверки

{methods} методов ARM, {cases} проверок разметки, 19 программ. См. suite-results.json и navigation-verification.json. Обе сборки проверены с индексом на 10 000 книг. При переносе полей два теста читали старые смещения. После обновления адресов count и rows тесты запущены повторно. Файловая система, отрисовка, таймеры и запуск движка заменены в тестах. Эскизы отражают команды рисования. Электронная бумага, реальная клавиатура и скорость носителя не эмулируются. Ограничения и план проверки приведены в README.md и CATALOG-TESTING.md.
'''
    (HERE/'2026-12-14_reverse-dexp-library-r12-2-report.md').write_text(report,encoding='utf-8');print('report',methods,'ARM methods',cases,'layout checks')
if __name__=='__main__':main()
