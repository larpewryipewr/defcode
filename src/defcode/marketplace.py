"""Client for an explicitly configured read-only Marketplace catalog."""

import hashlib
import hmac
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from defcode import __version__
from defcode.config import config_dir
from defcode.free_ai import request
from defcode.plugins import PluginManager

SITE = "https://defplugin.base44.app/"
MAX_DOWNLOAD = 1024 * 1024


def _download(url):
    if urlsplit(url).scheme != "https":
        raise ValueError("Marketplace catalog and downloads require HTTPS.")
    with request(url) as response:
        data = response.read(MAX_DOWNLOAD + 1)
    if len(data) > MAX_DOWNLOAD:
        raise ValueError("Marketplace response exceeds 1 MiB.")
    return data


def catalog(refresh=False):
    url = os.environ.get("DEFCODE_MARKETPLACE_CATALOG_URL")
    if not url:
        raise ValueError(f"No public catalog URL configured. Open {SITE} or configure DEFCODE_MARKETPLACE_CATALOG_URL.")
    directory = config_dir() / "catalog"
    directory.mkdir(parents=True, exist_ok=True)
    cache = directory / (hashlib.sha256(url.encode()).hexdigest() + ".json")
    if cache.exists() and not refresh:
        data = cache.read_bytes()
    else:
        data = _download(url)
    index = json.loads(data)
    if not isinstance(index, dict) or index.get("schema_version") != 1 or not isinstance(index.get("plugins"), list):
        raise ValueError("Unsupported Marketplace catalog format.")
    if any(not isinstance(plugin, dict) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", str(plugin.get("id", "")))
           for plugin in index["plugins"]):
        raise ValueError("Invalid catalog plugin identifier.")
    if len({plugin["id"] for plugin in index["plugins"]}) != len(index["plugins"]):
        raise ValueError("Duplicate catalog plugin identifier.")
    if refresh or not cache.exists():
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as stream:
            stream.write(data)
            pending = Path(stream.name)
        try:
            pending.replace(cache)
        finally:
            pending.unlink(missing_ok=True)
    return index["plugins"]


def install_def(entry):
    if entry.get("format") != "def":
        raise ValueError("Marketplace installation supports declarative DEF files. Review other formats in the repository.")
    version = entry.get("defcode_min")
    if version and (not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version)
                    or tuple(map(int, version.split("."))) > tuple(map(int, __version__.split(".")))):
        raise ValueError("Plugin requires a different version of Helium Code.")
    digest = str(entry.get("sha256", ""))
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Catalog entry has no valid SHA-256.")
    data = _download(str(entry.get("download_url", "")))
    if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), digest):
        raise ValueError("Marketplace file failed SHA-256 verification.")
    manifest = json.loads(data)
    if not isinstance(manifest, dict) or manifest.get("name") != entry["id"]:
        raise ValueError("Downloaded DEF name does not match the catalog.")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / (entry["id"] + ".def")
        path.write_bytes(data)
        return PluginManager(config_dir()).install(path)
