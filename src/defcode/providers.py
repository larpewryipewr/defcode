"""Provider adapters for native and OpenAI-compatible APIs."""

from __future__ import annotations

import base64
import json
import os
import sqlite3
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from defcode import puter_ai
from defcode.config import MODE_LIMITS
from defcode.quota import QuotaError
from defcode.free_ai import GatewayError, events, gateway_request, request
from defcode.credentials import saved_key


class ProviderError(RuntimeError):
    """A provider request failed or was not configured."""


def _finish(answer: str, data: dict[str, Any], return_metadata: bool, protocol: str) -> str | tuple[str, dict[str, int | None]]:
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    if protocol == "ollama":
        input_tokens = data.get("prompt_eval_count")
        output_tokens = data.get("eval_count")
    elif protocol == "anthropic":
        input_tokens = usage.get("input_tokens")
        output_tokens = usage.get("output_tokens")
    else:
        input_tokens = usage.get("prompt_tokens")
        output_tokens = usage.get("completion_tokens")
    if not return_metadata:
        return answer
    return answer, {
        "input_tokens": int(input_tokens) if isinstance(input_tokens, (int, float)) else None,
        "output_tokens": int(output_tokens) if isinstance(output_tokens, (int, float)) else None,
    }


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
        raise ProviderError(f"Could not connect to API: {exc}") from exc
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProviderError("API returned invalid JSON.") from exc
    if not isinstance(parsed, dict):
        raise ProviderError("API returned an unexpected response format.")
    if parsed.get("error"):
        raise ProviderError(str(parsed["error"]))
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


def _api_key(config: dict[str, Any]) -> str:
    env_name = str(config.get("api_key_env", "")).strip()
    if not env_name:
        return ""
    value = os.environ.get(env_name, "")
    fallback_names = {
        "ZAI_API_KEY": ("GLM_API_KEY",),
        "KIMI_API_KEY": ("MOONSHOT_API_KEY",),
    }
    if not value:
        for fallback in fallback_names.get(env_name, ()):
            value = os.environ.get(fallback, "")
            if value:
                break
    if not value:
        value = saved_key(config)
    if not value and str(config.get("provider", "")) in {"openai-compatible", "lm-studio", "custom-openai", "custom-anthropic"}:
        return ""
    if not value:
        alternatives = fallback_names.get(env_name, ())
        suffix = " or " + " or ".join(alternatives) if alternatives else ""
        raise ProviderError(f"API key is not configured. Set {env_name}{suffix} in the environment or save it with :key.")
    return value


def model_catalog(config):
    protocol = config["protocol"]
    base_url = config["base_url"].rstrip("/")
    try:
        if protocol == "puter":
            return {"data": [{"id": model} for model in puter_ai.MODELS]}
        if protocol == "free":
            with gateway_request(config, "/v1/models") as response:
                return json.load(response)
        if protocol == "ollama":
            key_env = str(config.get("api_key_env", "")).strip()
            key = (os.environ.get(key_env) or saved_key(config)) if key_env else ""
            with request(base_url + "/api/tags", token=key, timeout=config["timeout"]) as response:
                return {"data": [{"id": item["name"]} for item in json.load(response)["models"]]}
        key = _api_key(config)
        if protocol == "anthropic":
            headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
            reply = request(base_url + "/v1/models", timeout=config["timeout"], headers=headers)
        else:
            reply = request(base_url + "/models", token=key, timeout=config["timeout"])
        with reply:
            return {"data": [{"id": item["id"]} for item in json.load(reply)["data"]]}
    except (GatewayError, ValueError, OSError, TypeError, KeyError) as exc:
        raise ProviderError(str(exc)) from exc


def _free_complete(config, messages, system_prompt, images, max_tokens, on_delta, on_model, return_metadata):
    if images:
        raise ProviderError("Helium Code Free AI currently accepts text attachments only.")
    payload = {"model": config.get("model") or "auto", "max_tokens": max_tokens,
               "messages": [{"role": "system", "content": system_prompt}, *messages]}
    try:
        try:
            response = gateway_request(config, "/v1/chat/completions", payload)
        except GatewayError as exc:
            if exc.status not in {502, 503, 504}:
                raise
            time.sleep(0.5)
            response = gateway_request(config, "/v1/chat/completions", payload)
        with response:
            selected = response.headers.get("X-DefCode-Model")
            if selected and on_model:
                on_model(selected)
            answer, usage = [], {}
            for event in events(response):
                if event == b"[DONE]":
                    return _finish("".join(answer), {"usage": usage}, return_metadata, "openai")
                chunk = json.loads(event)
                if chunk.get("error"):
                    raise ProviderError(chunk["error"]["message"])
                if chunk.get("usage"):
                    usage = chunk["usage"]
                for choice in chunk.get("choices", []):
                    delta = choice.get("delta", {}).get("content")
                    if delta:
                        answer.append(delta)
                        if on_delta:
                            on_delta(delta)
        raise ProviderError("The Free AI stream ended before completion.")
    except (GatewayError, ValueError, OSError, TypeError, KeyError) as exc:
        raise ProviderError(f"Free AI: {exc}") from exc


