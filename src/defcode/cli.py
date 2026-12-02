"""DefCode terminal interface."""

from __future__ import annotations

import argparse
import os
import platform
import shlex
import shutil
import sys
from typing import Any

from defcode import __version__
from defcode.attachments import AttachmentBundle, load_attachments
from defcode.config import MODE_LIMITS, PROVIDERS, config_dir, load_config, save_config, set_setting
from defcode.generation import GenerationError, parse_generation_response, write_generation
from defcode.plugins import PluginManager
from defcode.providers import ProviderError, complete

SYSTEM_PROMPT = (
    "Ты DefCode — помощник по разработке ПО. Отвечай на языке пользователя. "
    "Помогай проектировать, писать, объяснять и исправлять программы. "
    "Не утверждай, что код запущен или протестирован, если этого не было. "
    "Не выполняй команды и не запускай сгенерированные файлы автоматически. "
    "Не добавляй скрытые функции, сбор секретов, разрушительные действия или сетевую активность без явного запроса."
)


def _banner() -> None:
    print("\033[1;36m")
    print("  ██████╗ ███████╗███████╗ ██████╗ ██████╗ ██████╗ ███████╗")
    print("  ██╔══██╗██╔════╝██╔════╝██╔════╝██╔═══██╗██╔══██╗██╔════╝")
    print("  ██║  ██║█████╗  █████╗  ██║     ██║   ██║██║  ██║█████╗  ")
    print("  ██║  ██║██╔══╝  ██╔══╝  ██║     ██║   ██║██║  ██║██╔══╝  ")
    print("  ██████╔╝███████╗███████╗╚██████╗╚██████╔╝██████╔╝███████╗")
    print("  ╚═════╝ ╚══════╝╚══════╝ ╚═════╝ ╚═════╝ ╚══════╝")
    print("\033[0m")
    print(f"  DefCode Terminal v{__version__}  |  Mini · Small · Medium · Large · Max")
    print("  Введи :help для списка команд. Команда :quit завершает работу.\n")


def _warn_bundle(bundle: AttachmentBundle) -> None:
    for warning in bundle.warnings:
        print(f"Предупреждение: {warning}")


def _system_prompt(plugin_context: Any, suffix: str = "") -> str:
    additions = "\n".join(plugin_context.system_additions) if plugin_context else ""
    return "\n\n".join(part for part in (SYSTEM_PROMPT, additions, suffix) if part)


def _prepare_user_text(question: str, bundle: AttachmentBundle) -> str:
    if bundle.text:
        return f"{question}\n\nСодержимое приложенных файлов:\n{bundle.text}"
    return question


def _request(config: dict[str, Any], messages: list[dict[str, str]], bundle: AttachmentBundle, system: str) -> str:
    _warn_bundle(bundle)
    print("DefCode думает...\n")
    return complete(config, messages, system, bundle.images)


def _make_generation(config: dict[str, Any], kind: str, prompt: str, bundle: AttachmentBundle, output_dir: str) -> None:
    if kind == "ready":
        format_prompt = (
            "Создай одну готовую к запуску программу. Верни один основной файл с исходным кодом "
            "и README.md с инструкцией. Не добавляй зависимостей без необходимости."
        )
    else:
        format_prompt = (
            "Создай полноценный структурированный проект с файлами исходников, конфигурацией, "
            "README.md и тестами там, где это уместно."
        )
    schema = (
        'Верни только JSON без Markdown-обрамления: {"name":"короткое-имя","summary":"описание",'
        '"entrypoint":"относительный/путь","files":[{"path":"путь/файла","content":"полный текст файла"}]}. '
        "Пути должны быть относительными. Не используй абсолютные пути и .. . "
        "Не добавляй секреты, API-ключи и пароли. Код не запускается автоматически."
    )
    system = _system_prompt(None, f"РЕЖИМ СОЗДАНИЯ: {kind.upper()}\n{format_prompt}\n{schema}")
    user = _prepare_user_text(prompt, bundle)
    try:
        answer = _request(config, [{"role": "user", "content": user}], bundle, system)
        payload = parse_generation_response(answer)
        root, written = write_generation(payload, output_dir)
    except (ProviderError, GenerationError, OSError, ValueError) as exc:
        print(f"Не удалось создать проект: {exc}")
        return
    print(f"\nГотово: {root}")
    print(f"Файлов создано: {len(written)}")
    if payload.get("entrypoint"):
        print(f"Точка входа: {payload['entrypoint']}")
    print("DefCode сохранил файлы, но не запускал их. Проверь содержимое перед запуском.")


