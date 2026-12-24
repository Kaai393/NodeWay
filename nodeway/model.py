"""Portable JSON format, graph validation and editing primitives (no Qt)."""

from __future__ import annotations

import math
import re
from collections import deque
from uuid import uuid4

from .sampling import COMMON, TEXT_FIELDS, TEXT_OPTIONS
from .sizes import SIZES

TITLES = {
    "text": "Text Input",
    "read_text": "Read Text",
    "save_text": "Save Text",
    "image": "Image Input",
    "combine": "Combine",
    "template": "Fill Template",
    "escape": "Escape Text",
    "llm": "LLM Request",
    "text_completion": "Text Completion",
    "xml": "XML Parser",
    "replace": "Replace Text",
    "extract": "Extract Matches",
    "filter": "Filter Lines",
    "listfilter": "Filter By List",
    "split": "Split Text",
    "stats": "Text Statistics",
    "sort": "Sort Lines",
    "truncate": "Truncate Text",
    "normalize": "Normalize Text",
    "case": "Change Case",
    "shuffle": "Shuffle Lines",
    "wrap": "Wrap Text",
    "number": "Number Lines",
    "wordfreq": "Word Frequency",
    "diff": "Compare Texts",
    "slice": "Slice Lines",
    "indent": "Indent Lines",
    "join": "Join Lines",
    "dedupe": "Dedupe Lines",
    "reverse": "Reverse Lines",
    "jsonfmt": "Format JSON",
    "jsonget": "JSON Extract",
    "mdtext": "Markdown to Text",
    "repeat": "Repeat Text",
    "pad": "Pad Lines",
    "interleave": "Interleave Lines",
    "hash": "Hash Text",
    "read_st_card": "Read ST card",
    "write_st_card": "Write ST card",
    "size": "Size Pick",
    "lora": "LoRA",
    "anima": "Anima Turbo",
    "krea": "Krea 2 Turbo",
    "moss": "MOSS-SFT",
    "read_metadata": "Read Metadata",
    "strip_metadata": "Remove Metadata",
    "postprocessing": "Postprocessing",
    "display": "Text Display",
    "display_image": "Display Image",
    "save_image": "Save Image",
    "chat_input": "Chat Input",
    "history": "Chat History",
    "return": "Return Chat Response",
    "wildcards_read": "Read Wildcards Bank",
    "wildcards_write": "Write Wildcards Bank",
}
# The local, offline text operations. They never reach a network service.
TEXT_TOOLS = (
    "replace",
    "extract",
    "filter",
    "listfilter",
    "stats",
    "sort",
    "truncate",
    "normalize",
    "case",
    "shuffle",
    "wrap",
    "number",
    "wordfreq",
    "diff",
    "template",
    "slice",
    "indent",
    "join",
    "dedupe",
    "reverse",
    "escape",
    "split",
    "jsonfmt",
    "jsonget",
    "mdtext",
    "repeat",
    "pad",
    "interleave",
    "hash",
)
# Replace Text and Extract Matches share the search fields.
SEARCHERS = ("replace", "extract")
# Sort Lines, Truncate Text, Normalize Text, Change Case and Shuffle Lines have
# their own small settings.
ORDERS = ("az", "za", "short", "long")
LIMITS = ("words", "characters")
BLANK_MODES = ("keep", "collapse", "remove")
CASE_MODES = ("upper", "lower", "title", "sentence")
RANKS = ("count", "az")
# Fill Template fills {a} through {d} from its four text inputs.
TEMPLATE_PORTS = ("a", "b", "c", "d")
# Slice Lines keeps a head, a tail, the rest after a skip, or every Nth line.
SLICE_MODES = ("first", "last", "skip", "every")
# Filter By List keeps shared lines or drops the listed ones.
LIST_MODES = ("shared", "except")
# Escape Text rewrites characters that break XML, JSON or URLs.
ESCAPE_MODES = ("xml", "json", "url")
# Format JSON indents by 0 (compact), 2 or 4 spaces.
JSON_INDENTS = (0, 2, 4)
# Pad Lines widens short lines from one side or centers them.
PAD_ALIGNS = ("end", "start", "center")
# Hash Text digests the connected text with one of these algorithms.
HASH_ALGOS = ("sha256", "sha1", "md5")
# JSON Extract either stops the run on a missing key or leaves the text empty.
JSON_MISS_MODES = ("stop", "empty")
LLM_KINDS = ("llm", "text_completion")
HORDE_MODELS = {"anima": "Anima-Turbo-v1.1", "krea": "Krea2-Turbo_fp8", "moss": "MOSS-Image-SFT"}
VISION_PORTS = ("image", "image2", "image3", "image4", "image5")
DEFAULT_SAMPLER = "er_sde"
SAMPLER_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
# Stable Horde's image validator accepts at most five adapters per generation.
LORA_PORTS = tuple(f"lora{i}" for i in range(1, 6))
LORA_DEFAULTS = {
    "loraName": "",
    "isVersion": False,
    "modelWeight": 1.0,
    "clipWeight": 1.0,
    "triggerWords": "",
    "loraEnabled": True,
}
IMAGE_VIEWS = ("display_image", "save_image", "strip_metadata", "postprocessing")
# Canvas dimensions are logical scene units, never generation pixels. The card's
# current contents (e.g. XML outputs) impose additional display minima at runtime.
MAX_NODE_WIDTH, MAX_NODE_HEIGHT = 2048, 4096
IMAGE_RULES = ("optional", "all", "distinct")
# Label, minimum, maximum. Zero always means neutral; values are portable integers.
ADJUSTMENTS = {
    "brightness": ("Brightness", -100, 100),
    "contrast": ("Contrast", -100, 100),
    "highlights": ("Highlights", -100, 100),
    "shadows": ("Shadows", -100, 100),
    "saturation": ("Saturation", -100, 100),
    "vibrance": ("Vibrance", -100, 100),
    "hue": ("Hue", -180, 180),
    "temperature": ("Temperature", -100, 100),
    "hdr": ("HDR effect", 0, 100),
    "bloom": ("Bloom", 0, 100),
    "sharpness": ("Sharpness", 0, 100),
}
ST_KINDS = ("read_st_card", "write_st_card")
ST_FIELDS = {
    "name": "Name",
    "description": "Description",
    "personality": "Personality",
    "scenario": "Scenario",
    "first_mes": "First message",
    "mes_example": "Example dialogue",
    "system_prompt": "System prompt",
    "post_history_instructions": "Post-history instructions",
    "alternate_greetings": "Alternate greetings",
    "tags": "Tags",
    "creator_notes": "Creator notes",
    "creator": "Creator",
    "character_version": "Character version",
    "nickname": "Nickname",
    "group_only_greetings": "Group greetings",
    "character_book": "Character book (JSON)",
    "extensions": "Extensions (JSON)",
}
IMAGE_KINDS = ("image", *HORDE_MODELS, *IMAGE_VIEWS, *ST_KINDS)
RESIZE_DEFAULTS = {"resize": False, "resizeMode": "longest", "resizePixels": 1024, "resizeMP": 1.0}
DEFAULT_GENERATION = {
    "width": 1024,
    "height": 1024,
    "steps": 8,
    "cfg": 1.0,
    "seed": "",
    "sampler": "",
    "replaceUnsafe": True,
    "shared": False,
    "downgrade": True,
    "trusted": False,
    "slow": True,
    "extraSlow": False,
    "writeMetadata": False,
    "useAnonymous": False,
}
SEPARATORS = {"Blank line": "\n\n", "New line": "\n", "Space": " ", "Comma": ", ", "None": ""}
# Split Text cuts on these named separators. The comma is bare so a list
# without spaces still splits; Trim parts cleans the rest.
SPLIT_SEPARATORS = {"Comma": ",", "Semicolon": ";", "New line": "\n", "Blank line": "\n\n", "Space": " "}
MAX_BYTES = 16 * 1024 * 1024
ID = re.compile(r"[a-zA-Z0-9_-]{1,80}")