def complete(config: dict[str, Any], messages: list[dict[str, str]], system_prompt: str, images: list[Any] | None = None, *, return_metadata: bool = False, on_delta=None, on_model=None) -> str | tuple[str, dict[str, int | None]]:
    provider = str(config.get("provider", "ollama"))
    protocol = str(config.get("protocol", "ollama"))
    model = str(config.get("model", "")).strip()
    if not model and protocol != "free":
        raise ProviderError("Model is not set. Use :model MODEL_NAME or open :settings.")
    image_list = images or []
    max_tokens = MODE_LIMITS.get(str(config.get("mode", "Medium")), 2048)
    timeout = int(config.get("timeout", 180))
    base_url = str(config.get("base_url", "")).rstrip("/")

    if protocol == "free":
        return _free_complete(config, messages, system_prompt, image_list, max_tokens, on_delta, on_model, return_metadata)

    if protocol == "puter":
        try:
            answer, usage = puter_ai.complete(
                config, [{"role": "system", "content": system_prompt}, *_openai_messages(messages, image_list)], on_delta)
        except (puter_ai.PuterError, QuotaError, sqlite3.Error) as exc:
            raise ProviderError(str(exc)) from exc
        return (answer, usage) if return_metadata else answer

    if protocol == "ollama":
        key_env = str(config.get("api_key_env", "")).strip()
        key = (os.environ.get(key_env) or saved_key(config)) if key_env else ""
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        latest_user_index = max((i for i, item in enumerate(messages) if item.get("role") == "user"), default=-1)
        encoded_images = [encoded for _, encoded in _image_data(image_list)]
        ollama_messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for index, item in enumerate(messages):
            message: dict[str, Any] = {"role": item.get("role", "user"), "content": item.get("content", "")}
            if index == latest_user_index and encoded_images:
                message["images"] = encoded_images
            ollama_messages.append(message)
        payload = {"model": model, "messages": ollama_messages, "stream": False, "options": {"num_predict": max_tokens}}
        data = _post_json(f"{base_url}/api/chat", payload, headers, timeout)
        answer = data.get("message", {}).get("content")
        if answer is None:
            raise ProviderError(f"Unexpected Ollama response: {data}")
        return _finish(str(answer), data, return_metadata, "ollama")

    key = _api_key(config)
    if protocol == "anthropic":
        headers = {
            "Content-Type": "application/json",
            "anthropic-version": "2023-06-01",
        }
        if key:
            headers["x-api-key"] = key
        payload = {
            "model": model,
            "max_tokens": max_tokens,
            "system": system_prompt,
            "messages": _anthropic_messages(messages, image_list),
            "stream": False,
        }
        data = _post_json(f"{base_url}/v1/messages", payload, headers, timeout)
        content = data.get("content", [])
        if isinstance(content, list):
            return _finish("\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict) and part.get("type") == "text"), data, return_metadata, "anthropic")
        raise ProviderError("Anthropic-compatible endpoint returned an unexpected response.")

    if protocol != "openai":
        raise ProviderError(f"Unsupported provider protocol: {protocol}")

    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if provider == "openrouter":
        headers["HTTP-Referer"] = "https://github.com/larpewryipewr/defcode"
        headers["X-Title"] = "Helium Code"
    payload: dict[str, Any] = {
        "model": model,
        "messages": [{"role": "system", "content": system_prompt}] + _openai_messages(messages, image_list),
        "stream": False,
    }
    if provider == "openai":
        payload["max_completion_tokens"] = max_tokens
    else:
        payload["max_tokens"] = max_tokens
    data = _post_json(f"{base_url}/chat/completions", payload, headers, timeout)
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError(f"Unexpected OpenAI-compatible response: {data}") from exc
    if isinstance(content, list):
        return _finish("\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict)), data, return_metadata, "openai")
    return _finish(str(content or ""), data, return_metadata, "openai")
