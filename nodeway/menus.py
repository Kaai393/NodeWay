"""Editor commands used by the canvas and node-header wheels."""

from . import dialogs
from .model import IMAGE_KINDS, node_by_id, uid
from .radial import Choice, node_groups
from .visuals import ACCENT, COLORS


class CanvasMenus:
    def selection_choices(self):
        chosen = [n for n in self.doc["nodes"] if n["id"] in self.view.marked]
        groups = {n["group"]["id"] for n in chosen if "group" in n}
        single = len(groups) == 1 and all("group" in n for n in chosen)
        return (
            Choice(
                "Rename group…" if single else "Group nodes…",
                "group",
                self.make_group if len(chosen) > 1 or single else None,
                tip="Ctrl-click node headers to select two or more nodes",
            ),
            Choice("Ungroup", "ungroup", (lambda: self.assign_group(None)) if groups else None),
            Choice(
                "Clear selection", "close", (lambda: self.view.select(None)) if chosen else None
            ),
            Choice("Select all", "graph", self.view.select_all if self.doc["nodes"] else None),
            Choice(
                "Reset size",
                "fit",
                self.reset_sizes if chosen else None,
                tip="Restore automatic sizes for the selection",
            ),
        )

    def reset_sizes(self):
        nodes = []
        for node in self.doc["nodes"]:
            if node["id"] in self.view.marked:
                node = {
                    key: value
                    for key, value in node.items()
                    if key not in ("nodeWidth", "nodeHeight")
                }
            nodes.append(node)
        self.apply({**self.doc, "nodes": nodes})
        self.notify("Restored automatic sizes")

    def make_group(self):
        chosen = [n for n in self.doc["nodes"] if n["id"] in self.view.marked]
        if not chosen:
            return
        old = chosen[0].get("group")
        same = old and all(n.get("group") == old for n in chosen)
        if len(chosen) < 2 and not same:
            return
        name = dialogs.ask(
            self,
            "Rename group" if same else "Group nodes",
            old["name"] if same else "Node group",
            "Label",
            48,
            "Drag any member to move the entire group. Wires are unchanged.",
        )
        if name:
            self.assign_group({"id": old["id"] if same else uid(), "name": name})

    def assign_group(self, group):
        nodes = []
        for n in self.doc["nodes"]:
            if n["id"] in self.view.marked:
                n = n.copy()
                if group:
                    n["group"] = group
                else:
                    n.pop("group", None)
            nodes.append(n)
        self.apply({**self.doc, "nodes": nodes})
        if not group:
            self.view.select(None)
        self.notify("Group saved in working copy" if group else "Nodes ungrouped")

    def add_menu(self, point, scene_pos):
        def add(kind):
            self.add_node(kind, scene_pos)

        groups = node_groups(add)
        if scene_pos is None:
            self.wheel.open_at(point, "Nodes", groups)
            return
        self.wheel.open_at(
            point,
            "Canvas",
            (
                Choice("Nodes", "graph", groups),
                Choice("Text Input", "text", lambda: add("text"), COLORS["text"]),
                Choice("Image Input", "image", lambda: add("image"), COLORS["image"]),
                Choice(
                    "Find node",
                    "search",
                    self.focus_palette,
                    "#aad0ff",
                    "Search the palette (Ctrl+K)",
                ),
                Choice("Run workflow", "play", self.run if self.doc["nodes"] else None),
                Choice("Undo", "undo", self.undo if self.undo_stack else None, "#b1cafb"),
                Choice("Fit canvas", "fit", self.view.fit, "#94dbce"),
                Choice("Selection", "group", self.selection_choices(), "#bf9dfa"),
            ),
        )

    def node_menu(self, key, point):
        node = node_by_id(self.doc, key)
        if not node:
            return
        if key not in self.view.marked:
            self.view.select(key)
        self.view.selected = key
        collapsed = node.get("collapsed", False)
        lite = node["lite"]

        def inspect():
            if node["kind"] in IMAGE_KINDS:
                self.preview_image(key)
            elif key in self.results:
                text = "\n\n".join(f"{port}: {value}" for port, value in self.results[key].items())
                dialogs.show_text(self, node["label"], text)

        self.wheel.open_at(
            point,
            "Node",
            (
                Choice("Edit label…", "edit", lambda: self.rename_node(key)),
                Choice("Duplicate", "copy", lambda: self.duplicate_node(key), "#a6ccff"),
                Choice(
                    "Hide from Lite" if lite else "Show in Lite",
                    "lite",
                    lambda: self.patch(key, {"lite": not lite}),
                    "#70dbc3",
                    "Available in Lite Mode",
                ),
                Choice(
                    "Inspect result",
                    "display",
                    inspect if key in self.results else None,
                    COLORS["display"],
                ),
                Choice("Delete node", "delete", lambda: self.delete_node(key), "#ff9595"),
                Choice(
                    "Expand" if collapsed else "Collapse",
                    "down" if collapsed else "up",
                    lambda: self.patch(key, {"collapsed": not collapsed}),
                    "#e7e7e7",
                ),
                Choice("Selection", "group", self.selection_choices(), "#bf9dfa"),
                Choice("Nodes", "graph", node_groups(self.add_node), ACCENT),
            ),
        )
