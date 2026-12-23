"""Single-pass workflows with optional hosted chat and raw text completions."""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import re
from xml.dom import minidom
from xml.parsers.expat import ExpatError

from PyQt6.QtGui import QImage

from .conversation import history_window, latest_input, send_branch
from .horde import generate_image
from .images import decode, input_value, save_images
from .metadata import read_metadata, strip_metadata
from .model import (
    HORDE_MODELS,
    IMAGE_KINDS,
    IMAGE_VIEWS,
    LLM_KINDS,
    LORA_DEFAULTS,
    VISION_PORTS,
    WorkflowError,
    check_inputs,
    clean_tags,
    order,
    validate,
)
from .postprocessing import process_image
from .prompts import expand
from .remote import api_base, authorization, exchange
from .sampling import COMMON, TEXT_OPTIONS
from .storage import ROOT, save_texts
from .textops import (
    change_case,
    compare_texts,
    dedupe_lines,
    escape_text,
    extract_json,
    extract_matches,
    filter_lines,
    fill_template,
    format_json,
    hash_text,
    indent_lines,
    interleave_lines,
    join_lines,
    list_filter,
    markdown_text,
    normalize_text,
    number_lines,
    pad_lines,
    repeat_text,
    replace_text,
    reverse_lines,
    shuffle_lines,
    slice_lines,
    sort_lines,
    split_text,
    text_stats,
    truncate_text,
    word_frequency,
    wrap_text,
)
from .tavern import read_outputs, vision_pixels, write_card
from .wildcards import apply_bank, bank_text, check_plan, parse_bank

log = logging.getLogger(__name__)
LIMIT = 2_000_000


def parse_xml(
    text: str, tags: list[str], first_level: bool, *, check_prompts=False
) -> dict[str, str]:
    """Parse a fragment, including multiple roots. Never accept a DTD or entity declaration."""
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", text, flags=re.IGNORECASE):
        raise WorkflowError("XML document types and custom entities are disabled.")
    fragment = re.sub(r"^\s*<\?xml\b[^?]*\?>", "", text, count=1)
    try:
        document = minidom.parseString("<nw-root>" + fragment + "</nw-root>")
    except (ExpatError, RecursionError, ValueError) as exc:
        raise WorkflowError(
            "Malformed XML. Check that tags match and special characters are escaped."
        ) from exc
    found = {tag: [] for tag in tags}
    total = 0
    stack = [(document.documentElement, 0)]
    while stack:
        element, depth = stack.pop()
        if depth > 100:
            raise WorkflowError("XML is nested too deeply.")
        stack.extend(
            (c, depth + 1) for c in reversed(element.childNodes) if c.nodeType == c.ELEMENT_NODE
        )
        if depth == 0 or (first_level and depth != 1):
            continue
        parts, todo = [], [element]
        while todo:
            child = todo.pop()
            if child.nodeType in (child.TEXT_NODE, child.CDATA_SECTION_NODE):
                total += len(child.data)
                if total > LIMIT:
                    raise WorkflowError("XML result exceeds the text limit.")
                parts.append(child.data)
            else:
                todo.extend(reversed(child.childNodes))
        found.setdefault(element.tagName, []).append("".join(parts))
        if len(found) > 200:
            raise WorkflowError("Too many XML outputs. Try first-level tags only.")
    document.unlink()
    clean_tags(",".join(found))
    if check_prompts:
        # Validate the complete batch before even the first image can be submitted.
        if not tags:
            raise WorkflowError("Set XML tags before enabling image prompt checks.")
        checked = {}
        unique = set()
        for tag in tags:
            values = found[tag]
            if len(values) != 1 or not values[0].strip():
                raise WorkflowError(f"Expected one nonempty <{tag}> prompt. Review the XML reply.")
            value = values[0].strip()
            key = " ".join(value.casefold().split())
            if key in unique:
                raise WorkflowError(f"The <{tag}> prompt repeats an earlier scene.")
            if "###" in value:
                raise WorkflowError(f"Remove the negative prompt separator from <{tag}>.")
            checked[tag] = value
            unique.add(key)
        return checked
    return {key: "\n".join(items) for key, items in found.items()}


