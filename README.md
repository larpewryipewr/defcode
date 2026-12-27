# Helium 1.0

Инструмент для программирования с ИИ: чат в терминале и GUI, построенный на движке OpenCode 2.6.7.

## Возможности

- **Чат с ИИ** в терминале и в браузере (GUI).
- **Модели:** GPT 6 Luna через провайдера Helium (нужен ключ Helium), а также Anthropic, OpenAI, OpenRouter и другие со своими ключами; Ollama — в GUI.
- **Luna отвечает целиком**, а не по частям.
- **Темы:** бирюзовая, синяя, фиолетовая; тёмная и светлая.
- **Helium Duet** — цепочка из до 5 шагов с агентами `helium`, OpenCode, Claude Code, Codex CLI или своим CLI. Изменения попадают в проект только после команды apply.
- **Android:** только чат, без доступа к файлам и командам.

## Установка

Скачайте архив для своей системы со [страницы релиза](https://github.com/larpewryipewr/defcode/releases/tag/v1.0.0) и распакуйте:

| Система | Файл |
|---|---|
| Linux | `helium-1.0-linux-x64.tar.gz` |
| Windows | `helium-1.0-windows-x64.zip` |
| macOS (Intel) | `helium-1.0-darwin-x64.tar.gz` |
| macOS (Apple Silicon) | `helium-1.0-darwin-arm64.tar.gz` |
| Android | `helium-1.0-android.apk` |

Пример для Linux:

```bash
mkdir -p ~/helium ~/.local/bin
tar -xzf helium-1.0-linux-x64.tar.gz -C ~/helium
ln -sf ~/helium/helium ~/.local/bin/helium   # команда helium из любой папки
helium --version
```

> ⚠️ Windows, macOS и Android на устройствах не проверялись.

## Первый запуск и ключ

Сохраните ключ Helium (для GPT 6 Luna):

```bash
helium auth set helium   # введите ваш_ключ
```

Затем запустите чат:

```bash
helium          # чат в терминале
helium gui      # окно в браузере (можно указать папку: helium gui [папка])
```

Если переезжаете с версии 0.3.x (DefCode, проект закрыт) — перенесите настройки:

```bash
helium migrate
```

## Helium Duet

Цепочка шагов выполняется по порядку; файлы проекта меняются **только после apply**. Шаги работают в отдельной копии проекта (git worktree) со снимком после каждого шага. Это не песочница.

Запускайте из папки своего проекта: это должен быть git-репозиторий хотя бы с одним коммитом. Пример [`examples/duet.json`](examples/duet.json) лежит в исходниках (в архивах релиза его нет) и использует `claude`, `codex` и `opencode`: установите их или замените в файле.

```bash
helium duet run /путь/к/исходникам/examples/duet.json "добавь валидацию ввода"
helium duet apply <run>            # применить изменения к проекту
helium duet rollback <run> <шаг>   # откатиться к состоянию после шага
helium duet resume <run> <шаг>     # продолжить с указанного шага
```

## Сборка из исходников

```bash
git clone https://github.com/larpewryipewr/defcode helium-code
cd helium-code
bun install
bun run build
./dist/helium
```

Такая сборка использует движок из npm без названия helium.

## Ограничения

- Рабочая копия проекта в Duet — не песочница.
- Android-версия — только чат, без доступа к файлам и командам.
- Windows, macOS и Android на устройствах не проверялись.
- Версии 0.3.x относятся к DefCode, который закрыт.

## Лицензии и благодарности

Движок собран из OpenCode v2.6.7 (лицензия MIT). Проект **не связан** с командой OpenCode. Спасибо авторам OpenCode.

Co-authored-by: Claude <noreply@anthropic.com>

Co-authored-by: Qwen-Coder <qwen-coder@alibabacloud.com>