def _help() -> None:
    print(
        """
Команды в DefCode:
  :help                         показать эту справку
  :attach ПУТЬ                  прикрепить файл или папку к следующему запросу
  :create ready ОПИСАНИЕ        создать готовую программу
  :create project ОПИСАНИЕ       создать структурированный проект
  :mode Mini|Small|Medium|Large|Max
  :provider ollama|openai-compatible|openai|anthropic
  :plugins                      список установленных плагинов
  :plugins install ПАПКА        установить локальную папку плагина
  :plugins enable ИМЯ           включить доверенный плагин
  :plugins disable ИМЯ          выключить плагин
  :clear                        очистить историю диалога
  :quit                         выйти

Файлы: текст, код, PDF (дополнительный пакет), DOCX, PPTX, XLSX, фото.
Видео: FFmpeg выбирает до четырёх кадров с интервалом около 10 секунд.
API-ключи задаются переменными окружения OPENAI_API_KEY и ANTHROPIC_API_KEY.
"""
    )


def _plugins_command(manager: PluginManager, args: list[str]) -> None:
    if not args or args[0] == "list":
        plugins = manager.list_plugins()
        if not plugins:
            print(f"Плагины не установлены. Каталог: {manager.plugins_dir}")
            return
        for plugin in plugins:
            state = "включён" if plugin["enabled"] else "выключен"
            print(f"  {plugin['name']} v{plugin['version']} — {state}: {plugin['description']}")
        return
    action = args[0]
    if action == "install" and len(args) >= 2:
        print("Устанавливаются только локальные папки. Проверь исходный код плагина.")
        try:
            print(f"Установлен плагин: {manager.install(args[1])}")
        except (ValueError, OSError, FileExistsError) as exc:
            print(f"Ошибка установки: {exc}")
        return
    if action == "enable" and len(args) >= 2:
        name = args[1]
        print("Внимание: включение запускает Python-код плагина с правами текущего пользователя.")
        print("Плагины не изолированы в песочнице. Включай только код, которому доверяешь.")
        if input("Включить? Напиши YES: ").strip() != "YES":
            print("Отменено.")
            return
        try:
            manager.set_enabled(name, True)
            manager.load_enabled()
            print(f"Плагин включён: {name}")
        except (ValueError, OSError) as exc:
            print(f"Ошибка: {exc}")
        return
    if action == "disable" and len(args) >= 2:
        try:
            manager.set_enabled(args[1], False)
            print(f"Плагин выключен: {args[1]}")
        except (ValueError, OSError) as exc:
            print(f"Ошибка: {exc}")
        return
    print("Использование: :plugins [list|install ПАПКА|enable ИМЯ|disable ИМЯ]")


