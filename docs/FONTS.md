# Шрифты для сборки и проверок

В корне находится `pressstart.ttf`, который использует скрипт отрисовки версии. В R11.1 тот же файл хранится в `FONT/UIFONT.TTF` и `FONT/VERDANA.TTF`. Его SHA-256 равен `7b939b816f8ce185dd8c2c59e85fb05d3dcd5cde0c0b0de4a1651cb5af9c2c2b`. [Сведения об авторстве шрифтов](../work/pixel-fonts-trial/LICENSES.md) · [Лицензия Press Start 2P](../PressStart2P-OFL.txt).

Для тестов смены гарнитуры и замеров отрисовки нужны локальные файлы PT Root UI. Поместите их в `paratype/` в корне проекта. Они не входят в скачиваемый комплект. В исходных тестах использовались следующие файлы.

| Имя | SHA-256 |
| --- | --- |
| `pt-root-ui_regular.ttf` | `8bb5aebbc860ae7a509d31e122b25f4f2cfb9c83580213fb725cbd4c53ac0742` |
| `pt-root-ui_medium.ttf` | `fffac20e803b96065d01046f8d2661809e865b967ecbe1608266e1a7cb6e2ed0` |
| `pt-root-ui_bold.ttf` | `ea302d91c40489ee210da709aac3928e8684d014f0e346927fa6bc51c245ff22` |

Стенд под Windows также читает системные шрифты из `C:\Windows\Fonts`. Для скачивания и проверки готовых образов через [images.py](../scripts/images.py) шрифты устанавливать не требуется.
