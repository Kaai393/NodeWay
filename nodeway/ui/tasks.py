"""Run monitor, inspectable snapshots and proposal review."""

from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QListWidget, QListWidgetItem, QProgressBar, QVBoxLayout

from ..catalog import CAT
from ..graph import uid
from .icons import icon
from .theme import BAD, GOLD, GOOD, Tone
from .widgets import Sheet, box, btn, clear, clip, combo, explain, glyph, lbl, put, row, search, view_text


def as_text(values):
    return '\n\n'.join(
        k
        + '\n'
        + (str(v) if not isinstance(v, (list, dict)) else json.dumps(v, ensure_ascii=False, indent=2))
        for k, v in values.items()
        if k != 'image'
    )


class Monitor(QFrame):
    def __init__(self, win):
        super().__init__()
        self.setObjectName('side')
        self.win = win
        self.queue = win.queue
        self.setMinimumWidth(266)
        self.setMaximumWidth(450)
        self.setObjectName('side')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.pause = btn('', 'pause', self.toggle, 'Pause or resume waiting tasks. Running tasks carry on.')
        header = row(
            glyph('tasks', Tone.bright, 18),
            lbl('Tasks', 'bold'),
            None,
            self.pause,
            btn('', 'trash', self.clear_history, 'Clear finished tasks'),
            btn('', 'close', self.win.toggle_tasks, 'Close the monitor. Jobs keep running.'),
            name='bar',
            pad=(13, 10, 10, 10),
        )
        self.find = search('Search tasks', self.sync)
        self.filter = combo(['All', 'Active', 'History', 'Failed'], fn=self.sync)
        self.items = QListWidget()
        self.items.itemDoubleClicked.connect(self.details)
        self.items.currentItemChanged.connect(self.select)
        self.info, self.info_layout = box('section', 12, 8)
        put(layout, header, row((self.find, 1), self.filter, pad=9), (self.items, 1), self.info)
        explain(
            self,
            'Tasks run in the background. Two can run at once. Select one to see its progress or stop it.',
        )

    def toggle(self):
        self.queue.paused = not self.queue.paused
        self.pause.setIcon(
            icon('play' if self.queue.paused else 'pause', GOLD if self.queue.paused else '#ddd')
        )
        self.queue.dispatch()

    def clear_history(self):
        self.queue.jobs = self.queue.active
        self.sync()

    def current(self):
        item = self.items.currentItem()
        return self.queue.find(item.data(Qt.UserRole)) if item else None

    def sync(self, *_):
        selected = self.current()
        self.items.blockSignals(True)
        self.items.clear()
        for job in sorted(self.queue.jobs, key=lambda j: (not j.busy, -j.number)):
            title = f'#{job.number}   {job.snap.graph["name"]}'
            mode = 'Chat' if job.snap.chat else 'Workflow'
            state = job.state
            if self.find.text().casefold() not in (title + mode + state + job.time_label).casefold():
                continue
            scope = self.filter.currentText()
            if (
                (scope == 'Active' and not job.busy)
                or (scope == 'History' and job.busy)
                or (scope == 'Failed' and state != 'Failed')
            ):
                continue
            colour = (
                BAD if job.error else Tone.bright if job.busy else GOOD if state == 'Complete' else GOLD
            )
            symbol = (
                'warning'
                if job.error
                else 'pulse'
                if job.busy
                else 'check'
                if state == 'Complete'
                else 'stop'
            )
            item = QListWidgetItem(
                icon(symbol, colour),
                clip(title, max(170, self.width() - 55))
                + '\n'
                + job.time_label
                + '  ·  '
                + mode
                + '  ·  '
                + state,
            )
            item.setData(Qt.UserRole, job.number)
            self.items.addItem(item)
            if selected == job:
                self.items.setCurrentItem(item)
        if self.items.currentRow() < 0 and self.items.count():
            self.items.setCurrentRow(0)
        self.items.blockSignals(False)
        self.select()

    def select(self, *_):
        clear(self.info_layout)
        j = self.current()
        if not j:
            put(self.info_layout, lbl('Run a workflow or send a message to see its progress.', 'dim', True))
            return
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(j.percent)
        bar.setTextVisible(False)
        bar.setFixedHeight(6)
        put(
            self.info_layout,
            row(
                lbl(f'#{j.number}  {j.state}', 'bold'),
                None,
                lbl(f'{j.percent}%' if j.busy else f'{j.elapsed:.2f} s', 'small'),
            ),
            bar,
            lbl(j.error[:240] or j.current, 'bad' if j.error else 'small', True),
        )
        controls = [btn('Details', 'eye', self.details)]
        if j.state == 'Waiting':
            controls.append(
                btn('', 'up', lambda: self.queue.promote(j), 'Move to the front of the waiting line')
            )
        if j.busy:
            controls.append(btn('Stop', 'stop', lambda: self.queue.cancel(j), style='danger'))
        else:
            controls.append(btn('Gallery', 'gallery', lambda: self.gallery(j), style='flat'))
        put(self.info_layout, row(*controls))

    def gallery(self, j):
        self.win.go(4)
        self.win.gallery.scope.setCurrentIndex(0)
        self.win.gallery.filter.setText(f'#{j.number} ')

    def details(self, *_):
        j = self.current()
        if not j:
            return
        d = Sheet(self, f'Task #{j.number} · {j.state}', 'tasks', 640, 660)
        put(
            d.form,
            lbl(j.snap.graph['name'], 'title'),
            lbl(j.error or j.current, 'bad' if j.error else 'dim', True),
        )
        if j.result:
            for path in j.result.saved:
                put(d.form, lbl('Saved  /  ' + path.name, 'good', True))
            for change in j.result.proposals:
                if change.changed or change.deleted:
                    put(
                        d.form,
                        btn('Review ' + change.summary(), 'tree', lambda r=change: self.win.review(r)),
                    )
            for n in j.snap.graph['nodes']:
                values = j.result.outputs.get(n['id'])
                if values:
                    put(
                        d.form,
                        row(
                            glyph(CAT[n['kind']].icon),
                            lbl(clip(n['label'], 310)),
                            None,
                            btn('Inspect', 'eye', lambda v=values, k=n: self.win.show_values(k, v)),
                        ),
                    )
            if j.result.trace:
                put(
                    d.form,
                    btn(
                        'Wildcard trace',
                        'tree',
                        lambda: view_text(d, 'Wildcard trace', '\n'.join(j.result.trace)),
                    ),
                )

        def load(rerun=False):
            d.accept()
            doc = {**j.snap.graph, 'id': uid(), 'name': j.snap.graph['name'][:168] + ' · copy'}
            if self.win.load_document(doc, None, 2, True):
                if rerun:
                    self.win.run()
                elif j.result:
                    self.win.outputs = j.result.outputs
                    self.win.refresh()

        extras = [btn('Load copy', 'copy', load)]
        if not j.snap.chat and not j.busy:
            extras.append(btn('Run as copy', 'play', lambda: load(True)))
        d.actions('Close', '', extras)
        d.exec()
