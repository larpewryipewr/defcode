"""Self-update DefCode from the official GitHub main branch."""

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
USER_AGENT = "DefCode-Updater"


class UpdateError(RuntimeError):
    """The update could not be downloaded, validated or installed."""


def _download_archive() -> bytes:
    request = Request(
        UPDATE_URL,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urlopen(request, timeout=60) as response:
            payload = response.read(MAX_ARCHIVE_BYTES + 1)
    except HTTPError as exc:
        raise UpdateError(f"GitHub returned HTTP {exc.code}.") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise UpdateError(f"Could not download the update: {exc}") from exc
    if not payload:
        raise UpdateError("GitHub returned an empty update archive.")
    if len(payload) > MAX_ARCHIVE_BYTES:
        raise UpdateError("Update archive is larger than the 30 MB safety limit.")
    return payload


def _extract_source(payload: bytes, destination: Path) -> Path:
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except (zipfile.BadZipFile, OSError) as exc:
        raise UpdateError("The downloaded update is not a valid ZIP archive.") from exc

    with archive:
        members = archive.infolist()
        if not members:
            raise UpdateError("The update archive is empty.")

        top_level: set[str] = set()
        total_size = 0
        for member in members:
            raw_name = member.filename
            if "\\" in raw_name:
                raise UpdateError("The update archive contains an unsafe path.")
            path = PurePosixPath(raw_name)
            if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
                raise UpdateError("The update archive contains an unsafe path.")
            if ":" in path.parts[0]:
                raise UpdateError("The update archive contains an unsafe path.")
            top_level.add(path.parts[0])
            mode = (member.external_attr >> 16) & 0o170000
            if mode == stat.S_IFLNK:
                raise UpdateError("The update archive contains a symbolic link.")
            total_size += member.file_size
            if total_size > MAX_EXTRACTED_BYTES:
                raise UpdateError("The extracted update would exceed the 80 MB safety limit.")

        if len(top_level) != 1:
            raise UpdateError("The update archive has an unexpected directory structure.")

        try:
            archive.extractall(destination)
        except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
            raise UpdateError(f"Could not extract the update: {exc}") from exc

    root = destination / next(iter(top_level))
    if not root.is_dir() or not (root / "pyproject.toml").is_file():
        raise UpdateError("The downloaded source does not contain pyproject.toml.")
    if not (root / "src" / "defcode" / "cli.py").is_file():
        raise UpdateError("The downloaded source is missing the DefCode CLI.")
    return root


def update_defcode() -> None:
    """Download and install the latest main-branch source into this Python environment."""
    print("DefCode updater: downloading the latest version from GitHub...")
    payload = _download_archive()

    with tempfile.TemporaryDirectory(prefix="defcode-update-") as temporary:
        source_dir = _extract_source(payload, Path(temporary))
        print("DefCode updater: installing into the current Python environment...")
        command = [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--upgrade",
            "--force-reinstall",
            str(source_dir),
        ]
        try:
            subprocess.run(command, check=True)
        except subprocess.CalledProcessError as exc:
            raise UpdateError(
                f"pip could not install the update (exit code {exc.returncode}). "
                "Your current DefCode installation has not been deliberately removed."
            ) from exc
        except OSError as exc:
            raise UpdateError(f"Could not start pip: {exc}") from exc

    print("DefCode has been updated successfully.")
    print("Close this DefCode session and run 'defcode' again to load the new version.")
