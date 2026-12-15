"""Portable state. Never install content or replace a user's library on startup."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .conversation import validate_turns
from .model import ID, MAX_BYTES, WorkflowError, validate

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger(__name__)


def directory(root: Path, name: str) -> Path:
    """Create a direct child directory; do not follow a redirected data folder."""
    root = Path(root).resolve()
    path = root / name
    if path.parent != root or path.resolve() != path:
        raise WorkflowError(f"Use a real {name}/ folder next to nw.py, not a link.")
    path.mkdir(exist_ok=True, parents=True)
    return path


def save_json(path: Path, obj):
    data = json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(data) > MAX_BYTES:
        raise WorkflowError("File exceeds 16 MiB. Try smaller images.")
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".nodeway-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def read_json(path: Path):
    with path.open("rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise WorkflowError("File exceeds 16 MiB.")
    return json.loads(data.decode("utf-8-sig"))


class Store:
    def __init__(self, root: Path = ROOT):
        self.root = Path(root).resolve()
        for name in (
            "workflows",
            "presets",
            "images",
            "logs",
            "config",
            "chats",
            "wildcards",
            "exports",
        ):
            directory(self.root, name)
        self.log_path = self.root / "logs/nodeway.log"
        self.session_path = self.root / "config/session.json"
        self.settings_path = self.root / "config/settings.json"
        self.library = {}

    def settings(self):
        if self.settings_path.is_file() and not self.settings_path.is_symlink():
            try:
                saved = read_json(self.settings_path)
                return {k: saved[k] for k in ("Horde", "url") if isinstance(saved.get(k), str)}
            except (OSError, ValueError, AttributeError, RecursionError):
                log.error("Invalid portable settings file")
        return {}

    def save_settings(self, session):
        save_json(self.settings_path, {k: session.get(k, "") for k in ("Horde", "url")})

    def chat_path(self, key):
        path = self.root / "chats" / (key + ".json")
        if not ID.fullmatch(key) or path.is_symlink() or path.is_reserved():
            raise WorkflowError("Invalid workflow ID or chat path.")
        return path

    def chat(self, key):
        path = self.chat_path(key)
        return validate_turns(read_json(path)) if path.is_file() else []

    def save_chat(self, key, turns):
        save_json(self.chat_path(key), validate_turns(turns))

    def export(self, doc, name):
        if name.lower().endswith(".json"):
            name = name[:-5]
        name = name.strip().rstrip(". ")
        if not name or any(ch in '<>:"/\\|?*' or ord(ch) < 32 for ch in name):
            raise WorkflowError("Use a file name, not a path. Exports stay in exports/.")
        folder = directory(self.root, "exports")
        path = folder / (name + ".json")
        if path.is_reserved():
            raise WorkflowError("Use a different file name.")
        # Never clobber a previous export, including an existing symbolic link.
        index = 1
        while path.exists() or path.is_symlink():
            index += 1
            path = folder / f"{name} ({index}).json"
        save_json(path, validate(doc))
        return path

    def start_logging(self):
        if self.log_path.is_symlink():
            raise WorkflowError("Log files must be local to logs/.")
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            handlers=[
                RotatingFileHandler(
                    self.log_path, maxBytes=1_048_576, backupCount=4, encoding="utf-8"
                )
            ],
        )
        # Provider and template content do not belong in application logs.
        logging.getLogger("dynamicprompts").setLevel(logging.CRITICAL + 1)
        log.info("Starting NodeWay")

    def load(self):
        self.library.clear()
        for folder in ("workflows", "presets"):
            for path in sorted(directory(self.root, folder).glob("*.json")):
                try:
                    if path.is_symlink():
                        raise WorkflowError("Linked workflows are not supported.")
                    doc = validate(read_json(path))
                    if doc["id"] in self.library:
                        raise WorkflowError("A file with this ID already exists.")
                    self.library[doc["id"]] = (doc, folder == "presets", path)
                except (OSError, ValueError, RecursionError):
                    log.exception("Cannot open %s", path.name)

    def write(self, doc, preset=False):
        doc = validate(doc)
        key = doc["id"]
        if key in self.library:
            _, is_preset, path = self.library[key]
            if is_preset != preset:
                raise WorkflowError("Use Save as to create an independent copy.")
        else:
            path = directory(self.root, "presets" if preset else "workflows") / (key + ".json")
            if path.exists() or path.is_symlink() or path.is_reserved():
                raise WorkflowError("A file with this name already exists or is reserved.")
        save_json(path, doc)
        self.library[key] = (doc, preset, path)

    def remove(self, key):
        if key in self.library and ID.fullmatch(key):
            self.library[key][2].unlink(missing_ok=True)
            del self.library[key]
            self.chat_path(key).unlink(missing_ok=True)

    def restore(self):
        if self.session_path.is_file() and not self.session_path.is_symlink():
            try:
                return validate(read_json(self.session_path))
            except (OSError, ValueError, RecursionError):
                log.exception("Cannot restore last working copy")
        return next((doc for doc, preset, _ in self.library.values() if not preset), None)
