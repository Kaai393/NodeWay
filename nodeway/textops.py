"""Local text operations for the offline text tools.

These run entirely on this desktop; no network access and no model deployment.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import math
import random
import re
from urllib.parse import quote, unquote

from .model import WorkflowError

# Bound the join so a pattern cannot build an unbounded result list in memory.
MAX_MATCHES = 100_000
# The offline tools never return more text than the workflow editor accepts.
LIMIT = 2_000_000
WORDS_PER_MINUTE = 200
SENTENCE_SPLIT = re.compile(r"(?<=[.!?。！？])\s+")
PARAGRAPH_SPLIT = re.compile(r"\n[ \t]*\n")
WORD_SPAN = re.compile(r"\S+")
SPACE_SPAN = re.compile(r"[ \t]+")
# A word for counting: letters and digits, never an underscore, with optional
# inner apostrophes so don't and O'Brien stay one word.
COUNTED_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
# Natural ordering compares digit runs as numbers: page2 sorts before page10.
DIGIT_SPAN = re.compile(r"(\d+)")
# Fill Template placeholders: exactly {a}, {b}, {c} or {d}.
TEMPLATE_FIELD = re.compile(r"\{([abcd])\}")
# Escape Text rewrites, character by character, so nothing is escaped twice.
XML_ENTITIES = {"&": "&amp;", "<": "&lt;", ">": "&gt;"}
XML_QUOTED = {**XML_ENTITIES, '"': "&quot;", "'": "&apos;"}
JSON_ESCAPES = {
    '"': '\\"',
    "\\": "\\\\",
    "\n": "\\n",
    "\r": "\\r",
    "\t": "\\t",
    "\b": "\\b",
    "\f": "\\f",
}
# Sentence case resumes after these marks; spaces and quotes only delay it.
SENTENCE_ENDS = ".!?\n。！？"
QUOTE_MARKS = "\"'([{“”‘’"
# A curly apostrophe joins a word exactly like the straight one.
APOSTROPHES = "'’"
# A valid percent escape is % followed by two hexadecimal digits. Decode runs
# stop before touching anything else, so "50% off" is an error, not data loss.
PERCENT_ESCAPE = re.compile(r"%([0-9A-Fa-f]{2})")
PERCENT_STRAY = re.compile(r"%(?![0-9A-Fa-f]{2})")
# quote() leaves exactly these characters unescaped when safe is empty.
URL_UNRESERVED = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-~")


def search_pattern(node: dict):
    """Compile the node's pattern. Literal mode escapes the search text."""
    pattern = node.get("pattern", "")
    if not pattern.strip("\0") or "\0" in pattern:
        raise WorkflowError("Enter a search pattern in the node settings.")
    flags = re.IGNORECASE if node.get("ignoreCase") else 0
    if node.get("multiline"):
        # Let ^ and $ match at every line start and end, not only the whole text.
        flags |= re.MULTILINE
    if not node.get("isRegex"):
        pattern = re.escape(pattern)
    try:
        return re.compile(pattern, flags)
    except re.error:
        raise WorkflowError("The regular expression does not compile. Check the syntax.") from None


def replace_text(text: str, node: dict) -> dict[str, str]:
    """Every occurrence becomes the replacement. Literal mode escapes backslashes."""
    engine = search_pattern(node)
    template = node.get("replacement", "")
    if not node.get("isRegex"):
        # In literal mode a backslash is data, not a group reference.
        template = template.replace("\\", "\\\\")
    try:
        value, count = engine.subn(template, text)
    except re.error:
        raise WorkflowError(
            "Invalid replacement template. Check group references or escape a backslash."
        ) from None
    return {"text": value, "count": f"{count:,}"}


def extract_matches(text: str, node: dict) -> dict[str, str]:
    """Collect every match, joined by the node's separator. Capture groups optional."""
    engine = search_pattern(node)
    group = node.get("capture", 0)
    if group and not node.get("isRegex"):
        raise WorkflowError("Capture groups require a regular expression pattern.")
    values: list[str] = []
    try:
        for match in engine.finditer(text):
            if match.end() == match.start():
                # Zero-width matches are positions, not content: skip them.
                continue
            try:
                value = match.group(group)
            except IndexError:
                raise WorkflowError(f"The pattern has no capture group {group}.") from None
            if value is None:
                # An optional group that did not take part is a position, not
                # content: it joins nothing, exactly like a zero-width match.
                continue
            values.append(value)
            if len(values) >= MAX_MATCHES:
                raise WorkflowError("Too many matches. Make the pattern more specific.")
    except re.error:
        raise WorkflowError("The regular expression failed while matching.") from None
    return {"text": node.get("separator", "\n").join(values), "count": f"{len(values):,}"}