def check_vision(node, args):
    """Optional safeguards for graphs which make no sense without all references."""
    rule = node.get("imageRule", "optional")
    if rule == "optional":
        return
    ports = VISION_PORTS[: node.get("imageCount", 1)]
    for i, port in enumerate(ports, 1):
        if not args.get(port):
            raise WorkflowError(
                f"Missing image {i}. Connect an image or load a PNG card with a portrait."
            )
    seen = set()
    for port in ports:
        picture = decode(args[port])
        if rule == "distinct":
            # Normalize palette/RGB/RGBA and ignore metadata. Hash one image at
            # a time instead of retaining five full-resolution pixel buffers.
            picture = picture.convertToFormat(QImage.Format.Format_RGBA8888)
            if picture.isNull():
                raise WorkflowError("Unable to compare reference pixels. Try smaller inputs.")
            buf = picture.constBits()
            buf.setsize(picture.sizeInBytes())
            signature = (picture.width(), picture.height(), hashlib.sha256(buf).digest())
            if signature in seen:
                raise WorkflowError("Choose different reference images before running.")
            seen.add(signature)


def payload(node: dict, inputs: dict) -> dict:
    model = node["model"].strip()
    if not model:
        raise WorkflowError("Set the model in request settings.")
    text_mode = node["kind"] == "text_completion"
    data = {"model": model, "stream": False}
    for param in TEXT_OPTIONS if text_mode else COMMON:
        if param.field in node:
            data[param.api_name] = node[param.field]
    if text_mode:
        if not inputs.get("prompt"):
            raise WorkflowError("Connect a prompt to Text Completion.")
        data["prompt"] = inputs["prompt"]
        suffix = inputs.get("suffix", node.get("suffix", ""))
        if suffix:
            data["suffix"] = suffix
        if node.get("echo"):
            data["echo"] = True
        if node.get("stop"):
            data["stop"] = node["stop"]
        if "completionSeed" in node:
            data["seed"] = node["completionSeed"]
        return data

    messages = []
    system = inputs.get("system", node.get("system", ""))
    if system:
        messages.append({"role": "system", "content": system})
    messages.extend(inputs.get("history", []))
    prompt = inputs.get("user", "")
    pictures = [
        {"type": "image_url", "image_url": {"url": inputs[port]}}
        for port in VISION_PORTS[: node.get("imageCount", 1)]
        if inputs.get(port)
    ]
    if pictures:
        # In Chat the user's text is already in History. Replace only this request's
        # copy of that message, keeping reusable image data out of the transcript.
        index = len(messages)
        last = len(messages) - 1 - int(inputs.get("_hasPost", False))
        if not prompt and last >= 0 and messages[last]["role"] == "user":
            index = last
            prompt = messages.pop(last)["content"]
        parts = [{"type": "text", "text": prompt}] if prompt else []
        parts = pictures + parts if node.get("imagesFirst") else parts + pictures
        messages.insert(index, {"role": "user", "content": parts})
    elif prompt:
        messages.append({"role": "user", "content": prompt})
    if not messages:
        raise WorkflowError("Connect a message, chat history or an image.")
    prefill = inputs.get("prefill", node.get("prefill", ""))
    if prefill:
        messages.append({"role": "assistant", "content": prefill})
    data["messages"] = messages
    if node.get("completionTokens") and "max_tokens" in data:
        data["max_completion_tokens"] = data.pop("max_tokens")
    if node.get("jsonMode"):
        data["response_format"] = {"type": "json_object"}
    if node.get("effort"):
        data["reasoning_effort"] = node["effort"]
    if node.get("stop"):
        data["stop"] = node["stop"]
    if "requestSeed" in node:
        # A locally set seed makes an otherwise random reply reproducible.
        data["seed"] = node["requestSeed"]
    return data


