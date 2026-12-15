"""The Dynamic Prompts language, not a script or Jinja interpreter."""

from __future__ import annotations

import logging
from pathlib import Path

from dynamicprompts.generators import RandomPromptGenerator
from dynamicprompts.wildcards.wildcard_manager import WildcardManager

from .model import WorkflowError

log = logging.getLogger(__name__)


def expand(template: str, root: Path) -> str:
    """One draw for the entire multi-line field, allowing variables across lines."""
    if not template:
        return ""
    try:
        folder = Path(root).resolve() / "wildcards"
        if "__" in template and folder.exists():
            if folder.resolve() != folder or any(p.is_symlink() for p in folder.rglob("*")):
                raise WorkflowError("Keep wildcard files directly in wildcards/ without links.")
        # Rebuild per evaluation: edits to local wildcard files take effect on the next run.
        generator = RandomPromptGenerator(
            wildcard_manager=WildcardManager(folder), ignore_whitespace=False
        )
        samples = generator.generate(template, num_images=1)
        if not samples:
            raise WorkflowError("Dynamic Prompts returned no text. Check the choices.")
        return samples[0]
    except WorkflowError:
        raise
    except Exception as exc:
        # Parser exceptions may quote the entire prompt. Only expose position/type.
        line, col = getattr(exc, "lineno", None), getattr(exc, "col", None)
        where = f" on line {line}, column {col}" if isinstance(line, int) else ""
        log.error("Dynamic Prompts: %s%s", type(exc).__name__, where)
        raise WorkflowError(
            f"Dynamic Prompts error{where}. Check braces, variables and local wildcards."
        ) from None
