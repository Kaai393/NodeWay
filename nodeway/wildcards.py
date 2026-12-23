"""Wildcards banks: scan files, resolve references, lay out and rewrite banks.

A bank is the ``wildcards`` folder or one of its subfolders. Wildcard names are
relative paths without the ``.txt`` suffix, so ``__colors/warm__`` refers to
``colors/warm.txt`` inside the active bank. The bank text produced here is the
portable, line-oriented format used by the Read and Write Wildcards Bank nodes
and by the Wildcards Manager.
"""

from __future__ import annotations

import os
import re
import shutil
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .model import WorkflowError
from .storage import _check_part

BANK_LIMIT = 2_000
BANK_BYTES = 16 * 1024 * 1024
FILE_BYTES = 4 * 1024 * 1024
ENTRY_LIMIT = 100_000
NAME_LIMIT = 200
DEPTH_LIMIT = 8
BANK_HEADER = "# NodeWay wildcards bank"
FORMAT_LINE = "# format 1"
DIRECTIVE = re.compile(r"^##\s+(FILE|END FILE|DELETE FILE|DELETE FOLDER):?\s*(.*)$")
# Mirrors the Dynamic Prompts wildcard body: no whitespace or markup characters.
REFERENCE = re.compile(r"__(?=\S)([^{}#\\\s$()]+?)(?<=\S)__")


@dataclass
class Wildcard:
    """One .txt file: its relative name, its lines and its raw references."""

    name: str
    path: Path
    lines: list[str]
    refs: Counter = field(default_factory=Counter)
    broken: Counter = field(default_factory=Counter)

    @property
    def entries(self) -> int:
        return sum(1 for line in self.lines if line.strip())


@dataclass
class Graph:
    files: list[Wildcard]
    edges: dict[tuple[str, str], int]
    inbound: Counter
    outbound: Counter
    targets: dict[str, list[str]]
    broken: dict[str, Counter]


@dataclass
class BankPlan:
    """A parsed bank text, ready for validation and writing."""

    bank: str
    files: dict[str, list[str]]
    delete_files: list[str]
    delete_folders: list[str]


@dataclass
class Report:
    files: int = 0
    entries: int = 0
    deleted_files: int = 0
    deleted_folders: int = 0
    missing: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        parts = [f"Wrote {self.files} file(s) with {self.entries:,} entries."]
        if self.deleted_files or self.deleted_folders:
            parts.append(
                f"Deleted {self.deleted_files} file(s) and "
                f"{self.deleted_folders} folder(s)."
            )
        if self.missing:
            shown = ", ".join(self.missing[:8])
            more = "…" if len(self.missing) > 8 else ""
            parts.append(f"Already absent: {shown}{more}")
        return " ".join(parts)


def clean_bank(bank) -> str:
    """Validate a bank name: empty for the root, otherwise a relative folder."""
    if bank is None or bank == "":
        return ""
    if not isinstance(bank, str) or len(bank) > NAME_LIMIT:
        raise WorkflowError("Wildcard bank names are limited to 200 characters.")
    bank = bank.strip().replace("\\", "/").strip("/")
    if not bank:
        return ""
    parts = bank.split("/")
    for part in parts:
        if not part:
            raise WorkflowError("Wildcard bank names cannot contain empty path parts.")
        _check_part(part)
    return "/".join(parts)


def clean_name(name) -> str:
    """Validate a wildcard name and drop an optional .txt suffix."""
    if not isinstance(name, str) or len(name) > NAME_LIMIT:
        raise WorkflowError("Wildcard names are limited to 200 characters.")
    name = name.strip().replace("\\", "/").strip("/")
    if name.lower().endswith(".txt"):
        name = name[: -len(".txt")]
    name = name.strip("/")
    if not name:
        raise WorkflowError("A wildcard name cannot be empty.")
    for part in name.split("/"):
        if not part:
            raise WorkflowError("Wildcard names cannot contain empty path parts.")
        _check_part(part)
    return name


def bank_root(root: Path, bank: str = "") -> Path:
    """Return the real bank folder; never follow a link out of wildcards/."""
    root = Path(root).resolve()
    base = root / "wildcards"
    if base.is_symlink():
        raise WorkflowError("Keep the wildcards folder directly next to nw.py, not a link.")
    if not bank:
        return base
    bank = clean_bank(bank)
    path = base
    for part in bank.split("/"):
        path = path / part
        if path.is_symlink():
            raise WorkflowError("Wildcard banks cannot contain links.")
    return path


