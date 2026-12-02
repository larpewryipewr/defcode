"""HTTP adapters for Ollama, OpenAI-compatible servers, OpenAI and Anthropic."""

from __future__ import annotations

import base64
import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from defcode.config import MODE_LIMITS


class ProviderError(RuntimeError):
    """A provider request failed or was not configured."""


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: int) -> dict[str, Any]:
    request = Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(detail)
            message = parsed.get("error", {}).get("message") or parsed.get("message") or detail
        except (json.JSONDecodeError, AttributeError):
            message = detail or str(exc)
        raise ProviderError(f"HTTP {exc.code}: {message}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ProviderError(f"Не удалось подключиться к API: {exc}") from exc
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProviderError("API вернул невалидный JSON.") from exc
    if not isinstance(parsed, dict):
        raise ProviderError("API вернул неожиданный формат ответа.")
    return parsed


def _image_data(images: list[Any]) -> list[tuple[str, str]]:
    result: list[tuple[str, str]] = []
    for image in images:
        mime = getattr(image, "mime_type", "image/jpeg")
        data = getattr(image, "data", b"")
        if data:
            result.append((mime, base64.b64encode(data).decode("ascii")))
    return result


def _openai_messages(messages: list[dict[str, str]], images: list[Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    latest_user_index = max((i for i, item in enumerate(messages) if item.get("role") == "user"), default=-1)
    encoded_images = _image_data(images)
    for index, item in enumerate(messages):
        role = item.get("role", "user")
        content: Any = item.get("content", "")
        if index == latest_user_index and encoded_images:
            parts: list[dict[str, Any]] = [{"type": "text", "text": str(content)}]
            for mime, encoded in encoded_images:
                parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}", "detail": "auto"}})
            content = parts
        result.append({"role": role, "content": content})
    return result


def _anthropic_messages(messages: list[dict[str, str]], images: list[Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    latest_user_index = max((i for i, item in enumerate(messages) if item.get("role") == "user"), default=-1)
    encoded_images = _image_data(images)
    for index, item in enumerate(messages):
        role = item.get("role", "user")
        text = str(item.get("content", ""))
        content: Any = text
        if index == latest_user_index and encoded_images:
            content = [{"type": "text", "text": text}]
            for mime, encoded in encoded_images:
                content.append({"type": "image", "source": {"type": "base64", "media_type": mime, "data": encoded}})
        result.append({"role": role, "content": content})
    return result


def complete(config: dict[str, Any], messages: list[dict[str, str]], system_prompt: str, images: list[Any] | None = None) -> str:
    provider = str(config.get("provider", "ollama"))
    model = str(config.get("model", "")).strip()
    if not model:
        raise ProviderError("Модель не выбрана. Укажи её командой: defcode config set model ИМЯ_МОДЕЛИ")
    image_list = images or []
    max_tokens = MODE_LIMITS.get(str(config.get("mode", "Medium")), 2048)
    timeout = int(config.get("timeout", 180))

    if provider in {"openai", "openai-compatible"}:
        if provider == "openai":
            base_url = str(config.get("openai_base_url", "https://api.openai.com/v1")).rstrip("/")
            api_key = os.environ.get("OPENAI_API_KEY")
        else:
            base_url = str(config.get("base_url", "http://localhost:1234/v1")).rstrip("/")
            api_key = os.environ.get("OPENAI_COMPATIBLE_API_KEY", "")
        if provider == "openai" and not api_key:
            raise ProviderError("Для OpenAI задай переменную окружения OPENAI_API_KEY.")
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system_prompt}] + _openai_messages(messages, image_list),
            "stream": False,
        }
        payload["max_completion_tokens" if provider == "openai" else "max_tokens"] = max_tokens
        data = _post_json(f"{base_url}/chat/completions", payload, headers, timeout)
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Неожиданный ответ OpenAI-совместимого API: {data}") from exc
        if isinstance(content, list):
            return "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
        return str(content or "")

    if provider == "anthropic":
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise ProviderError("Для Anthropic задай переменную окружения ANTHROPIC_API_KEY.")
        base_url = str(config.get("anthropic_base_url", "https://api.anthropic.com")).rstrip("/")
        headers = {"Content-Type": "application/json", "x-api-key": api_key, "anthropic-version": "2023-06-01"}
        payload = {
            "model": model,
            "max_tokens": max_tokens,
            "system": system_prompt,
            "messages": _anthropic_messages(messages, image_list),
        }
        data = _post_json(f"{base_url}/v1/messages", payload, headers, timeout)
        content = data.get("content", [])
        if isinstance(content, list):
            return "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict) and part.get("type") == "text")
        raise ProviderError("Anthropic вернул неожиданный формат ответа.")

    if provider == "ollama":
        base_url = str(config.get("base_url", "http://localhost:11434")).rstrip("/")
        latest_user_index = max((i for i, item in enumerate(messages) if item.get("role") == "user"), default=-1)
        encoded_images = [encoded for _, encoded in _image_data(image_list)]
        ollama_messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for index, item in enumerate(messages):
            message: dict[str, Any] = {"role": item.get("role", "user"), "content": item.get("content", "")}
            if index == latest_user_index and encoded_images:
                message["images"] = encoded_images
            ollama_messages.append(message)
        payload = {"model": model, "messages": ollama_messages, "stream": False, "options": {"num_predict": max_tokens}}
        data = _post_json(f"{base_url}/api/chat", payload, {"Content-Type": "application/json"}, timeout)
        answer = data.get("message", {}).get("content")
        if answer is None:
            raise ProviderError(f"Неожиданный ответ Ollama: {data}")
        return str(answer)

    raise ProviderError(f"Неизвестный провайдер: {provider}")
