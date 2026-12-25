"""DefCode settings, provider presets and workspace configuration."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

MODE_LIMITS = {"Mini": 512, "Small": 1024, "Medium": 2048, "Large": 4096, "Max": 8192, "Normal": 2048, "Pro": 4096}
# Reasoning effort for Puter models -> output-token ceiling (reasoning counts toward it).
EFFORTS = {"low": 4096, "medium": 8192, "high": 16000, "xhigh": 32000, "max": 64000}

PROVIDER_PRESETS: dict[str, dict[str, str]] = {
    "defcode-free": {"label": "Helium Code Free AI", "protocol": "free", "base_url": "", "api_key_env": "DEFCODE_FREE_TOKEN"},
    "puter": {"label": "Puter.js · GPT-6 Luna, Claude Sonnet 5.6 / Haiku 5.5", "protocol": "puter", "base_url": "https://api.puter.com", "api_key_env": "PUTER_AUTH_TOKEN"},
    "deepseek": {"label": "DeepSeek", "protocol": "openai", "base_url": "https://api.deepseek.com", "api_key_env": "DEEPSEEK_API_KEY"},
    "gemini": {"label": "Google Gemini", "protocol": "openai", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "api_key_env": "GEMINI_API_KEY"},
    "qwen": {"label": "Qwen · DashScope International", "protocol": "openai", "base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "api_key_env": "DASHSCOPE_API_KEY"},
    "lm-studio": {"label": "LM Studio", "protocol": "openai", "base_url": "http://localhost:1234/v1", "api_key_env": "LM_STUDIO_API_KEY"},
    "ollama": {"label": "Ollama · local models", "protocol": "ollama", "base_url": "http://localhost:11434", "api_key_env": ""},
    "openai": {"label": "OpenAI API · ChatGPT models", "protocol": "openai", "base_url": "https://api.openai.com/v1", "api_key_env": "OPENAI_API_KEY"},
    "anthropic": {"label": "Claude Platform", "protocol": "anthropic", "base_url": "https://api.anthropic.com", "api_key_env": "ANTHROPIC_API_KEY"},
    "glm": {"label": "GLM · Z.ai", "protocol": "openai", "base_url": "https://api.z.ai/api/paas/v4", "api_key_env": "ZAI_API_KEY"},
    "openrouter": {"label": "OpenRouter", "protocol": "openai", "base_url": "https://openrouter.ai/api/v1", "api_key_env": "OPENROUTER_API_KEY"},
    "kimi": {"label": "Kimi · Moonshot", "protocol": "openai", "base_url": "https://api.moonshot.ai/v1", "api_key_env": "KIMI_API_KEY"},
    "openai-compatible": {"label": "OpenAI-compatible local API", "protocol": "openai", "base_url": "http://localhost:1234/v1", "api_key_env": "OPENAI_COMPATIBLE_API_KEY"},
    "custom-openai": {"label": "Custom OpenAI-compatible API", "protocol": "openai", "base_url": "https://api.example.com/v1", "api_key_env": "CUSTOM_API_KEY"},
    "custom-anthropic": {"label": "Other Anthropic API", "protocol": "anthropic", "base_url": "https://api.example.com", "api_key_env": "CUSTOM_ANTHROPIC_API_KEY"},
    "opencode-zen": {"label": "OpenCode Zen", "protocol": "openai", "base_url": "https://opencode.ai/zen/v1", "api_key_env": "OPENCODE_API_KEY"},
}

PROVIDER_ALIASES = {
    "chatgpt": "openai",
    "openai-chatgpt": "openai",
    "claude": "anthropic",
    "claude-platform": "anthropic",
    "zai": "glm",
    "z.ai": "glm",
    "moonshot": "kimi",
    "github": "github-models",
    "custom": "custom-openai",
    "custom-openai-compatible": "custom-openai",
}
ALLOWED_SETTINGS = {
    "provider", "model", "base_url", "api_key_env", "protocol",
    "custom_provider_name", "mode", "timeout", "workspace", "language", "theme", "permission", "favorites", "effort",
}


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
    preset = PROVIDER_PRESETS["ollama"]
    return {
        "provider": "ollama",
        "model": "",
        "base_url": preset["base_url"],
        "api_key_env": preset["api_key_env"],
        "protocol": preset["protocol"],
        "custom_provider_name": "",
        "mode": "Medium",
        "timeout": 180,
        "workspace": str(Path.cwd()),
    }


def normalize_provider(name: str) -> str:
    value = name.strip().lower().replace("_", "-").replace(" ", "-")
    value = PROVIDER_ALIASES.get(value, value)
    if value == "github-models":
        raise ValueError(
            "GitHub Models was retired on July 30, 2026. "
            "Use the GitHub plugin for repository operations."
        )
    if value not in PROVIDER_PRESETS:
        raise ValueError("Unknown provider. Available: " + ", ".join(sorted(PROVIDER_PRESETS)))
    return value


def set_provider(data: dict[str, Any], provider: str) -> dict[str, Any]:
    key = normalize_provider(provider)
    preset = PROVIDER_PRESETS[key]
    data["provider"] = key
    data["base_url"] = preset["base_url"]
    data["protocol"] = preset["protocol"]
    data["api_key_env"] = preset["api_key_env"]
    data["custom_provider_name"] = ""
    if key == "defcode-free":
        data["model"] = "auto"
    elif key == "puter":
        data["model"] = "openai/gpt-6-luna"
        data.setdefault("effort", "medium")
    return data


def _migrate_legacy_config(data: dict[str, Any], stored: dict[str, Any]) -> dict[str, Any]:
    if "protocol" in stored:
        return data
    provider = str(stored.get("provider", "ollama")).lower()
    if provider == "openai":
        set_provider(data, "openai")
        data["base_url"] = stored.get("openai_base_url", data["base_url"])
    elif provider == "anthropic":
        set_provider(data, "anthropic")
    elif provider == "openai-compatible":
        set_provider(data, "openai-compatible")
        old_url = stored.get("base_url")
        if old_url and old_url != "http://localhost:11434":
            data["base_url"] = old_url
    else:
        set_provider(data, "ollama")
        if stored.get("base_url"):
            data["base_url"] = stored["base_url"]
    return data


def load_config() -> dict[str, Any]:
    data = default_config()
    path = config_path()
    if not path.exists():
        return data
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(stored, dict):
            data.update({key: value for key, value in stored.items() if key in ALLOWED_SETTINGS})
            _migrate_legacy_config(data, stored)
    except (OSError, json.JSONDecodeError):
        print(f"Warning: could not read {path}; defaults will be used.")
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
    if key == "provider":
        return set_provider(data, value)
    if key not in ALLOWED_SETTINGS:
        raise ValueError(f"Unknown setting: {key}")
    if key == "mode" and data.get("provider") == "puter" and value.lower() in EFFORTS:
        key = "effort"  # with Puter, the mode is the reasoning effort
    if key == "effort":
        value = value.lower()
        if value not in EFFORTS:
            raise ValueError("effort: " + ", ".join(EFFORTS))
    elif key == "mode":
        found = next((name for name in MODE_LIMITS if name.lower() == value.lower()), None)
        if found is None:
            raise ValueError("mode: " + ", ".join(MODE_LIMITS))
        value = found
    elif key == "timeout":
        number = int(value)
        if not 10 <= number <= 900:
            raise ValueError("timeout must be between 10 and 900 seconds")
        data[key] = number
        return data
    elif key == "protocol":
        if value not in {"openai", "anthropic", "ollama", "free", "puter"}:
            raise ValueError("protocol: openai, anthropic, ollama, free or puter")
    elif key == "api_key_env":
        if value and not all(ch.isalnum() or ch == "_" for ch in value):
            raise ValueError("API key environment variable must contain only letters, numbers and underscores.")
    elif key == "base_url":
        if not value.startswith(("https://", "http://")):
            raise ValueError("base_url must start with https:// or http://")
    elif key == "workspace":
        value = str(Path(value).expanduser())
        if not value.strip():
            raise ValueError("workspace path cannot be empty")
    data[key] = value
    return data
