"""All mutable state lives next to nw.py. Workflow writes are atomic."""

from __future__ import annotations

import json
import logging
import os
import tempfile
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .model import ID, MAX_BYTES, WorkflowError, validate

ROOT = Path(__file__).resolve().parents[1]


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
        for name in ("workflows", "presets", "images", "logs", "config"):
            (root / name).mkdir(exist_ok=True, parents=True)
        self.log_path = root / "logs/nodeway.log"
        self.session_path = root / "config/session.json"
        self.library = {}

    def start_logging(self):
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            handlers=[
                RotatingFileHandler(self.log_path, maxBytes=1_048_576, backupCount=4, encoding="utf-8")
            ],
        )
        logging.info("Starting NodeWay")

    def load(self):
        marker = self.root / "config/examples.json"
        if not marker.exists():
            examples = read_json(Path(__file__).with_name("examples.json"))
            for folder, docs in examples.items():
                for doc in docs:
                    path = self.root / folder / (doc["id"] + ".json")
                    if not path.exists():
                        save_json(path, validate(doc))
            save_json(marker, {"installed": True})
        self.library.clear()
        priority = ["story", "prompt", "extract", "summarize"]
        for folder in ("workflows", "presets"):

            def rank(path):
                return (priority.index(path.stem) if path.stem in priority else len(priority), path.name)

            for path in sorted((self.root / folder).glob("*.json"), key=rank):
                try:
                    doc = validate(read_json(path))
                    if doc["id"] in self.library:
                        raise WorkflowError("A file with this ID already exists.")
                    self.library[doc["id"]] = (doc, folder == "presets", path)
                except Exception:
                    logging.exception("Cannot open %s", path.name)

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
            self.library[key][2].unlink(missing_ok=True)
            del self.library[key]

    def restore(self):
        if self.session_path.is_file():
            try:
                return validate(read_json(self.session_path))
            except Exception:
                logging.exception("Cannot restore last working copy")
        return next((doc for doc, preset, _ in self.library.values() if not preset), None)
