"""Inspect a dry run without exposing connection headers or serialized image data."""

from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPlainTextEdit, QTabWidget

from .widgets import Sheet, btn, copy_text, lbl, put


def request_text(requests):
    """Human-readable request bodies in the exact send order, including role boundaries."""
    sections = []
    for i, request in enumerate(requests, 1):
        body = request['body']
        title = body.get('model') or ', '.join(body.get('models', []))
        lines = [f'{i:02d}   {request["node"]}   /   {title}']
        messages = body.get('messages') or []
        if not messages:
            lines.extend(['PROMPT', body.get('prompt', '')])
            if body.get('suffix'):
                lines.extend(['SUFFIX', body['suffix']])
        for num, item in enumerate(messages, 1):
            text = item['content']
            if isinstance(text, list):
                text = '\n'.join(p['text'] if p['type'] == 'text' else p['image_url']['url'] for p in text)
            lines.append(f'{num:02d}   {item["role"].upper()}   ·   {len(text):,} characters\n{text}')
        sections.append('\n\n'.join(lines))
    return '\n\n──────────────────────────\n\n'.join(sections)


class ContextView(Sheet):
    def __init__(self, parent, title, path, count, result):
        super().__init__(parent, 'Context · ' + title, 'layers', 795, 728)
        self.form.setAlignment(Qt.AlignmentFlag(0))
        put(
            self.form,
            lbl(path, 'hint', True),
            lbl(
                f'{count} messages before history limits, including any draft. This preview makes no requests or writes. Images and future results use placeholders; unseeded draws can change.',
                'dim',
                True,
            ),
        )
        self.tabs = QTabWidget()
        self.pages = []
        if result.requests:
            self.add_page('Messages', request_text(result.requests))
            self.add_page('Request JSON', json.dumps(result.requests, ensure_ascii=False, indent=2))
        else:
            self.add_page('Local output', result.reply)
        if result.trace:
            self.add_page('Wildcard trace', '\n'.join(result.trace))
        put(self.form, (self.tabs, 1))
        self.actions('Close', '', [btn('Copy current view', 'copy', self.copy)])

    def add_page(self, caption, source):
        view = QPlainTextEdit()
        view.setReadOnly(True)
        view.setMinimumHeight(220)
        view.setPlainText(
            source[:260000]
            + ('\n\n[Display limited. Copy for the full text.]' if len(source) > 260000 else '')
        )
        self.pages.append(source)
        self.tabs.addTab(view, caption)

    def copy(self):
        copy_text(self.pages[self.tabs.currentIndex()])