def sort_lines(text: str, node: dict) -> dict[str, str]:
    """Sort whole lines. Unique keeps the first copy of each line before sorting."""
    lines = text.splitlines()
    fold = node.get("ignoreCase")
    if node.get("unique"):
        seen = set()
        distinct = []
        key = str.casefold if fold else str
        for line in lines:
            token = key(line)
            if token not in seen:
                seen.add(token)
                distinct.append(line)
        lines = distinct

    def natural(line: str):
        # Tagged pairs keep digits and letters comparable: (1, int) vs (0, str).
        return tuple(
            (1, int(part)) if part.isdigit() else (0, part.casefold() if fold else part)
            for part in DIGIT_SPAN.split(line)
        )

    order = node.get("order", "az")
    if order in ("short", "long"):
        # Length order: the shorter or the longer lines come first, and
        # equally long lines fall back to spelling order in either direction.
        first = (lambda line: -len(line)) if order == "long" else len
        tiebreak = natural if node.get("natural") else (str.casefold if fold else str)
        lines.sort(key=lambda line: (first(line), tiebreak(line)))
    elif node.get("natural"):
        lines.sort(key=natural, reverse=order == "za")
    else:
        lines.sort(
            key=str.casefold if fold else None,
            reverse=order == "za",
        )
    tail = "\n" if text.endswith(("\n", "\r\n")) else ""
    return {"text": "\n".join(lines) + tail}


def truncate_text(text: str, node: dict) -> dict[str, str]:
    """Keep a prefix of the text: whole words or exact characters, plus a marker.

    Word mode keeps the original spacing of the surviving prefix, so paragraph
    breaks and indentation survive the cut instead of being collapsed.
    """
    limit = node.get("limit", 240)
    marker = node.get("marker", "…")
    if node.get("by", "words") == "words":
        kept = 0
        end = 0
        for match in WORD_SPAN.finditer(text):
            kept += 1
            if kept > limit:
                break
            end = match.end()
        if kept <= limit:
            return {"text": text}
        head = text[:end]
    else:
        if len(text) <= limit:
            return {"text": text}
        head = text[:limit]
    return {"text": head + marker}


def normalize_text(text: str, node: dict) -> dict[str, str]:
    """Tidy whitespace and line endings without touching the words."""
    if node.get("endings", True):
        # Every classic line ending becomes a plain newline.
        text = text.replace("\r\n", "\n").replace("\r", "\n")
    if node.get("tabs"):
        text = text.replace("\t", " " * node.get("tabSize", 4))
    lines = text.split("\n")
    # A final newline is a terminator, not an empty line, so blank-line
    # passes never eat the last break of "a\nb\n".
    tail = ""
    if len(lines) > 1 and not lines[-1]:
        lines, tail = lines[:-1], "\n"
    if node.get("spaces"):
        # Repeated spaces and tabs become a single space; leading indentation
        # is removed so a cleaned list has no leftover half-indented lines.
        lines = [SPACE_SPAN.sub(" ", line.lstrip(" \t")) for line in lines]
    if node.get("trim", True):
        lines = [line.rstrip(" \t") for line in lines]
    mode = node.get("blanks", "collapse")
    if mode != "keep":
        kept = []
        for line in lines:
            if not line.strip():
                # Remove drops every blank line; collapse keeps at most one, and
                # never keeps blanks at the very start of the text.
                if mode == "remove" or not kept:
                    continue
                if kept[-1].strip():
                    kept.append("")
            else:
                kept.append(line)
        lines = kept
    text = "\n".join(lines) + tail
    if node.get("strip"):
        text = text.strip()
    if node.get("endNewline"):
        text = text.rstrip() + "\n" if text.rstrip() else ""
    return {"text": text}


def change_case(text: str, node: dict) -> dict[str, str]:
    """Re-letter the whole text without moving or losing a character."""
    mode = node.get("letterCase", "upper")
    if mode == "lower":
        return {"text": text.lower()}
    if mode == "upper":
        return {"text": text.upper()}
    if mode == "title":
        out = []
        previous = " "
        for ch in text:
            if ch.isalpha():
                # A word starts after anything but a letter, digit or apostrophe,
                # so "don't" and "don’t" keep their s and "well-known"
                # capitalizes both parts.
                head = not (previous.isalnum() or previous in APOSTROPHES)
                out.append(ch.upper() if head else ch.lower())
            else:
                out.append(ch)
            previous = ch
        return {"text": "".join(out)}
    # Sentence case: lowercase everything, then start a capital after a sentence
    # mark. Numbers do not open a new sentence, so 3.14 stays quiet.
    out = []
    head = True
    for ch in text.lower():
        if head and ch.isalpha():
            out.append(ch.upper())
            head = False
        elif ch in SENTENCE_ENDS:
            out.append(ch)
            head = True
        elif not ch.isspace() and ch not in QUOTE_MARKS:
            out.append(ch)
            head = False
        else:
            out.append(ch)
    return {"text": "".join(out)}


