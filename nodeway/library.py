"""The portable library tree. Paths stay out of workflow JSON and chat IDs."""

from __future__ import annotations

import logging

from PyQt6.QtCore import QMimeData, QSize, Qt
from PyQt6.QtGui import QColor, QDrag
from PyQt6.QtWidgets import QComboBox, QMenu, QMessageBox, QTreeWidget, QTreeWidgetItem

from . import dialogs
from .examples import EXAMPLES
from .model import WorkflowError, uid
from .storage import LIBRARIES
from .visuals import ACCENT, COLORS, icon

log = logging.getLogger(__name__)
ID_ROLE = Qt.ItemDataRole.UserRole
FOLDER_ROLE = ID_ROLE.value + 1
EXAMPLE_ROLE = ID_ROLE.value + 2
DRAG_TYPE = "application/x-nodeway-library-entry"


def display_path(path):
    base, *parts = path.split("/")
    return "  /  ".join([base.title(), *parts])


def folder_combo(folders, selected):
    picker = QComboBox()
    picker.setMinimumContentsLength(24)
    picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    for path in folders:
        picker.addItem(icon("folder", "#bfb1ff"), display_path(path), path)
    picker.setCurrentIndex(max(0, picker.findData(selected)))
    return picker


class LibraryTree(QTreeWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.store = owner.store
        self.setObjectName("library")
        self.setHeaderHidden(True)
        self.setIndentation(14)
        self.setIconSize(QSize(16, 16))
        self.setMinimumHeight(104)
        self.setUniformRowHeights(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setExpandsOnDoubleClick(False)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setAutoScroll(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.menu)
        self.itemClicked.connect(owner.select_library)
        self.itemExpanded.connect(lambda item: self.expanded_change(item, True))
        self.itemCollapsed.connect(lambda item: self.expanded_change(item, False))
        self.open_paths = {"workflows", "examples"}
        self.by_key = {}
        self.by_path = {}
        self.past, self.future = [], []
        self.query = ""

    def expanded_change(self, item, state):
        path = item.data(0, FOLDER_ROLE)
        if item.data(0, EXAMPLE_ROLE) == "examples":
            path = "examples"
        if not self.query and path:
            (self.open_paths.add if state else self.open_paths.discard)(path)

    def selection_folder(self, preset=False):
        root = "presets" if preset else "workflows"
        item = self.currentItem()
        folder = item.data(0, FOLDER_ROLE) if item else None
        if folder and folder.split("/")[0] == root:
            return folder
        return root

    def locations(self, preset):
        root = LIBRARIES[int(preset)]
        return sorted((p for p in self.store.folders if p.split("/")[0] == root), key=str.casefold)

    def save_destination(self, title, initial, preset=False, parent=None):
        start = parent or self.selection_folder(preset)
        choices = self.locations(preset)
        if len(choices) == 1:
            name = dialogs.ask(self.owner, title, initial)
            return name, start
        form = dialogs.Form(self.owner, title)
        name = form.line("Name", initial)
        picker = folder_combo(choices, start)
        form.fields.addRow("Folder", picker)
        name.setFocus()
        if form.exec() and name.text().strip():
            return name.text().strip(), picker.currentData()
        return None, None

    def refresh(self, *, reveal=None, folder=None):
        """Search globally, showing ancestor folders. Preserve expansion across filters."""
        self.query = self.owner.search.text().strip().casefold()
        y = self.verticalScrollBar().value()
        active = self.owner.doc["id"]
        selected = reveal or active
        focus = folder or (
            self.store.folder_of(selected) if selected in self.store.library else None
        )
        if focus and not self.query:
            parts = focus.split("/")
            self.open_paths.update("/".join(parts[: i + 1]) for i in range(len(parts)))
        visible = set()
        rows = []
        for key, (doc, preset, _) in self.store.library.items():
            group = self.store.folder_of(key)
            if self.query in (group + "/" + doc["name"]).casefold():
                rows.append((doc["name"], group, key, preset))
                visible.add(group)
        for group in self.store.folders:
            if self.query in group.casefold():
                visible.add(group)
        for group in tuple(visible):
            while "/" in group:
                group = group.rsplit("/", 1)[0]
                visible.add(group)
        self.blockSignals(True)
        try:
            self.clear()
            self.by_key = {}
            self.by_path = {}
            for path in sorted(visible, key=lambda p: (p.startswith("presets"), p.casefold())):
                root = path in LIBRARIES
                parent = self if root else self.by_path[path.rsplit("/", 1)[0]]
                item = QTreeWidgetItem(parent, [path.title() if root else path.rsplit("/", 1)[1]])
                item.setData(0, FOLDER_ROLE, path)
                item.setIcon(0, icon("folder", "#ffc376" if not root else "#c6c6c6"))
                item.setToolTip(0, display_path(path) + "  ·  Right-click for folder actions")
                item.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
                self.by_path[path] = item
            for name, parent, key, preset in sorted(rows, key=lambda row: row[0].casefold()):
                item = QTreeWidgetItem(self.by_path[parent], [name])
                item.setData(0, ID_ROLE, key)
                item.setData(0, FOLDER_ROLE, parent)
                tint = ACCENT if key == active else "#bcbcbc"
                item.setIcon(0, icon("lite" if preset else "graph", tint))
                item.setToolTip(
                    0,
                    display_path(parent) + "  /  " + name + ("  ·  Open a copy" if preset else ""),
                )
                if key == active:
                    item.setForeground(0, QColor("#c8afff"))
                self.by_key[key] = item
            for path, item in self.by_path.items():
                item.setExpanded(bool(self.query) or path in self.open_paths)
            self.by_example = {}
            root = None
            for key, (title, glyph, hint) in EXAMPLES.items():
                if self.query not in f"examples/{title} {hint}".casefold():
                    continue
                if root is None:
                    root = QTreeWidgetItem(self, ["Examples"])
                    root.setIcon(0, icon("folder", ACCENT))
                    root.setData(0, EXAMPLE_ROLE, "examples")
                    root.setToolTip(0, "Built-in workflows · Each opens as a new copy")
                item = QTreeWidgetItem(root, [title])
                item.setIcon(0, icon(glyph, COLORS[glyph]))
                item.setToolTip(0, hint + "\nOpens an editable copy.")
                item.setData(0, EXAMPLE_ROLE, key)
                self.by_example[key] = item
            if root is not None:
                root.setExpanded(bool(self.query) or "examples" in self.open_paths)
            if not visible and not self.by_example:
                empty = QTreeWidgetItem(self, ["No matches"])
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
            item = self.by_path.get(folder) if folder else self.by_key.get(selected)
            if item:
                self.setCurrentItem(item)
                self.scrollToItem(item)
            elif not self.query:
                self.verticalScrollBar().setValue(y)
        finally:
            self.blockSignals(False)
        self.update_arrows()

    def first_match(self):
        if self.by_key:
            self.owner.select_library(next(iter(self.by_key.values())))
            self.setFocus()
        elif self.by_example:
            self.owner.select_library(next(iter(self.by_example.values())))
            self.setFocus()
        elif self.by_path:
            self.setCurrentItem(list(self.by_path.values())[-1])
            self.setFocus()

    def update_arrows(self):
        for stack, arrow in ((self.past, self.owner.back_btn), (self.future, self.owner.next_btn)):
            stack[:] = [k for k in stack[-100:] if k in self.store.library]
            arrow.setEnabled(bool(stack))

    def remember(self, key):
        if key in self.store.library:
            self.past.append(key)
        self.future.clear()

    def travel(self, forward=False):
        source, dest = (self.future, self.past) if forward else (self.past, self.future)
        if not source or not self.owner.can_leave():
            return
        current = self.owner.doc["id"]
        if current in self.store.library:
            dest.append(current)
        key = source.pop()
        self.owner.search.clear()
        self.owner.open_doc(self.store.library[key][0], remember=False)

    def reload(self):
        try:
            self.store.load()
            self.owner.notify("Library refreshed · working copy unchanged")
        except (OSError, ValueError, RuntimeError):
            log.exception("Library reload failed")
            self.owner.notify("Could not reload the library. Check Logs.", True)
        self.refresh()
        self.owner.update_chrome()

    def operation(self, fn):
        try:
            fn()
        except WorkflowError as exc:
            self.owner.notify(str(exc), True)
        except (OSError, RuntimeError):
            log.exception("Library operation failed")
            self.owner.notify("Cannot change the library. Check permissions and Logs.", True)
        finally:
            self.owner.update_chrome()

    def new_folder(self, parent=None):
        current = self.currentItem()
        parent = parent or (current.data(0, FOLDER_ROLE) if current else None) or "workflows"
        name = dialogs.ask(
            self.owner, "New folder", "", "Name", 80, "Inside " + display_path(parent)
        )
        if not name:
            return

        def create():
            target = self.store.create_folder(parent, name)
            self.owner.search.clear()
            self.refresh(folder=target)
            self.owner.notify("Created " + display_path(target))

        self.operation(create)

    def rename_item(self, key, path):
        if key:
            doc, preset, _ = self.store.library[key]
            current = key == self.owner.doc["id"]
            initial = self.owner.doc["name"] if current else doc["name"]
            name = dialogs.ask(
                self.owner, "Rename preset" if preset else "Rename workflow", initial
            )
            if name:
                self.store.write({**doc, "name": name}, preset)
                if current:
                    # Renaming a saved item must not commit unsaved graph edits.
                    self.owner.apply({**self.owner.doc, "name": name})
                self.refresh(reveal=key)
            return
        if not path or path in LIBRARIES:
            return
        name = dialogs.ask(self.owner, "Rename folder", path.rsplit("/", 1)[1])
        if name:
            target = self.store.rename_folder(path, name)
            self.open_paths = {
                target + p[len(path) :] if p == path or p.startswith(path + "/") else p
                for p in self.open_paths
            }
            self.owner.search.clear()
            self.refresh(folder=target)
            self.owner.notify("Renamed folder")

    def remove_item(self, key, path):
        if not key and (not path or path in LIBRARIES):
            return
        if key and self.owner.queue.chat_busy(key):
            raise WorkflowError("Wait for the pending chat reply or cancel it in Tasks first.")
        prompt = "Delete this saved file and its chat?" if key else "Remove this empty folder?"
        option = QMessageBox.StandardButton
        if (
            QMessageBox.question(
                self.owner, "Remove from library", prompt, option.Yes | option.No, option.No
            )
            != option.Yes
        ):
            return
        if key:
            self.store.remove(key)
            if key == self.owner.doc["id"]:
                self.owner.open_doc({**self.owner.doc, "id": uid()})
        else:
            self.store.remove_folder(path)
            self.open_paths.discard(path)
        self.refresh()
        self.owner.notify("Removed saved file" if key else "Removed folder")

    def move_item(self, key, target=None):
        doc, preset, _ = self.store.library[key]
        if not target:
            form = dialogs.Form(self.owner, "Move to folder", doc["name"])
            picker = folder_combo(self.locations(preset), self.store.folder_of(key))
            form.fields.addRow("Folder", picker)
            if not form.exec():
                return
            target = picker.currentData()
        self.store.move(key, target)
        self.owner.search.clear()
        self.refresh(reveal=key)
        self.owner.notify("Moved to " + display_path(target))

    def menu(self, point):
        item = self.itemAt(point)
        key = item.data(0, ID_ROLE) if item else None
        path = (item.data(0, FOLDER_ROLE) if item else None) or "workflows"
        menu = QMenu(self)
        actions = {}

        def action(text, fn):
            actions[menu.addAction(text)] = fn

        example = item.data(0, EXAMPLE_ROLE) if item else None
        if example:
            if example == "examples":
                action(
                    "Collapse" if item.isExpanded() else "Expand",
                    lambda: self.owner.select_library(item),
                )
            else:
                action("Open a copy", lambda: self.owner.open_template(example))
                action("Open in Lite", lambda: self.owner.open_template(example, lite=True))
        elif key:
            doc, preset, _ = self.store.library[key]
            action(
                "Open a copy" if preset else "Open workflow",
                lambda: self.owner.select_library(item),
            )
            action("Move to folder…", lambda: self.move_item(key))
            action("Rename…", lambda: self.rename_item(key, path))
            action("Export JSON…", lambda: self.owner.export_file(doc))
            menu.addSeparator()
            action(
                "Delete preset…" if preset else "Delete workflow…",
                lambda: self.remove_item(key, path),
            )
        else:
            if path.split("/")[0] == "workflows":
                action("New workflow here…", lambda: self.owner.new(path))
            action("New folder…", lambda: self.new_folder(path))
            if path not in LIBRARIES:
                action("Rename folder…", lambda: self.rename_item(None, path))
                action("Remove empty folder…", lambda: self.remove_item(None, path))
            menu.addSeparator()
            action("Expand all", self.expandAll)
            action("Collapse all", self.collapseAll)
            action("Refresh library   F5", self.reload)
        choice = menu.exec(self.viewport().mapToGlobal(point))
        if choice in actions:
            self.operation(actions[choice])
        menu.deleteLater()

    def startDrag(self, _actions):
        item = self.currentItem()
        key = item.data(0, ID_ROLE) if item else None
        if not key:
            return
        drag, data = QDrag(self), QMimeData()
        data.setData(DRAG_TYPE, key.encode("ascii"))
        drag.setMimeData(data)
        drag.setPixmap(item.icon(0).pixmap(20, 20))
        drag.exec(Qt.DropAction.MoveAction)
        drag.deleteLater()

    def _drop_target(self, event):
        if event.source() is not self or not event.mimeData().hasFormat(DRAG_TYPE):
            return None
        key = bytes(event.mimeData().data(DRAG_TYPE)).decode("ascii")
        item = self.itemAt(event.position().toPoint())
        path = item.data(0, FOLDER_ROLE) if item else None
        if not path or key not in self.store.library:
            return None
        current = self.store.folder_of(key)
        if current != path and current.split("/")[0] == path.split("/")[0]:
            return key, path
        return None

    def dragEnterEvent(self, event):
        if event.source() is self and event.mimeData().hasFormat(DRAG_TYPE):
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        target = self._drop_target(event)
        if target:
            self.setCurrentItem(self.by_path[target[1]])
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        target = self._drop_target(event)
        if target:
            self.operation(lambda: self.move_item(*target))
            event.acceptProposedAction()

    def keyPressEvent(self, event):
        item = self.currentItem()
        if event.key() == Qt.Key.Key_Escape:
            self.owner.search.clear()
            self.owner.view.setFocus()
        elif item and event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return):
            self.owner.select_library(item)
        elif item and event.key() in (Qt.Key.Key_F2, Qt.Key.Key_Delete):
            if item.data(0, EXAMPLE_ROLE):
                return
            key, path = item.data(0, ID_ROLE), item.data(0, FOLDER_ROLE)
            fn = self.rename_item if event.key() == Qt.Key.Key_F2 else self.remove_item
            self.operation(lambda: fn(key, path))
        else:
            super().keyPressEvent(event)