class WorkflowError(ValueError):
    """An error whose message is suitable for a user and safe to log."""


def uid() -> str:
    return uuid4().hex


def blank(name="Untitled Workflow") -> dict:
    return {"version": 1, "id": uid(), "name": name, "nodes": [], "links": []}


def entry() -> dict:
    return {"id": uid(), "prefix": "", "postfix": ""}


def generation_defaults(kind: str) -> dict:
    if kind == "moss":
        return {**DEFAULT_GENERATION, "steps": 25, "cfg": 2.5, "useAnonymous": True}
    return DEFAULT_GENERATION.copy()


def make_node(kind: str, x: int, y: int) -> dict:
    node = {
        "id": uid(),
        "kind": kind,
        "label": TITLES[kind],
        "x": x,
        "y": y,
        "lite": kind
        in (
            "text",
            "read_text",
            "save_text",
            "display",
            "size",
            "lora",
            "read_metadata",
            *TEXT_TOOLS,
            *IMAGE_KINDS,
            "wildcards_read",
            "wildcards_write",
        ),
    }
    if kind == "text":
        node["dynamicPrompts"] = False
    elif kind == "image":
        node.update(RESIZE_DEFAULTS)
    elif kind == "postprocessing":
        node["adjustments"] = {}
    elif kind == "replace":
        node.update(pattern="", replacement="")
    elif kind == "extract":
        node.update(pattern="", separator="\n", capture=0)
    elif kind == "sort":
        node.update(order="az")
    elif kind == "truncate":
        node.update(limit=240, by="words", marker="…")
    elif kind == "normalize":
        node.update(
            endings=True,
            trim=True,
            tabs=False,
            tabSize=4,
            blanks="collapse",
            spaces=False,
            strip=False,
            endNewline=False,
        )
    elif kind == "case":
        node.update(letterCase="upper")
    elif kind == "shuffle":
        node.update(seed="", pick=0, unique=False, skipEmpty=False)
    elif kind == "wrap":
        node.update(wrapWidth=80, reflow=False, breakWords=False)
    elif kind == "number":
        node.update(start=1, separator=". ", pad=True)
    elif kind == "wordfreq":
        node.update(top=25, minLength=1, ignoreCase=True, rank="count")
    elif kind == "diff":
        node.update(context=1)
    elif kind == "template":
        node.update(keepUnused=False)
    elif kind == "slice":
        node.update(mode="first", sliceCount=5, skipEmpty=False)
    elif kind == "indent":
        node.update(indentWidth=4, dedent=False)
    elif kind == "escape":
        node.update(escapeMode="xml", escapeQuotes=False)
    elif kind == "jsonfmt":
        node.update(jsonIndent=2, sortKeys=False)
    elif kind == "repeat":
        node.update(times=2, separator="\n")
    elif kind == "pad":
        node.update(padWidth=24, padAlign="end", padChar=" ")
    elif kind == "interleave":
        node.update(skipEmpty=False)
    elif kind == "hash":
        node.update(hashAlgo="sha256", hashUpper=False)
    elif kind == "jsonget":
        node.update(jsonPath="", jsonMissing="stop", jsonArrayLines=False)
    elif kind == "mdtext":
        node.update(mdKeepMarkers=False, mdKeepUrls=False)
    elif kind == "join":
        node.update(separator=", ", skipEmpty=False, trim=False)
    elif kind == "split":
        node.update(separator=",", trim=True, keepEmpty=False)
    elif kind == "filter":
        node.update(pattern="", invert=False)
    elif kind == "listfilter":
        node.update(mode="shared", ignoreCase=False)
    elif kind == "dedupe":
        node.update(ignoreCase=False)
    elif kind == "reverse":
        node.update(skipEmpty=False)
    elif kind == "combine":
        node.update(entries=[entry(), entry()], separator="\n\n", skipEmpty=False)
    elif kind in ST_KINDS:
        node.update(stFields={}, extraPorts=False)
    elif kind == "size":
        node.update(width=1024, height=1024)
    elif kind in LLM_KINDS:
        node.update(provider="Custom", model="gpt-4o-mini" if kind == "llm" else "", maxTokens=1024)
        if kind == "llm":
            node.update(imageCount=1, imagesFirst=False)
    elif kind == "lora":
        node.update(LORA_DEFAULTS)
    elif kind in HORDE_MODELS:
        node.update(generation_defaults(kind))
    elif kind == "history":
        node.update(postRole="user", postMessage="")
    elif kind == "wildcards_read":
        node["bank"] = ""
    elif kind == "wildcards_write":
        node.update(bank="", allowDelete=True)
    elif kind == "xml":
        node.update(tags=[], firstLevel=False)
    return node


