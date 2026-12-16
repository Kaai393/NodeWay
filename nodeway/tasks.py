"""Queue, history and inspection in one non-modal, collapsible sidebar."""

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QSizePolicy,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from .conversation import CHAT_SOURCES
from .visuals import ACCENT, button, icon, label, pixmap

STATE_STYLE = {
    "Running": ("play", ACCENT),
    "Queued": ("clock", "#ebcb79"),
    "Cancelling": ("close", "#ffbe74"),
    "Completed": ("check", "#80dcb2"),
    "Cancelled": ("close", "#bfbfbf"),
    "Failed": ("alert", "#ff928e"),
}


class TaskPanel(QFrame):
    def __init__(self, owner):
        super().__init__()
        self.owner, self.queue = owner, owner.queue
        self.setObjectName("taskPanel")
        self.setStyleSheet("""
          QFrame#taskPanel { background:#262626; border-left:1px solid #111; }
          QTreeWidget#jobs { padding:0; outline:none; background:#1e1e1e; alternate-background-color:#252525; }
          QTreeWidget#jobs::item { padding:8px 2px; border:none; border-bottom:1px solid #131313; }
          QTreeWidget#jobs::item:hover { background:#383838; }
          QTreeWidget#jobs::item:selected { background:#49382d; color:#ffe1cc; }
          QFrame#taskPanel QPushButton { padding:5px 6px; }
          QFrame#taskPanel QPushButton#square { padding:0; }
        """)
        self.setFixedWidth(320)
        body = QVBoxLayout(self)
        body.setContentsMargins(10, 9, 10, 10)
        body.setSpacing(6)
        header = QHBoxLayout()
        badge = label()
        badge.setPixmap(pixmap("tasks", ACCENT, 20))
        header.addWidget(badge)
        header.addWidget(label("Tasks", name="title"))
        header.addStretch()
        self.hide_btn = button(
            symbol="close",
            callback=lambda: owner.show_tasks(False),
            tip="Hide Tasks (Ctrl+J)",
            flat=True,
        )
        header.addWidget(self.hide_btn)
        body.addLayout(header)
        self.summary = label(name="small")
        self.summary.setStyleSheet(
            "background:#1d1d1d; border-top:1px solid #101010; "
            "border-bottom:1px solid #494949; padding:6px; border-radius:4px;"
        )
        body.addWidget(self.summary)
        tools = QHBoxLayout()
        tools.setSpacing(5)
        self.filter = QComboBox()
        self.filter.setAccessibleName("Filter tasks")
        self.filter.addItems(["All tasks", "Active", "History", "Failed"])
        self.filter.currentIndexChanged.connect(self.change_filter)
        tools.addWidget(self.filter, 1)
        self.pause_btn = button(
            "Pause",
            "pause",
            self.queue.pause,
            tip="Pause or resume dispatch. Running jobs keep going.",
        )
        tools.addWidget(self.pause_btn)
        self.clear_btn = button(
            symbol="delete",
            callback=self.queue.clear,
            tip="Clear finished history, including in-memory run copies",
        )
        tools.addWidget(self.clear_btn)
        body.addLayout(tools)
        find = QHBoxLayout()
        find.setSpacing(5)
        self.search = QLineEdit()
        self.search.setAccessibleName("Search tasks by number, workflow, type or state")
        self.search.setPlaceholderText("Find a task or #…")
        self.search.addAction(icon("search", "#bdbdbd"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(65)
        self.search.textChanged.connect(self.change_filter)
        self.search.returnPressed.connect(self.table_focus)
        find.addWidget(self.search, 1)
        self.promote_btn = button(
            symbol="up",
            callback=lambda: self.queue.promote(self.current()),
            tip="Move selected waiting task to front of queue",
        )
        self.pictures_btn = button(
            symbol="gallery", callback=self.pictures, tip="Open this task’s images in Gallery"
        )
        find.addWidget(self.promote_btn)
        find.addWidget(self.pictures_btn)
        body.addLayout(find)
        self.stack = QStackedWidget()
        self.stack.setMinimumSize(150, 82)
        self.table = QTreeWidget()
        self.table.setObjectName("jobs")
        self.table.setAccessibleName("Workflow and chat tasks")
        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)
        self.table.setAlternatingRowColors(True)
        self.table.setHeaderLabels(["Workflow", "State"])
        self.table.setHeaderHidden(True)
        self.table.header().setStretchLastSection(False)
        self.table.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(1, 101)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table.currentItemChanged.connect(self.update_selection)
        self.table.itemDoubleClicked.connect(self.inspect)
        self.empty = label("No tasks yet", name="hint")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.setStyleSheet("background:#1e1e1e; border:1px solid #474747; padding:10px;")
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setAccessibleName("Task details")
        for page in (self.table, self.empty, self.details):
            self.stack.addWidget(page)
        body.addWidget(self.stack, 1)
        self.meter = QProgressBar()
        self.meter.setAccessibleName("Selected run · node progress")
        self.meter.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.meter.setFixedHeight(22)
        self.meter.setStyleSheet("""
            QProgressBar { background:#181818; border:1px solid #101010; border-bottom-color:#454545; border-radius:4px; color:#fff; font-weight:600; font-size:12px; }
            QProgressBar::chunk { border-radius:3px; background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #be682c,stop:1 #784120); }
        """)
        body.addWidget(self.meter)
        self.note = label(name="hint")
        self.note.setWordWrap(True)
        self.note.setFixedHeight(43)
        self.note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        body.addWidget(self.note)
        actions = QGridLayout()
        actions.setSpacing(5)
        self.inspect_btn = button("Details", "log", self.inspect)
        self.cancel_btn = button("Cancel task", "close", lambda: self.queue.cancel(self.current()))
        self.restore_btn = button(
            "Load copy", "folder", self.restore, tip="Open a new workflow from this snapshot"
        )
        self.retry_btn = button(
            "Run again",
            "retry",
            lambda: self.restore(True),
            tip="Run a new copy with current settings. For chat, retry in Chat.",
        )
        for index, control in enumerate(
            (self.inspect_btn, self.cancel_btn, self.restore_btn, self.retry_btn)
        ):
            actions.addWidget(control, index // 2, index % 2)
        body.addLayout(actions)
        self.timer = QTimer(self)
        self.timer.setInterval(350)
        self.timer.timeout.connect(self.tick)
        self.queue.changed.connect(self.refresh)
        self.hide()

    def current(self):
        item = self.table.currentItem()
        return item.job if item else None

    def table_focus(self):
        if self.current():
            self.table.setFocus()

    def pictures(self):
        job = self.current()
        if job and job.images:
            self.owner.show_gallery()
            self.owner.gallery_tab.show_task(job.number)

    def change_filter(self):
        self.stack.setCurrentWidget(self.table)
        self.refresh()

    def refresh(self):
        if not self.isVisible():
            return
        selected = self.current()
        inspecting = self.stack.currentWidget() == self.details
        self.table.blockSignals(True)
        self.table.clear()
        running = sum(bool(job.worker) for job in self.queue.active)
        queued = len(self.queue.active) - running
        paused = self.queue.paused
        self.summary.setText(
            f"{running} running    ·    {queued} waiting" + ("    ·    Paused" if paused else "")
        )
        self.pause_btn.setText("  Resume" if paused else "  Pause")
        self.pause_btn.setIcon(icon("play", ACCENT) if paused else icon("pause"))
        self.clear_btn.setEnabled(bool(self.queue.records))
        mode = self.filter.currentIndex()
        query = self.search.text().casefold().strip()
        for job in self.queue.active + self.queue.records:
            if (
                (mode == 1 and job.terminal)
                or (mode == 2 and not job.terminal)
                or (mode == 3 and job.state != "Failed")
            ):
                continue
            if query.startswith("#") and query[1:].isdigit():
                if query != f"#{job.number}":
                    continue
            elif (
                query
                not in f"#{job.number} {job.name} {job.mode} {job.state} {job.date}".casefold()
            ):
                continue
            symbol, tint = STATE_STYLE[job.state]
            title = " ".join(job.name.splitlines())
            item = QTreeWidgetItem(
                [f"#{job.number}  {title}\n{job.mode}  ·  {job.date[11:16]}", ""]
            )
            item.job = job
            item.setToolTip(0, f"{title}\n{job.mode} · {job.date}")
            item.setIcon(0, icon(symbol, tint))
            item.setForeground(1, QColor(tint))
            item.setTextAlignment(1, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight)
            self.set_elapsed(item)
            self.table.addTopLevelItem(item)
            if job is selected:
                self.table.setCurrentItem(item)
        if not self.current() and self.table.topLevelItemCount():
            self.table.setCurrentItem(self.table.topLevelItem(0))
        self.table.blockSignals(False)
        self.empty.setText(
            "No tasks in this view."
            if mode or query
            else "Run a workflow or send a chat message to see it here."
        )
        if not self.current():
            self.stack.setCurrentWidget(self.empty)
        elif inspecting and selected is self.current():
            self.show_details()
        else:
            self.stack.setCurrentWidget(self.table)
        if self.stack.currentWidget() != self.details:
            self.details.clear()
        self.update_selection()
        if running:
            self.timer.start()
        else:
            self.timer.stop()

    def set_elapsed(self, item):
        job = item.job
        elapsed = f"{job.duration:.1f} s" if job.worker else f"{job.duration:.2f} s"
        item.setText(1, f"{job.state}\n" + ("—" if job.state == "Queued" else elapsed))

    def tick(self):
        for index in range(self.table.topLevelItemCount()):
            item = self.table.topLevelItem(index)
            if item.job.worker:
                self.set_elapsed(item)
        self.update_selection()
        if self.current() and self.current().worker and self.stack.currentWidget() == self.details:
            old = self.details.verticalScrollBar().value()
            self.show_details()
            self.details.verticalScrollBar().setValue(old)

    def update_selection(self):
        job = self.current()
        details = self.stack.currentWidget() == self.details
        self.inspect_btn.setText("  Back" if details else "  Details")
        self.inspect_btn.setIcon(icon("prev" if details else "log"))
        self.inspect_btn.setEnabled(bool(job))
        waiting = [j for j in self.queue.active if not j.worker]
        self.promote_btn.setEnabled(job in waiting[1:])
        self.pictures_btn.setEnabled(bool(job and job.images))
        self.meter.setVisible(bool(job and job.total))
        if job and job.total:
            done = job.total if job.state == "Completed" else max(0, job.step - 1)
            self.meter.setRange(0, job.total)
            self.meter.setValue(done)
            if job in waiting:
                title = f"Waiting  ·  {waiting.index(job) + 1} of {len(waiting)}"
            elif job.state == "Completed":
                title = f"{job.total} nodes completed"
            else:
                title = f"{job.step}/{job.total}  ·  {job.stage or job.state}"
            if job.images:
                title += f"   ·   {job.images} img"
            self.meter.setFormat(
                self.meter.fontMetrics().elidedText(
                    title, Qt.TextElideMode.ElideRight, self.width() - 44
                )
            )
            self.meter.setToolTip(title)
        note = job.note if job else "History keeps summaries, not credentials or prompts."
        self.note.setText(note[:130])
        self.note.setToolTip(note)
        available = bool(job and job.terminal and job.snapshot)
        self.restore_btn.setEnabled(available)
        chat_related = available and any(
            n["kind"] in (*CHAT_SOURCES, "return") for n in job.snapshot["nodes"]
        )
        self.retry_btn.setEnabled(available and not chat_related)
        self.cancel_btn.setEnabled(bool(job and job.state in ("Queued", "Running")))

    def show_details(self):
        job = self.current()
        self.details.setPlainText(f"#{job.number}   {job.name}\n{job.state}\n\n" + job.inspect())
        self.stack.setCurrentWidget(self.details)

    def inspect(self):
        if not self.current():
            return
        if self.stack.currentWidget() == self.details:
            self.stack.setCurrentWidget(self.table)
            self.details.clear()
        else:
            self.show_details()
        self.update_selection()

    def restore(self, run=False):
        job = self.current()
        if job and job.snapshot and self.owner.restore_run(job, run):
            self.owner.show_tasks(False)
            self.owner.view.fit()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def hideEvent(self, event):
        self.timer.stop()
        self.table.clear()
        self.details.clear()
        self.stack.setCurrentWidget(self.table)
        super().hideEvent(event)
