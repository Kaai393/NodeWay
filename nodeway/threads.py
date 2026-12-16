"""Conversation index embedded beneath the workflow library while in Chat."""

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from .visuals import ACCENT, button, icon, label


class ThreadPanel(QFrame):
    def __init__(self, chat):
        super().__init__()
        self.chat = chat
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        divider = QFrame()
        divider.setFixedHeight(2)
        divider.setObjectName("divider")
        outer.addWidget(divider)
        row = QHBoxLayout()
        row.addWidget(label("Conversations", name="title"))
        row.addStretch()
        row.addWidget(button(symbol="plus", callback=self.create, tip="New conversation"))
        outer.addLayout(row)
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Find a conversation…")
        self.search.addAction(icon("search", "#aaa"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(self.refresh)
        self.search.returnPressed.connect(lambda: self.open(self.list.item(0)))
        outer.addWidget(self.search)
        self.list = QListWidget()
        self.list.setAccessibleName("Conversations in the current workflow")
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemClicked.connect(self.open)
        self.list.itemActivated.connect(self.open)
        outer.addWidget(self.list, 1)
        self.key = None
        self.hide()

    def create(self):
        self.search.clear()
        self.chat.new_thread()

    def open(self, item):
        if item and item.key != self.chat.thread_id:
            self.chat.change_thread("open", item.key)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        if self.isHidden():
            return
        chat = self.chat
        key = chat.app.doc["id"]
        if key != self.key:
            self.key = key
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
        query = self.search.text().strip().casefold()
        self.list.clear()
        for ident, (name, count) in reversed(chat.threads.items()):
            if query not in name.casefold():
                continue
            pending = chat.app.queue.chat_busy(key, ident)
            draft = ident != chat.thread_id and (key, ident) in chat.drafts
            symbol = "clock" if pending else ("edit" if draft else "chat")
            tint = ACCENT if pending or ident == chat.thread_id else "#bdbdbd"
            item = QListWidgetItem(icon(symbol, tint), f"{name}   ·   {count}")
            item.setToolTip(name + (" · Pending reply" if pending else " · Draft" if draft else ""))
            item.key = ident
            self.list.addItem(item)
            if ident == chat.thread_id:
                self.list.setCurrentItem(item)