def _interactive(initial_attachments: list[str] | None = None) -> int:
    config = load_config()
    manager = PluginManager(config_dir())
    plugin_context = manager.load_enabled()
    history: list[dict[str, str]] = []
    pending_paths = list(initial_attachments or [])
    _banner()
    print(f"Провайдер: {config['provider']} | Модель: {config['model'] or 'не выбрана'} | Режим: {config['mode']}")
    while True:
        try:
            line = input("\033[1;32mdefcode>\033[0m ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nЗавершение DefCode.")
            return 0
        if not line:
            continue
        if not line.startswith(":"):
            bundle = load_attachments(pending_paths)
            pending_paths.clear()
            message = _prepare_user_text(line, bundle)
            try:
                answer = _request(config, history + [{"role": "user", "content": message}], bundle, _system_prompt(plugin_context))
                print(answer + "\n")
                history.extend([{"role": "user", "content": message}, {"role": "assistant", "content": answer}])
                history[:] = history[-20:]
            except ProviderError as exc:
                print(f"Ошибка API: {exc}")
            continue

        try:
            parts = shlex.split(line[1:])
        except ValueError as exc:
            print(f"Ошибка команды: {exc}")
            continue
        if not parts:
            continue
        command, args = parts[0].lower(), parts[1:]
        if command in {"quit", "exit", "q"}:
            return 0
        if command == "help":
            _help()
        elif command == "attach":
            if not args:
                print("Укажи путь к файлу или папке.")
            else:
                pending_paths.extend(args)
                print(f"Прикрепление добавлено. Путей в очереди: {len(pending_paths)}")
        elif command == "clear":
            history.clear()
            print("История диалога очищена.")
        elif command == "mode":
            if not args:
                print("Доступно: " + ", ".join(MODE_LIMITS))
            else:
                try:
                    set_setting(config, "mode", args[0])
                    save_config(config)
                    print(f"Режим: {config['mode']}")
                except ValueError as exc:
                    print(exc)
        elif command == "provider":
            if not args:
                print("Провайдеры: " + ", ".join(sorted(PROVIDERS)))
            else:
                try:
                    set_setting(config, "provider", args[0])
                    save_config(config)
                    print(f"Провайдер: {config['provider']}")
                except ValueError as exc:
                    print(exc)
        elif command == "plugins":
            _plugins_command(manager, args)
            plugin_context = manager.load_enabled()
        elif command == "create":
            if len(args) < 2 or args[0] not in {"ready", "project"}:
                print("Использование: :create ready|project ОПИСАНИЕ")
                continue
            bundle = load_attachments(pending_paths)
            pending_paths.clear()
            _make_generation(config, args[0], " ".join(args[1:]), bundle, "defcode-output")
        elif command == "config":
            print(f"Файл настроек: {config_dir() / 'config.json'}")
            for key, value in config.items():
                print(f"  {key}: {value}")
        elif command in plugin_context.commands:
            try:
                plugin_context.commands[command].handler(args)
            except Exception as exc:
                print(f"Ошибка команды плагина {command}: {exc}")
        else:
            print("Неизвестная команда. Введи :help.")
    return 0


def _setup() -> int:
    config = load_config()
    print("Настройка DefCode. API-ключи вводить здесь не нужно — используй переменные окружения.")
    print("Провайдеры: ollama, openai-compatible, openai, anthropic")
    provider = input(f"Провайдер [{config['provider']}]: ").strip() or config["provider"]
    try:
        set_setting(config, "provider", provider)
    except ValueError as exc:
        print(exc)
        return 2
    model = input(f"Имя модели [{config['model'] or 'не задана'}]: ").strip()
    if model:
        config["model"] = model
    if config["provider"] in {"ollama", "openai-compatible"}:
        default_url = "http://localhost:11434" if config["provider"] == "ollama" else "http://localhost:1234/v1"
        url = input(f"API URL [{config['base_url'] or default_url}]: ").strip()
        config["base_url"] = url or config["base_url"] or default_url
    elif config["provider"] == "anthropic":
        config["anthropic_base_url"] = "https://api.anthropic.com"
    mode = input(f"Режим Mini/Small/Medium/Large/Max [{config['mode']}]: ").strip()
    if mode:
        try:
            set_setting(config, "mode", mode)
        except ValueError as exc:
            print(exc)
            return 2
    path = save_config(config)
    print(f"Настройки сохранены: {path}")
    if config["provider"] == "openai" and not os.environ.get("OPENAI_API_KEY"):
        print("Задай OPENAI_API_KEY в окружении.")
    if config["provider"] == "anthropic" and not os.environ.get("ANTHROPIC_API_KEY"):
        print("Задай ANTHROPIC_API_KEY в окружении.")
    return 0


