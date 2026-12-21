"""Local text operations for Replace Text, Extract Matches and Text Statistics.

These run entirely on this desktop; no network access and no model deployment.
"""

from __future__ import annotations

import re

from .model import WorkflowError

# Bound the join so a pattern cannot build an unbounded result list in memory.
MAX_MATCHES = 100_000
WORDS_PER_MINUTE = 200
SENTENCE_SPLIT = re.compile(r"(?<=[.!?。！？])\s+")
PARAGRAPH_SPLIT = re.compile(r"\n[ \t]*\n")
WORD_SPAN = re.compile(r"\S+")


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
                values.append(match.group(group))
            except IndexError:
                raise WorkflowError(f"The pattern has no capture group {group}.") from None
            if len(values) >= MAX_MATCHES:
                raise WorkflowError("Too many matches. Make the pattern more specific.")
    except re.error:
        raise WorkflowError("The regular expression failed while matching.") from None
    return {"text": node.get("separator", "\n").join(values), "count": f"{len(values):,}"}


def sort_lines(text: str, node: dict) -> dict[str, str]:
    """Sort whole lines. Unique keeps the first copy of each line before sorting."""
    lines = text.splitlines()
    if node.get("unique"):
        seen = set()
        distinct = []
        key = str.casefold if node.get("ignoreCase") else str
        for line in lines:
            token = key(line)
            if token not in seen:
                seen.add(token)
                distinct.append(line)
        lines = distinct
    lines.sort(
        key=str.casefold if node.get("ignoreCase") else None,
        reverse=node.get("order", "az") == "za",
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


def text_stats(text: str) -> str:
    """A plain-text report a writer can read, wire to a prompt or copy."""
    words = len(text.split())
    sentences = sum(1 for part in SENTENCE_SPLIT.split(text) if part.strip())
    paragraphs = sum(1 for part in PARAGRAPH_SPLIT.split(text) if part.strip())
    minutes = words / WORDS_PER_MINUTE
    reading = "under a minute" if minutes < 1 else f"{round(minutes):,} min"
    return (
        f"Characters: {len(text):,}\n"
        f"Without spaces: {len(''.join(text.split())):,}\n"
        f"Words: {words:,}\n"
        f"Lines: {len(text.splitlines()):,}\n"
        f"Sentences: {sentences:,}\n"
        f"Paragraphs: {paragraphs:,}\n"
        f"Reading time: {reading}"
    )