def list_banks(root: Path, limit: int = 100) -> list[str]:
    """The root bank and every subfolder that directly holds a .txt file."""
    base = Path(root).resolve() / "wildcards"
    banks = [""]
    if not base.is_dir() or base.is_symlink():
        return banks
    for path in sorted(base.rglob("*")):
        if len(banks) >= limit:
            break
        if not path.is_dir() or path.is_symlink():
            continue
        if path.resolve() != path:
            continue
        if any(child.suffix.lower() == ".txt" and child.is_file() for child in path.iterdir()):
            banks.append(path.relative_to(base).as_posix())
    return banks


def _read(path: Path) -> str:
    try:
        if path.stat().st_size > FILE_BYTES:
            return ""
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return ""


def scan_bank(root: Path, bank: str = "") -> list[Wildcard]:
    """Every wildcard in the bank, sorted by relative name."""
    base = bank_root(root, bank)
    files: list[Wildcard] = []
    if not base.is_dir():
        return files
    for path in sorted(base.rglob("*.txt")):
        if path.is_symlink() or not path.is_file() or path.resolve() != path:
            continue
        if len(files) >= BANK_LIMIT:
            raise WorkflowError(f"A bank may hold at most {BANK_LIMIT} wildcards.")
        text = _read(path)
        lines = text.splitlines()
        if len(lines) > ENTRY_LIMIT:
            raise WorkflowError(f"{path.name} exceeds {ENTRY_LIMIT:,} lines.")
        card = Wildcard(path.relative_to(base).with_suffix("").as_posix(), path, lines)
        for ref in REFERENCE.findall(text):
            card.refs[ref] += 1
        files.append(card)
    return files


def resolve(ref: str, files: list[Wildcard]) -> Wildcard | None:
    """Match a reference exactly, then as Dynamic Prompts' recursive fallback."""
    ref = ref.strip().replace("\\", "/").strip("/")
    if not ref or ".." in ref.split("/"):
        return None
    by_name = {card.name: card for card in files}
    if ref in by_name:
        return by_name[ref]
    if "/" in ref:
        matches = [card for card in files if card.name.endswith("/" + ref)]
    else:
        matches = [card for card in files if card.name.rsplit("/", 1)[-1] == ref]
    return matches[0] if len(matches) == 1 else None


def build_graph(files: list[Wildcard]) -> Graph:
    """Weight every reference and keep unresolved names for the UI to flag."""
    edges: dict[tuple[str, str], int] = {}
    inbound: Counter = Counter()
    outbound: Counter = Counter()
    targets: dict[str, list[str]] = {card.name: [] for card in files}
    broken: dict[str, Counter] = {}
    for card in files:
        for ref, count in card.refs.items():
            target = resolve(ref, files)
            if target is None:
                broken.setdefault(card.name, Counter())[ref] += count
                continue
            if target.name == card.name:
                continue
            key = (card.name, target.name)
            edges[key] = edges.get(key, 0) + count
            inbound[target.name] += count
            outbound[card.name] += count
            targets[card.name].append(target.name)
    return Graph(files, edges, inbound, outbound, targets, broken)


def columns(graph: Graph) -> list[list[str]]:
    """Left-to-right layers: composite wildcards first, inner leaves last.

    Depth is the longest chain of outgoing references. A wildcard that refers to
    others is therefore left of them, and a leaf that refers to nothing sits in
    the rightmost column. Within a column, the most connected files come first.
    """
    depth: dict[str, int] = {}

    def measure(name: str, seen: set[str]) -> int:
        if name in depth:
            return depth[name]
        if name in seen:
            return 0
        seen.add(name)
        value = 0
        for target in sorted(set(graph.targets.get(name, ()))):
            value = max(value, measure(target, seen) + 1)
        seen.discard(name)
        depth[name] = value
        return value

    for card in graph.files:
        measure(card.name, set())
    deepest = max(depth.values(), default=0)
    groups: dict[int, list[str]] = {}
    for name, value in depth.items():
        groups.setdefault(deepest - value, []).append(name)
    result = []
    for column in range(deepest + 1):
        names = groups.get(column, [])
        names.sort(
            key=lambda name: (
                -(graph.inbound[name] + graph.outbound[name]),
                name,
            )
        )
        result.append(names)
    return result


def escape_line(line: str) -> str:
    """Escape content lines that would otherwise look like a directive."""
    return "\\" + line if line.startswith(("\\", "#")) else line


def unescape_line(line: str) -> str:
    return line[1:] if line.startswith("\\") else line


