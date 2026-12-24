"""Bounded queue. Only queued signals cross the GUI thread boundary."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from threading import Event

import httpx
from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot

from .providers import Cancelled
from .runtime import Engine, Hooks, Result, Snapshot


@dataclass
class Job:
    number: int
    snap: Snapshot
    state: str = 'Waiting'
    current: str = 'Waiting'
    node_id: str = ''
    percent: int = 0
    error: str = ''
    stream: str = ''
    result: Result | None = None
    time_label: str = field(default_factory=lambda: datetime.now().strftime('%H:%M:%S'))
    stop: Event = field(default_factory=Event)
    started: float = 0.0
    elapsed: float = 0.0

    @property
    def busy(self):
        return self.state in ('Waiting', 'Running', 'Stopping')


class Signals(QObject):
    step = Signal(int, int, int, str, str)
    partial = Signal(int, str, str)
    image = Signal(int, str, str)
    done = Signal(int, str, object, str)


class Runner(QRunnable):
    def __init__(self, workspace, job, signals):
        super().__init__()
        self.ws = workspace
        self.job = job
        self.signals = signals

    def run(self):
        number = self.job.number
        signal = self.signals
        hooks = Hooks(
            self.job.stop,
            lambda *a: signal.step.emit(number, *a),
            lambda *a: signal.partial.emit(number, *a),
            lambda *a: signal.image.emit(number, *a),
        )
        try:
            result = Engine(self.ws, self.job.snap, hooks).run()
        except Cancelled:
            signal.done.emit(number, 'Stopped', None, '')
        except httpx.HTTPError as exc:
            signal.done.emit(
                number,
                'Failed',
                None,
                f'Network problem ({type(exc).__name__}). Check the connection and API base.',
            )
        except Exception as exc:
            if self.job.stop.is_set():
                signal.done.emit(number, 'Stopped', None, '')
            else:
                signal.done.emit(number, 'Failed', None, str(exc)[:800] or type(exc).__name__)
        else:
            signal.done.emit(number, 'Complete', result, '')


class Queue(QObject):
    changed = Signal()
    finished = Signal(object)
    picture = Signal(int, str, str)
    stream = Signal(object)

    def __init__(self, workspace):
        super().__init__()
        self.ws = workspace
        self.jobs = []
        self.paused = False
        self.counter = 0
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.signals = Signals(self)
        self.signals.step.connect(self._progress, Qt.QueuedConnection)
        self.signals.partial.connect(self._partial, Qt.QueuedConnection)
        self.signals.image.connect(self.picture, Qt.QueuedConnection)
        self.signals.done.connect(self._done, Qt.QueuedConnection)

    @property
    def active(self):
        return [job for job in self.jobs if job.busy]

    def pending(self, thread_id):
        return next((j for j in self.active if j.snap.thread_id == thread_id and thread_id), None)

    def find(self, number):
        return next((j for j in self.jobs if j.number == number), None)

    def submit(self, snapshot):
        if len(self.active) >= 12:
            raise ValueError('Queue full. Wait for a task to finish.')
        if self.pending(snapshot.thread_id):
            raise ValueError('There is already a pending reply in this conversation.')
        self.counter += 1
        job = Job(self.counter, snapshot)
        self.jobs.append(job)
        self.dispatch()
        return job

    def dispatch(self):
        free = 2 - sum(j.state != 'Waiting' for j in self.active)
        for job in self.active:
            if self.paused or not free:
                break
            if job.state == 'Waiting':
                job.state = 'Running'
                job.started = time.monotonic()
                self.pool.start(Runner(self.ws, job, self.signals))
                free -= 1
        self.changed.emit()

    def promote(self, job):
        if job.state == 'Waiting':
            self.jobs.remove(job)
            self.jobs.insert(0, job)
            self.dispatch()

    def cancel(self, job):
        if job and job.busy:
            job.stop.set()
            if job.state == 'Waiting':
                self._done(job.number, 'Stopped', None, '')
            else:
                job.state = 'Stopping'
                self.changed.emit()

    @Slot(int, int, int, str, str)
    def _progress(self, key, done, total, title, node):
        job = self.find(key)
        if job:
            job.percent = round(100 * done / max(total, 1))
            job.current = title
            job.node_id = node
            self.changed.emit()

    @Slot(int, str, str)
    def _partial(self, key, node, text):
        job = self.find(key)
        if job and any(
            link['from'] == node and link['port'] == 'reply' and link['to'] == n['id']
            for n in job.snap.graph['nodes']
            if n['kind'] == 'return'
            for link in job.snap.graph['links']
        ):
            job.stream += text
            self.stream.emit(job)

    @Slot(int, str, object, str)
    def _done(self, key, state, result, error):
        job = self.find(key)
        if not job:
            return
        job.elapsed = time.monotonic() - job.started if job.started else 0
        job.state = state
        job.error = error
        job.result = result
        job.stream = ''
        # Retire the key snapshot as well as bounding finished results.
        config = job.snap.config
        job.snap.config = type(config)(config.url, config.model)
        self.finished.emit(job)
        past = sorted((j for j in self.jobs if not j.busy), key=lambda j: -j.number)
        retained = {}
        for i, old in enumerate(past):
            for n in old.snap.graph['nodes']:
                if n.get('image'):
                    retained[id(n['image'])] = len(n['image'])
            if old.result:
                for outputs in old.result.outputs.values():
                    for value in outputs.values():
                        if isinstance(value, str):
                            retained[id(value)] = len(value)
            if i >= 12 or (i > 0 and sum(retained.values()) > 105_000_000):
                self.jobs.remove(old)
        self.dispatch()
