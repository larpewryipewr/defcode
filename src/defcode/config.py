"""Portable configuration and mode limits for DefCode."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

MODE_LIMITS = {"Mini": 512, "Small": 1024, "Medium": 2048, "Large": 4096, "Max": 8192}
PROVIDERS = {"ollama", "openai-compatible", "openai", "anthropic"}
ALLOWED_SETTINGS = {"provider", "model", "base_url", "openai_base_url", "anthropic_base_url", "mode", "timeout"}


def config_dir() -> Path:
    if os.name == "nt":
        root = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return root / "DefCode"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "DefCode"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "defcode"


def config_path() -> Path:
    return config_dir() / "config.json"


def default_config() -> dict[str, Any]:
    return {
        "provider": "ollama",
        "model": "",
        "base_url": "http://localhost:11434",
        "openai_base_url": "https://api.openai.com/v1",
        "anthropic_base_url": "https://api.anthropic.com",
        "mode": "Medium",
        "timeout": 180,
    }


def load_config() -> dict[str, Any]:
    data = default_config()
    path = config_path()
    if not path.exists():
        return data
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(stored, dict):
            data.update({key: value for key, value in stored.items() if key in ALLOWED_SETTINGS})
    except (OSError, json.JSONDecodeError):
        print(f"Предупреждение: не удалось прочитать конфигурацию {path}. Используются настройки по умолчанию.")
    return data


def save_config(data: dict[str, Any]) -> Path:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    safe_data = {key: data[key] for key in ALLOWED_SETTINGS if key in data}
    path.write_text(json.dumps(safe_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        if os.name != "nt":
            path.chmod(0o600)
    except OSError:
        pass
    return path


def set_setting(data: dict[str, Any], key: str, value: str) -> dict[str, Any]:
    if key not in ALLOWED_SETTINGS:
        raise ValueError(f"Неизвестная настройка: {key}")
    if key == "provider" and value not in PROVIDERS:
        raise ValueError("provider: ollama, openai-compatible, openai или anthropic")
    if key == "mode":
        found = next((name for name in MODE_LIMITS if name.lower() == value.lower()), None)
        if found is None:
            raise ValueError("mode: Mini, Small, Medium, Large или Max")
        value = found
    if key == "timeout":
        number = int(value)
        if not 10 <= number <= 900:
            raise ValueError("timeout должен быть от 10 до 900 секунд")
        data[key] = number
    else:
        data[key] = value
    return data