def _doctor() -> int:
    config = load_config()
    print(f"DefCode {__version__}")
    print(f"OS: {platform.platform()}")
    print(f"Python: {platform.python_version()}")
    print(f"Config: {config_dir()}")
    print(f"Provider: {config['provider']}")
    print(f"Model: {config['model'] or 'не задана'}")
    print(f"FFmpeg: {shutil.which('ffmpeg') or 'не найден (нужен для видео)'}")
    if config["provider"] == "openai" and not os.environ.get("OPENAI_API_KEY"):
        print("OPENAI_API_KEY: не задан")
    elif config["provider"] == "anthropic" and not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY: не задан")
    else:
        print("API key: проверка не выполнялась и секреты не выводятся")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="defcode", description="DefCode — ИИ-помощник программиста в терминале")
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("chat", help="интерактивный режим").add_argument("--attach", action="append", default=[])
    ask = sub.add_parser("ask", help="один запрос к модели")
    ask.add_argument("prompt")
    ask.add_argument("--attach", action="append", default=[])
    ask.add_argument("--mode", choices=list(MODE_LIMITS))
    create = sub.add_parser("create", help="создать программу или проект")
    create.add_argument("kind", choices=["ready", "project"])
    create.add_argument("prompt")
    create.add_argument("--attach", action="append", default=[])
    create.add_argument("--mode", choices=list(MODE_LIMITS))
    create.add_argument("--output", default="defcode-output")
    config_parser = sub.add_parser("config", help="показать или изменить настройки")
    config_parser.add_argument("operation", choices=["show", "set"], nargs="?", default="show")
    config_parser.add_argument("key", nargs="?")
    config_parser.add_argument("value", nargs="?")
    sub.add_parser("setup", help="мастер первоначальной настройки")
    plugins = sub.add_parser("plugins", help="управление плагинами")
    plugins.add_argument("operation", choices=["list", "install", "enable", "disable"], nargs="?", default="list")
    plugins.add_argument("name_or_path", nargs="?")
    sub.add_parser("doctor", help="проверить окружение")
    sub.add_parser("version", help="показать версию")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.action in {None, "chat"}:
        return _interactive(getattr(args, "attach", []))
    if args.action == "setup":
        return _setup()
    if args.action == "doctor":
        return _doctor()
    if args.action == "version":
        print(f"DefCode {__version__}")
        return 0
    if args.action == "config":
        config = load_config()
        if args.operation == "show":
            for key, value in config.items():
                print(f"{key}: {value}")
            print(f"Файл: {config_dir() / 'config.json'}")
            return 0
        if not args.key or args.value is None:
            parser.error("config set требует KEY VALUE")
        try:
            set_setting(config, args.key, args.value)
            save_config(config)
            print(f"Сохранено: {args.key}")
        except ValueError as exc:
            parser.error(str(exc))
        return 0
    if args.action == "plugins":
        manager = PluginManager(config_dir())
        operation = args.operation
        target = args.name_or_path
        if operation == "list":
            _plugins_command(manager, [])
        elif operation == "install" and target:
            _plugins_command(manager, ["install", target])
        elif operation == "enable" and target:
            _plugins_command(manager, ["enable", target])
        elif operation == "disable" and target:
            _plugins_command(manager, ["disable", target])
        else:
            parser.error("plugins install|enable|disable требует путь или имя")
        return 0
    if args.action in {"ask", "create"}:
        config = load_config()
        if args.mode:
            config["mode"] = args.mode
        bundle = load_attachments(args.attach)
        user = _prepare_user_text(args.prompt, bundle)
        if args.action == "ask":
            try:
                print(_request(config, [{"role": "user", "content": user}], bundle, SYSTEM_PROMPT))
            except ProviderError as exc:
                print(f"Ошибка API: {exc}", file=sys.stderr)
                return 2
            return 0
        _make_generation(config, args.kind, args.prompt, bundle, args.output)
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
