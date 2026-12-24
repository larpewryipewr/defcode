"""Local project notes. User-approved notes and HELIUM.md provide context."""

import os
import sqlite3
from contextlib import closing
from pathlib import Path

from defcode.config import config_dir


def project_path(config):
    return Path(config.get("workspace") or ".").expanduser().resolve()


def memory(config, operation="list", name=None, text=None):
    directory = config_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "memory.sqlite"
    fd = os.open(path, os.O_CREAT | os.O_WRONLY, 0o600)
    os.close(fd)
    project = str(project_path(config))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS notes (
            project TEXT, name TEXT, text TEXT, enabled INTEGER, PRIMARY KEY(project, name))""")
        if operation == "list":
            return [{"name": n, "text": t, "enabled": bool(e)} for n, t, e in db.execute(
                "SELECT name, text, enabled FROM notes WHERE project=? ORDER BY name", (project,))]
        if not name or len(name) > 80:
            raise ValueError("A note name of 1–80 characters is required.")
        if operation == "set":
            if not text or len(text) > 8000:
                raise ValueError("Note text must contain 1–8000 characters.")
            db.execute("""INSERT INTO notes VALUES (?, ?, ?, 1)
                       ON CONFLICT(project, name) DO UPDATE SET text=excluded.text""", (project, name, text))
        elif operation == "delete":
            db.execute("DELETE FROM notes WHERE project=? AND name=?", (project, name))
        else:
            db.execute("UPDATE notes SET enabled=? WHERE project=? AND name=?",
                       (int(operation == "enable"), project, name))
    return []


def context(config):
    path = project_path(config) / "HELIUM.md"
    if not path.exists():
        path = project_path(config) / "DEFCODE.md"
    notes = []
    if not path.is_symlink() and path.is_file():
        with path.open(encoding="utf-8", errors="replace") as stream:
            notes.append(stream.read(8000))
    if (config_dir() / "memory.sqlite").exists():
        notes.extend(note["text"] for note in memory(config) if note["enabled"])
    return "\n\n".join(notes)[:16000]
