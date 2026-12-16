"""Bounded run queue. QThreads consume snapshots; only the GUI thread commits results."""

from __future__ import annotations

import logging
import time
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
from threading import Event

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from .conversation import history, send_branch
from .engine import execute
from .model import HORDE_MODELS, WorkflowError
from .storage import read_json, save_json

log = logging.getLogger(__name__)
MAX_ACTIVE = 2
MAX_OUTSTANDING = 12
MAX_RECORDS = 100
MAX_SNAPSHOTS = 10
SNAPSHOT_BUDGET = 64 * 1024 * 1024
FINAL = ("Completed", "Failed", "Cancelled")


def compatible(current, submitted):
    """Never replace newer inputs. Layout and old display output are not inputs."""
    if current["id"] != submitted["id"] or current["links"] != submitted["links"]:
        return False

    def inputs(node):
        skip = {
            "x",
            "y",
            "portraitX",
            "portraitY",
            "collapsed",
            "lite",
            "label",
            "group",
            "nodeWidth",
            "nodeHeight",
        }
        if node["kind"] == "display":
            skip.add("text")
        if node["kind"] in HORDE_MODELS:
            skip.add("image")
        return {k: v for k, v in node.items() if k not in skip}

    return [inputs(n) for n in current["nodes"]] == [inputs(n) for n in submitted["nodes"]]


def _weight(value, seen):
    if id(value) in seen:
        return 0
    seen.add(id(value))
    if isinstance(value, dict):
        return sum(_weight(v, seen) for v in value.values())
    if isinstance(value, (list, tuple)):
        return sum(_weight(v, seen) for v in value)
    return value.__sizeof__()


@dataclass(eq=False)
class Run:
    number: int
    name: str
    mode: str
    date: str
    state: str = "Queued"
    elapsed: float = 0.0
    note: str = "Waiting for a slot"
    snapshot: dict | None = None
    credentials: dict = field(default_factory=dict, repr=False)
    turns: list = field(default_factory=list, repr=False)
    values: dict = field(default_factory=dict, repr=False)
    output: dict | None = None
    thread_id: str = "main"
    retry: int | None = None
    writes_chat: bool = False
    worker: Worker | None = None
    started: float = 0.0
    total: int = 0
    step: int = 0
    stage: str = ""
    images: int = 0

    @property
    def terminal(self):
        return self.state in FINAL

    @property
    def duration(self):
        return time.monotonic() - self.started if self.worker else self.elapsed

    def summary(self):
        # No graph, prompts, images, API settings, transcript or error bodies on disk.
        return {
            key: getattr(self, key)
            for key in ("number", "name", "mode", "date", "state", "elapsed")
        }

    def inspect(self):
        lines = [f"{self.mode} / {self.date} / {self.duration:.2f} s", self.note]
        if self.total:
            lines.append(f"Node {self.step} / {self.total}   ·   {self.stage or 'Not started'}")
        if self.images:
            lines.append(f"Generated: {self.images}   ·   Open Gallery to review")
        if self.snapshot and self.values:
            for node in self.snapshot["nodes"]:
                values = self.values.get(node["id"])
                if not values:
                    continue
                lines.append("\n" + node["label"])
                for port, value in values.items():
                    if isinstance(value, str) and value.startswith("data:image/"):
                        value = "Image (load this run to inspect)"
                    elif not isinstance(value, str):
                        value = f"{len(value)} messages" if port == "history" else str(value)
                    if value:
                        lines.append(
                            f"{port}: {value[:12000]}" + (" [...]" if len(value) > 12000 else "")
                        )
        return "\n".join(lines)[:2_000_000]


class Worker(QThread):
    progress = pyqtSignal(str)
    advancing = pyqtSignal(str)
    produced = pyqtSignal(str, str)

    def __init__(self, job, owner):
        super().__init__(owner)
        self.job = job
        self.root = owner.root
        self.stop = Event()
        self.rendered = []
        self.result = None
        self.error = ""

    def run(self):
        job = self.job
        try:
            self.result = execute(
                job.snapshot,
                job.credentials,
                lambda node: self.advancing.emit(node["label"]),
                root=self.root,
                history=history(job.turns, job.retry),
                chat_only=job.mode == "Chat",
                cancel=self.stop,
                progress=self.progress.emit,
                generated=lambda node, image: self.produced.emit(node["label"], image),
            )
        except WorkflowError as exc:
            self.error = str(exc)
        except Exception:
            log.exception("Unexpected workflow failure")
            self.error = "Unexpected workflow failure. See Logs for details."
        finally:
            job.credentials.clear()