def completion(node: dict, inputs: dict, credentials: dict) -> dict:
    data = payload(node, inputs)
    text_mode = node["kind"] == "text_completion"
    endpoint = api_base(credentials) + ("/completions" if text_mode else "/chat/completions")
    service = "Text completion" if text_mode else "Chat completion"
    log.info("%s requested", service)
    response = exchange(endpoint, service, authorization(credentials), data)
    try:
        choice = response["choices"][0]
        if text_mode:
            text = choice["text"]
            if not isinstance(text, str) or not text:
                raise WorkflowError("The API returned no readable text completion.")
            probs = choice.get("logprobs")
            detail = json.dumps(probs, ensure_ascii=False) if isinstance(probs, dict) else ""
            log.info("Text completion received")
            return {"text": text, "logprobs": detail}
        msg = choice["message"]
        reply = msg.get("content") or ""
        thinking = msg.get("reasoning_content") or msg.get("reasoning") or ""
        if not all(isinstance(s, str) for s in (reply, thinking)) or not (reply or thinking):
            raise WorkflowError("The API returned no readable completion.")
        log.info("Chat completion received")
        return {"reply": reply, "thinking": thinking}
    except (TypeError, KeyError, IndexError, AttributeError):
        raise WorkflowError(f"Unexpected {service.lower()} format. Check your endpoint.") from None