def serialize_files(files: list[Wildcard], bank: str = "") -> str:
    header = clean_bank(bank) or "wildcards"
    lines = [
        f"{BANK_HEADER}: {header}",
        FORMAT_LINE,
        "# One entry per line. A leading backslash escapes a line; remove it when reading.",
        "# ## FILE: name starts a file and ## END FILE closes it.",
        "# ## DELETE FILE: name and ## DELETE FOLDER: name remove obsolete items.",
    ]
    for card in files:
        lines.append("")
        lines.append(f"## FILE: {card.name}")
        lines.extend(escape_line(line) for line in card.lines)
        lines.append("## END FILE")
    return "\n".join(lines) + "\n"


def bank_text(root: Path, bank: str = "") -> tuple[str, list[Wildcard]]:
    files = scan_bank(root, bank)
    return serialize_files(files, bank), files


def parse_bank(text: str, bank: str = "") -> BankPlan:
    """Parse the bank text strictly; every path is checked before writing."""
    if not isinstance(text, str) or not text.strip():
        raise WorkflowError("Connect a nonempty wildcards bank text.")
    if len(text) > BANK_BYTES:
        raise WorkflowError("The wildcards bank text exceeds 16 MiB.")
    lines = text.splitlines()
    if len(lines) > 1_000_000:
        raise WorkflowError("The wildcards bank text has too many lines.")
    expected = clean_bank(bank) or "wildcards"
    header = None
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(BANK_HEADER):
            header = stripped[len(BANK_HEADER) :].lstrip(": ").strip()
            break
        if stripped.startswith("## "):
            break
    if header is not None and header != expected:
        raise WorkflowError(
            f"This text is for bank '{header}', but this node writes '{expected}'."
        )

    files: dict[str, list[str]] = {}
    deletes: list[str] = []
    folders: list[str] = []
    current: str | None = None
    content: list[str] = []

    def close():
        nonlocal current, content
        if current is None:
            return
        if current in files:
            raise WorkflowError(f"Wildcard '{current}' appears twice in the bank text.")
        files[current] = content
        current, content = None, []

    for raw in lines:
        match = DIRECTIVE.match(raw)
        if match:
            kind, argument = match.group(1), match.group(2).strip()
            if kind == "FILE":
                if current is not None:
                    raise WorkflowError(f"Missing ## END FILE for '{current}'.")
                current = clean_name(argument)
                content = []
            elif kind == "END FILE":
                if current is None:
                    raise WorkflowError("## END FILE has no matching ## FILE.")
                close()
            elif kind == "DELETE FILE":
                if current is not None:
                    raise WorkflowError(f"Missing ## END FILE for '{current}'.")
                name = clean_name(argument)
                if name not in deletes:
                    deletes.append(name)
            else:
                if current is not None:
                    raise WorkflowError(f"Missing ## END FILE for '{current}'.")
                name = clean_name(argument).strip("/")
                if name and name not in folders:
                    folders.append(name)
            continue
        if raw.startswith("## "):
            raise WorkflowError(f"Unknown bank directive: {raw[:80]}")
        if current is not None:
            content.append(unescape_line(raw))
    if current is not None:
        raise WorkflowError(f"Missing ## END FILE for '{current}'.")

    if not files and not deletes and not folders:
        raise WorkflowError("The bank text contains no files or deletions.")
    if len(files) > BANK_LIMIT:
        raise WorkflowError(f"A bank may hold at most {BANK_LIMIT} wildcards.")
    folded: dict[str, str] = {}
    for name, rows in files.items():
        if name.casefold() in folded:
            raise WorkflowError(
                f"'{name}' and '{folded[name.casefold()]}' differ only by case."
            )
        folded[name.casefold()] = name
        if len(rows) > ENTRY_LIMIT:
            raise WorkflowError(f"Wildcard '{name}' exceeds {ENTRY_LIMIT:,} lines.")
    for name in deletes:
        if name in files:
            raise WorkflowError(f"'{name}' is both written and marked for deletion.")
    for folder in folders:
        for name in files:
            if name == folder or name.startswith(folder + "/"):
                raise WorkflowError(
                    f"'{name}' is written inside folder '{folder}', which is marked for deletion."
                )
    return BankPlan(expected, files, deletes, folders)


def _target(base: Path, name: str, ext: bool = True) -> Path:
    """File targets gain a .txt suffix; folder targets keep the plain name."""
    path = base.joinpath(*name.split("/"))
    if ext and path.suffix != ".txt":
        return path.with_suffix(path.suffix + ".txt")
    return path