class RunQueue(QObject):
    changed = pyqtSignal()
    progress = pyqtSignal(str)
    settled = pyqtSignal(object, object)
    picture = pyqtSignal(int, int, str, str)

    def __init__(self, owner):
        super().__init__(owner)
        self.root = owner.store.root
        self.path = self.root / "config" / "tasks.json"
        self.paused = False
        self.active = []
        self.records = []
        self._load()
        self.counter = max((job.number for job in self.records), default=0)

    def _load(self):
        if self.path.is_symlink() or not self.path.is_file():
            return
        try:
            rows = read_json(self.path)
            if not isinstance(rows, list):
                raise ValueError
            for row in rows[:MAX_RECORDS]:
                if (
                    not isinstance(row, dict)
                    or set(row) != {"number", "name", "mode", "date", "state", "elapsed"}
                    or type(row["number"]) is not int
                    or row["state"] not in FINAL
                    or row["mode"] not in ("Chat", "Workflow")
                    or type(row["elapsed"]) not in (float, int)
                    or not 0 <= row["elapsed"] < 1e9
                    or any(
                        not isinstance(row[key], str) or len(row[key]) > 80
                        for key in ("name", "date")
                    )
                ):
                    continue
                self.records.append(Run(**row, note="Summary from a previous session."))
        except (OSError, ValueError, RecursionError):
            log.warning("Could not load task summaries")

    def _save(self):
        try:
            save_json(self.path, [job.summary() for job in self.records])
        except (ValueError, OSError):
            log.exception("Could not save task summaries")

    def chat_busy(self, key, thread=None):
        return any(
            job.writes_chat
            and job.snapshot["id"] == key
            and (thread is None or job.thread_id == thread)
            for job in self.active
        )

    def submit(self, doc, credentials, turns, thread_id, chat_only, retry):
        if len(self.active) >= MAX_OUTSTANDING:
            raise WorkflowError("Queue full. Wait for a task or cancel a queued run.")
        writes = any(n["kind"] == "return" for n in doc["nodes"])
        if writes and self.chat_busy(doc["id"], thread_id):
            raise WorkflowError("Wait for this conversation's reply first.")
        self.counter += 1
        job = Run(
            self.counter,
            doc["name"],
            "Chat" if chat_only else "Workflow",
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            snapshot=deepcopy(doc),
            credentials=credentials.copy(),
            turns=deepcopy(turns),
            retry=retry,
            thread_id=thread_id,
            writes_chat=writes,
            total=len(send_branch(doc) if chat_only else doc["nodes"]),
        )
        self.active.append(job)
        self._pump()
        return job

    def _pump(self):
        running = sum(job.worker is not None for job in self.active)
        for job in self.active:
            if self.paused or running >= MAX_ACTIVE:
                break
            if job.worker:
                continue
            job.started = time.monotonic()
            job.state, job.note = "Running", "Starting..."
            job.worker = Worker(job, self)
            job.worker.progress.connect(self._progress)
            job.worker.advancing.connect(self._advancing)
            job.worker.produced.connect(self._produced)
            job.worker.finished.connect(self._finished)
            job.worker.finished.connect(job.worker.deleteLater)
            job.worker.start()
            log.info("Task %d started (%s)", job.number, job.mode)
            running += 1
        self.changed.emit()

    def _advancing(self, title):
        worker = self.sender()
        job = worker.job
        if job.state == "Running":
            job.step += 1
            job.stage = title
            job.note = f"Running {title}…"
            self.progress.emit(f"#{job.number}  {job.step}/{job.total}  ·  {job.note}")

    def _produced(self, title, value):
        # Queued signals deliver on the GUI thread before the corresponding finish.
        # The image is available even if a later node fails or is cancelled.
        worker = self.sender()
        job = worker.job
        worker.rendered.append((title, value))
        job.images += 1
        self.picture.emit(job.number, job.images, title, value)

    def _progress(self, text):
        worker = self.sender()
        if worker and worker.job.state == "Running":
            worker.job.note = text
            self.progress.emit(f"#{worker.job.number}  {text}")

    def _finished(self):
        # Consume the result only after the thread has exited. Late cancellation
        # cannot turn a successfully committed Save Image into a cancelled job.
        worker = self.sender()
        job = worker.job
        job.elapsed = job.duration
        job.worker = None
        if worker.result is not None:
            job.output, job.values = worker.result
            count = sum("filename" in result for result in job.values.values())
            job.state = "Completed"
            job.note = f"Completed in {job.elapsed:.2f} s" + (
                f" / {count} saved to images/" if count else ""
            )
        elif worker.stop.is_set():
            job.state, job.note = "Cancelled", "Run cancelled"
        else:
            job.state, job.note = "Failed", worker.error
        self._settle(job, worker.rendered)

    def _settle(self, job, rendered):
        self.active.remove(job)
        job.credentials.clear()
        self.records.insert(0, job)
        del self.records[MAX_RECORDS:]
        log.info("Task %d %s in %.2f s", job.number, job.state, job.elapsed)
        self.settled.emit(job, rendered)
        job.turns = []
        budget = SNAPSHOT_BUDGET
        for index, record in enumerate(self.records):
            if not record.snapshot:
                continue
            budget -= _weight((record.snapshot, record.output, record.values), set())
            if index >= MAX_SNAPSHOTS or (index and budget < 0):
                record.snapshot = record.output = None
                record.values = {}
        self._save()
        self._pump()

    def promote(self, job):
        """Move one waiting run to the next free slot. Never restart active work."""
        if job not in self.active or job.state != "Queued":
            return
        self.active.remove(job)
        head = next((i for i, j in enumerate(self.active) if not j.worker), len(self.active))
        self.active.insert(head, job)
        self._pump()

    def pause(self):
        self.paused = not self.paused
        self._pump()

    def cancel(self, job):
        if job not in self.active:
            return
        if job.worker:
            job.worker.stop.set()
            job.state = "Cancelling"
            job.note = "Cancelling after the active network operation..."
            self.changed.emit()
        else:
            job.state, job.note = "Cancelled", "Run cancelled before starting"
            self._settle(job, [])

    def cancel_all(self):
        previous = self.paused
        self.paused = True
        for job in self.active.copy():
            self.cancel(job)
        self.paused = previous
        self.changed.emit()

    def clear(self):
        self.records.clear()
        self._save()
        self.changed.emit()