def execute(
    doc: dict,
    credentials=None,
    report=lambda node: None,
    request=completion,
    *,
    root=ROOT,
    history=None,
    chat_only=False,
    generate=generate_image,
    cancel=None,
    progress=lambda message: None,
    generated=lambda node, value: None,
) -> tuple[dict, dict]:
    """Return an updated copy plus per-port results. No partial edits on failure."""
    graph = validate(copy.deepcopy(doc))
    needed = {n["id"] for n in send_branch(graph)} if chat_only else None
    if sum(n["kind"] == "return" for n in graph["nodes"]) > 1:
        raise WorkflowError("Use only one Return Chat Response node per workflow.")
    check_inputs(n for n in graph["nodes"] if needed is None or n["id"] in needed)
    results = {}
    pending_images = {}
    pending_texts = {}
    pending_banks = {}
    posted = set()
    links = {}
    for link in graph["links"]:
        links.setdefault(link["to"], []).append(link)
    budget = 0
    counted_images = set()
    for node in order(graph):
        key, kind = node["id"], node["kind"]
        if needed is not None and key not in needed:
            continue
        if cancel and cancel.is_set():
            raise WorkflowError("Run cancelled.")
        report(node)
        args = {link["input"]: results[link["from"]][link["port"]] for link in links.get(key, [])}
        try:
            if kind == "text":
                template = node.get("text", "")
                value = expand(template, root) if node.get("dynamicPrompts") else template
                out = {"text": value}
            elif kind == "size":
                out = {"width": node["width"], "height": node["height"]}
            elif kind == "lora":
                out = {"lora": {k: node.get(k, v) for k, v in LORA_DEFAULTS.items()}}
            elif kind in HORDE_MODELS:
                image = generate(node, args, credentials or {}, cancel=cancel, progress=progress)
                generated(node, image)
                # Previews are session data, not inputs to subsequent workflow runs.
                out = {"image": image}
            elif kind == "image":
                out = {"image": input_value(node), "caption": node.get("text", "")}
            elif kind == "read_st_card":
                out = read_outputs(node, args)
            elif kind == "write_st_card":
                image = write_card(node, args)
                pending_images[key] = image
                out = {"image": image}
            elif kind == "read_text":
                # The file was embedded in the workflow when it was chosen.
                out = {"text": node.get("text", "")}
            elif kind == "save_text":
                if not args.get("text", "").strip():
                    raise WorkflowError("Connect nonempty text to save.")
                pending_texts[key] = args["text"]
                out = {"text": args["text"]}
            elif kind in (*IMAGE_VIEWS, "read_metadata"):
                value = args.get("image")
                if not value:
                    raise WorkflowError("Connect a nonempty image output.")
                if kind == "read_metadata":
                    out = read_metadata(value)
                elif kind == "postprocessing":
                    out = {
                        "image": process_image(
                            value,
                            node["adjustments"],
                            node.get("rotate", 0),
                            node.get("flipH", False),
                            node.get("flipV", False),
                        )
                    }
                elif kind == "strip_metadata":
                    out = {"image": strip_metadata(value)}
                else:
                    if kind == "save_image":
                        pending_images[key] = value
                    else:
                        decode(value)  # Validate the preview without writing it to disk.
                    out = {"image": value}
            elif kind == "combine":
                pieces = []
                size = 0
                skip = node.get("skipEmpty", False)
                for row in node["entries"]:
                    if row["id"] in args:
                        if skip and not args[row["id"]].strip():
                            # An optional part stayed blank: leave it out entirely.
                            continue
                        part = row["prefix"] + args[row["id"]] + row["postfix"]
                        size += len(part)
                        if size > LIMIT:
                            raise WorkflowError("Combined text exceeds the text limit.")
                        pieces.append(part)
                out = {"text": node.get("separator", "\n\n").join(pieces)}
            elif kind == "xml":
                out = parse_xml(
                    args.get("text", ""),
                    node["tags"],
                    node.get("firstLevel", False),
                    check_prompts=node.get("promptCheck", False),
                )
                node["tags"] = list(out)
            elif kind == "replace":
                out = replace_text(args.get("text", ""), node)
            elif kind == "extract":
                out = extract_matches(args.get("text", ""), node)
            elif kind == "stats":
                out = {"text": text_stats(args.get("text", ""))}
            elif kind == "sort":
                out = sort_lines(args.get("text", ""), node)
            elif kind == "truncate":
                out = truncate_text(args.get("text", ""), node)
            elif kind == "normalize":
                out = normalize_text(args.get("text", ""), node)
            elif kind == "case":
                out = change_case(args.get("text", ""), node)
            elif kind == "shuffle":
                out = shuffle_lines(args.get("text", ""), node)
            elif kind == "wrap":
                out = wrap_text(args.get("text", ""), node)
            elif kind == "number":
                out = number_lines(args.get("text", ""), node)
            elif kind == "wordfreq":
                out = word_frequency(args.get("text", ""), node)
            elif kind == "diff":
                out = compare_texts(args.get("a", ""), args.get("b", ""), node)
            elif kind == "template":
                out = fill_template(node.get("text", ""), args, node)
            elif kind == "slice":
                out = slice_lines(args.get("text", ""), node)
            elif kind == "indent":
                out = indent_lines(args.get("text", ""), node)
            elif kind == "escape":
                out = escape_text(args.get("text", ""), node)
            elif kind == "jsonfmt":
                out = format_json(args.get("text", ""), node)
            elif kind == "jsonget":
                out = extract_json(args.get("text", ""), node)
            elif kind == "mdtext":
                out = markdown_text(args.get("text", ""), node)
            elif kind == "repeat":
                out = repeat_text(args.get("text", ""), node)
            elif kind == "pad":
                out = pad_lines(args.get("text", ""), node)
            elif kind == "hash":
                out = hash_text(args.get("text", ""), node)
            elif kind == "interleave":
                if "with" not in args:
                    raise WorkflowError("Connect a second text to weave with.")
                out = interleave_lines(args.get("text", ""), args["with"], node)
            elif kind == "split":
                out = split_text(args.get("text", ""), node)
            elif kind == "filter":
                out = filter_lines(args.get("text", ""), node)
            elif kind == "listfilter":
                if "list" not in args:
                    raise WorkflowError("Connect a list of lines to compare against.")
                out = list_filter(args.get("text", ""), args["list"], node)
            elif kind == "join":
                out = join_lines(args.get("text", ""), node)
            elif kind == "dedupe":
                out = dedupe_lines(args.get("text", ""), node)
            elif kind == "reverse":
                out = reverse_lines(args.get("text", ""), node)
            elif kind in LLM_KINDS:
                check_vision(node, args)
                for port in VISION_PORTS:
                    if args.get(port):
                        args[port] = vision_pixels(args[port])
                        if any(
                            link["input"] == "history" and link["from"] in posted
                            for link in links.get(key, [])
                        ):
                            args["_hasPost"] = True
                out = request(node, args, credentials or {})
            elif kind == "chat_input":
                out = {"text": latest_input(history)}
            elif kind == "wildcards_read":
                text, cards = bank_text(root, node.get("bank", ""))
                out = {"text": text, "count": str(len(cards))}
            elif kind == "wildcards_write":
                if not args.get("text", "").strip():
                    raise WorkflowError("Connect a wildcards bank text to write.")
                plan = parse_bank(args["text"], node.get("bank", ""))
                allow = node.get("allowDelete", True)
                check_plan(root, node.get("bank", ""), plan, allow)
                for other, (other_bank, _plan, _allow) in pending_banks.items():
                    if other_bank == node.get("bank", ""):
                        raise WorkflowError(
                            "Use only one Write Wildcards Bank node per bank in a run."
                        )
                pending_banks[key] = (node.get("bank", ""), plan, allow)
                out = {
                    "report": (
                        f"Validated {len(plan.files)} file(s) and "
                        f"{len(plan.delete_files) + len(plan.delete_folders)} deletion(s)."
                    ),
                    "files": str(len(plan.files)),
                    "deleted": str(len(plan.delete_files) + len(plan.delete_folders)),
                }
            elif kind == "history":
                messages = history_window(history or [], node)
                post = args.get("post", node.get("postMessage", ""))
                if post.strip():
                    posted.add(key)
                    messages.append({"role": node.get("postRole", "user"), "content": post})
                out = {"history": messages}
            elif kind == "return":
                if not args.get("text", "").strip():
                    raise WorkflowError("Connect a nonempty reply to return to Chat.")
                out = {"text": args["text"]}
            elif kind == "display":
                # The display keeps the wired text as its own content, so the
                # card still shows the result after the run is closed.
                node["text"] = args.get("text", "")
                out = {"text": node["text"]}
            else:
                # validate() restricts kinds to TITLES, every one of which is
                # handled above. Reaching this line means a dispatch is missing.
                raise WorkflowError(f"'{kind}' is not a runnable node kind.")
            if any(
                isinstance(v, str) and len(v) > LIMIT
                for port, v in out.items()
                if kind not in IMAGE_KINDS or port != "image"
            ):
                raise WorkflowError("Text exceeds two million characters.")
            if kind == "history":
                budget += sum(len(msg["content"]) for msg in messages)
            else:
                for port, value in out.items():
                    if not isinstance(value, str):
                        continue
                    if kind in IMAGE_KINDS and port == "image":
                        if id(value) in counted_images:
                            continue
                        counted_images.add(id(value))
                    budget += len(value)
            if budget > 64_000_000:
                raise WorkflowError("Workflow output is too large.")
            results[key] = out
        except WorkflowError as exc:
            raise WorkflowError(f"{node['label']}: {exc}") from None
    if cancel and cancel.is_set():
        raise WorkflowError("Run cancelled.")
    validate(graph)
    if pending_images:
        try:
            cards = {n["id"] for n in graph["nodes"] if n["kind"] == "write_st_card"}
            saved = save_images(root, pending_images, cards=cards)
        except OSError:
            raise WorkflowError(
                "Cannot write to images/. Check permissions and free space."
            ) from None
        for key, name in saved.items():
            results[key]["filename"] = name
        log.info("Saved %d image(s) to images/", len(saved))
    if pending_texts:
        try:
            saved = save_texts(root, pending_texts)
        except OSError:
            raise WorkflowError(
                "Cannot write to exports/. Check permissions and free space."
            ) from None
        for key, name in saved.items():
            results[key]["filename"] = name
        log.info("Saved %d text file(s) to exports/", len(saved))
    if pending_banks:
        for key, (bank, plan, allow) in pending_banks.items():
            try:
                report = apply_bank(root, bank, plan, allow)
            except OSError:
                raise WorkflowError(
                    "Cannot write to wildcards/. Check permissions and free space."
                ) from None
            results[key]["report"] = report.text
            results[key]["files"] = str(report.files)
            results[key]["deleted"] = str(report.deleted_files + report.deleted_folders)
        log.info("Updated %d wildcards bank(s)", len(pending_banks))
    return graph, results
