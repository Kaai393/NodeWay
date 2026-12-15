"""The deterministic workflow executor and optional remote chat-completion transport."""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import ssl
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener, HTTPSHandler
from xml.dom import minidom
from xml.parsers.expat import ExpatError

from .model import MAX_BYTES, PROVIDERS, WorkflowError, clean_tags, order, validate

log = logging.getLogger(__name__)
LIMIT = 2_000_000


def parse_xml(text: str, tags: list[str], first_level: bool) -> dict[str, str]:
    """Parse a fragment, including multiple roots. Never accept a DTD or entity declaration."""
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", text, flags=re.I):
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
    return {key: "\n".join(items) for key, items in found.items()}


def payload(node: dict, inputs: dict) -> dict:
    messages = []
    if inputs.get("system"):
        messages.append({"role": "system", "content": inputs["system"]})
    prompt, image = inputs.get("user", ""), inputs.get("image", "")
    if prompt or image:
        content = prompt
        if image:
            content = [{"type": "text", "text": prompt}] if prompt else []
            content.append({"type": "image_url", "image_url": {"url": image}})
        messages.append({"role": "user", "content": content})
    if not messages:
        raise WorkflowError("Connect a system message, a user message or an image.")
    if not node["model"].strip():
        raise WorkflowError("Set the model in request settings.")
    data = {"model": node["model"].strip(), "messages": messages, "stream": False}
    if "maxTokens" in node:
        data["max_completion_tokens" if node["provider"] == "OpenAI" else "max_tokens"] = node[
            "maxTokens"
        ]
    if "temperature" in node:
        data["temperature"] = node["temperature"]
    if "topP" in node:
        data["top_p"] = node["topP"]
    if node.get("jsonMode"):
        data["response_format"] = {"type": "json_object"}
    if node.get("effort"):
        if node["provider"] == "OpenRouter":
            data["reasoning"] = {"effort": node["effort"]}
        else:
            data["reasoning_effort"] = node["effort"]
    return data


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # never forward a bearer token to a different location


def completion(node: dict, inputs: dict, credentials: dict) -> dict:
    data = payload(node, inputs)
    provider = node["provider"]
    endpoint, _, variable = PROVIDERS[provider]
    if provider == "Custom":
        endpoint = credentials.get("url") or os.getenv("NODEWAY_API_URL", "")
    key = credentials.get(provider) or os.getenv(variable, "")
    if not key:
        raise WorkflowError(f"Enter a {provider} key in API settings or set {variable}.")
    url = urlsplit(endpoint)
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        raise WorkflowError("Enter the full HTTPS chat completions URL in API settings.")
    log.info("Requesting %s chat completion", provider)
    try:
        req = Request(
            endpoint,
            data=json.dumps(data, ensure_ascii=False).encode(),
            headers={
                "Authorization": "Bearer " + key.strip(),
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "NodeWay/1.0",
            },
            method="POST",
        )
        client = build_opener(HTTPSHandler(context=ssl.create_default_context()), NoRedirect())
        with client.open(req, timeout=120) as response:
            raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise WorkflowError("The API response is too large.")
        msg = json.loads(raw)["choices"][0]["message"]
        reply = msg.get("content") or ""
        thinking = msg.get("reasoning_content") or msg.get("reasoning") or ""
        if not all(isinstance(s, str) for s in (reply, thinking)) or not (reply or thinking):
            raise WorkflowError(f"{provider} returned no readable completion.")
        log.info("%s request completed", provider)
        return {"reply": reply, "thinking": thinking}
    except HTTPError as exc:
        hints = {
            400: "Check model, inputs and parameters.",
            401: "Check your API key.",
            403: "Check model access.",
            404: "Check endpoint and model.",
            429: "Check quota or retry later.",
        }
        raise WorkflowError(
            f"{provider}: HTTP {exc.code}. " + hints.get(exc.code, "The provider rejected the request.")
        ) from None
    except (URLError, OSError) as exc:
        raise WorkflowError(
            f"{provider} connection failed ({type(exc).__name__}). Check your network and TLS settings."
        ) from None
    except WorkflowError:
        raise
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        raise WorkflowError(f"{provider}: invalid request or unexpected API response.") from None


def execute(
    doc: dict, credentials=None, report=lambda node: None, request=completion
) -> tuple[dict, dict]:
    """Return an updated copy plus per-port results. No partial edits on failure."""
    graph = copy.deepcopy(validate(doc))
    results = {}
    links = {}
    for link in graph["links"]:
        links.setdefault(link["to"], []).append(link)
    budget = 0
    for node in order(graph):
        key, kind = node["id"], node["kind"]
        report(node)
        args = {link["input"]: results[link["from"]][link["port"]] for link in links.get(key, [])}
        try:
            if kind == "text":
                out = {"text": node.get("text", "")}
            elif kind in ("image", "generate"):
                # Generation is deliberately a placeholder. A manually loaded preview can flow downstream.
                out = {"image": node.get("image", "")}
            elif kind == "combine":
                pieces = []
                size = 0
                for row in node["entries"]:
                    if row["id"] in args:
                        part = row["prefix"] + args[row["id"]] + row["postfix"]
                        size += len(part)
                        if size > LIMIT:
                            raise WorkflowError("Combined text exceeds the text limit.")
                        pieces.append(part)
                out = {"text": node.get("separator", "\n\n").join(pieces)}
            elif kind == "xml":
                out = parse_xml(args.get("text", ""), node["tags"], node.get("firstLevel", False))
                node["tags"] = list(out)
            elif kind == "llm":
                out = request(node, args, credentials or {})
            else:
                node["text"] = args.get("text", "")
                out = {"text": node["text"]}
            if kind not in ("image", "generate") and any(len(s) > LIMIT for s in out.values()):
                raise WorkflowError("Text exceeds two million characters.")
            budget += sum(map(len, out.values()))
            if budget > 64_000_000:
                raise WorkflowError("Workflow output is too large.")
            results[key] = out
        except WorkflowError as exc:
            raise WorkflowError(f"{node['label']}: {exc}") from None
    return graph, results
