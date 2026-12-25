"""Helium's keyboard UI. Redirected streams use the ordinary CLI."""
import os
import sys
from pathlib import Path

from prompt_toolkit import Application
from prompt_toolkit.application import get_app
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import Layout, Window, HSplit, VSplit
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.styles import Style
from prompt_toolkit.utils import get_cwidth
from prompt_toolkit.widgets import TextArea, Frame
from prompt_toolkit.output import ColorDepth

SNOW = (
    "       ╲ │ ╱       ",
    " ╲_     ╲│╱     _╱ ",
    " ╱ ‾‾───╲│╱───‾‾ ╲ ",
    " ╲ __───╱│╲───__ ╱ ",
    " ╱‾     ╱│╲     ‾╲ ",
    "       ╱ │ ╲       ",
)
COMMANDS = [
    ("model", "Модель и провайдер", "Provider and model"),
    ("plan", "Сначала план, без записи файлов", "Plan without writing files"),
    ("init", "Изучить проект и создать HELIUM.md", "Create HELIUM.md"),
    ("undo", "Отменить последнее /init", "Undo last /init"),
    ("sessions", "Диалоги в этом окне", "Chats in this window"),
    ("new", "Начать новый диалог", "New chat"),
    ("mcp", "Внешние инструменты", "External tools"),
    ("compact", "Оставить последние две пары сообщений", "Keep last two exchanges"),
    ("attach", "Прикрепить файл", "Attach file"),
    ("connect", "Настроить подключение", "Set up a provider"),
    ("setup", "Язык, тема и подключение", "Language, theme and connection"),
    ("plugins", "Управление плагинами", "Manage plugins"),
    ("diff", "Изменения Git", "Git changes"),
    ("help", "Все команды", "All commands"),
    ("effort", "Режим: от low до max (Puter)", "Reasoning effort (Puter)"),
    ("github", "Репозитории, issues, PR, clone", "Repositories, issues, PRs"),
    ("quit", "Выход", "Exit"),
]


def rich():
    return sys.stdin.isatty() and sys.stdout.isatty() and os.getenv("TERM") != "dumb"


def ru(c):
    return str(c.get("language") or os.getenv("DEFCODE_LANG") or os.getenv("LANG", "ru")).lower().startswith("ru")


def fit(value, width, center=False):
    value = "".join(x if x.isprintable() else " " for x in str(value))
    if get_cwidth(value) > width:
        value = value[:width]
        while value and get_cwidth(value) >= width:
            value = value[:-1]
        value += "…"
    space = max(0, width - get_cwidth(value))
    left = space // 2 if center else 0
    return " " * left + value + " " * (space - left)


def colors(c):
    light = c.get("theme") == "light"
    plain = c.get("theme") == "terminal" or "NO_COLOR" in os.environ
    fg, bg, muted, blue, gold = (
        ("#15171a", "#f7f8fa", "#545960", "#145c9b", "#935b04") if light else
        ("#f8fcfd", "#232323", "#b3b6ba", "#8dccff", "#ffcb55"))
    return Style.from_dict({
        "": "" if plain else f"{fg} bg:{bg}",
        "caption": "" if plain else muted,
        "frame.border": "" if plain else muted,
        "accent": "bold" if plain else f"bold {gold}",
        "link": "underline" if plain else blue,
        "selected": "reverse bold" if plain else f"bold {bg} bg:{fg}",
    })


