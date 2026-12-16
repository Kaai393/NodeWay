"""Bounded run queue. QThreads consume snapshots; only the GUI thread commits results."""

from __future__ import annotations

import logging
import time
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime
from threading import Event

from PyQt6.QtCore import QObject, QThread, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from .conversation import history
from .dialogs import show_text
from .engine import execute
from .model import HORDE_MODELS, WorkflowError
from .storage import read_json, save_json
from .visuals import button, label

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
        skip = {"x", "y", "portraitX", "portraitY", "collapsed", "lite", "label"}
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
                lambda n: self.progress.emit("Running " + n["label"] + "..."),
                root=self.root,
                history=history(job.turns, job.retry),
                chat_only=job.mode == "Chat",
                cancel=self.stop,
                progress=self.progress.emit,
                generated=lambda node, image: self.rendered.append((node["label"], image)),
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
            job.worker.finished.connect(self._finished)
            job.worker.finished.connect(job.worker.deleteLater)
            job.worker.start()
            log.info("Task %d started (%s)", job.number, job.mode)
            running += 1
        self.changed.emit()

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
        self.paused = True
        for job in self.active.copy():
            self.cancel(job)
        self.paused = False
        self.changed.emit()

    def clear(self):
        self.records.clear()
        self._save()
        self.changed.emit()


class TaskDialog(QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.queue = owner.queue
        self.setWindowTitle("Tasks / NodeWay")
        screen = self.screen().availableGeometry()
        self.resize(min(890, screen.width() - 36), min(580, screen.height() - 75))
        body = QVBoxLayout(self)
        body.setContentsMargins(14, 14, 14, 14)
        body.setSpacing(10)
        top = QHBoxLayout()
        top.addWidget(label("Task history", name="subhead"))
        self.filter = QComboBox()
        self.filter.addItems(["All tasks", "Active", "History", "Failed"])
        self.filter.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.filter)
        top.addStretch()
        self.pause_btn = button("Pause queue", callback=self.queue.pause)
        top.addWidget(self.pause_btn)
        top.addWidget(button("Clear history", callback=self.queue.clear))
        body.addLayout(top)
        self.table = QTreeWidget()
        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)
        self.table.setAlternatingRowColors(True)
        self.table.setHeaderLabels(["#", "Workflow", "Type", "State", "Time", "Submitted"])
        header = self.table.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for index, width in ((0, 49), (2, 85), (3, 105), (4, 82), (5, 161)):
            self.table.setColumnWidth(index, width)
        self.table.currentItemChanged.connect(self.update_selection)
        self.table.itemDoubleClicked.connect(self.inspect)
        body.addWidget(self.table, 1)
        self.note = label(name="hint")
        self.note.setWordWrap(True)
        self.note.setMinimumHeight(36)
        body.addWidget(self.note)
        controls = QHBoxLayout()
        self.inspect_btn = button("Details", "log", self.inspect)
        self.restore_btn = button("Load copy", "folder", self.restore)
        self.retry_btn = button(
            "Run again",
            "retry",
            lambda: self.restore(True),
            tip="Open a copy, then run with current settings",
        )
        self.cancel_btn = button("Cancel task", "close", lambda: self.queue.cancel(self.current()))
        for control in (self.inspect_btn, self.restore_btn, self.retry_btn, self.cancel_btn):
            controls.addWidget(control)
        controls.addStretch()
        controls.addWidget(button("Close", callback=self.reject))
        body.addLayout(controls)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.queue.changed.connect(self.refresh)

    def current(self):
        item = self.table.currentItem()
        return item.job if item else None

    def refresh(self):
        if not self.isVisible():
            return
        selected = self.current()
        self.table.clear()
        self.pause_btn.setText("Resume queue" if self.queue.paused else "Pause queue")
        group = self.filter.currentIndex()
        for job in self.queue.active + self.queue.records:
            if (
                (group == 1 and job.terminal)
                or (group == 2 and not job.terminal)
                or (group == 3 and job.state != "Failed")
            ):
                continue
            item = QTreeWidgetItem(
                [str(job.number), job.name, job.mode, job.state, f"{job.duration:.2f} s", job.date]
            )
            item.job = job
            item.setToolTip(1, job.name)
            self.table.addTopLevelItem(item)
            if job is selected:
                self.table.setCurrentItem(item)
        if not self.current() and self.table.topLevelItemCount():
            self.table.setCurrentItem(self.table.topLevelItem(0))
        self.update_selection()

    def tick(self):
        for index in range(self.table.topLevelItemCount()):
            item = self.table.topLevelItem(index)
            if item.job.worker:
                item.setText(4, f"{item.job.duration:.1f} s")
        self.update_selection()

    def update_selection(self):
        job = self.current()
        self.note.setText(
            job.note if job else "No matching tasks. Run a workflow or send a message to start."
        )
        self.inspect_btn.setEnabled(bool(job))
        available = bool(job and job.terminal and job.snapshot)
        self.restore_btn.setEnabled(available)
        has_history = available and any(
            n["kind"] in ("history", "return") for n in job.snapshot["nodes"]
        )
        self.retry_btn.setEnabled(available and not has_history)
        self.cancel_btn.setEnabled(bool(job and job.state in ("Queued", "Running")))

    def inspect(self):
        job = self.current()
        if job:
            show_text(self, f"Task {job.number}: {job.state}", job.inspect())

    def restore(self, run=False):
        job = self.current()
        if job and job.snapshot and self.owner.restore_run(job, run):
            self.hide()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
        self.timer.start(300)

    def hideEvent(self, event):
        self.timer.stop()
        self.table.clear()
        super().hideEvent(event)
