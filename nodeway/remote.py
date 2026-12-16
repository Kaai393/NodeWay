"""HTTPS transport. Never include provider bodies, URLs or keys in errors."""

from __future__ import annotations

import json
import logging
import os
import ssl
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from . import __version__
from .model import MAX_BYTES, WorkflowError

log = logging.getLogger(__name__)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def exchange(
    url, service, headers=None, data=None, *, timeout=120, method=None, binary=False, array=False
):
    try:
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
            raise WorkflowError(f"{service}: a secure HTTPS endpoint is required.")
        fields = {"User-Agent": f"NodeWay/{__version__}", **(headers or {})}
        if not binary:
            fields["Accept"] = "application/json"
        raw = None
        if data is not None:
            fields["Content-Type"] = "application/json"
            raw = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        req = Request(url, data=raw, headers=fields, method=method)
        client = build_opener(HTTPSHandler(context=ssl.create_default_context()), NoRedirect())
        with client.open(req, timeout=timeout) as response:
            raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise WorkflowError(f"{service}: API response too large.")
        if binary:
            return raw
        obj = json.loads(raw)
        if array:
            if not isinstance(obj, list):
                raise WorkflowError(f"{service}: expected a JSON array.")
            return obj
        if not isinstance(obj, dict):
            raise WorkflowError(f"{service}: expected a JSON object.")
        return obj
    except HTTPError as exc:
        hints = {
            400: "Check model, inputs and parameters.",
            401: "Check your API key.",
            403: "Check permissions, available credits and model access.",
            404: "Check the endpoint, model or job expiry.",
            429: "Check quota or retry later.",
            503: "Service unavailable. Retry later.",
        }
        log.error("%s: HTTP %d", service, exc.code)
        raise WorkflowError(
            f"{service}: HTTP {exc.code}. "
            + hints.get(exc.code, "Request refused. Check settings.")
        ) from None
    except (URLError, OSError, HTTPException) as exc:
        log.error("%s connection failed (%s)", service, type(exc).__name__)
        raise WorkflowError(
            f"{service}: connection failed. Check your network and TLS settings."
        ) from None
    except WorkflowError:
        raise
    except (ValueError, TypeError, RecursionError):
        raise WorkflowError(f"{service}: invalid request or unexpected API response.") from None


def api_base(credentials):
    value = (credentials.get("url") or os.getenv("NODEWAY_API_URL", "")).strip().rstrip("/")
    try:
        parts = urlsplit(value)
        if (
            parts.scheme == "https"
            and parts.hostname
            and parts.username is None
            and not parts.query
            and not parts.fragment
            and not any(ch.isspace() for ch in value)
        ):
            for suffix in ("/chat/completions", "/completions"):
                if parts.path.endswith(suffix):
                    return value.removesuffix(suffix)
            return value
    except ValueError:
        pass
    raise WorkflowError("Enter an HTTPS API base or completions URL in API settings.")


def authorization(credentials):
    key = credentials.get("Custom") or os.getenv("NODEWAY_API_KEY", "")
    return {"Authorization": "Bearer " + key.strip()} if key else {}


def fetch_models(credentials):
    data = exchange(
        api_base(credentials) + "/models", "Model list", authorization(credentials), timeout=25
    )
    models = data.get("data")
    if not isinstance(models, list):
        raise WorkflowError("Expected an OpenAI-compatible model list. Enter a model ID manually.")
    ids = {
        item["id"]
        for item in models
        if isinstance(item, dict)
        and isinstance(item.get("id"), str)
        and item["id"].strip()
        and len(item["id"]) <= 200
    }
    if not ids:
        raise WorkflowError("No models returned. Enter a model ID manually.")
    log.info("Loaded %d models", len(ids))
    return sorted(ids, key=str.casefold)