def screen(c, state, *, home=False, title="", rows=None, footer="", initial="", secret=False, multiple=False, inline=False):
    """Use one responsive layout for chat, filtered lists and secret entry."""
    chat = not title
    full = (home or not chat) and not inline
    russian = ru(c)
    index = 0
    selected = list(initial) if multiple else []
    field = TextArea(multiline=False, password=secret, text="" if multiple else initial, height=1)
    field.buffer.cursor_position = len(field.text)
    kb = KeyBindings()

    def choices():
        query = field.text.casefold()
        if chat:
            if not query.startswith("/") or " " in query:
                return []
            return [("/" + key, a if russian else b) for key, a, b in COMMANDS if ("/" + key).startswith(query)]
        return [(key, desc) for key, desc in (rows or []) if query in (key + " " + desc).casefold()]

    @field.buffer.on_text_changed.add_handler
    def changed(_):
        nonlocal index
        index = 0

    @kb.add("up")
    @kb.add("down")
    def move(event):
        nonlocal index
        index = (index + (1 if event.key_sequence[-1].key == "down" else -1)) % max(len(choices()), 1)

    @kb.add("tab")
    def toggle(event):
        if chat:
            state["plan"] = not state["plan"]

    if multiple:
        @kb.add("a")
        def add_model(event):
            event.app.exit(result=("+",selected))

        @kb.add(" ")
        @kb.add("d")
        def mark(event):
            if not choices():
                return
            key = choices()[index][0]
            if key == "+":
                return
            if key in selected:
                selected.remove(key)
            elif event.data != "d":
                selected.append(key)
                return
            if event.data == "d":
                selected.insert(0, key)

    @kb.add("enter")
    def accept(event):
        matches = choices()
        if matches:
            key = matches[index][0]
            if multiple:
                event.app.exit(result=(key, selected or [key]))
            else:
                event.app.exit(result=key)
        elif rows is None or chat:
            event.app.exit(result=field.text.strip())

    @kb.add("escape")
    @kb.add("c-c")
    @kb.add("c-d")
    def cancel(event):
        if chat and field.text:
            field.text = ""
        else:
            event.app.exit(result="/quit" if chat else None)

    def height():
        count = get_app().output.get_size().rows
        return max(0, count - 4) if full else min(7, len(choices()), max(0, count - 4))

    def content():
        w = get_app().output.get_size().columns
        h = height()
        result = []
        lines = [("", "", False)] * h
        matches = choices()
        if h and full:
            path = str(c.get("workspace") or Path.cwd()).replace(str(Path.home()), "~", 1)
            lines[0] = ("class:caption", " ❄  helium — " + path, False)
        if title and full and h >= 3:
            lines[2] = ("bold", "  " + title, False)
        if matches:
            start = min(4 if title else max(2, (h-len(matches))//2), max(0, h - 1)) if full else 0
            offset = max(0, index - (h - start) + 1)
            for i, (key, label) in enumerate(matches[offset:offset+h-start], offset):
                mark = "❯ " if i == index else "  "
                if multiple and key != "+":
                    mark += "[✓] " if key in selected else "[ ] "
                    if selected and key == selected[0]:
                        label = "● " + ("по умолчанию" if russian else "default")
                text = (key.ljust(12) + label if chat else label if not multiple or key == "+" else key + "  " + label)
                lines[start+i-offset] = ("class:selected" if i == index else "", " " + mark + text, False)
        elif home and h >= 2:
            intro = list(SNOW) + ["", "Helium Code", "", "ИИ-агент для кода в вашем терминале" if russian else "Your coding agent in the terminal"]
            if h < 17:
                intro = ["❄", "Helium Code"] if h < 14 else intro[:-2]
            top = max(1, (h - len(intro) - 4) // 2)
            for y, line in enumerate(intro, top):
                if y < h:
                    lines[y] = ("bold" if line == "Helium Code" else "class:caption" if line == intro[-1] and len(line)>16 else "", line, True)
            if h >= 7:
                hints = [("/init", "изучить проект и создать HELIUM.md" if russian else "scan project and create HELIUM.md"),
                         ("/model", "выбрать модель или провайдера" if russian else "select provider or model"),
                         ("@файл" if russian else "@file", "добавить файл в контекст" if russian else "attach a file")]
                for y, (cmd, hint) in enumerate(hints, h-4):
                    lines[y] = ("hint", "  " + cmd.ljust(10) + hint, False)
        for y, (style, line, centered) in enumerate(lines):
            shade = 7 + int(28*y/max(1,h-1))
            bg = "" if c.get("theme") in {"light","terminal"} or "NO_COLOR" in os.environ or style == "class:selected" else " bg:#" + f"{shade:02x}"*3
            data = fit(line, w, centered)
            if style == "hint":
                result.extend([("class:link" + bg, data[:12]), (bg, data[12:])])
            else:
                result.append((style + bg, data))
            if y+1 < h:
                result.append(("", "\n"))
        return result

    def status():
        width = get_app().output.get_size().columns
        if not chat:
            return fit(" " + footer, width)
        label = ("◇ План" if russian else "◇ Plan") if state["plan"] else ("● Сборка" if russian else "● Build")
        model = c.get("model") or ("модель" if russian else "model")
        if c.get("provider") == "puter":
            model += " · " + str(c.get("effort") or "medium")
        right = f"[{model}]  ·  {state['count']}  / " + ("команды" if russian else "commands")
        left = " " + label + (" (Tab — сменить режим)" if russian else " (Tab — switch mode)")
        if len(left + right) + 3 > width:
            left = " " + label + "  Tab"
        return fit(left + " " * max(2, width-len(left+right)-1) + right, width)

    def prefix():
        if not chat and not field.text and rows and not multiple and not inline:
            return " ❯ Поиск " if russian else " ❯ Search "
        return " ❯ " if field.text or not chat else (" ❯ Что сделаем? " if russian else " ❯ What shall we build? ")

    def window(func, **kw):
        return Window(FormattedTextControl(func), wrap_lines=False, **kw)
    body = HSplit([window(content, height=height),
                   Frame(VSplit([window(prefix, width=lambda: len(prefix()), style="class:accent"), field])),
                   window(status, height=1, style="class:caption")])
    app = Application(layout=Layout(body, focused_element=field), full_screen=full,
                      erase_when_done=True, key_bindings=kb, style=colors(c),
                      color_depth=ColorDepth.DEPTH_24_BIT if os.getenv("COLORTERM") in ("truecolor","24bit") else None)
    app.ttimeoutlen = .1
    return app.run()


def setup(config, first=1):
    from defcode.config import PROVIDER_PRESETS, set_provider, set_setting, save_config
    from defcode.credentials import store_key
    from defcode.providers import model_catalog, ProviderError

    draft = dict(config)
    if not isinstance(draft.get("favorites"),list):
        draft["favorites"] = []
    step = first
    models = []
    notice = ""
    while step:
        def ask(title, rows=None, footer=None, **kwargs):
            hint = footer or ("↑↓ выбрать   Enter далее   Esc назад" if ru(draft) else "↑↓ choose   Enter next   Esc back")
            return screen(draft, {}, title=f"{step}/4  {title}", rows=rows, footer=hint, **kwargs)

        def tr(a, b):
            return a if ru(draft) else b

        if step == 1:
            groups = [
                ("language", "Язык / Language", [("ru","Русский"), ("en","English")]),
                ("theme", tr("Тема","Theme"), [("graphite",tr("Графит","Graphite")),("light",tr("Светлая","Light")),("terminal",tr("Цвета терминала","Terminal colors"))]),
                ("permission", tr("Создание файлов","File creation"), [
                    ("ask",tr("Спрашивать перед записью","Confirm before writing")),
                    ("allow",tr("Создавать без подтверждения","Create without confirmation")),
                    ("plan",tr("Начинать с плана","Start in plan mode"))]),
            ]
            entries = []
            for name, label, options in groups:
                current = draft.get(name, ("ru" if ru(draft) else "en") if name == "language" else options[0][0])
                entries.extend((name+"="+key, ("● " if key == current else "○ ")+label+"  ·  "+title)
                               for key, title in options)
            entries.insert(0, ("next",tr("Далее  →  Провайдер","Next  →  Provider")))
            answer = ask(tr("Настроим Helium Code","Set up Helium Code"), entries)
            if answer is None:
                return False
            if answer != "next":
                name, value = answer.split("=")
                draft[name] = value
                continue
        elif step == 2:
            options = [(key, ("● " if key == draft["provider"] else "○ ") + item["label"])
                       for key, item in PROVIDER_PRESETS.items()]
            options.sort(key=lambda item: item[0] != draft["provider"])
            answer = ask(tr("Выберите провайдера · Поиск","Choose a provider · Search"), options)
            if answer is None:
                step -= 1
                continue
            if answer != draft["provider"]:
                set_provider(draft, answer)
                draft["favorites"] = []
                if draft["protocol"] not in {"free", "puter"}:
                    draft["model"] = ""
            notice = ""
        elif step == 3:
            if draft["protocol"] == "puter":
                models = [row["id"] for row in model_catalog(draft)["data"]]
                notice = tr("Puter · после настройки: helium puter install и login", "Puter · then run: helium puter install and login")
                step += 1
                continue
            try:
                if draft["provider"].startswith("custom-"):
                    name = ask(tr("Название","Name"), initial=draft.get("custom_provider_name",""))
                    if name is None:
                        step -= 1
                        continue
                    draft["custom_provider_name"] = name
                url = ask("Base URL  ·  " + draft["provider"], initial=draft["base_url"])
                if url is None:
                    step -= 1
                    continue
                set_setting(draft, "base_url", url.strip().rstrip("/"))
                if draft.get("api_key_env"):
                    secret = ask(tr("API-ключ · пусто для сохранённого ключа или env","API key · blank for saved key or env"),
                                 secret=True, footer=tr("Enter — сохранить в системной связке ключей", "Enter — save in OS keyring"))
                    if secret is None:
                        step -= 1
                        continue
                    if secret:
                        store_key(draft, secret)
                models = list(draft.get("favorites") or [])
                if draft["model"]:
                    models.insert(0, draft["model"])
                choice = ask(tr("Подключение","Connection"), [
                    ("fetch", tr("Проверить подключение и загрузить модели","Test connection and load models")),
                    ("manual", tr("Указать ID модели вручную","Enter model ID manually"))])
                if choice is None:
                    step -= 1
                    continue
                notice = ""
                if choice == "fetch":
                    try:
                        data = model_catalog({**draft, "timeout": 12})
                        models += [row["id"] for row in data["data"] if isinstance(row.get("id"),str)]
                    except (ProviderError, OSError, ValueError, KeyError):
                        notice = tr("Модели недоступны · введите ID", "Models unavailable · enter ID")
            except ValueError as exc:
                ask(str(exc), [("ok", "OK")])
                continue
        elif step == 4:
            models = list(dict.fromkeys(models))
            favorites = list(dict.fromkeys([x for x in [draft["model"], *draft.get("favorites",[])] if x in models]))
            if draft["protocol"] == "puter":
                models = list(dict.fromkeys(models + [row["id"] for row in model_catalog(draft)["data"]]))
            answer = ask(notice or tr("Модели · ","Models · ") + draft["provider"],
                         [(m, "") for m in models] + [("+", tr("+ Добавить по ID","+ Add model by ID"))],
                         footer=tr("Пробел — отметить   d — основная   a — добавить   Enter — готово", "Space select   d default   a add   Enter finish"),
                         multiple=True, initial=favorites)
            if answer is None:
                step -= 2 if draft["protocol"] == "puter" else 1
                continue
            key, selected = answer
            if key == "+":
                model = ask("Model ID")
                if model:
                    models.insert(0, model)
                    draft["model"] = model
                    draft["favorites"] = [s for s in selected if s != "+"]
                    notice = ""
                continue
            draft.update(model=selected[0], favorites=selected)
            save_config(draft)
            config.update(draft)
            return True
        step += 1
