# helium 1.0 (Based on OpenCode 2.6.7 / на основе OpenCode 2.6.7)

- **Название helium** в терминале и свои темы: бирюзовая, синяя, фиолетовая; тёмная и светлая.
- **GUI для компьютера** (`helium gui`): мастер настройки, чаты, файлы проекта, изменения, запрос разрешений.
- **Android** с тем же интерфейсом (только чат, без доступа к файлам и командам).
- **Исправлена ошибка GPT 6 Luna** `'stream_options' parameter is only allowed when 'stream' is true`. Ответ появляется целиком, а не по частям.
- **Helium Duet**: до 5 CLI-агентов в одной цепочке.

## Установка

Linux и macOS:

```
mkdir helium && tar -xzf helium-1.0-*.tar.gz -C helium
./helium/helium-gui ~/путь/к/проекту   # окно
./helium/helium                        # терминал
```

Windows: распакуйте zip и запустите `helium-gui.cmd`. Android: установите APK.

Для GPT 6 Luna нужен ключ Helium: его спросит мастер настройки (в терминале: `helium auth set helium`).

GUI открывается в окне браузера. Сборки для Windows и macOS на реальных устройствах не проверялись. APK подписан отладочным ключом.

Движок собран из [OpenCode](https://github.com/anomalyco/opencode) v2.6.7 (лицензия MIT, файл `LICENSE.opencode`) с изменённым названием. Helium не связан с командой OpenCode.