def shuffle_lines(text: str, node: dict) -> dict[str, str]:
    """Reorder lines at random. The same seed draws the same order."""
    lines = text.splitlines()
    if node.get("skipEmpty"):
        # Blank lines are spacing, not choices: leave them out of the draw.
        lines = [line for line in lines if line.strip()]
    if node.get("unique"):
        seen = set()
        distinct = []
        for line in lines:
            if line not in seen:
                seen.add(line)
                distinct.append(line)
        lines = distinct
    seed = node.get("seed", "")
    # A stable digest turns any short text seed into a reproducible draw.
    source = (
        int.from_bytes(hashlib.sha256(seed.encode("utf-8")).digest()[:8], "big")
        if seed
        else None
    )
    random.Random(source).shuffle(lines)
    pick = node.get("pick", 0)
    if pick:
        lines = lines[:pick]
    # A final newline terminates the last line; with every line dropped by
    # the skip or the pick there is nothing to terminate, so no lone newline.
    tail = "\n" if lines and text.endswith(("\n", "\r\n")) else ""
    return {"text": "\n".join(lines) + tail}


def text_stats(text: str) -> str:
    """A plain-text report a writer can read, wire to a prompt or copy."""
    words = len(text.split())
    sentences = sum(1 for part in SENTENCE_SPLIT.split(text) if part.strip())
    paragraphs = sum(1 for part in PARAGRAPH_SPLIT.split(text) if part.strip())
    minutes = words / WORDS_PER_MINUTE
    reading = "under a minute" if minutes < 1 else f"{round(minutes):,} min"
    # Distinct words fold case, so The and the count once.
    distinct = len({word.casefold() for word in text.split()})
    return (
        f"Characters: {len(text):,}\n"
        f"Without whitespace: {len(''.join(text.split())):,}\n"
        f"Words: {words:,}\n"
        f"Distinct words: {distinct:,}\n"
        f"Lines: {len(text.splitlines()):,}\n"
        f"Sentences: {sentences:,}\n"
        f"Paragraphs: {paragraphs:,}\n"
        f"Reading time: {reading}"
    )


def wrap_text(text: str, node: dict) -> dict[str, str]:
    """Fold lines to a column width without changing or losing a word.

    Lines already within the width pass through completely unchanged; only
    longer lines are re-wrapped, so ordinary spacing survives everywhere else.
    """
    width = node.get("wrapWidth", 80)
    break_words = node.get("breakWords", False)
    lines = text.splitlines()
    if node.get("reflow"):
        # Join consecutive nonblank lines into paragraphs before wrapping;
        # blank lines keep their place as paragraph breaks.
        merged, current = [], []
        for line in lines:
            if line.strip():
                current.append(line.strip())
            else:
                if current:
                    merged.append(" ".join(current))
                    current = []
                merged.append("")
        if current:
            merged.append(" ".join(current))
        lines = merged

    def wrap_line(line: str) -> list[str]:
        if len(line) <= width:
            return [line]
        if not line.strip():
            # A whitespace-only line is blank spacing with no words to fold:
            # it keeps its place unchanged instead of vanishing.
            return [line]
        rows, current = [], ""
        for word in line.split():
            # Without breaking, one overlong word simply stands on its own row.
            pieces = (
                [word[i : i + width] for i in range(0, len(word), width)]
                if break_words and len(word) > width
                else [word]
            )
            for piece in pieces:
                candidate = piece if not current else current + " " + piece
                if len(candidate) <= width or not current:
                    current = candidate
                else:
                    rows.append(current)
                    current = piece
        if current:
            rows.append(current)
        return rows

    out: list[str] = []
    for line in lines:
        out.extend(wrap_line(line))
    tail = "\n" if text.endswith(("\n", "\r\n")) else ""
    return {"text": "\n".join(out) + tail}


def number_lines(text: str, node: dict) -> dict[str, str]:
    """Prefix every line with its running number, original spelling intact."""
    lines = text.splitlines()
    if not lines:
        return {"text": ""}
    start = node.get("start", 1)
    separator = node.get("separator", ". ")
    # Right-aligned labels line the numbers up in a column; the width comes
    # from the highest number actually printed, not a fixed guess.
    width = len(str(start + len(lines) - 1)) if node.get("pad", True) else 0
    rows = [
        f"{(start + i):>{width}}{separator}{line}" if width else f"{start + i}{separator}{line}"
        for i, line in enumerate(lines)
    ]
    tail = "\n" if text.endswith(("\n", "\r\n")) else ""
    return {"text": "\n".join(rows) + tail}


def word_frequency(text: str, node: dict) -> dict[str, str]:
    """Count every word and rank the counts. The report is one word per line."""
    fold = str.casefold if node.get("ignoreCase") else str
    shortest = node.get("minLength", 1)
    counts: dict[str, int] = {}
    for match in COUNTED_WORD.finditer(text):
        token = match.group()
        if len(token) < shortest:
            continue
        token = fold(token)
        counts[token] = counts.get(token, 0) + 1
    if node.get("rank", "count") == "az":
        ranked = sorted(counts.items())
    else:
        # Most frequent first; equally frequent words fall back to A → Z.
        ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    top = node.get("top", 25)
    if top:
        ranked = ranked[:top]
    return {
        "text": "\n".join(f"{word}: {count:,}" for word, count in ranked),
        "count": f"{len(counts):,}",
    }


