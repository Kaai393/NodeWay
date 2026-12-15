"""All mutable state lives next to nw.py. Workflow writes are atomic."""

from __future__ import annotations

import base64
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
    if path.stat().st_size > MAX_BYTES:
        raise WorkflowError("File exceeds 16 MiB.")
    return json.loads(path.read_text(encoding="utf-8-sig"))


class Store:
    def __init__(self, root: Path = ROOT):
        self.root = root
        for name in ("workflows", "presets", "images", "logs", "config", "chats"):
            (root / name).mkdir(exist_ok=True, parents=True)
        self.log_path = root / "logs/nodeway.log"
        self.session_path = root / "config/session.json"
        self.settings_path = root / "config/settings.json"
        self.library = {}

    def settings(self):
        if self.settings_path.is_file():
            try:
                saved = read_json(self.settings_path)
                return {k: saved[k] for k in ("Horde", "url") if isinstance(saved.get(k), str)}
            except (OSError, ValueError, AttributeError, RecursionError):
                log.error("Invalid portable settings file")
        return {}

    def save_settings(self, session):
        save_json(self.settings_path, {k: session.get(k, "") for k in ("Horde", "url")})

    def chat_path(self, key):
        if not ID.fullmatch(key):
            raise WorkflowError("Invalid workflow ID.")
        return self.root / "chats" / (key + ".json")

    def chat(self, key):
        path = self.chat_path(key)
        return validate_turns(read_json(path)) if path.is_file() else []

    def save_chat(self, key, turns):
        save_json(self.chat_path(key), validate_turns(turns))

    def start_logging(self):
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            handlers=[
                RotatingFileHandler(
                    self.log_path, maxBytes=1_048_576, backupCount=4, encoding="utf-8"
                )
            ],
        )
        log.info("Starting NodeWay")

    def _install_examples(self):
        """Seed new files only. A damaged distribution must not lock out user data."""
        marker = self.root / "config/examples.json"
        update = self.root / "config/examples-1.1.json"
        if update.exists():
            return
        examples = read_json(Path(__file__).with_name("examples.json"))
        if not isinstance(examples, dict) or not all(
            isinstance(examples.get(k), list) for k in ("workflows", "presets")
        ):
            raise WorkflowError("Invalid examples manifest")
        upgrade = marker.exists()
        complete = True
        for folder in ("workflows", "presets"):
            for raw in examples[folder]:
                try:
                    doc = validate(raw)
                    if upgrade and doc["id"] not in ("chat", "illustrate", "krea2"):
                        continue
                    path = self.root / folder / (doc["id"] + ".json")
                    if path.exists():
                        continue
                    if doc["id"] == "illustrate":
                        self._optional_preview(doc)
                    save_json(path, validate(doc))
                except (OSError, TypeError, ValueError, RecursionError):
                    complete = False
                    log.exception("Skipping a damaged bundled example in %s", folder)
        if complete:
            save_json(marker, {"installed": True})
            save_json(update, {"installed": True})

    @staticmethod
    def _optional_preview(doc):
        target = next((n for n in doc["nodes"] if n["id"] == "art"), None)
        if not target or target.get("image"):
            return
        try:
            with Path(__file__).with_name("valley.webp").open("rb") as handle:
                art = handle.read(9_000_000)
            if (len(art) >= 8_999_980 or len(art) < 20 or art[:4] != b"RIFF"
                    or art[8:12] != b"WEBP" or int.from_bytes(art[4:8], "little") + 8 != len(art)):
                raise ValueError("invalid WebP or file too large")
        except (OSError, ValueError) as exc:
            log.warning("Optional valley.webp unavailable (%s); using an empty preview", exc)
            return
        target["image"] = "data:image/webp;base64," + base64.b64encode(art).decode("ascii")

    def load(self):
        try:
            self._install_examples()
        except (OSError, TypeError, ValueError, RecursionError):
            log.exception("Could not install examples. Loading existing library instead.")
        self.library.clear()
        priority = ["story", "chat", "illustrate", "prompt", "extract", "summarize"]
        for folder in ("workflows", "presets"):

            def rank(path):
                return (
                    priority.index(path.stem) if path.stem in priority else len(priority),
                    path.name,
                )

            for path in sorted((self.root / folder).glob("*.json"), key=rank):
                try:
                    doc = validate(read_json(path))
                    if doc["id"] in self.library:
                        raise WorkflowError("A file with this ID already exists.")
                    self.library[doc["id"]] = (doc, folder == "presets", path)
                except Exception:
                    log.exception("Cannot open %s", path.name)

    def write(self, doc, preset=False):
        doc = validate(doc)
        key = doc["id"]
        if key in self.library:
            _, preset, path = self.library[key]
        else:
            path = self.root / ("presets" if preset else "workflows") / (key + ".json")
            if path.exists():
                raise WorkflowError("A file with this name already exists.")
        save_json(path, doc)
        self.library[key] = (doc, preset, path)

    def remove(self, key):
        if key in self.library and ID.fullmatch(key):
            self.chat_path(key).unlink(missing_ok=True)
            self.library[key][2].unlink(missing_ok=True)
            del self.library[key]

    def restore(self):
        if self.session_path.is_file():
            try:
                return validate(read_json(self.session_path))
            except Exception:
                log.exception("Cannot restore last working copy")
        return next((doc for doc, preset, _ in self.library.values() if not preset), None)
