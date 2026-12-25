"""Puter.js provider: runtime installation, sign-in and streamed chat through Node.js."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any

from defcode import quota
from defcode.config import EFFORTS, config_dir
from defcode.credentials import saved_key, store_key

MODELS = {
    "openai/gpt-6-luna": "GPT-6 Luna",
    "claude-sonnet-5-6": "Claude Sonnet 5.6",
    "claude-haiku-5-5": "Claude Haiku 5.5",
}
ALIASES = {
    "luna": "openai/gpt-6-luna", "gpt-6-luna": "openai/gpt-6-luna",
    "sonnet": "claude-sonnet-5-6", "haiku": "claude-haiku-5-5",
}
# Puter identity is independent of whatever provider is currently selected.
ACCOUNT = {"provider": "puter", "base_url": "https://api.puter.com", "api_key_env": "PUTER_AUTH_TOKEN"}
SOURCE = Path(__file__).with_name("puter")


class PuterError(RuntimeError):
    pass


def runtime_dir() -> Path:
    return config_dir() / "puter-runtime"


def token() -> str:
    return os.environ.get("PUTER_AUTH_TOKEN", "").strip() or saved_key(ACCOUNT)


def installed() -> bool:
    target = runtime_dir()
    lock = target / "package-lock.json"
    return (
        (target / "node_modules" / "@heyputer" / "puter.js").is_dir()
        and lock.is_file()
        and lock.read_bytes() == (SOURCE / "package-lock.json").read_bytes()
    )


def install() -> None:
    """Install the pinned SDK into the Helium config folder."""
    npm = shutil.which("npm")
    if not npm or not shutil.which("node"):
        raise PuterError("Puter needs Node.js 20+ with npm: https://nodejs.org")
    target = runtime_dir()
    target.mkdir(parents=True, exist_ok=True)
    for name in ("package.json", "package-lock.json", "bridge.mjs"):
        shutil.copyfile(SOURCE / name, target / name)
    result = subprocess.run([npm, "ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=target)
    if result.returncode:
        (target / "package-lock.json").unlink(missing_ok=True)
        raise PuterError(f"npm ci failed with exit code {result.returncode}.")


def _command(*args: str) -> list[str]:
    node = shutil.which("node")
    if not node or not installed():
        raise PuterError("Puter.js is not installed. Run: helium puter install")
    bridge = runtime_dir() / "bridge.mjs"
    shutil.copyfile(SOURCE / "bridge.mjs", bridge)  # follows Helium updates
    return [node, str(bridge), *args]


def login() -> None:
    """Open the browser, receive a Puter token and keep it in the OS keyring."""
    try:
        result = subprocess.run(_command("login"), capture_output=True, text=True, encoding="utf-8", timeout=300)
    except subprocess.TimeoutExpired:
        raise PuterError("Sign-in was not completed within 5 minutes.") from None
    for line in result.stdout.splitlines():
        event = json.loads(line)
        if event["type"] == "token":
            try:
                store_key(ACCOUNT, event["token"])
            except ValueError as exc:
                raise PuterError(f"{exc} Alternatively set PUTER_AUTH_TOKEN.") from None
            return
        if event["type"] == "error":
            raise PuterError(event["message"])
    raise PuterError(result.stderr.strip() or "Sign-in failed.")


def _estimate(text: str) -> int:
    # Bytes rather than characters, so Cyrillic text is not under-counted.
    return max(1, len(text.encode("utf-8")) // 3)


def _input_estimate(messages: list[dict[str, Any]]) -> int:
    total = 0
    for message in messages:
        content = message["content"]
        if isinstance(content, str):
            total += _estimate(content) + 4
        else:
            total += sum(_estimate(part["text"]) if part["type"] == "text" else 1600 for part in content)
    return total


def _used(usage: dict[str, Any] | None) -> tuple[int, int] | None:
    details = (usage or {}).get("details")
    if not details:
        return None
    incoming = sum(int(details.get(key) or 0) for key in
                   ("inputTokens", "cacheReadTokens", "cacheWrite5mTokens", "cacheWrite1hTokens",
                    "cacheWrite30mTokens", "cacheWrite12hTokens"))
    return incoming, int(details.get("outputTokens") or 0)


def complete(config: dict[str, Any], messages: list[dict[str, Any]], on_delta=None) -> tuple[str, dict[str, int | None]]:
    """Stream one reply. `messages` are OpenAI-style and include the system prompt."""
    auth = token()
    if not auth:
        raise PuterError("Not signed in to Puter. Run: helium puter login (or set PUTER_AUTH_TOKEN).")
    command = _command()
    model = str(config.get("model") or "openai/gpt-6-luna")
    model = ALIASES.get(model.lower(), model)
    effort = str(config.get("effort") or "medium")
    estimate = _input_estimate(messages)
    reserved, max_tokens, window = quota.reserve(estimate, EFFORTS.get(effort, EFFORTS["medium"]))

    answer: list[str] = []
    usage: dict[str, Any] | None = None
    started = done = False
    try:
        payload = json.dumps({"messages": messages, "model": model, "reasoning_effort": effort, "max_tokens": max_tokens})
        idle = max(int(config.get("timeout", 180)), 10)
        with tempfile.TemporaryFile() as errors:
            process = subprocess.Popen(
                command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors,
                env={**os.environ, "PUTER_AUTH_TOKEN": auth},
            )
            watchdog = None
            try:
                process.stdin.write(payload.encode("utf-8"))
                process.stdin.close()
                watchdog = threading.Timer(idle, process.kill)
                watchdog.start()
                for line in process.stdout:
                    watchdog.cancel()
                    watchdog = threading.Timer(idle, process.kill)
                    watchdog.start()
                    event = json.loads(line)
                    if event["type"] == "error":
                        raise PuterError(f"Puter: {event['message']}".replace(auth, "***"))
                    started = True
                    if event["type"] == "text":
                        answer.append(event["text"])
                        if on_delta:
                            on_delta(event["text"])
                    elif event["type"] == "usage":
                        usage = event
                    elif event["type"] == "done":
                        done = True
                        break
            finally:
                if watchdog:
                    watchdog.cancel()
                if not done:
                    process.kill()
                process.wait()
                process.stdout.close()
            if not done:
                errors.seek(0)
                detail = errors.read().decode("utf-8", errors="replace").replace(auth, "***").strip()[-500:]
                raise PuterError(detail or "The Puter stream ended before completion (timeout or network error).")
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        raise PuterError(f"Puter bridge failed: {exc}") from exc
    finally:
        exact = _used(usage)
        if exact:
            actual = sum(exact)
        else:  # interrupted or unreported: charge what we know reached the model
            actual = estimate + _estimate("".join(answer)) if started else 0
        quota.settle(reserved, actual, window)
    text = "".join(answer)
    if not text:
        raise PuterError("The model returned no text. Try a lower effort level.")
    exact = _used(usage)
    return text, {"input_tokens": exact[0] if exact else None, "output_tokens": exact[1] if exact else None}