def compare_texts(a: str, b: str, node: dict) -> dict[str, str]:
    """A unified diff of two texts: what moved from A to B, line by line."""
    lines = list(
        difflib.unified_diff(
            a.splitlines(),
            b.splitlines(),
            fromfile="A",
            tofile="B",
            lineterm="",
            n=node.get("context", 1),
        )
    )
    # Header lines (--- A, +++ B) are labels; count only real additions and cuts.
    changes = sum(1 for line in lines if line[:1] in "+-" and not line.startswith(("+++", "---")))
    return {"text": "\n".join(lines), "count": f"{changes:,}"}


def fill_template(body: str, values: dict[str, str], node: dict) -> dict[str, str]:
    """Assemble text from a pattern: each {a}..{d} becomes its input's value.

    A placeholder is replaced with the connected value, again on every repeat.
    An unwired input becomes empty, or keeps its written form when the node
    asks for it. Braces that are not one of the four placeholders are data and
    never touched. Wired values are never rescanned, so a value containing
    {b} prints as written.
    """
    keep = node.get("keepUnused", False)

    def substitute(match):
        name = match.group(1)
        if name in values:
            return values[name]
        return match.group(0) if keep else ""

    return {"text": TEMPLATE_FIELD.sub(substitute, body)}


def slice_lines(text: str, node: dict) -> dict[str, str]:
    """Keep a head, a tail, the rest after a skip, or every Nth line."""
    lines = text.splitlines()
    if node.get("skipEmpty"):
        # Blank lines are spacing, not content: leave them out before slicing.
        lines = [line for line in lines if line.strip()]
    mode = node.get("mode", "first")
    number = node.get("sliceCount", 5)
    if mode == "last":
        # A slice bigger than the text keeps every line.
        kept = lines[-number:] if number else []
    elif mode == "skip":
        kept = lines[number:]
    elif mode == "every":
        # Step 0 or 1 keeps every line, like a passthrough.
        kept = lines[:: max(number, 1)]
    else:
        kept = lines[:number] if number else []
    # As in Shuffle Lines, a lone terminator never outlives every kept line.
    tail = "\n" if kept and text.endswith(("\n", "\r\n")) else ""
    return {"text": "\n".join(kept) + tail, "count": f"{len(kept):,}"}


def indent_lines(text: str, node: dict) -> dict[str, str]:
    """Add or remove leading spaces on every line, leaving blank lines alone.

    Indenting never adds trailing spaces, because a blank line stays exactly as
    written. Removal takes at most the requested spaces and never touches any
    other character, so a line with less indentation loses only what it has.
    """
    width = node.get("indentWidth", 4)
    rows = []
    for line in text.splitlines():
        if not line.strip():
            # Blank lines are spacing; they keep their place unchanged.
            rows.append(line)
        elif node.get("dedent", False):
            count = 0
            while count < width and count < len(line) and line[count] == " ":
                count += 1
            rows.append(line[count:])
        else:
            rows.append(" " * width + line)
    tail = "\n" if text.endswith(("\n", "\r\n")) else ""
    return {"text": "\n".join(rows) + tail}


def join_lines(text: str, node: dict) -> dict[str, str]:
    """Merge every line into one text with the chosen separator.

    The result is a single assembled string, so a trailing newline of the
    source is not a terminator here: it belongs to the line structure the
    join replaces. Trim takes only spaces and tabs from each line's ends,
    so the words themselves are never touched.
    """
    lines = text.splitlines()
    if node.get("skipEmpty"):
        # Blank lines are spacing, not parts: leave them out of the join.
        lines = [line for line in lines if line.strip()]
    if node.get("trim"):
        lines = [line.strip(" \t") for line in lines]
    return {"text": node.get("separator", ", ").join(lines), "count": f"{len(lines):,}"}


def dedupe_lines(text: str, node: dict) -> dict[str, str]:
    """Keep the first copy of each line and drop later repeats.

    Case folding compares without changing the kept line's spelling, exactly
    as the sorter does. Blank lines are ordinary lines: the first blank
    survives and later blanks are repeats, unless they differ in width.
    """
    fold = str.casefold if node.get("ignoreCase") else str
    seen = set()
    kept = []
    for line in text.splitlines():
        token = fold(line)
        if token in seen:
            continue
        seen.add(token)
        kept.append(line)
    tail = "\n" if text.endswith(("\n", "\r\n")) else ""
    removed = len(text.splitlines()) - len(kept)
    return {"text": "\n".join(kept) + tail, "count": f"{removed:,}"}


