"""Portable state. Never install content or replace a user's library on startup."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from copy import deepcopy
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path, PureWindowsPath

from .conversation import validate_turns
from .model import ID, MAX_BYTES, WorkflowError, uid, validate

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger(__name__)
LIBRARIES = ("workflows", "presets")
MAX_DEPTH = 12
# Five independent 9 MB image inputs can occupy 60 MB once encoded.
WORKFLOW_BYTES = 64 * 1024 * 1024


def _check_part(part: str):
    if (
        not isinstance(part, str)
        or not part
        or part != part.strip()
        or len(part) > 80
        or len(part.encode("utf-8")) > 240
        or part.startswith(".")
        or part.endswith(".")
        or PureWindowsPath(part).is_reserved()
        or any(char in '<>:"/\\|?*' or ord(char) < 32 for char in part)
    ):
        raise WorkflowError(
            "Use a portable folder name without dots at the ends or path separators."
        )


def _available(parent: Path, name: str) -> Path:
    # Avoid colliding on a different desktop, even on a case-sensitive OS.
    if any(item.name.casefold() == name.casefold() for item in parent.iterdir()):
        raise WorkflowError("That name is already in use. Choose a different one.")
    return parent / name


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
    limit = WORKFLOW_BYTES if isinstance(obj, dict) and "nodes" in obj else MAX_BYTES
    if len(data) > limit:
        raise WorkflowError(f"File exceeds {limit // 1048576} MiB. Reduce the contents.")
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".nodeway-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def read_json(path: Path, limit=WORKFLOW_BYTES):
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise WorkflowError(f"File exceeds {limit // 1048576} MiB.")
    return json.loads(data.decode("utf-8-sig"))


def save_texts(root: Path, outputs: dict[str, str]) -> dict[str, str]:
    """Publish text reports as a final step. Names never come from a node label."""
    saved = {}
    folder = directory(root, "exports")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    try:
        for key, value in outputs.items():
            path = folder / f"Text-{stamp}-{uid()[:10]}.txt"
            with path.open("x", encoding="utf-8") as stream:
                stream.write(value)
            saved[key] = path.name
        return saved
    except OSError:
        for filename in saved.values():
            (folder / filename).unlink(missing_ok=True)
        raise WorkflowError(
            "Could not save the text file. Check exports/ permissions and free space."
        ) from None


def save_chat_export(root: Path, name: str, text: str) -> str:
    """Write one chat transcript to exports/ as Markdown, next to nw.py.

    The thread name is reduced to letters for the file name and a timestamp
    keeps every export: an export never replaces an older one.
    """
    folder = directory(root, "exports")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    safe = "".join(c for c in name if c.isalnum() or c in "- _").strip() or "Chat"
    path = folder / f"Chat-{safe[:40].rstrip()}-{stamp}-{uid()[:6]}.md"
    try:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(text)
    except OSError:
        raise WorkflowError(
            "Could not export the chat. Check exports/ permissions and free space."
        ) from None
    return path.name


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
        self.folders = set(LIBRARIES)

    def settings(self):
        if self.settings_path.is_file() and not self.settings_path.is_symlink():
            try:
                saved = read_json(self.settings_path, MAX_BYTES)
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

    def conversations(self, key):
        path = self.chat_path(key)
        obj = read_json(path, MAX_BYTES) if path.is_file() else []
        if isinstance(obj, list):
            # Legacy single transcripts stay readable without a migration on launch.
            return {
                "active": "main",
                "threads": {"main": {"name": "Conversation", "turns": validate_turns(obj)}},
            }
        return self._validated_chats(obj)

    @staticmethod
    def _validated_chats(obj):
        if (
            not isinstance(obj, dict)
            or set(obj) != {"active", "threads"}
            or not isinstance(obj["threads"], dict)
            or len(obj["threads"]) > 100
            or not isinstance(obj["active"], str)
            or obj["active"] not in obj["threads"]
        ):
            raise WorkflowError("Invalid chat collection or over 100 conversations.")
        for ident, thread in obj["threads"].items():
            if (
                not ID.fullmatch(ident)
                or not isinstance(thread, dict)
                or set(thread) != {"name", "turns"}
                or not isinstance(thread["name"], str)
                or not thread["name"].strip()
                or len(thread["name"]) > 80
            ):
                raise WorkflowError("Invalid conversation name or ID.")
            validate_turns(thread["turns"])
        return obj

    def chat(self, key):
        obj = self.conversations(key)
        return obj["threads"][obj["active"]]["turns"]

    def save_conversations(self, key, obj):
        save_json(self.chat_path(key), self._validated_chats(obj))

    def save_chat(self, key, turns, thread=None):
        obj = self.conversations(key)
        thread = thread or obj["active"]
        if thread not in obj["threads"]:
            raise WorkflowError("This conversation is no longer available.")
        obj["threads"][thread]["turns"] = validate_turns(turns)
        self.save_conversations(key, obj)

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

    def folder_path(self, folder: str) -> Path:
        """Only existing directories below the two roots. Recheck at every operation."""
        parts = folder.split("/") if isinstance(folder, str) else []
        if not parts or parts[0] not in LIBRARIES or len(parts) > MAX_DEPTH + 1:
            raise WorkflowError("Invalid library path or too many nested folders.")
        path = self.root
        for part in parts:
            _check_part(part)
            path = path / part
            if path.is_symlink() or not path.is_dir() or path.resolve() != path:
                raise WorkflowError("Missing or linked library folder. Refresh the library.")
        return path

    def folder_of(self, key: str) -> str:
        return self.library[key][2].parent.relative_to(self.root).as_posix()

    def create_folder(self, parent: str, name: str) -> str:
        _check_part(name)
        if parent.count("/") >= MAX_DEPTH:
            raise WorkflowError(f"At most {MAX_DEPTH} nested folders are supported.")
        path = _available(self.folder_path(parent), name)
        path.mkdir()
        new = parent + "/" + name
        self.folders.add(new)
        return new

    def rename_folder(self, folder: str, name: str) -> str:
        old = self.folder_path(folder)
        if folder in LIBRARIES:
            raise WorkflowError("Library roots cannot be renamed.")
        _check_part(name)
        if old.name == name:
            return folder
        new = _available(old.parent, name)
        old.rename(new)
        target = new.relative_to(self.root).as_posix()
        self.folders = {
            target + f[len(folder) :] if f == folder or f.startswith(folder + "/") else f
            for f in self.folders
        }
        for key, (doc, preset, path) in self.library.items():
            if old in path.parents:
                self.library[key] = (doc, preset, new / path.relative_to(old))
        return target

    def remove_folder(self, folder: str):
        path = self.folder_path(folder)
        if folder in LIBRARIES or any(path.iterdir()):
            raise WorkflowError("Only empty subfolders can be removed.")
        path.rmdir()  # Never recursively delete even if the folder changed on disk.
        self.folders.discard(folder)

    def _checked_member(self, key: str) -> Path:
        path = self.library[key][2]
        self.folder_path(self.folder_of(key))
        if path.is_symlink() or not path.is_file() or path.resolve() != path:
            raise WorkflowError("Library file changed or missing. Refresh or use Save as.")
        return path

    def move(self, key: str, folder: str):
        doc, preset, _ = self.library[key]
        source = self._checked_member(key)
        parent = self.folder_path(folder)
        if folder.split("/")[0] != LIBRARIES[int(preset)]:
            raise WorkflowError("Use Save as to convert a workflow or preset.")
        if source.parent != parent:
            dest = _available(parent, source.name)
            source.rename(dest)
            self.library[key] = (doc, preset, dest)

    def load(self):
        self.library.clear()
        self.folders = set(LIBRARIES)
        for folder in LIBRARIES:
            directory(self.root, folder)
            self._scan(folder, folder == "presets")

    def _scan(self, folder: str, preset: bool):
        parent = self.folder_path(folder)
        self.folders.add(folder)
        items = sorted(parent.iterdir(), key=lambda p: p.name.casefold())
        children = []
        for path in items:
            try:
                if path.is_symlink():
                    raise WorkflowError("Linked library files and folders are not supported.")
                if path.is_dir():
                    children.append(path)
                elif path.suffix.lower() == ".json" and path.is_file():
                    doc = validate(read_json(path))
                    if doc["id"] in self.library:
                        raise WorkflowError("A file with this ID already exists.")
                    self.library[doc["id"]] = (doc, preset, path)
            except (OSError, ValueError, RuntimeError):
                log.exception("Cannot open %s", path.name)
        # Prefer previously supported top-level files over duplicate IDs in subfolders.
        for child in children:
            try:
                self._scan(folder + "/" + child.name, preset)
            except (OSError, ValueError, RuntimeError):
                log.exception("Cannot open subfolder %s", child.name)

    def write(self, doc, preset=False, folder=None):
        doc = validate(deepcopy(doc))
        key = doc["id"]
        group = "presets" if preset else "workflows"
        if key in self.library:
            if self.library[key][1] != preset:
                raise WorkflowError("Use Save as to create an independent copy.")
            path = self._checked_member(key)
        else:
            target = folder or group
            parent = self.folder_path(target)
            if target.split("/")[0] != group or PureWindowsPath(key + ".json").is_reserved():
                raise WorkflowError("Invalid destination or reserved file name.")
            path = _available(parent, key + ".json")
        save_json(path, doc)
        self.library[key] = (doc, preset, path)

    def remove(self, key):
        if key in self.library and ID.fullmatch(key):
            chat_path = self.chat_path(key)
            self._checked_member(key).unlink()
            del self.library[key]
            chat_path.unlink(missing_ok=True)

    def restore(self):
        if self.session_path.is_file() and not self.session_path.is_symlink():
            try:
                return validate(read_json(self.session_path))
            except (OSError, ValueError, RecursionError):
                log.exception("Cannot restore last working copy")
        return next((doc for doc, preset, _ in self.library.values() if not preset), None)