def node_by_id(doc: dict, key: str) -> dict | None:
    return next((n for n in doc["nodes"] if n["id"] == key), None)


# Node search skips structure: ids, positions and sizes are noise, never
# content, so a query never matches them by accident.
SEARCH_SKIP = {
    "id",
    "x",
    "y",
    "collapsed",
    "lite",
    "nodeWidth",
    "nodeHeight",
    "portraitX",
    "portraitY",
    "group",
}


def searchable(node: dict) -> list[tuple[str, str]]:
    """Name a field and its text for every string the node carries.

    The kind joins the list under its own name, so a query can find every
    request or every wildcard node by kind as well as by content. Numbers,
    booleans and coordinates are never text and never match.
    """
    pairs: list[tuple[str, str]] = []
    pairs.append(("kind", node["kind"]))

    def walk(key, value):
        if isinstance(value, str):
            if value.strip():
                pairs.append((key, value))
        elif isinstance(value, dict):
            for inner, item in value.items():
                if inner not in SEARCH_SKIP:
                    walk(inner, item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                walk(key, item)

    for key, value in node.items():
        if key not in SEARCH_SKIP:
            walk(key, value)
    return pairs


def search_nodes(doc: dict, query: str = "") -> list[dict]:
    """Match nodes whose kind, label or content contains the query.

    The match is casefolded plain text, never a pattern, so a fragment such
    as `mood` finds the Text Input that carries it and `llm` finds every
    request. Each hit carries the id, the kind, the label, the field that
    matched and a one-line preview cut close around the match, so the
    dialog can name what was found. An empty query lists every node, which
    doubles as an index of the graph.
    """
    term = query.strip().casefold()
    hits = []
    for node in doc["nodes"]:
        pairs = searchable(node)
        if term and not any(term in value.casefold() for _name, value in pairs):
            continue
        field, preview = "", ""
        if term:
            for name, value in pairs:
                folded = value.casefold()
                index = folded.find(term)
                if index < 0:
                    continue
                start = folded.rfind("\n", 0, index) + 1
                end = folded.find("\n", index)
                end = len(folded) if end < 0 else end
                line = value[start:end].strip()
                rel = index - start
                keep = 34
                left = max(0, rel - keep)
                right = min(len(line), rel + len(term) + keep)
                preview = line[left:right].strip()
                if left > 0:
                    preview = "…" + preview
                if right < len(line):
                    preview += "…"
                field = name
                break
        else:
            for name, value in pairs:
                if name in ("kind", "label"):
                    continue
                first = value.strip().splitlines()[0].strip()
                if first:
                    field, preview = name, first[:70]
                    break
        hits.append(
            {
                "id": node["id"],
                "kind": node["kind"],
                "label": node["label"],
                "field": field,
                "preview": preview,
            }
        )
    return hits


def incoming(doc: dict, node: dict, name: str) -> dict | None:
    return next(
        (link for link in doc["links"] if link["to"] == node["id"] and link["input"] == name), None
    )


def wired_images(doc, node):
    return {port: edge for port in VISION_PORTS if (edge := incoming(doc, node, port))}


def min_image_count(doc, node):
    return max((VISION_PORTS.index(p) + 1 for p in wired_images(doc, node)), default=1)


def ports(node: dict, output: bool) -> list[str]:
    k = node["kind"]
    if output:
        if k == "read_st_card":
            return ["image", *ST_FIELDS]
        if k == "xml":
            return node["tags"]
        if k == "llm":
            return ["reply", "thinking"]
        if k == "text_completion":
            return ["text", "logprobs"]
        if k == "lora":
            return ["lora"]
        if k == "image":
            return ["image", "caption"]
        if k == "read_metadata":
            return ["prompt", "negative", "metadata"]
        if k in ("strip_metadata", "postprocessing"):
            return ["image"]
        if k == "size":
            return ["width", "height"]
        if k in IMAGE_VIEWS:
            return []
        if k in IMAGE_KINDS:
            return ["image"]
        if k == "history":
            return ["history"]
        if k == "wildcards_read":
            return ["text", "count"]
        if k == "wildcards_write":
            return ["report", "files", "deleted"]
        if k in ("replace", "extract", "wordfreq", "diff", "slice", "escape", "split", "filter", "listfilter", "jsonfmt", "jsonget", "mdtext", "repeat", "pad", "interleave", "hash"):
            # A counted result as text: matches, joins, kept lines, keys,
            # values, copies, padded rows, woven lines or hashed characters.
            return ["text", "count"]
        if k in ("join", "dedupe", "reverse"):
            # The joined parts, removed repeats or flipped lines as text.
            return ["text", "count"]
        return [] if k in ("display", "return") else ["text"]
    if k == "diff":
        return ["a", "b"]
    if k == "listfilter":
        return ["text", "list"]
    if k == "interleave":
        return ["text", "with"]
    if k == "template":
        return list(TEMPLATE_PORTS)
    if k == "write_st_card":
        return ["image", *ST_FIELDS]
    if k in ("read_st_card", "read_metadata"):
        return ["image"]
    if k == "combine":
        return [row["id"] for row in node["entries"]]
    if k == "llm":
        images = VISION_PORTS[: node.get("imageCount", 1)]
        return ["system", "history", "user", *images, "prefill"]
    if k == "text_completion":
        return ["prompt", "suffix"]
    if k == "history":
        return ["post"]
    if k in HORDE_MODELS:
        return ["text", "negative", "width", "height", *LORA_PORTS]
    if k in IMAGE_VIEWS:
        return ["image"]
    if k == "wildcards_read":
        return []
    if k == "wildcards_write":
        return ["text"]
    return (
        []
        if k in ("text", "read_text", "image", "size", "lora", "chat_input")
        else ["text"]
    )


def port_type(node: dict, port: str, output: bool) -> str:
    """Use the node kind as well as the name (XML tags may be named 'image')."""
    kind = node["kind"]
    if output:
        if kind == "lora":
            return "lora"
        if kind == "size":
            return "number"
        if kind == "history":
            return "history"
        if kind in IMAGE_KINDS and port == "image":
            return "image"
    else:
        if kind in HORDE_MODELS and port in LORA_PORTS:
            return "lora"
        if kind in HORDE_MODELS and port in ("width", "height"):
            return "number"
        if kind == "llm" and port == "history":
            return "history"
        if kind == "llm" and port in VISION_PORTS:
            return "image"
        if kind in IMAGE_VIEWS or (kind in ("read_metadata", *ST_KINDS) and port == "image"):
            return "image"
    return "text"


def size_links(doc, node):
    """Resolve dimensions for the inspector without evaluating a paid branch."""
    result = {}
    for name in ("width", "height"):
        link = incoming(doc, node, name)
        if link:
            result[name] = node_by_id(doc, link["from"])[link["port"]]
    return result


def order(doc: dict) -> list[dict]:
    """Kahn's algorithm: evaluate each node exactly once, including on fan-out."""
    index = {n["id"]: n for n in doc["nodes"]}
    if len(index) != len(doc["nodes"]):
        raise WorkflowError("Duplicate node ID.")
    waiting = {key: 0 for key in index}
    children = {key: [] for key in index}
    used = set()
    for link in doc["links"]:
        a, b, p, q = (link[key] for key in ("from", "to", "port", "input"))
        if (
            a not in index
            or b not in index
            or p not in ports(index[a], True)
            or q not in ports(index[b], False)
        ):
            raise WorkflowError("This connection has a missing node or port.")
        source_type = port_type(index[a], p, True)
        target_type = port_type(index[b], q, False)
        if source_type != target_type:
            raise WorkflowError(f"Cannot connect a {source_type} output to a {target_type} input.")
        if (b, q) in used:
            raise WorkflowError("An input can have only one source.")
        used.add((b, q))
        children[a].append(b)
        waiting[b] += 1
    queue = deque(k for k in index if not waiting[k])
    ordered = []
    while queue:
        key = queue.popleft()
        ordered.append(index[key])
        for other in children[key]:
            waiting[other] -= 1
            if waiting[other] == 0:
                queue.append(other)
    if len(ordered) != len(index):
        raise WorkflowError("Loops are not allowed. Connect nodes in one direction.")
    return ordered


def connect(doc: dict, source: str, port: str, target: str, name: str):
    links = [link for link in doc["links"] if (link["to"], link["input"]) != (target, name)]
    if len(links) >= 3000:
        raise WorkflowError("Maximum of 3,000 connections reached.")
    links.append({"from": source, "port": port, "to": target, "input": name})
    order({**doc, "links": links})
    doc["links"] = links


def clean_tags(raw: str) -> list[str]:
    tags = []
    for item in re.split("[,;\\s]+", raw):
        tag = item.strip("<>/")
        if not tag or tag in tags:
            continue
        if len(tag) > 100 or not re.fullmatch(r"[^\W\d][\w.:-]*", tag):
            raise WorkflowError("Use tag names, for example title, summary, body.")
        tags.append(tag)
    if len(tags) > 200:
        raise WorkflowError("At most 200 different tag names are supported.")
    return tags


def check_inputs(nodes):
    """Catch incomplete example inputs before any API request, even for headless runs."""
    for node in nodes:
        if node["kind"] == "image" and node.get("required") and not node.get("image"):
            raise WorkflowError(f"{node['label']}: choose or paste an image before running.")


def validate(doc: dict) -> dict:
    """Reject malformed files, including fields that might contain API keys."""

    def check(ok):
        if not ok:
            raise WorkflowError("Invalid NodeWay workflow. Check the file format and field limits.")

    def string(value, length, required=False):
        check(isinstance(value, str) and len(value) <= length and "\0" not in value)
        try:
            value.encode("utf-8")
        except UnicodeError:
            raise WorkflowError("A field contains invalid Unicode.") from None
        if required:
            check(value.strip())

    try:
        check(set(doc) == {"version", "name", "id", "nodes", "links"} and doc["version"] == 1)
        check(ID.fullmatch(doc["id"]))
        string(doc["name"], 80, True)
        check(isinstance(doc["nodes"], list) and len(doc["nodes"]) <= 300)
        check(isinstance(doc["links"], list) and len(doc["links"]) <= 3000)
        previews = set()
        groups = {}
        for n in doc["nodes"]:
            # The old preview was a local image, not an API request. Keep its
            # picture and outgoing wires, without ever converting it to a paid job.
            if n["kind"] == "generate":
                previews.add(n["id"])
                n.update(RESIZE_DEFAULTS, kind="image")
                if n["label"] == "Image Generation":
                    n["label"] = TITLES["image"]
            check(
                not (
                    set(n)
                    - {
                        "id",
                        "kind",
                        "label",
                        "x",
                        "y",
                        "nodeWidth",
                        "nodeHeight",
                        "adjustments",
                        "imageRule",
                        "portraitX",
                        "portraitY",
                        "lite",
                        "collapsed",
                        "group",
                        "text",
                        "image",
                        "separator",
                        "entries",
                        "tags",
                        "firstLevel",
                        "provider",
                        "model",
                        "temperature",
                        "topP",
                        "maxTokens",
                        "jsonMode",
                        "effort",
                        "postRole",
                        "postMessage",
                        "historyLimit",
                        "pattern",
                        "replacement",
                        "isRegex",
                        "ignoreCase",
                        "multiline",
                        "capture",
                        "order",
                        "unique",
                        "by",
                        "limit",
                        "marker",
                        "endings",
                        "trim",
                        "tabs",
                        "tabSize",
                        "blanks",
                        "spaces",
                        "strip",
                        "endNewline",
                        "letterCase",
                        "seed",
                        "pick",
                        "skipEmpty",
                        "wrapWidth",
                        "reflow",
                        "breakWords",
                        "start",
                        "pad",
                        "top",
                        "minLength",
                        "rank",
                        "natural",
                        "context",
                        "keepUnused",
                        "invert",
                        "keepEmpty",
                        "mode",
                        "sliceCount",
                        "indentWidth",
                        "dedent",
                        "escapeMode",
                        "escapeQuotes",
                        "escapeDecode",
                        "jsonIndent",
                        "sortKeys",
                        "jsonPath",
                        "jsonMissing",
                        "jsonArrayLines",
                        "mdKeepMarkers",
                        "mdKeepUrls",
                        "times",
                        "rotate",
                        "flipH",
                        "flipV",
                        "padWidth",
                        "padAlign",
                        "padChar",
                        "hashAlgo",
                        "hashUpper",
                        "requestSeed",
                        "completionTokens",
                        "prefill",
                        "system",
                        "imageCount",
                        "imagesFirst",
                        *TEXT_FIELDS,
                        *LORA_DEFAULTS,
                        "dynamicPrompts",
                        "sessionOnly",
                        "required",
                        "promptCheck",
                        "stFields",
                        "stVersion",
                        "extraPorts",
                        "bank",
                        "allowDelete",
                        *RESIZE_DEFAULTS,
                        *DEFAULT_GENERATION,
                    }
                )
            )
            check(ID.fullmatch(n["id"]) and n["kind"] in TITLES)
            for key in ("x", "y"):
                check(math.isfinite(n[key]) and abs(n[key]) <= 100000)
            for key, low, high in (
                ("nodeWidth", 160, MAX_NODE_WIDTH),
                ("nodeHeight", 96, MAX_NODE_HEIGHT),
            ):
                if key in n:
                    check(type(n[key]) is int and low <= n[key] <= high)
            for key in ("portraitX", "portraitY"):
                if key in n:
                    check(math.isfinite(n[key]) and abs(n[key]) <= 100000)
            string(n["label"], 80, True)
            if "group" in n:
                group = n["group"]
                check(isinstance(group, dict) and set(group) == {"id", "name"})
                check(ID.fullmatch(group["id"]))
                string(group["name"], 48, True)
                check(groups.setdefault(group["id"], group["name"]) == group["name"])
            check(type(n["lite"]) is bool)
            for switch, kinds in (
                ("sessionOnly", ("text",)),
                ("required", ("text", "image")),
                ("promptCheck", ("xml",)),
            ):
                if switch in n:
                    check(n["kind"] in kinds and type(n[switch]) is bool)
            if n["kind"] in ("wildcards_read", "wildcards_write"):
                bank = n.get("bank", "")
                check(
                    bank == ""
                    or (
                        isinstance(bank, str)
                        and len(bank) <= 200
                        and "\\" not in bank
                        and not bank.startswith("/")
                        and not bank.endswith("/")
                        and all(
                            part
                            and part == part.strip()
                            and not part.startswith(".")
                            and not part.endswith(".")
                            and not any(c in '<>:"/\\|?*' or ord(c) < 32 for c in part)
                            for part in bank.split("/")
                        )
                    )
                )
                if n["kind"] == "wildcards_read":
                    check("allowDelete" not in n)
                else:
                    check(type(n.get("allowDelete", True)) is bool)
            else:
                check({"bank", "allowDelete"}.isdisjoint(n))
            # Migrate 1.7 inputs in place just as we migrate the old generate node.
            # Keep literal text, but never re-serialize the retired switches.
            if n["kind"] == "text":
                n.pop("sessionOnly", None)
                n.pop("required", None)
            if n["kind"] == "postprocessing":
                settings = n.setdefault("adjustments", {})
                check(isinstance(settings, dict) and settings.keys() <= ADJUSTMENTS.keys())
                for key, value in settings.items():
                    _, low, high = ADJUSTMENTS[key]
                    check(type(value) is int and low <= value <= high)
                check(n.get("rotate", 0) in (0, 1, 2, 3))
                for key in ("flipH", "flipV"):
                    check(type(n.get(key, False)) is bool)
            else:
                check("adjustments" not in n)
                check({"rotate", "flipH", "flipV"}.isdisjoint(n))
            for key in ("collapsed", "firstLevel", "jsonMode", "dynamicPrompts", "resize"):
                check(type(n.get(key, False)) is bool)
            if n["kind"] in ST_KINDS:
                fields = n["stFields"]
                check(isinstance(fields, dict) and not set(fields).difference(ST_FIELDS))
                check(type(n.get("extraPorts", False)) is bool)
                check(n.get("stVersion", "") in ("", "V1", "V2", "V3"))
                for value in fields.values():
                    string(value, 2_000_000)
            else:
                check(not {"stFields", "stVersion", "extraPorts"}.intersection(n))
            if n["kind"] == "image":
                resize = {**RESIZE_DEFAULTS, **n}
                check(resize["resizeMode"] in ("longest", "shortest", "megapixels"))
                check(type(resize["resizePixels"]) is int and 1 <= resize["resizePixels"] <= 32768)
                check(
                    type(resize["resizeMP"]) in (int, float) and 0.01 <= resize["resizeMP"] <= 100
                )
            if n["kind"] == "size":
                check(type(n["width"]) is int and type(n["height"]) is int)
                check((n["width"], n["height"]) in SIZES)
            string(n.get("text", ""), 2_000_000)
            string(n.get("separator", ""), 10000)
            string(n.get("image", ""), 12_000_000)
            if n.get("image"):
                header, content = n["image"].split(",", 1)
                check(
                    header
                    in (
                        "data:image/png;base64",
                        "data:image/jpeg;base64",
                        "data:image/webp;base64",
                        "data:image/gif;base64",
                    )
                )
                check(re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", content))
                check(len(content) % 4 == 0)
            if n["kind"] == "combine":
                check(isinstance(n["entries"], list) and 1 <= len(n["entries"]) <= 500)
                check(len(set(ports(n, False))) == len(n["entries"]))
                for row in n["entries"]:
                    check(set(row) == {"id", "prefix", "postfix"} and ID.fullmatch(row["id"]))
                    string(row["prefix"], 10000)
                    string(row["postfix"], 10000)
            if n["kind"] == "xml":
                check(isinstance(n["tags"], list) and n["tags"] == clean_tags(",".join(n["tags"])))
            if n["kind"] in SEARCHERS:
                # Shared search fields for Replace Text and Extract Matches.
                string(n.get("pattern", ""), 10000)
                for key in ("isRegex", "ignoreCase", "multiline"):
                    check(type(n.get(key, False)) is bool)
            elif n["kind"] == "filter":
                # Filter Lines shares the search fields, but matches each line
                # on its own, so per-line boundary flags do not apply.
                string(n.get("pattern", ""), 10000)
                for key in ("isRegex", "ignoreCase", "invert"):
                    check(type(n.get(key, False)) is bool)
                check("multiline" not in n)
            else:
                check(not {"pattern", "isRegex", "multiline"}.intersection(n))
                if n["kind"] in ("sort", "wordfreq", "dedupe", "listfilter"):
                    # Case folding also serves the line sorter, the counter,
                    # the duplicate remover and the list filter.
                    check(type(n.get("ignoreCase", False)) is bool)
                else:
                    check("ignoreCase" not in n)
            if n["kind"] == "replace":
                string(n.get("replacement", ""), 10000)
            else:
                check("replacement" not in n)
            if n["kind"] == "extract":
                group = n.get("capture", 0)
                check(type(group) is int and 0 <= group <= 9)
            else:
                check("capture" not in n)
            if n["kind"] in ("sort", "shuffle"):
                # Shared unique-lines switch: the first copy of each line wins.
                if n["kind"] == "sort":
                    check(n.get("order", "az") in ORDERS)
                else:
                    check("order" not in n)
                check(type(n.get("unique", False)) is bool)
            else:
                check({"order", "unique"}.isdisjoint(n))
            if n["kind"] == "shuffle":
                string(n.get("seed", ""), 128)
                pick = n.get("pick", 0)
                check(type(pick) is int and 0 <= pick <= 1_000_000)
                check(type(n.get("skipEmpty", False)) is bool)
            elif n["kind"] in ("combine", "slice", "join", "reverse", "interleave"):
                # Combine omits blank rows; the slicer, joiner, flipper and
                # weaver can leave blank lines out first. The draw fields stay
                # on Shuffle.
                check(type(n.get("skipEmpty", False)) is bool)
                check({"seed", "pick"}.isdisjoint(n))
            elif n["kind"] not in HORDE_MODELS:
                # Horde generations keep their own numeric-text seed field.
                check({"seed", "pick", "skipEmpty"}.isdisjoint(n))
            if n["kind"] == "truncate":
                check(n.get("by", "words") in LIMITS)
                limit = n.get("limit", 240)
                check(type(limit) is int and 1 <= limit <= 1_000_000)
                string(n.get("marker", "…"), 20)
            else:
                check({"by", "limit", "marker"}.isdisjoint(n))
            if n["kind"] == "normalize":
                check(n.get("blanks", "collapse") in BLANK_MODES)
                size = n.get("tabSize", 4)
                check(type(size) is int and 1 <= size <= 8)
                for key, default in (
                    ("endings", True),
                    ("trim", True),
                    ("tabs", False),
                    ("spaces", False),
                    ("strip", False),
                    ("endNewline", False),
                ):
                    check(type(n.get(key, default)) is bool)
            else:
                if n["kind"] in ("join", "split"):
                    # Join trims line ends before assembling; Split trims each
                    # part after cutting. Both keep the field off other kinds.
                    check(type(n.get("trim", n["kind"] == "split")) is bool)
                    check(
                        {
                            "endings",
                            "tabs",
                            "tabSize",
                            "blanks",
                            "spaces",
                            "strip",
                            "endNewline",
                        }.isdisjoint(n)
                    )
                else:
                    check(
                        {
                            "endings",
                            "trim",
                            "tabs",
                            "tabSize",
                            "blanks",
                            "spaces",
                            "strip",
                            "endNewline",
                        }.isdisjoint(n)
                    )
            if n["kind"] == "case":
                check(n.get("letterCase", "upper") in CASE_MODES)
            else:
                check("letterCase" not in n)
            if n["kind"] == "wrap":
                width = n.get("wrapWidth", 80)
                check(type(width) is int and 20 <= width <= 200)
                for key in ("reflow", "breakWords"):
                    check(type(n.get(key, False)) is bool)
            else:
                check({"wrapWidth", "reflow", "breakWords"}.isdisjoint(n))
            if n["kind"] == "number":
                start = n.get("start", 1)
                check(type(start) is int and 0 <= start <= 1_000_000)
                check(type(n.get("pad", True)) is bool)
            else:
                check({"start", "pad"}.isdisjoint(n))
            if n["kind"] == "wordfreq":
                top = n.get("top", 25)
                check(type(top) is int and 0 <= top <= 1_000_000)
                shortest = n.get("minLength", 1)
                check(type(shortest) is int and 1 <= shortest <= 100)
                check(n.get("rank", "count") in RANKS)
            else:
                check({"top", "minLength", "rank"}.isdisjoint(n))
            if n["kind"] == "diff":
                context = n.get("context", 1)
                check(type(context) is int and 0 <= context <= 9)
            else:
                check("context" not in n)
            if n["kind"] == "template":
                check(type(n.get("keepUnused", False)) is bool)
            else:
                check("keepUnused" not in n)
            if n["kind"] == "filter":
                # Invert turns keep-matching into remove-matching.
                check(type(n.get("invert", False)) is bool)
            else:
                check("invert" not in n)
            if n["kind"] == "split":
                # Empty parts are kept only on request; trim defaults to on.
                check(type(n.get("keepEmpty", False)) is bool)
                check(type(n.get("trim", True)) is bool)
            else:
                check("keepEmpty" not in n)
            if n["kind"] == "slice":
                check(n.get("mode", "first") in SLICE_MODES)
                number = n.get("sliceCount", 5)
                check(type(number) is int and 0 <= number <= 1_000_000)
            elif n["kind"] == "listfilter":
                check(n.get("mode", "shared") in LIST_MODES)
                check("sliceCount" not in n)
            else:
                check({"mode", "sliceCount"}.isdisjoint(n))
            if n["kind"] == "indent":
                width = n.get("indentWidth", 4)
                check(type(width) is int and 1 <= width <= 16)
                check(type(n.get("dedent", False)) is bool)
            else:
                check({"indentWidth", "dedent"}.isdisjoint(n))
            if n["kind"] == "escape":
                check(n.get("escapeMode", "xml") in ESCAPE_MODES)
                for key in ("escapeQuotes", "escapeDecode"):
                    check(type(n.get(key, False)) is bool)
            else:
                check({"escapeMode", "escapeQuotes", "escapeDecode"}.isdisjoint(n))
            if n["kind"] == "hash":
                check(n.get("hashAlgo", "sha256") in HASH_ALGOS)
                check(type(n.get("hashUpper", False)) is bool)
            else:
                check({"hashAlgo", "hashUpper"}.isdisjoint(n))
            if n["kind"] == "jsonfmt":
                check(n.get("jsonIndent", 2) in JSON_INDENTS)
                check(type(n.get("sortKeys", False)) is bool)
            else:
                check({"jsonIndent", "sortKeys"}.isdisjoint(n))
            if n["kind"] == "jsonget":
                string(n.get("jsonPath", ""), 500)
                check(n.get("jsonMissing", "stop") in JSON_MISS_MODES)
                check(type(n.get("jsonArrayLines", False)) is bool)
            else:
                check({"jsonPath", "jsonMissing", "jsonArrayLines"}.isdisjoint(n))
            if n["kind"] == "mdtext":
                for key in ("mdKeepMarkers", "mdKeepUrls"):
                    check(type(n.get(key, False)) is bool)
            else:
                check({"mdKeepMarkers", "mdKeepUrls"}.isdisjoint(n))
            if n["kind"] == "repeat":
                times = n.get("times", 2)
                check(type(times) is int and 1 <= times <= 1000)
            else:
                check("times" not in n)
            if n["kind"] == "pad":
                width = n.get("padWidth", 24)
                check(type(width) is int and 1 <= width <= 200)
                check(n.get("padAlign", "end") in PAD_ALIGNS)
                fill = n.get("padChar", " ")
                check(isinstance(fill, str) and len(fill) == 1 and fill not in "\n\r\0")
            else:
                check({"padWidth", "padAlign", "padChar"}.isdisjoint(n))
            if n["kind"] == "sort":
                check(type(n.get("natural", False)) is bool)
            else:
                check("natural" not in n)
            if n["kind"] == "history":
                check(n.get("postRole", "user") in ("user", "system"))
                string(n.get("postMessage", ""), 2_000_000)
                limit = n.get("historyLimit", 0)
                check(type(limit) is int and 0 <= limit <= 5000)
            else:
                check("historyLimit" not in n)
            if n["kind"] == "lora":
                adapter = {**LORA_DEFAULTS, **n}
                string(adapter["loraName"], 255)
                string(adapter["triggerWords"], 2000)
                for key in ("isVersion", "loraEnabled"):
                    check(type(adapter[key]) is bool)
                for key in ("modelWeight", "clipWeight"):
                    check(type(adapter[key]) in (int, float) and -5 <= adapter[key] <= 5)
            else:
                check(LORA_DEFAULTS.keys().isdisjoint(n))
            if n["kind"] in HORDE_MODELS:
                settings = {**generation_defaults(n["kind"]), **n}
                for field in ("width", "height"):
                    size = settings[field]
                    check(type(size) is int and 64 <= size <= 3072 and size % 64 == 0)
                check(type(settings["steps"]) is int and 1 <= settings["steps"] <= 500)
                check(type(settings["cfg"]) in (int, float) and 0 <= settings["cfg"] <= 100)
                string(settings["seed"], 128)
                check(settings["sampler"] == "" or SAMPLER_NAME.fullmatch(settings["sampler"]))
                for field, default in DEFAULT_GENERATION.items():
                    if type(default) is bool:
                        check(type(settings[field]) is bool)
            else:
                check({"sampler", "writeMetadata", "useAnonymous"}.isdisjoint(n))
            if n["kind"] in LLM_KINDS:
                # Old v1 files keep their model ID, never a provider-specific transport.
                check(n.get("provider", "Custom") in ("OpenAI", "OpenRouter", "DeepSeek", "Custom"))
                n["provider"] = "Custom"
                string(n["model"], 200)
                for param in COMMON if n["kind"] == "llm" else TEXT_OPTIONS:
                    if param.field in n:
                        check(param.accepts(n[param.field]))
            if n["kind"] == "llm":
                count = n.get("imageCount", 1)
                check(type(count) is int and 1 <= count <= len(VISION_PORTS))
                check(type(n.get("imagesFirst", False)) is bool)
                check(n.get("imageRule", "optional") in IMAGE_RULES)
                string(n.get("prefill", ""), 2_000_000)
                string(n.get("system", ""), 2_000_000)
                check(type(n.get("completionTokens", False)) is bool)
                check(n.get("effort", "") in ("", "none", "low", "medium", "high"))
                seed = n.get("requestSeed", 0)
                check(type(seed) is int and -(2**63) <= seed < 2**63)
            else:
                check(
                    {
                        "system",
                        "prefill",
                        "imageCount",
                        "imagesFirst",
                        "imageRule",
                        "requestSeed",
                    }.isdisjoint(n)
                )
            if n["kind"] == "text_completion":
                check({"jsonMode", "effort", "completionTokens"}.isdisjoint(n))
                string(n.get("suffix", ""), 2_000_000)
                check(type(n.get("echo", False)) is bool)
                seed = n.get("completionSeed", 0)
                check(type(seed) is int and -(2**63) <= seed < 2**63)
                stops = n.get("stop", [])
                check(isinstance(stops, list) and len(stops) <= 4)
                for stop in stops:
                    string(stop, 1024)
                    check(stop)
            elif n["kind"] == "llm":
                # The chat request accepts the same stop sequences as the
                # completion endpoint; the other completion fields stay there.
                stops = n.get("stop", [])
                check(isinstance(stops, list) and len(stops) <= 4)
                for stop in stops:
                    string(stop, 1024)
                    check(stop)
                check((TEXT_FIELDS - {"stop"}).isdisjoint(n))
            else:
                check(TEXT_FIELDS.isdisjoint(n))
        for link in doc["links"]:
            check(
                set(link) == {"from", "to", "port", "input"}
                and all(isinstance(v, str) for v in link.values())
            )
        if previews:
            doc["links"] = [
                link
                for link in doc["links"]
                if not (link["to"] in previews and link["input"] == "text")
            ]
        order(doc)
        return doc
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        raise WorkflowError("Invalid NodeWay workflow data.") from exc