def reverse_lines(text: str, node: dict) -> dict[str, str]:
    """Flip the line order: the last line comes first, the first last."""
    lines = text.splitlines()
    if node.get("skipEmpty"):
        # Blank lines are spacing; flip only the rows that carry content.
        lines = [line for line in lines if line.strip()]
    lines.reverse()
    # A final newline terminates the last line; when the skip dropped every
    # line there is nothing left to terminate, so no lone newline survives.
    tail = "\n" if lines and text.endswith(("\n", "\r\n")) else ""
    return {"text": "\n".join(lines) + tail, "count": f"{len(lines):,}"}


def split_text(text: str, node: dict) -> dict[str, str]:
    """Cut the connected text into lines on a separator — the inverse of Join.

    Trim takes spaces, tabs and line breaks from the ends of every part, so
    the words themselves are never touched. Empty parts — the gaps between
    two neighboring separators, or around the ends — are dropped unless the
    node asks to keep them. A final newline is a terminator of the last line,
    not part of any piece, so it never survives into the result.
    """
    separator = node.get("separator", ",")
    if not separator:
        raise WorkflowError("Choose a separator. Empty text cannot be split.")
    parts = text.split(separator)
    if node.get("trim", True):
        parts = [part.strip() for part in parts]
    if not node.get("keepEmpty", False):
        # An empty part is a gap between separators, not content.
        parts = [part for part in parts if part]
    return {"text": "\n".join(parts), "count": f"{len(parts):,}"}


def filter_lines(text: str, node: dict) -> dict[str, str]:
    """Keep the lines that contain a match — or drop exactly those with Remove.

    Each line is searched on its own, so ^ and $ anchor at that line's ends
    without any extra flags. A line is kept or dropped whole; the words are
    never rewritten. When every line is dropped there is nothing to
    terminate, so no lone trailing newline survives.
    """
    engine = search_pattern(node)
    remove = node.get("invert", False)
    kept = [line for line in text.splitlines() if bool(engine.search(line)) != remove]
    tail = "\n" if kept and text.endswith(("\n", "\r\n")) else ""
    return {"text": "\n".join(kept) + tail, "count": f"{len(kept):,}"}


def list_filter(text: str, listing: str, node: dict) -> dict[str, str]:
    """Keep the lines that appear in a second list — or remove exactly those.

    The list's blank lines are never entries. A line of the text is tested
    whole, optionally without case, so blank lines of the text are ordinary
    lines: they cannot appear in the list, so Shared drops them and Except
    keeps them. When every line is dropped there is nothing to terminate,
    so no lone trailing newline survives.
    """
    fold = str.casefold if node.get("ignoreCase") else str
    entries = {fold(line) for line in listing.splitlines() if line.strip()}
    shared = node.get("mode", "shared") == "shared"
    kept = [line for line in text.splitlines() if (fold(line) in entries) == shared]
    tail = "\n" if kept and text.endswith(("\n", "\r\n")) else ""
    return {"text": "\n".join(kept) + tail, "count": f"{len(kept):,}"}


def parse_json_document(text: str):
    """Read one JSON document with the strict grammar both JSON tools share.

    The two JavaScript constants NaN and Infinity are not part of the JSON
    grammar, so they stop the run like any other syntax mistake, and so does
    a number so large that it can only be stored as an infinity. Duplicate
    object keys keep the last value, like every JSON reader.
    """

    def reject_constant(raw: str):
        raise WorkflowError(f"'{raw}' is not part of JSON. Replace it with a number or null.")

    def finite_float(raw: str):
        value = float(raw)
        if not math.isfinite(value):
            raise WorkflowError(f"The number {raw} is too large for JSON.")
        return value

    try:
        return json.loads(text, parse_constant=reject_constant, parse_float=finite_float)
    except WorkflowError:
        raise
    except json.JSONDecodeError as exc:
        raise WorkflowError(
            f"Invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}."
        ) from None
    except (ValueError, RecursionError):
        raise WorkflowError("This JSON is too large or too deeply nested to read.") from None


def format_json(text: str, node: dict) -> dict[str, str]:
    """Validate JSON and print it again, pretty or compact, with optional sorting.

    The rewrite is a full parse, not a cosmetic pass: a document that cannot be
    read fails the run with the position of the first mistake, and a document
    that can be read comes back with exactly the same values. Numbers keep
    their written value but may be printed in a shorter form, because the
    standard number grammar has one spelling per value.
    """
    if not text.strip():
        raise WorkflowError("Connect JSON text to format.")
    data = parse_json_document(text)
    indent = node.get("jsonIndent", 2)
    try:
        value = json.dumps(
            data,
            ensure_ascii=False,
            indent=indent or None,
            separators=(",", ": ") if indent else (",", ":"),
            sort_keys=node.get("sortKeys", False),
        )
    except (ValueError, TypeError, RecursionError):
        raise WorkflowError("This JSON cannot be written back. Check circular data.") from None
    if len(value) > LIMIT:
        raise WorkflowError("Formatted JSON exceeds the text limit.")
    if isinstance(data, dict):
        counted = len(data)
    elif isinstance(data, list):
        counted = len(data)
    else:
        counted = 1
    return {"text": value, "count": f"{counted:,}"}


