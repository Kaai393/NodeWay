"""Cancellable, single-image Stable Horde jobs. Called from the workflow thread."""

from __future__ import annotations

import base64
import logging
import os
import re
import time
from threading import Event
from urllib.parse import urlsplit

from . import __version__
from .model import DEFAULT_GENERATION, HORDE_MODELS, WorkflowError
from .remote import exchange
from .sizes import horde_pixels

BASE = "https://aihorde.net/api/v2/generate/"
ANONYMOUS = "0000000000"
AGENT = {"Client-Agent": f"NodeWay:{__version__}:github.com/LeiLeiMio393/NodeWay"}
log = logging.getLogger(__name__)


def horde_key(credentials):
    return credentials.get("Horde") or os.getenv("STABLE_HORDE_API_KEY") or ANONYMOUS


def generation_payload(node, inputs, anonymous=False):
    cfg = {**DEFAULT_GENERATION, **node}
    prompt, negative = inputs.get("text", "").strip(), inputs.get("negative", "").strip()
    if not prompt:
        raise WorkflowError("Connect a nonempty prompt.")
    if negative:
        prompt += "###" + negative
    params = {
        "width": horde_pixels(inputs.get("width", cfg["width"])),
        "height": horde_pixels(inputs.get("height", cfg["height"])),
        "steps": cfg["steps"],
        "cfg_scale": cfg["cfg"],
        "n": 1,
        "sampler_name": "er_sde",
        "scheduler": "simple",
    }
    if cfg["seed"].strip():
        params["seed"] = cfg["seed"].strip()
    return {
        "models": [HORDE_MODELS[node["kind"]]],
        "params": params,
        "prompt": prompt,
        "nsfw": False,
        "censor_nsfw": True,
        "r2": False,
        "replacement_filter": cfg["replaceUnsafe"],
        "shared": anonymous or cfg["shared"],
        "allow_downgrade": cfg["downgrade"],
        "trusted_workers": cfg["trusted"],
        "slow_workers": cfg["slow"],
        "extra_slow_workers": cfg["slow"] and cfg["extraSlow"],
    }


def read_image(result):
    if result.get("censored") or result.get("state") in ("censored", "faulted"):
        raise WorkflowError("Stable Horde did not deliver an uncensored image.")
    value = result.get("img")
    if not isinstance(value, str) or not value:
        raise WorkflowError("Stable Horde returned no image.")
    try:
        if value.startswith("https://"):
            # Do not forward credentials to object storage, even for a signed URL.
            host = urlsplit(value).hostname or ""
            if not host.endswith(
                (".r2.cloudflarestorage.com", ".r2.dev", ".aihorde.net", ".stablehorde.net")
            ):
                raise WorkflowError("Unexpected image storage host.")
            data = exchange(value, "Image download", timeout=40, binary=True)
        else:
            encoded = value.partition(",")[2] if value.startswith("data:") else value
            data = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise WorkflowError("Invalid Stable Horde image encoding.") from None
    if len(data) > 8_999_970:
        raise WorkflowError("Image exceeds 9 MB. Try a smaller resolution.")
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        fmt = "webp"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        fmt = "png"
    elif data.startswith(b"\xff\xd8\xff"):
        fmt = "jpeg"
    else:
        raise WorkflowError("Unrecognized Stable Horde image format.")
    return f"data:image/{fmt};base64," + base64.b64encode(data).decode("ascii")


def generate_image(node, inputs, credentials, *, cancel=None, progress=lambda message: None):
    stop = cancel or Event()
    key = horde_key(credentials)
    data = generation_payload(node, inputs, key == ANONYMOUS)
    log.info("Submitting %s to Stable Horde", data["models"][0])
    job = exchange(BASE + "async", "Stable Horde", {**AGENT, "apikey": key}, data, timeout=45)
    job_id = job.get("id")
    if not isinstance(job_id, str) or not re.fullmatch(r"[a-zA-Z0-9-]{1,80}", job_id):
        raise WorkflowError("Stable Horde did not return a job ID.")
    status_url = BASE + "status/" + job_id
    deadline = time.monotonic() + 600
    progress("Stable Horde: waiting for a worker...")
    try:
        while time.monotonic() < deadline:
            if stop.wait(2.0):
                raise WorkflowError("Run cancelled.")
            status = exchange(BASE + "check/" + job_id, "Stable Horde", AGENT, timeout=30)
            if status.get("faulted"):
                raise WorkflowError(
                    "Stable Horde could not complete the job. Try another model or size."
                )
            if status.get("done"):
                break
            if status.get("is_possible") is False:
                progress("Stable Horde: no compatible worker available yet. Wait or cancel.")
            elif status.get("processing"):
                progress("Stable Horde: generating image...")
            else:
                pos, delay = status.get("queue_position"), status.get("wait_time")
                if isinstance(pos, int) and isinstance(delay, int):
                    progress(f"Stable Horde: queue {pos}, estimated wait {delay}s")
        else:
            raise WorkflowError("Stable Horde timed out after 10 minutes. Retry later.")
    except WorkflowError:
        try:
            exchange(status_url, "Stable Horde", AGENT, method="DELETE", timeout=8)
        except WorkflowError:
            log.warning("Could not remove job from queue")
        raise
    response = exchange(status_url, "Stable Horde", AGENT, timeout=45)
    images = response.get("generations")
    if (
        response.get("faulted")
        or not isinstance(images, list)
        or not images
        or not isinstance(images[0], dict)
    ):
        raise WorkflowError("Stable Horde finished without an image.")
    image = read_image(images[0])
    log.info("Stable Horde generation received")
    return image
