"""Safe self-update from the official Helium Code source repository."""

from __future__ import annotations

import io
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

UPDATE_URL = "https://github.com/larpewryipewr/defcode/archive/refs/heads/main.zip"
MAX_ARCHIVE_BYTES = 30 * 1024 * 1024
MAX_EXTRACTED_BYTES = 80 * 1024 * 1024
USER_AGENT = "Helium-Code-Updater"


class UpdateError(RuntimeError):
    """The update could not be downloaded, validated or installed."""


def _download_archive() -> bytes:
    request = Request(UPDATE_URL, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    try:
        with urlopen(request, timeout=60) as response:
            payload = response.read(MAX_ARCHIVE_BYTES + 1)
    except HTTPError as exc:
        raise UpdateError(f"GitHub returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise UpdateError(f"Could not download update: {exc}") from exc
    if not payload:
        raise UpdateError("GitHub returned an empty update archive.")
    if len(payload) > MAX_ARCHIVE_BYTES:
        raise UpdateError("Update archive exceeds the 30 MB safety limit.")
    return payload


def _extract_source(payload: bytes, destination: Path) -> Path:
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except (zipfile.BadZipFile, OSError) as exc:
        raise UpdateError("Downloaded update is not a valid ZIP archive.") from exc
    with archive:
        members = archive.infolist()
        if not members:
            raise UpdateError("Update archive is empty.")
        top_level: set[str] = set()
        total_size = 0
        for member in members:
            raw = member.filename
            if "\\" in raw:
                raise UpdateError("Archive contains an unsafe path.")
            path = PurePosixPath(raw)
            if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
                raise UpdateError("Archive contains an unsafe path.")
            if ":" in path.parts[0]:
                raise UpdateError("Archive contains an unsafe path.")
            top_level.add(path.parts[0])
            mode = (member.external_attr >> 16) & 0o170000
            if mode == stat.S_IFLNK:
                raise UpdateError("Archive contains a symbolic link.")
            total_size += member.file_size
            if total_size > MAX_EXTRACTED_BYTES:
                raise UpdateError("Extracted update exceeds the 80 MB safety limit.")
        if len(top_level) != 1:
            raise UpdateError("Archive has an unexpected directory structure.")
        try:
            archive.extractall(destination)
        except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
            raise UpdateError(f"Could not extract update: {exc}") from exc
    root = destination / next(iter(top_level))
    if not (root / "pyproject.toml").is_file() or not (root / "src" / "defcode" / "cli.py").is_file():
        raise UpdateError("Downloaded source is missing required Helium Code files.")
    return root


def update_defcode() -> None:
    if getattr(sys, "frozen", False):
        raise UpdateError("Portable build: install an updated Helium Code archive.")
    print("Helium Code: checking for updates...")
    payload = _download_archive()
    with tempfile.TemporaryDirectory(prefix="defcode-update-") as temporary:
        source_dir = _extract_source(payload, Path(temporary))
        import tomllib
        from defcode import __version__
        with (source_dir / "pyproject.toml").open("rb") as metadata:
            incoming = tomllib.load(metadata).get("project", {}).get("version")
        if incoming and tuple(map(int, incoming.split("."))) < tuple(map(int, __version__.split("."))):
            raise UpdateError(f"GitHub main is older ({incoming}). Keeping Helium Code {__version__}.")
        print("Helium Code: installing the latest version in this Python environment...")
        command = [sys.executable, "-m", "pip", "install", "--upgrade", "--force-reinstall", str(source_dir)]
        try:
            subprocess.run(command, check=True)
        except subprocess.CalledProcessError as exc:
            raise UpdateError(f"pip failed with exit code {exc.returncode}. No uninstall command was run.") from exc
        except OSError as exc:
            raise UpdateError(f"Could not start pip: {exc}") from exc
    print("Helium Code updated. Close this session and start 'defcode' again.")