# A JSON Extract path position: ASCII digits only, so a Unicode numeral in a
# key path indexes nothing by accident.
PATH_INDEX = re.compile(r"[0-9]+")
# The longest key path a node may carry.
MAX_PATH = 500


def extract_json(text: str, node: dict) -> dict[str, str]:
    """Read one value out of JSON along a key path, completely offline.

    The path reads like the JSON itself: object keys joined by dots, and
    array positions as plain numbers, so scenes.0.name reaches the first
    scene's name and an empty path hands over the whole document. Strings
    print without quotes; numbers, booleans and null print in their JSON
    form; an object prints as compact JSON. When the path lands on an array
    and Array items as lines is on, every element takes its own line. A key
    that is not there, or a position past the end of the array, stops the
    run — or leaves the text empty when the node asks for it, so an optional
    field can branch instead of failing. Walking into a value that cannot
    hold the next part — naming a key in an array, or stepping inside a
    string — always stops the run and names the part, because an empty
    result would only hide a mistyped path.
    """
    if not text.strip():
        raise WorkflowError("Connect JSON text to read.")
    data = parse_json_document(text)
    raw = node.get("jsonPath", "")
    if len(raw) > MAX_PATH:
        raise WorkflowError(f"The key path is longer than {MAX_PATH} characters.")
    parts = [part.strip() for part in raw.split(".")] if raw.strip() else []
    if raw.strip() and not all(parts):
        raise WorkflowError("Write the key path without empty parts, like scenes.0.name.")

    def where(depth):
        return "the document" if depth == 0 else f"'{parts[depth - 1]}'"

    def missing(depth, detail):
        if node.get("jsonMissing", "stop") == "empty":
            return {"text": "", "count": "0"}
        raise WorkflowError(f"The path found nothing at {where(depth)} — {detail}")

    current = data
    for depth, part in enumerate(parts):
        if isinstance(current, dict):
            # Inside an object every part is a key, so a key that looks like
            # a number — "0" — still names its entry.
            if part not in current:
                return missing(depth, f"no key '{part}' is written there.")
            current = current[part]
        elif isinstance(current, list):
            if not PATH_INDEX.fullmatch(part):
                raise WorkflowError(
                    f"'{part}' names a key, but the path reaches an array at "
                    f"{where(depth)}. Use a position number instead."
                )
            index = int(part)
            if index >= len(current):
                return missing(
                    depth,
                    f"position {part} is past the end — the array holds "
                    f"{len(current):,} item(s).",
                )
            current = current[index]
        else:
            raise WorkflowError(
                f"The path reaches a plain value at {where(depth)}; "
                f"'{part}' has nothing left to walk into."
            )

    def render(value):
        if isinstance(value, str):
            return value
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    if node.get("jsonArrayLines", False) and isinstance(current, list):
        lines = [render(item) for item in current]
    else:
        lines = [render(current)]
    value = "\n".join(lines)
    if len(value) > LIMIT:
        raise WorkflowError("The extracted JSON exceeds the text limit.")
    return {"text": value, "count": f"{len(lines):,}"}


def pad_lines(text: str, node: dict) -> dict[str, str]:
    """Widen every short line to the width with a fill character.

    Padding goes to the end of the line by default — text stays left-aligned
    and the gap closes on the right — or to the start for right-aligned
    columns, or splits around the text so it sits in the middle. A center gap
    that cannot split evenly puts the extra character on the right. Lines
    already at or beyond the width and blank lines pass through untouched, so
    nothing is ever cut and spacing keeps its place.
    The Padded port counts the lines that actually received fill characters.
    """
    width = node.get("padWidth", 24)
    align = node.get("padAlign", "end")
    fill = node.get("padChar", " ")
    if fill is None:
        fill = " "
    if len(fill) != 1:
        raise WorkflowError("Pad with exactly one character.")
    rows, padded = [], 0
    for line in text.splitlines():
        if not line.strip():
            # Blank lines are spacing; they never gain trailing characters.
            rows.append(line)
        elif len(line) < width:
            padded += 1
            gap = width - len(line)
            if align == "end":
                rows.append(line + fill * gap)
            elif align == "start":
                rows.append(fill * gap + line)
            else:
                left = gap // 2
                rows.append(fill * left + line + fill * (gap - left))
        else:
            rows.append(line)
    tail = "\n" if text.endswith(("\n", "\r\n")) else ""
    return {"text": "\n".join(rows) + tail, "count": f"{padded:,}"}


