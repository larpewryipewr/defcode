"""Parse and safely write generated programs and project files."""

from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath
from typing import Any


class GenerationError(ValueError):
    pass


def safe_relative_path(raw: str) -> PurePosixPath:
    value = str(raw).replace("\\", "/").strip()
    path = PurePosixPath(value)
    if not value or not path.parts or path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise GenerationError(f"Небезопасный путь файла: {raw}")
    if ":" in path.parts[0]:
        raise GenerationError(f"Недопустимый путь файла: {raw}")
    reserved = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
    if any(part.split(".")[0].upper() in reserved for part in path.parts):
        raise GenerationError(f"Зарезервированное имя файла: {raw}")
    return path


def parse_generation_response(raw: str) -> dict[str, Any]:
    cleaned = raw.strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start < 0 or end < start:
        raise GenerationError("Модель не вернула JSON-объект с файлами.")
    try:
        payload = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError as exc:
        raise GenerationError(f"Не удалось разобрать список файлов: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("files"), list):
        raise GenerationError("В ответе ожидается объект с массивом files.")
    if not payload["files"] or len(payload["files"]) > 50:
        raise GenerationError("Проект должен содержать от 1 до 50 файлов.")
    return payload


def _slug(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip()).strip("-._")
    return cleaned[:48] or "defcode-project"


def write_generation(payload: dict[str, Any], output_dir: str | Path) -> tuple[Path, list[str]]:
    name = _slug(str(payload.get("name", "defcode-project")))
    root_base = Path(output_dir).expanduser().resolve()
    root_base.mkdir(parents=True, exist_ok=True)
    root = root_base / name
    suffix = 2
    while root.exists():
        root = root_base / f"{name}-{suffix}"
        suffix += 1
    root.mkdir(parents=True, exist_ok=False)
    written: list[str] = []
    total_bytes = 0
    try:
        for item in payload["files"]:
            if not isinstance(item, dict):
                raise GenerationError("Элемент files должен быть объектом.")
            relative = safe_relative_path(str(item.get("path", "")))
            content = item.get("content")
            if not isinstance(content, str):
                raise GenerationError(f"У файла {relative} отсутствует текстовое содержимое.")
            encoded = content.encode("utf-8")
            total_bytes += len(encoded)
            if len(encoded) > 2_000_000 or total_bytes > 10_000_000:
                raise GenerationError("Превышен лимит размера генерируемого проекта.")
            destination = (root / Path(*relative.parts)).resolve()
            try:
                destination.relative_to(root.resolve())
            except ValueError as exc:
                raise GenerationError(f"Путь выходит за пределы проекта: {relative}") from exc
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(encoded)
            written.append(relative.as_posix())
        if not (root / "README.md").exists():
            summary = str(payload.get("summary", "Проект создан Helium Code."))
            (root / "README.md").write_text(f"# {payload.get('name', name)}\n\n{summary}\n", encoding="utf-8")
            written.append("README.md")
    except Exception:
        import shutil
        shutil.rmtree(root, ignore_errors=True)
        raise
    return root, written
