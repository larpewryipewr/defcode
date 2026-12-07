"""Local file, image and video-frame attachment handling."""

from __future__ import annotations

import mimetypes
import os
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

MAX_TEXT_FILE = 1_000_000
MAX_TEXT_TOTAL = 60_000
MAX_IMAGE_BYTES = 6 * 1024 * 1024
MAX_VIDEO_BYTES = 250 * 1024 * 1024
MAX_IMAGES = 8
MAX_FILES = 20

TEXT_SUFFIXES = {
    ".txt", ".md", ".rst", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml", ".toml",
    ".ini", ".cfg", ".log", ".xml", ".html", ".css", ".js", ".jsx", ".ts", ".tsx",
    ".py", ".pyi", ".java", ".kt", ".kts", ".c", ".h", ".cpp", ".hpp", ".cs", ".go",
    ".rs", ".rb", ".php", ".swift", ".sh", ".bash", ".zsh", ".ps1", ".bat", ".sql",
    ".gradle", ".properties",
}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mpeg", ".mpg"}


@dataclass
class ImageAttachment:
    name: str
    mime_type: str
    data: bytes


@dataclass
class AttachmentBundle:
    text_parts: list[str] = field(default_factory=list)
    images: list[ImageAttachment] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n\n".join(self.text_parts)


def _xml_text(data: bytes) -> str:
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return ""
    return "\n".join(node.text.strip() for node in root.iter() if node.text and node.text.strip())


def _office_text(path: Path) -> str:
    collected: list[str] = []
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if path.suffix.lower() == ".docx":
            targets = [name for name in names if name == "word/document.xml"]
        elif path.suffix.lower() == ".pptx":
            targets = sorted(name for name in names if name.startswith("ppt/slides/slide") and name.endswith(".xml"))
        elif path.suffix.lower() in {".odt", ".odp", ".ods"}:
            targets = ["content.xml"]
        else:
            targets = [name for name in names if name == "xl/sharedStrings.xml"]
            targets += sorted(name for name in names if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"))
        for name in targets:
            try:
                content = _xml_text(archive.read(name))
                if content:
                    collected.append(content)
            except (KeyError, OSError, zipfile.BadZipFile):
                continue
    return "\n".join(collected)


def _add_text(bundle: AttachmentBundle, label: str, text: str, total_chars: int) -> int:
    remaining = max(0, MAX_TEXT_TOTAL - total_chars)
    text = text[:remaining]
    if text:
        bundle.text_parts.append(f"--- Файл: {label} ---\n{text}")
        return total_chars + len(text)
    bundle.warnings.append(f"Текст из {label} не добавлен: достигнут лимит контекста.")
    return total_chars


def _command_exists(command: str) -> bool:
    from shutil import which
    return which(command) is not None


def _extract_video(path: Path, bundle: AttachmentBundle) -> None:
    if path.stat().st_size > MAX_VIDEO_BYTES:
        bundle.warnings.append(f"Видео {path.name} слишком большое (лимит 250 МБ).")
        return
    ffmpeg = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    if not _command_exists(ffmpeg):
        bundle.warnings.append(f"Для кадров из {path.name} установи FFmpeg и повтори :attach.")
        return
    with tempfile.TemporaryDirectory(prefix="defcode-video-") as temp_dir:
        pattern = str(Path(temp_dir) / "frame-%02d.jpg")
        command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(path),
                   "-vf", "fps=1/10,scale=960:-1", "-frames:v", "4", "-q:v", "4", pattern]
        try:
            subprocess.run(command, check=True, capture_output=True, timeout=90)
        except (subprocess.SubprocessError, OSError) as exc:
            bundle.warnings.append(f"Не удалось извлечь кадры из {path.name}: {exc}")
            return
        frames = sorted(Path(temp_dir).glob("frame-*.jpg"))
        if not frames:
            bundle.warnings.append(f"В видео {path.name} не удалось найти кадры.")
            return
        bundle.text_parts.append(f"--- Видео: {path.name} ---\nК модели прикреплены {len(frames)} кадров, выбранных примерно с интервалом 10 секунд.")
        for index, frame in enumerate(frames, start=1):
            if len(bundle.images) >= MAX_IMAGES:
                bundle.warnings.append("Достигнут общий лимит изображений и видеокадров.")
                break
            bundle.images.append(ImageAttachment(f"{path.name} — кадр {index}", "image/jpeg", frame.read_bytes()))


def load_attachments(paths: list[str]) -> AttachmentBundle:
    bundle = AttachmentBundle()
    total_chars = 0
    visited = 0
    expanded: list[Path] = []
    for raw in paths:
        path = Path(raw).expanduser()
        if not path.exists():
            bundle.warnings.append(f"Путь не найден: {path}")
            continue
        if path.is_dir():
            expanded.extend(item for item in sorted(path.rglob("*")) if item.is_file())
        elif path.is_file():
            expanded.append(path)
    for path in expanded:
        visited += 1
        if visited > MAX_FILES:
            bundle.warnings.append(f"Превышен лимит: можно прикрепить не более {MAX_FILES} файлов за раз.")
            break
        suffix = path.suffix.lower()
        try:
            size = path.stat().st_size
            if suffix in IMAGE_SUFFIXES:
                if size > MAX_IMAGE_BYTES:
                    bundle.warnings.append(f"Изображение {path.name} превышает лимит 6 МБ.")
                elif len(bundle.images) >= MAX_IMAGES:
                    bundle.warnings.append("Превышен лимит в 8 изображений и кадров.")
                else:
                    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
                    bundle.images.append(ImageAttachment(path.name, mime, path.read_bytes()))
            elif suffix in VIDEO_SUFFIXES:
                _extract_video(path, bundle)
            elif suffix == ".pdf":
                if size > MAX_TEXT_FILE:
                    bundle.warnings.append(f"PDF {path.name} слишком большой для локального извлечения текста (лимит 1 МБ).")
                    continue
                try:
                    from pypdf import PdfReader
                    reader = PdfReader(str(path))
                    text = "\n".join(page.extract_text() or "" for page in reader.pages[:80])
                    total_chars = _add_text(bundle, path.name, text, total_chars)
                except ImportError:
                    bundle.warnings.append("PDF: установи поддержку командой pip install 'defcode-lite[pdf]'.")
            elif suffix in {".docx", ".pptx", ".xlsx", ".odt", ".odp", ".ods"}:
                if size > MAX_TEXT_FILE:
                    bundle.warnings.append(f"Документ {path.name} слишком большой (лимит 1 МБ).")
                    continue
                total_chars = _add_text(bundle, path.name, _office_text(path), total_chars)
            elif suffix in TEXT_SUFFIXES or path.name.lower() in {"dockerfile", "makefile"}:
                if size > MAX_TEXT_FILE:
                    bundle.warnings.append(f"Текстовый файл {path.name} превышает лимит 1 МБ.")
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                total_chars = _add_text(bundle, path.name, text, total_chars)
            else:
                bundle.warnings.append(f"Формат {path.name} пока не поддерживается.")
        except (OSError, zipfile.BadZipFile, ValueError) as exc:
            bundle.warnings.append(f"Не удалось прочитать {path.name}: {exc}")
    return bundle