def interleave_lines(text: str, other: str, node: dict) -> dict[str, str]:
    """Weave two texts line by line, alternating, then follow with the rest.

    The first line of Text comes first, then the first line of With, then the
    second of Text, and so on; when one side runs out, the remaining lines of
    the other follow, so nothing is ever dropped. Blank lines are spacing and
    stay out of the weave when Skip empty is on. The Lines port counts the
    woven lines. As in the other line tools, a final newline on the first
    input terminates the result.
    """
    first = text.splitlines()
    second = other.splitlines()
    if node.get("skipEmpty", False):
        # Blank lines are spacing; weave only the rows that carry content.
        first = [line for line in first if line.strip()]
        second = [line for line in second if line.strip()]
    woven = []
    for index in range(max(len(first), len(second))):
        if index < len(first):
            woven.append(first[index])
        if index < len(second):
            woven.append(second[index])
    tail = "\n" if woven and text.endswith(("\n", "\r\n")) else ""
    return {"text": "\n".join(woven) + tail, "count": f"{len(woven):,}"}


def repeat_text(text: str, node: dict) -> dict[str, str]:
    """Print the connected text again, the chosen number of times, joined.

    The separator stands between the copies, so two copies are joined once
    and the result never ends with a dangling separator. Useful for building
    a batch of scene prompts from one draft, or for padding a test with a
    known block.
    """
    times = node.get("times", 2)
    if not times or times < 1:
        raise WorkflowError("Repeat the text at least once.")
    if not text:
        raise WorkflowError("Connect text to repeat.")
    result = node.get("separator", "\n").join([text] * times)
    if len(result) > LIMIT:
        raise WorkflowError("Repeated text exceeds the text limit.")
    return {"text": result, "count": f"{times:,}"}


def escape_text(text: str, node: dict) -> dict[str, str]:
    """Rewrite characters that break XML, JSON or a URL, in one pass."""
    mode = node.get("escapeMode", "xml")
    count = 0
    if mode == "url":
        if node.get("escapeDecode", False):
            # Decode runs against the connected text itself, so a percent sign
            # that is not a complete escape is reported instead of kept as
            # data. One pass never decodes the result again: %25 stays '%'.
            stray = PERCENT_STRAY.search(text)
            if stray:
                start = stray.start()
                raise WorkflowError(
                    f"'{text[start : start + 3]}' is not a complete percent escape."
                )
            try:
                value = unquote(text, errors="strict")
            except UnicodeDecodeError:
                raise WorkflowError(
                    "The escapes form bytes that are not valid UTF-8 text."
                ) from None
            return {"text": value, "count": f"{len(PERCENT_ESCAPE.findall(text)):,}"}
        value = quote(text, safe="")
        count = sum(1 for ch in text if ch not in URL_UNRESERVED)
        return {"text": value, "count": f"{count:,}"}
    if mode == "json":
        out = []
        for ch in text:
            rep = JSON_ESCAPES.get(ch)
            if rep is None and (ch < " " or ch == "\x7f"):
                # Every remaining control character becomes a readable escape.
                rep = f"\\u{ord(ch):04x}"
            if rep is not None:
                count += 1
                out.append(rep)
            else:
                out.append(ch)
    else:
        # & is written before the reader meets &amp; as data: a single pass over
        # the source characters, so no entity is escaped a second time.
        table = XML_QUOTED if node.get("escapeQuotes") else XML_ENTITIES
        out = []
        for ch in text:
            if ch in table:
                count += 1
                out.append(table[ch])
            else:
                out.append(ch)
    return {"text": "".join(out), "count": f"{count:,}"}


def hash_text(text: str, node: dict) -> dict[str, str]:
    """Digest the connected text into a hexadecimal checksum.

    The same text always produces the same digest, so two digests that match
    prove two texts are identical, and a digest that changes proves the text
    changed. The digest covers every character, including spaces, line breaks
    and a final newline. Empty text stops the run, because a hash of nothing
    is almost always a wire that was meant to carry something.
    """
    if not text:
        raise WorkflowError("Connect text to hash.")
    algo = node.get("hashAlgo", "sha256")
    data = text.encode("utf-8")
    if algo == "md5":
        try:
            digest = hashlib.md5(data, usedforsecurity=False)
        except TypeError:
            # A hashlib without the keyword argument, outside FIPS mode.
            digest = hashlib.md5(data)
    else:
        digest = hashlib.new(algo, data)
    value = digest.hexdigest()
    if node.get("hashUpper", False):
        value = value.upper()
    return {"text": value, "count": f"{len(text):,}"}


