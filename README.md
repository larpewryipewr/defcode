# Helium Code 1.2

Инструмент для программирования с ИИ: чат в терминале и GUI, построенный на движке OpenCode 2.7.0.

[Подключение Android, лимит, плагины и Git](docs/release-1.2.md)

## Новое в 1.2

- Единый лимит GPT 6 Luna для текущего профиля ПК и подключённых телефонов — 1 млн токенов за последние 5 часов. Проверка через `helium usage`. Остальные провайдеры учитываются отдельно.
- На ПК откройте «Телефон» и включите доступ. В приложении Android вставьте личный код в «Связь с ПК». Для Helium держите ПК включённым. Нужен OpenSSL на ПК.
- В GUI можно менять шрифт, размер текста, плотность и панель файлов. Добавлены поиск по файлам и менеджер локальных плагинов.
- Доступен импорт серверных плагинов OpenCode и совместимых навыков и команд Codex и Claude Code. Хуки и MCP не запускаются автоматически.
- Команда `helium commit -m "Описание"` добавляет подпись Helium Code к коммиту из подготовленных изменений. Для ссылки на аккаунт GitHub укажите его noreply-адрес в настройках.

## Возможности

- **Чат с ИИ** в терминале, в OpenCode GUI и в браузере.
- **Модели:** GPT 6 Luna через провайдера Helium (нужен ключ Helium), а также Anthropic, OpenAI, OpenRouter и другие со своими ключами; Ollama — в GUI.
- **Luna отвечает целиком**, а не по частям.
- **Темы:** бирюзовая, синяя, фиолетовая; тёмная и светлая.
- **Helium Duet** — цепочка из до 5 шагов с агентами `helium`, OpenCode, Claude Code, Codex CLI или своим CLI. Изменения попадают в проект только после команды apply.
- **Android:** только чат, без доступа к файлам и командам.

## Установка

Для сборки из Git доступны команды ниже. Имена файлов, создаваемых процессом выпуска на GitHub, приведены в таблице.

| Система | Файл |
|---|---|
| Linux | `helium-1.2.0-linux-x64.tar.gz` |
| Windows | `helium-1.2.0-windows-x64.zip` |
| macOS (Intel) | `helium-1.2.0-darwin-x64.tar.gz` |
| macOS (Apple Silicon) | `helium-1.2.0-darwin-arm64.tar.gz` |
| Android | `helium-1.2.0-android.apk` |

Пример для Linux:

```bash
tar xzf helium-1.2.0-linux-x64.tar.gz

./helium
```

> ⚠️ Windows, macOS и Android на устройствах не проверялись.

## Первый запуск и ключ

Сохраните ключ Helium (для GPT 6 Luna):

```bash
helium auth set helium   # введите ваш_ключ
```

Затем запустите чат:

```bash
helium          # OpenCode GUI
helium cli      # терминал
helium update --check  # проверка опубликованных релизов GitHub
helium update   # установка с проверкой SHA-256
helium gui .    # графический клиент OpenCode
helium gui --web # настройки и чат в браузере
```

Если переезжаете с версии 0.3.x (DefCode, проект закрыт) — перенесите настройки:

```bash
helium migrate
```

## Helium Duet

Цепочка шагов выполняется по порядку; файлы проекта меняются **только после apply**. Отдельная папка каждого шага — это не песочница.

Пример (`examples/duet.json`):

```bash
helium duet run examples/duet.json "добавь валидацию ввода"
helium duet apply <run>            # применить изменения к проекту
helium duet rollback <run> <шаг>   # откатиться к состоянию после шага
helium duet resume <run> <шаг>     # продолжить с указанного шага
```

## Сборка из исходников

```bash
bun install --frozen-lockfile
bun run build
```

Для сборки нужны Bun и Rust с Cargo. Запустите `dist/helium gui .`. Для настроек Helium откройте `helium gui --web`. Вариант Rust доступен при локальной сборке через `helium gui --native`.

## Ограничения

- Отдельная папка шага Duet — не песочница.
- Android-версия — только чат, без доступа к файлам и командам.
- Windows, macOS и Android на устройствах не проверялись.
- Версии 0.3.x относятся к DefCode, который закрыт.

## Лицензии и благодарности

Движок собран из OpenCode v2.7.0 (лицензия MIT). Проект **не связан** с командой OpenCode. Спасибо авторам OpenCode.

---

Co-Authored-By: Claude <noreply@anthropic.com>
