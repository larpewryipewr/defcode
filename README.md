# DefCode Terminal

<p align="center">
  <img src="assets/defcode-logo.webp" alt="DefCode logo" width="180">
</p>

DefCode — кроссплатформенный ИИ-помощник программиста в терминале. Он подключается к облачным API и локальным моделям, читает файлы, анализирует изображения и кадры видео, а также создаёт готовые программы и многoфайловые проекты.

## Возможности

- Провайдеры: Ollama, OpenAI-compatible API (локальный сервер модели), OpenAI API и Anthropic API.
- Вложения: текст и исходный код, PDF (опциональный пакет), DOCX, PPTX, XLSX, изображения PNG/JPEG/WebP/GIF.
- Видео: FFmpeg извлекает до четырёх кадров с интервалом примерно 10 секунд; кадры прикрепляются к запросу как изображения.
- Генерация: режим ready создаёт готовую программу с README, project создаёт структуру проекта с несколькими файлами.
- Профили: Mini, Small, Medium, Large и Max задают лимит длины ответа.
- Плагины: локальные расширения из отдельного репозитория larpewryipewr/defcode-plugin.
- Платформы: Windows, Linux, macOS и FreeBSD/другие Unix-подобные ОС при наличии Python 3.11+.

Модель и API должны поддерживать vision, если нужно анализировать фото или кадры видео.

## Установка

Для установки доступны три установщика в корне репозитория:

| Файл | Система |
|---|---|
| install.sh | Linux, macOS, FreeBSD и Unix-подобные системы |
| install.ps1 | Windows PowerShell |
| install.bat | Windows CMD (запускает install.ps1) |

Требуется Python 3.11 или новее. Для install.sh нужны tar и один из инструментов curl или fetch. Установщик PowerShell скачивает исходный архив GitHub, если его запускают отдельно от клона репозитория.

### Linux / macOS / FreeBSD

Из клона репозитория:

~~~sh
git clone https://github.com/larpewryipewr/defcode.git
cd defcode
chmod +x install.sh
./install.sh
~~~

Или скачать и запустить скрипт:

~~~sh
curl -fsSL https://raw.githubusercontent.com/larpewryipewr/defcode/main/install.sh | sh
~~~

Команда defcode устанавливается в ~/.local/bin. При необходимости добавь этот каталог в PATH, как подскажет установщик.

### Windows PowerShell

Открой PowerShell в папке репозитория:

~~~powershell
git clone https://github.com/larpewryipewr/defcode.git
cd defcode
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
~~~

### Windows CMD

Запусти install.bat из папки репозитория:

~~~bat
git clone https://github.com/larpewryipewr/defcode.git
cd defcode
install.bat
~~~

PowerShell-установщик добавляет DefCode\venv\Scripts в пользовательский PATH. Открой новое окно терминала после установки.

### Что делают установщики

- Проверяют наличие Python 3.11+.
- Скачивают исходники DefCode, если запуск идёт не из клона репозитория.
- Создают отдельное виртуальное окружение в пользовательском каталоге.
- Устанавливают пакет DefCode и команду defcode.
- Не запрашивают и не сохраняют API-ключи.

По умолчанию виртуальное окружение размещается в ~/.local/share/defcode/venv на Unix-подобных системах и %LOCALAPPDATA%\DefCode\venv на Windows. Можно изменить каталог установки переменной DEFCODE_HOME.

После установки:

~~~bash
defcode setup
defcode doctor
defcode
~~~

Для извлечения текста из PDF установи дополнительный пакет внутри окружения или используй обычную установку исходников с опцией PDF. Для видео установи FFmpeg и проверь его командой ffmpeg -version.

## Настройка провайдеров

~~~bash
defcode config set provider ollama
defcode config set model qwen2.5-coder:7b
defcode config set base_url http://localhost:11434
~~~

Для локального OpenAI-совместимого сервера:

~~~bash
defcode config set provider openai-compatible
defcode config set model LOCAL_MODEL_NAME
defcode config set base_url http://localhost:1234/v1
~~~

Для OpenAI API:

~~~bash
defcode config set provider openai
defcode config set model MODEL_NAME
~~~

Перед запуском установи переменную OPENAI_API_KEY в окружении системы. Для Anthropic используй provider anthropic, имя модели и переменную ANTHROPIC_API_KEY. Секреты не записываются в config.json и не выводятся командой doctor.

## Режимы

~~~bash
defcode config set mode Mini
defcode config set mode Small
defcode config set mode Medium
defcode config set mode Large
defcode config set mode Max
~~~

Режим влияет на максимальный размер ответа (от 512 до 8192 токенов). Реальный набор возможностей зависит от выбранной модели и ограничений провайдера.

## Использование

Интерактивный режим:

~~~bash
defcode
~~~

Прикрепить файлы и задать вопрос:

~~~bash
defcode ask "Проанализируй этот проект" --attach ./src --attach ./README.md
defcode ask "Что происходит на изображении?" --attach ./screen.png
defcode ask "Кратко опиши ролик" --attach ./video.mp4
~~~

Создать программу или проект:

~~~bash
defcode create ready "Сделай простой таймер с графическим интерфейсом"
defcode create project "Создай заметочник с поиском и сохранением данных"
~~~

Внутри интерактивного режима доступны :attach, :create ready, :create project, :mode, :provider, :plugins, :clear и :quit. Пути с пробелами заключай в кавычки.

Результаты сохраняются в папке defcode-output/. DefCode не запускает сгенерированный код автоматически. Перед запуском проверь созданные файлы и их зависимости.

## Плагины

Репозиторий: https://github.com/larpewryipewr/defcode-plugin

~~~bash
defcode plugins install ./my-plugin
defcode plugins list
defcode plugins enable my-plugin
defcode plugins disable my-plugin
~~~

Плагины — доверенный Python-код и не запускаются в песочнице. Включай только те плагины, исходники которых ты проверил.

## Сборка

GitHub Actions собирает отдельные исполняемые файлы для Windows, Linux и macOS при запуске workflow Build binaries или публикации тега v*. Для FreeBSD и других Unix-систем рекомендуется установка из исходников через Python: универсальный бинарный артефакт для них этим workflow не заявлен.

## Разработка и тесты

~~~bash
python -m pip install -e .
python -m unittest discover -s tests -v
~~~

## Безопасность

- API-ключи берутся только из переменных окружения.
- Вложения читаются с локального диска и отправляются выбранному провайдеру; учитывай политику приватности провайдера.
- Сгенерированные файлы не выполняются автоматически.
- Перед запуском сгенерированных программ и включением плагинов проверяй их код.