# Markdown to Text rewrites the common Markdown of a model reply into plain
# text. Rules are applied one construct at a time in a fixed order, so every
# rewrite is counted and nothing is parsed twice.
MD_HEADING = re.compile(r"^ {0,3}#{1,6} +")
MD_CLOSE = re.compile(r"\s+#{1,6}\s*$")
MD_QUOTE = re.compile(r"^ {0,3}> ?")
MD_RULE = re.compile(r"^ {0,3}(?:(?:- ?){3,}|(?:\* ?){3,}|(?:_ ?){3,})$")
MD_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
MD_LIST = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)]) +")
MD_TABLE_SEP = re.compile(r"^\s*\|?(?: *:?-+:? *\|?)+\s*$")
MD_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
MD_LINK = re.compile(r"\[([^\]]*)\]\(([^)\s]+)[^)]*\)")
MD_AUTO = re.compile(r"<(https?://[^>\s]+)>")
MD_BOLD_ITALIC = re.compile(r"\*\*\*([^\s](?:[^*]|\*(?!\*\*))*?)\*\*\*")
MD_BOLD_STAR = re.compile(r"\*\*([^\s*](?:[^*]|\*(?!\*))*?)\*\*")
MD_BOLD_UNDER = re.compile(r"(?<!\w)__([^\s_](?:[^_]|_(?!_))*?)__(?!\w)")
MD_ITALIC_STAR = re.compile(r"\*([^\s*][^*]*?)\*")
MD_ITALIC_UNDER = re.compile(r"(?<![\w\\])_([^\s_][^_]*?)_(?!\w)")
MD_STRIKE = re.compile(r"~~([^\s~][^~]*?)~~")
MD_CODE = re.compile(r"`([^`\n]+)`")
MD_ESCAPE = re.compile(r"\\([\\`*_{}[\]()#+\-.!|>~])")


def markdown_text(text: str, node: dict) -> dict[str, str]:
    """Rewrite the Markdown of a model reply into plain text.

    Headings lose their hashes, emphasis and inline code lose their markers,
    images and links keep only their readable words, blockquotes lose the
    angle, list markers disappear unless Keep list markers is on, and table
    rows keep their cells with the pipes replaced by two spaces. Fenced code
    is real code, so the lines between two fences pass through untouched
    while the fence lines themselves are removed. Separator rows and
    horizontal rules are spacing, not content, and leave no line behind. A straight rewriting pass, not a full Markdown reader: inline
    constructs are rewritten in one fixed order — images, links, bold-italic,
    bold, italic, strikethrough, inline code, resolved escapes — so a marker
    inside another construct's text is rewritten too. Empty text passes
    through unchanged with a zero count, exactly as in Escape Text. The
    Marks port counts every rewritten construct.
    """
    marks = 0
    lines = text.splitlines()
    tail = "\n" if text.endswith(("\n", "\r\n")) else ""
    keep_markers = node.get("mdKeepMarkers", False)
    keep_urls = node.get("mdKeepUrls", False)
    fenced = False
    out = []
    for line in lines:
        fence = MD_FENCE.match(line)
        if fence:
            # A fence opens or closes a code block. The fence line itself is
            # removed; the code between two fences passes through untouched.
            fenced = not fenced
            marks += 1
            continue
        if fenced:
            out.append(line)
            continue
        if MD_RULE.match(line):
            # A horizontal rule separates paragraphs; it leaves no row behind.
            marks += 1
            continue
        if MD_TABLE_SEP.match(line):
            # The | --- | --- | row under a header carries no data.
            marks += 1
            continue
        if line.lstrip().startswith("|"):
            # A table data row keeps its cells; the pipes become two spaces.
            body = line.strip()
            body = body[1:-1] if body.endswith("|") else body[1:]
            out.append(body.replace("|", "  ").strip())
            marks += 1
            continue
        quote = MD_QUOTE.sub("", line, count=1)
        if quote != line:
            marks += 1
            line = quote
        heading = MD_HEADING.sub("", line, count=1)
        if heading != line:
            marks += 1
            line = MD_CLOSE.sub("", heading)
        marker = MD_LIST.match(line)
        if marker and not keep_markers:
            line = marker.group(1) + line[marker.end() :]
            marks += 1

        def rewrite(pattern, replacement, source):
            nonlocal marks
            result, count = pattern.subn(replacement, source)
            marks += count
            return result

        line = rewrite(MD_IMAGE, lambda m: m.group(1), line)
        if keep_urls:
            line = rewrite(MD_LINK, lambda m: f"{m.group(1)} ({m.group(2)})", line)
        else:
            line = rewrite(MD_LINK, lambda m: m.group(1), line)
        line = rewrite(MD_AUTO, lambda m: m.group(1), line)
        line = rewrite(MD_BOLD_ITALIC, lambda m: m.group(1), line)
        line = rewrite(MD_BOLD_STAR, lambda m: m.group(1), line)
        line = rewrite(MD_BOLD_UNDER, lambda m: m.group(1), line)
        line = rewrite(MD_ITALIC_STAR, lambda m: m.group(1), line)
        line = rewrite(MD_ITALIC_UNDER, lambda m: m.group(1), line)
        line = rewrite(MD_STRIKE, lambda m: m.group(1), line)
        line = rewrite(MD_CODE, lambda m: m.group(1), line)
        line = rewrite(MD_ESCAPE, lambda m: m.group(1), line)
        out.append(line)
    return {"text": "\n".join(out) + tail, "count": f"{marks:,}"}
