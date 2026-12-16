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
from .metadata import write_parameters
from .model import (
    DEFAULT_SAMPLER,
    HORDE_MODELS,
    LORA_DEFAULTS,
    LORA_PORTS,
    SAMPLER_NAME,
    WorkflowError,
    generation_defaults,
)
from .remote import exchange
from .sizes import horde_pixels

API = "https://aihorde.net/api/v2/"
BASE = API + "generate/"
ANONYMOUS = "0000000000"
AGENT = {"Client-Agent": f"NodeWay:{__version__}:github.com/LeiLeiMio393/NodeWay"}
log = logging.getLogger(__name__)

# Offline snapshot of the public sampler contract, not a per-model guarantee.
SAMPLERS = """
DDIM ddpm deis dpmpp_2m_cfg_pp dpmpp_2m_sde dpmpp_2m_sde_heun dpmpp_2s_ancestral_cfg_pp
dpmpp_3m_sde dpmsolver er_sde euler_ancestral_cfg_pp euler_cfg_pp exp_heun_2_x0
exp_heun_2_x0_sde gradient_estimation gradient_estimation_cfg_pp heunpp2 ipndm ipndm_v
k_dpm_2 k_dpm_2_a k_dpm_adaptive k_dpm_fast k_dpmpp_2m k_dpmpp_2s_a k_dpmpp_sde k_euler
k_euler_a k_heun k_lms lcm res_multistep res_multistep_ancestral
res_multistep_ancestral_cfg_pp res_multistep_cfg_pp sa_solver sa_solver_pece seeds_2
seeds_3 uni_pc uni_pc_bh2
""".split()
SCHEDULER = "simple"


def fetch_workers():
    """Read the public image catalog without sending a key, prompt or generation."""
    rows = exchange(
        API + "status/models?type=image", "Horde workers", AGENT, timeout=15, array=True
    )
    result = []
    for row in rows:
        if not isinstance(row, dict) or row.get("name") not in HORDE_MODELS.values():
            continue
        count = row.get("count")
        if type(count) is int and count >= 0:
            result.append((row["name"], count))
    return result


def fetch_samplers():
    """Public metadata only. Never forward either provider's credentials."""
    data = exchange(API + "status/sampler_constraints", "Horde samplers", AGENT, timeout=20)
    catalog = data.get("samplers")
    constraints = data.get("hard_constraints", {})
    if not isinstance(catalog, dict) or not isinstance(constraints, dict):
        raise WorkflowError("Unexpected sampler list. Kept the existing choices.")
    rejected = constraints.get("rejected_sampler_scheduler_pairings", [])
    if not isinstance(rejected, list):
        raise WorkflowError("Unexpected sampler constraints. Kept the existing choices.")
    excluded = {
        pair["sampler"]
        for pair in rejected
        if isinstance(pair, dict)
        and pair.get("scheduler") == SCHEDULER
        and isinstance(pair.get("sampler"), str)
    }
    names = [
        name
        for name, details in catalog.items()
        if SAMPLER_NAME.fullmatch(name) and isinstance(details, dict) and name not in excluded
    ]
    if not 1 <= len(names) <= 1024:
        raise WorkflowError("No usable sampler list. Kept the existing choices.")
    log.info("Loaded %d Stable Horde samplers", len(names))
    return sorted(names, key=str.casefold)


def horde_key(credentials, node=None):
    if node and node.get("useAnonymous", node["kind"] == "moss"):
        return ANONYMOUS
    return credentials.get("Horde") or os.getenv("STABLE_HORDE_API_KEY") or ANONYMOUS


def adapters(inputs):
    """Return the wire payload and literal triggers separately, in socket order."""
    if any(key.startswith("lora") and key not in LORA_PORTS for key in inputs):
        raise WorkflowError(f"Stable Horde accepts at most {len(LORA_PORTS)} LoRAs per image.")
    loras, triggers = [], []
    for index, port in enumerate(LORA_PORTS, 1):
        if port not in inputs:
            continue
        value = {**LORA_DEFAULTS, **inputs[port]}
        if not value["loraEnabled"]:
            continue
        name = value["loraName"].strip()
        if not name:
            raise WorkflowError(f"LoRA {index}: enter a name or Civitai ID, or disable the LoRA.")
        if value["isVersion"] and not re.fullmatch(r"[0-9]+", name):
            raise WorkflowError(f"LoRA {index}: use a numeric Civitai version ID.")
        loras.append(
            {
                "name": name,
                "model": value["modelWeight"],
                "clip": value["clipWeight"],
                "is_version": value["isVersion"],
            }
        )
        trigger = value["triggerWords"].strip()
        if "###" in trigger:
            raise WorkflowError(
                f"LoRA {index}: remove the negative prompt delimiter from triggers."
            )
        if trigger:
            triggers.append(trigger)
    return loras, triggers


def generation_payload(node, inputs, anonymous=False):
    cfg = {**generation_defaults(node["kind"]), **node}
    prompt, negative = inputs.get("text", "").strip(), inputs.get("negative", "").strip()
    if not prompt:
        raise WorkflowError("Connect a nonempty prompt.")
    loras, triggers = adapters(inputs)
    if triggers:
        # The prompt wire may itself contain the Horde negative separator.
        positive, sep, tail = prompt.partition("###")
        prompt = ", ".join([positive.rstrip(), *triggers]) + sep + tail
    if negative:
        prompt += "###" + negative
    if len(prompt.split()) > 7500:
        raise WorkflowError("The combined Stable Horde prompt exceeds 7,500 words.")
    params = {
        "width": horde_pixels(inputs.get("width", cfg["width"])),
        "height": horde_pixels(inputs.get("height", cfg["height"])),
        "steps": cfg["steps"],
        "cfg_scale": cfg["cfg"],
        "n": 1,
        "sampler_name": cfg["sampler"] or DEFAULT_SAMPLER,
        "scheduler": SCHEDULER,
    }
    if loras:
        params["loras"] = loras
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
        "shared": anonymous or cfg["useAnonymous"] or cfg["shared"],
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
    key = horde_key(credentials, node)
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
    for item in images[0].get("gen_metadata") or []:
        if (
            isinstance(item, dict)
            and item.get("type") == "lora"
            and item.get("value") in ("download_failed", "parse_failed", "baseline_mismatch")
        ):
            log.warning("Stable Horde worker could not apply a LoRA: %s", item["value"])
            progress("Stable Horde: a LoRA was not applied. Check Logs for details.")
    log.info("Stable Horde generation received")
    return write_parameters(image, data, images[0]) if node.get("writeMetadata") else image
