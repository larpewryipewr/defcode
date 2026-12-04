"""Workspace scanning and SDK discovery without running system commands."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from defcode.generation import write_generation

IGNORED_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "__pycache__",
    ".idea", ".vscode", "target", "dist", "build", ".gradle", ".tox",
    ".mypy_cache", ".pytest_cache", "vendor", ".next", ".nuxt",
}
SECRET_NAMES = {
    ".env", ".env.local", ".env.production", "id_rsa", "id_ed25519",
    "credentials", "secrets.json", "service-account.json",
}
SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".keystore", ".jks", ".sqlite", ".db"}
TEXT_SUFFIXES = {
    ".txt", ".md", ".rst", ".csv", ".json", ".jsonl", ".yaml", ".yml", ".toml",
    ".ini", ".cfg", ".xml", ".html", ".css", ".js", ".jsx", ".ts", ".tsx",
    ".py", ".pyi", ".java", ".kt", ".kts", ".c", ".h", ".cpp", ".hpp", ".cs",
    ".go", ".rs", ".rb", ".php", ".swift", ".sh", ".bash", ".zsh", ".ps1",
    ".bat", ".sql", ".gradle", ".properties", ".cmake",
}
SDK_COMMANDS = {
    "Python": ("python3", "python"),
    "Rust": ("rustc", "cargo"),
    "Node.js": ("node", "npm"),
    "Java/JDK": ("java", "javac"),
    "Android platform tools": ("adb",),
    "Gradle": ("gradle",),
    "FFmpeg": ("ffmpeg", "ffprobe"),
    "Go": ("go",),
    ".NET": ("dotnet",),
    "C/C++ compiler": ("clang", "gcc", "cl"),
    "CMake": ("cmake",),
}
SDK_ENV_VARS = (
    "ANDROID_HOME", "ANDROID_SDK_ROOT", "JAVA_HOME", "ANDROID_NDK_HOME",
    "ANDROID_NDK_ROOT", "FLUTTER_ROOT", "EMSDK", "GOPATH", "CARGO_HOME",
)


class WorkspaceError(ValueError):
    """The selected workspace is not safe or accessible."""


def resolve_workspace(value: str | Path, create: bool = True) -> Path:
    raw = Path(value).expanduser()
    if not raw.is_absolute():
        raw = Path.cwd() / raw
    try:
        resolved = raw.resolve()
    except OSError as exc:
        raise WorkspaceError(f"Cannot resolve workspace path: {exc}") from exc
    if resolved == Path(resolved.anchor):
        raise WorkspaceError("The filesystem root cannot be used as a DefCode workspace.")
    if os.name == "nt":
        windows_root = Path(os.environ.get("WINDIR", "C:/Windows"))
        program_files = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
        program_files_x86 = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))
        forbidden = [windows_root, program_files, program_files_x86, Path("C:/ProgramData"), Path("C:/System Volume Information")]
    else:
        forbidden = [
            Path("/etc"), Path("/bin"), Path("/sbin"), Path("/usr"), Path("/proc"),
            Path("/sys"), Path("/dev"), Path("/boot"), Path("/System"),
        ]
    for item in forbidden:
        try:
            system_path = item.resolve()
        except OSError:
            system_path = item
        if resolved == system_path or system_path in resolved.parents:
            raise WorkspaceError("System directories cannot be selected as a workspace.")
    try:
        if create:
            resolved.mkdir(parents=True, exist_ok=True)
        if not resolved.is_dir():
            raise WorkspaceError("Workspace path is not a directory.")
    except OSError as exc:
        raise WorkspaceError(f"Cannot open workspace: {exc}") from exc
    return resolved


def discover_sdks() -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    for label, commands in SDK_COMMANDS.items():
        match = next(((cmd, shutil.which(cmd)) for cmd in commands if shutil.which(cmd)), None)
        if match:
            found.append({"name": label, "command": match[0], "path": str(match[1])})
    for variable in SDK_ENV_VARS:
        value = os.environ.get(variable)
        if value:
            path = Path(value).expanduser()
            if path.exists():
                found.append({"name": variable, "command": "environment", "path": str(path)})

    home = Path.home()
    candidates = [
        ("Android SDK", home / "Android" / "Sdk"),
        ("Android SDK", home / "Library" / "Android" / "sdk"),
        ("Android SDK", Path("/opt/android-sdk")),
        ("Android SDK", Path("/usr/lib/android-sdk")),
        ("Rust Cargo home", home / ".cargo"),
        ("Java JDK", Path("/Library/Java/JavaVirtualMachines")),
    ]
    if os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
        program_files = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
        candidates.extend([
            ("Android SDK", local / "Android" / "Sdk"),
            ("Android SDK", Path("C:/Android/Sdk")),
            ("Android Studio", program_files / "Android" / "Android Studio"),
        ])
    if sys.platform == "darwin":
        candidates.append(("Android Studio", Path("/Applications/Android Studio.app")))
    for label, path in candidates:
        try:
            if path.exists():
                found.append({"name": label, "command": "directory", "path": str(path.resolve())})
        except OSError:
            continue

    unique: dict[tuple[str, str], dict[str, str]] = {}
    for item in found:
        unique[(item["name"], item["path"])] = item
    return list(unique.values())


def _is_secret(path: Path) -> bool:
    name = path.name.lower()
    return name in SECRET_NAMES or name.startswith(".env.") or path.suffix.lower() in SECRET_SUFFIXES


def scan_workspace(workspace: str | Path, max_files: int = 250, max_chars: int = 36_000) -> tuple[list[dict[str, str]], list[str]]:
    root = resolve_workspace(workspace, create=False)
    files: list[dict[str, str]] = []
    warnings: list[str] = []
    used_chars = 0
    visited = 0
    for current, dirs, names in os.walk(root, topdown=True, followlinks=False):
        dirs[:] = [
            name for name in sorted(dirs)
            if name not in IGNORED_DIRS
            and not name.startswith(".")
            and not (Path(current) / name).is_symlink()
        ]
        for name in sorted(names):
            path = Path(current) / name
            if path.is_symlink() or _is_secret(path):
                continue
            if name.lower() not in {"dockerfile", "makefile", "justfile"} and path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            visited += 1
            if visited > max_files:
                warnings.append(f"Workspace scan capped at {max_files} text files.")
                return files, warnings
            try:
                if path.stat().st_size > 250_000:
                    warnings.append(f"Skipped large file: {path.relative_to(root)}")
                    continue
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            relative = path.relative_to(root).as_posix()
            remaining = max_chars - used_chars
            if remaining <= 0:
                warnings.append(f"Workspace text capped at {max_chars} characters.")
                return files, warnings
            snippet = text[:remaining]
            files.append({"path": relative, "content": snippet})
            used_chars += len(snippet)
            if len(snippet) < len(text):
                warnings.append(f"Truncated workspace contents at {max_chars} characters.")
                return files, warnings
    return files, warnings


def format_workspace_context(workspace: str | Path) -> tuple[str, list[str]]:
    root = resolve_workspace(workspace, create=False)
    files, warnings = scan_workspace(root)
    sdks = discover_sdks()
    sdk_lines = [f"- {item['name']}: {item['path']}" for item in sdks] or ["- No common SDK tools detected in PATH or known environment variables."]
    file_parts = [f"--- {item['path']} ---\n{item['content']}" for item in files]
    context = (
        f"Selected workspace: {root}\n"
        "Detected SDKs and tools (discovered, not executed):\n"
        + "\n".join(sdk_lines)
        + "\nWorkspace files (secrets and dependency/build directories skipped):\n"
        + ("\n\n".join(file_parts) if file_parts else "(No readable source files found.)")
    )
    return context, warnings


def write_workspace_project(payload: dict, workspace: str | Path) -> tuple[Path, list[str]]:
    root = resolve_workspace(workspace, create=False)
    output = root / "DefCodeProjects"
    if output.is_symlink():
        raise WorkspaceError("DefCodeProjects cannot be a symbolic link.")
    try:
        resolved_output = output.resolve()
        resolved_output.relative_to(root)
    except (OSError, ValueError) as exc:
        raise WorkspaceError("Generated project directory must stay inside the selected workspace.") from exc
    return write_generation(payload, resolved_output)