def _check_target(base: Path, path: Path, name: str):
    if path == base:
        raise WorkflowError("A wildcard name cannot be the bank folder itself.")
    current = base
    for part in name.split("/"):
        current = current / part
        if current.is_symlink():
            raise WorkflowError(f"Cannot write '{name}' through a link.")
    try:
        path.resolve().relative_to(base.resolve())
    except ValueError:
        raise WorkflowError(f"Wildcard '{name}' escapes the bank folder.") from None


def check_plan(root: Path, bank: str, plan: BankPlan, allow_delete: bool = True):
    """Validate every path before the first byte is written."""
    base = bank_root(root, bank)
    if not allow_delete and (plan.delete_files or plan.delete_folders):
        raise WorkflowError(
            "This bank text marks files or folders for deletion, but Allow deletions is off."
        )
    for name in plan.delete_files:
        if name in plan.files:
            raise WorkflowError(f"'{name}' is both written and marked for deletion.")
        if any(name.startswith(folder + "/") for folder in plan.delete_folders):
            raise WorkflowError("A deleted file is inside a folder marked for deletion.")
    for name in plan.files:
        # Name the matching folder outside the generator: the loop variable of
        # an any(...) comprehension is not visible to the raising expression.
        hit = next(
            (folder for folder in plan.delete_folders if name == folder or name.startswith(folder + "/")),
            None,
        )
        if hit:
            raise WorkflowError(
                f"'{name}' is written inside folder '{hit}', which is marked for deletion."
            )
        _check_target(base, _target(base, name), name)
    for name in plan.delete_files:
        _check_target(base, _target(base, name), name)
    for name in plan.delete_folders:
        _check_target(base, _target(base, name, ext=False), name)
        if any(
            other != name and other.startswith(name + "/") for other in plan.delete_folders
        ):
            raise WorkflowError(f"Folder '{name}' contains another folder marked for deletion.")
    return base


def apply_bank(root: Path, bank: str, plan: BankPlan, allow_delete: bool = True) -> Report:
    """Write every file, then apply deletions; nothing is written before checks."""
    base = check_plan(root, bank, plan, allow_delete)
    report = Report()
    base.mkdir(parents=True, exist_ok=True)
    staged = []
    try:
        for name, rows in plan.files.items():
            target = _target(base, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            data = ("\n".join(rows) + "\n" if rows else "").encode("utf-8")
            fd, temporary = tempfile.mkstemp(dir=target.parent, prefix=".nw-wildcard-")
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            staged.append((name, Path(temporary), target))
        for _name, temporary, target in staged:
            os.replace(temporary, target)
    finally:
        for _name, temporary, _target_path in staged:
            temporary.unlink(missing_ok=True)
    report.files = len(staged)
    report.entries = sum(len(rows) for rows in plan.files.values())
    for name in plan.delete_files:
        target = _target(base, name)
        if target.is_symlink() or target.is_file():
            target.unlink()
            report.deleted_files += 1
        elif target.exists():
            raise WorkflowError(f"'{name}' is a folder; mark it with ## DELETE FOLDER.")
        else:
            report.missing.append(name)
    for name in sorted(plan.delete_folders, key=lambda value: value.count("/"), reverse=True):
        target = _target(base, name, ext=False)
        if target.is_symlink():
            target.unlink()
            report.deleted_folders += 1
        elif target.is_dir():
            shutil.rmtree(target)
            report.deleted_folders += 1
        elif target.exists():
            raise WorkflowError(f"'{name}' is a file; mark it with ## DELETE FILE.")
        else:
            report.missing.append(name)
    return report


def report_text(report: Report) -> str:
    return report.text


def segments(line: str) -> list[tuple[str, str]]:
    """Split a line into plain, randomization and wildcard-link fragments."""
    result: list[tuple[str, str]] = []
    buffer: list[str] = []
    index, size = 0, len(line)
    while index < size:
        if line.startswith("__", index):
            match = REFERENCE.match(line, index)
            if match:
                if buffer:
                    result.append(("".join(buffer), "text"))
                    buffer = []
                result.append((match.group(0), "ref"))
                index = match.end()
                continue
        if line[index] == "{":
            depth, cursor = 0, index
            while cursor < size:
                if line[cursor] == "{":
                    depth += 1
                elif line[cursor] == "}":
                    depth -= 1
                    if depth == 0:
                        cursor += 1
                        break
                cursor += 1
            if depth == 0 and cursor > index:
                if buffer:
                    result.append(("".join(buffer), "text"))
                    buffer = []
                result.append((line[index:cursor], "choice"))
                index = cursor
                continue
        buffer.append(line[index])
        index += 1
    if buffer:
        result.append(("".join(buffer), "text"))
    return result or [("", "text")]
