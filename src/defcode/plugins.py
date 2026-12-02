"""Local plugin loader. Plugins are trusted Python code, not sandboxed."""

from __future__ import annotations

import importlib.util
import json
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from shutil import copytree
from typing import Any, Callable


def _valid_name(name: str) -> bool:
    return bool(re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", name))


@dataclass
class PluginCommand:
    name: str
    description: str
    handler: Callable[[list[str]], Any]


@dataclass
class PluginContext:
    commands: dict[str, PluginCommand] = field(default_factory=dict)
    system_additions: list[str] = field(default_factory=list)

    def register_command(self, name: str, handler: Callable[[list[str]], Any], description: str = "") -> None:
        if not _valid_name(name):
            raise ValueError("Имя команды плагина должно быть в нижнем регистре: a-z, 0-9, _ или -.")
        if name in self.commands:
            raise ValueError(f"Команда плагина уже зарегистрирована: {name}")
        self.commands[name] = PluginCommand(name, description[:160], handler)

    def add_system_prompt(self, text: str) -> None:
        value = str(text).strip()
        if value:
            self.system_additions.append(value[:2000])


class PluginManager:
    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.plugins_dir = base_dir / "plugins"
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
        self.enabled_file = base_dir / "enabled-plugins.json"
        self.context = PluginContext()

    def enabled(self) -> list[str]:
        try:
            data = json.loads(self.enabled_file.read_text(encoding="utf-8"))
            return [name for name in data if isinstance(name, str) and _valid_name(name)]
        except (OSError, json.JSONDecodeError, TypeError):
            return []

    def _manifest(self, directory: Path) -> dict[str, Any]:
        path = directory / "plugin.json"
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Нет корректного plugin.json: {directory}") from exc
        name = manifest.get("name")
        if not isinstance(name, str) or not _valid_name(name):
            raise ValueError("Некорректное имя плагина в plugin.json.")
        if manifest.get("api_version") != 1:
            raise ValueError("Плагин использует несовместимую версию API. Ожидается api_version: 1.")
        entry = str(manifest.get("entrypoint", "plugin.py")).replace("\\", "/")
        pure = PurePosixPath(entry)
        if pure.is_absolute() or not pure.parts or any(part in {"", ".", ".."} for part in pure.parts):
            raise ValueError("Некорректный путь entrypoint в plugin.json.")
        return manifest

    def install(self, source: str | Path) -> str:
        source_path = Path(source).expanduser().resolve()
        if not source_path.is_dir():
            raise ValueError("Укажи путь к локальной папке плагина.")
        manifest = self._manifest(source_path)
        name = manifest["name"]
        destination = self.plugins_dir / name
        if destination.exists():
            raise FileExistsError(f"Плагин {name} уже установлен.")
        copytree(source_path, destination)
        self._manifest(destination)
        return name

    def set_enabled(self, name: str, enabled: bool) -> None:
        if not _valid_name(name):
            raise ValueError("Некорректное имя плагина.")
        self._manifest(self.plugins_dir / name)
        current = set(self.enabled())
        if enabled:
            current.add(name)
        else:
            current.discard(name)
        self.enabled_file.write_text(json.dumps(sorted(current), indent=2) + "\n", encoding="utf-8")

    def list_plugins(self) -> list[dict[str, Any]]:
        enabled = set(self.enabled())
        result = []
        for directory in sorted(self.plugins_dir.iterdir()):
            if not directory.is_dir():
                continue
            try:
                manifest = self._manifest(directory)
                result.append({"name": manifest["name"], "version": manifest.get("version", "unknown"),
                               "description": manifest.get("description", ""), "enabled": manifest["name"] in enabled})
            except ValueError:
                continue
        return result

    def load_enabled(self) -> PluginContext:
        self.context = PluginContext()
        for name in self.enabled():
            directory = self.plugins_dir / name
            try:
                manifest = self._manifest(directory)
                entry = directory.joinpath(*PurePosixPath(manifest.get("entrypoint", "plugin.py")).parts).resolve()
                entry.relative_to(directory.resolve())
                if not entry.is_file():
                    raise ValueError("Файл entrypoint не найден.")
                spec = importlib.util.spec_from_file_location(f"defcode_plugin_{name}", entry)
                if spec is None or spec.loader is None:
                    raise ValueError("Не удалось загрузить entrypoint.")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                register = getattr(module, "register", None)
                if not callable(register):
                    raise ValueError("В plugin.py должна быть функция register(api).")
                register(self.context)
            except Exception as exc:
                print(f"Плагин {name} не загружен: {exc}")
        return self.context
