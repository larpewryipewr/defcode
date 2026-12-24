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
    """Plugin store for portable DEF manifests and trusted Python extensions.

    DEF is data-only JSON and can be shared with Helium Code Full and Helium Code Lite.
    PY plugins are executable Python and are supported by Helium Code Lite only.
    """

    def __init__(self, base_dir: Path):
        self.base_dir = base_dir
        self.plugins_dir = base_dir / "plugins"
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
        self.enabled_file = base_dir / "enabled-plugins.json"
        self.context = PluginContext()

    @staticmethod
    def _plugin_id(value: str) -> str:
        value = str(value).strip()
        suffix = Path(value).suffix.lower()
        name = Path(value).stem if suffix == ".def" else value
        if not _valid_name(name):
            raise ValueError("Некорректное имя плагина.")
        return f"{name}.def" if suffix == ".def" else name

    def enabled(self) -> list[str]:
        try:
            data = json.loads(self.enabled_file.read_text(encoding="utf-8"))
            if not isinstance(data, list):
                return []
            result = []
            for item in data:
                try:
                    result.append(self._plugin_id(item))
                except ValueError:
                    continue
            return result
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

    def _def_manifest(self, path: Path) -> dict[str, Any]:
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"DEF-файл должен содержать корректный JSON: {path}") from exc
        if not isinstance(manifest, dict) or not isinstance(manifest.get("format", "DEF"), str) or manifest.get("format", "DEF").upper() != "DEF":
            raise ValueError("Ожидается формат DEF (JSON с format: DEF).")
        if manifest.get("api_version", 1) != 1:
            raise ValueError("Несовместимая версия DEF Plugin API; ожидается api_version: 1.")
        name = manifest.get("name", path.stem.lower().replace(" ", "-"))
        if not isinstance(name, str) or not _valid_name(name):
            raise ValueError("В DEF-файле некорректное поле name.")
        prompt = manifest.get("system_prompt", manifest.get("prompt", ""))
        if not isinstance(prompt, str) or len(prompt) > 8000:
            raise ValueError("system_prompt должен быть строкой не длиннее 8000 символов.")
        manifest["name"] = name
        manifest["system_prompt"] = prompt
        return manifest

    def install(self, source: str | Path) -> str:
        source_path = Path(source).expanduser().resolve()
        if source_path.is_file():
            suffix = source_path.suffix.lower()
            if suffix == ".def":
                manifest = self._def_manifest(source_path)
                name = manifest["name"]
                destination = self.plugins_dir / f"{name}.def"
                if destination.exists():
                    raise FileExistsError(f"Плагин {name} уже установлен.")
                destination.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                return f"{name}.def"
            if suffix == ".py":
                name = source_path.stem.lower().replace(" ", "-")
                if not _valid_name(name):
                    raise ValueError("Имя .PY плагина должно соответствовать a-z, 0-9, _ или -.")
                destination = self.plugins_dir / name
                if destination.exists():
                    raise FileExistsError(f"Плагин {name} уже установлен.")
                destination.mkdir()
                (destination / "plugin.py").write_text(source_path.read_text(encoding="utf-8"), encoding="utf-8")
                generated = {
                    "name": name, "version": "0.1.0", "description": "Imported from a standalone .PY plugin",
                    "api_version": 1, "entrypoint": "plugin.py"
                }
                (destination / "plugin.json").write_text(json.dumps(generated, indent=2) + "\n", encoding="utf-8")
                return name
            raise ValueError("Helium Code Lite принимает .DEF, .PY или папку с plugin.json. .RUST предназначен для Helium Code Full.")
        if not source_path.is_dir():
            raise ValueError("Укажи существующий .DEF/.PY файл или папку плагина.")
        manifest = self._manifest(source_path)
        name = manifest["name"]
        destination = self.plugins_dir / name
        if destination.exists():
            raise FileExistsError(f"Плагин {name} уже установлен.")
        copytree(source_path, destination)
        self._manifest(destination)
        return name

    def set_enabled(self, name: str, enabled: bool) -> None:
        plugin_id = self._plugin_id(name)
        if plugin_id.endswith(".def"):
            path = self.plugins_dir / plugin_id
            self._def_manifest(path)
        else:
            self._manifest(self.plugins_dir / plugin_id)
        current = set(self.enabled())
        if enabled:
            current.add(plugin_id)
        else:
            current.discard(plugin_id)
        self.enabled_file.write_text(json.dumps(sorted(current), indent=2) + "\n", encoding="utf-8")

    def uninstall(self, name: str) -> None:
        plugin_id = self._plugin_id(name)
        path = self.plugins_dir / plugin_id
        if plugin_id.endswith(".def"):
            self._def_manifest(path)
            path.unlink()
        else:
            self._manifest(path)
            import shutil
            shutil.rmtree(path)
        current = [item for item in self.enabled() if item != plugin_id]
        self.enabled_file.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")

    def list_plugins(self) -> list[dict[str, Any]]:
        enabled = set(self.enabled())
        result = []
        for path in sorted(self.plugins_dir.iterdir()):
            try:
                if path.is_file() and path.suffix.lower() == ".def":
                    manifest = self._def_manifest(path)
                    plugin_id = f"{manifest['name']}.def"
                    result.append({
                        "name": manifest["name"], "version": manifest.get("version", "1.0"),
                        "description": manifest.get("description", "Portable DEF plugin"),
                        "enabled": plugin_id in enabled, "type": "DEF", "id": plugin_id,
                    })
                elif path.is_dir():
                    manifest = self._manifest(path)
                    result.append({
                        "name": manifest["name"], "version": manifest.get("version", "unknown"),
                        "description": manifest.get("description", ""),
                        "enabled": manifest["name"] in enabled, "type": "PY", "id": manifest["name"],
                    })
            except ValueError:
                continue
        return result

    def load_enabled(self) -> PluginContext:
        self.context = PluginContext()
        for plugin_id in self.enabled():
            try:
                if plugin_id.endswith(".def"):
                    manifest = self._def_manifest(self.plugins_dir / plugin_id)
                    text = manifest.get("system_prompt", "")
                    if text:
                        self.context.add_system_prompt(f"[DEF plugin: {manifest['name']}]\n{text}")
                    continue
                directory = self.plugins_dir / plugin_id
                manifest = self._manifest(directory)
                entry = directory.joinpath(*PurePosixPath(manifest.get("entrypoint", "plugin.py")).parts).resolve()
                entry.relative_to(directory.resolve())
                if not entry.is_file():
                    raise ValueError("Файл entrypoint не найден.")
                spec = importlib.util.spec_from_file_location(f"defcode_plugin_{plugin_id}", entry)
                if spec is None or spec.loader is None:
                    raise ValueError("Не удалось загрузить entrypoint.")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                register = getattr(module, "register", None)
                if not callable(register):
                    raise ValueError("В plugin.py должна быть функция register(api).")
                register(self.context)
            except Exception as exc:
                print(f"Плагин {plugin_id} не загружен: {exc}")
        return self.context
