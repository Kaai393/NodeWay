"""Read-only example graphs, never auto-installed into a personal library."""

from .model import WorkflowError, uid, validate
from .storage import ROOT, read_json

# Short label, palette icon and guidance. Only these fixed files may be opened.
EXAMPLES = {
    "prompt-builder": (
        "Prompt builder",
        "combine",
        "Edit four sections in Lite and run offline. Save to keep your text.",
    ),
    "text-cleanup": (
        "Text cleanup",
        "replace",
        "Collapse spacing, mask e-mail addresses and measure the draft. Runs fully offline.",
    ),
    "random-prompt": (
        "Random prompt parts",
        "shuffle",
        "Tidy an artist list, draw three names at random and join them to a subject. Fully offline.",
    ),
    "word-counts": (
        "Word counts",
        "wordfreq",
        "Wrap the draft to tidy margins, number the lines and rank the most common words. Fully offline.",
    ),
    "text-templates": (
        "Text templates",
        "template",
        "Assemble a brief from three inputs, then keep the top lines. Fully offline.",
    ),
    "interleave-drafts": (
        "Alternating drafts",
        "interleave",
        "Center a title, weave two drafts line by line and measure the result. Fully offline.",
    ),
    "tag-cleanup": (
        "Tag cleanup",
        "split",
        "Split a copied tag line, drop the unwanted tags, sort and rejoin. Fully offline.",
    ),
    "file-diff": (
        "File diff",
        "diff",
        "Compare two text files line by line and read every change. Fully offline.",
    ),
    "wildcards-gardener": (
        "Wildcards gardener",
        "wildcards_read",
        "Send the wildcards bank to an LLM with the full update protocol, then write the reply back and apply deletions.",
    ),
    "json-reply": (
        "JSON reply",
        "jsonfmt",
        "Ask for a strict JSON object, check the reply and print it pretty. Connect your API to run.",
    ),
    "simple-chat": (
        "Simple Chat",
        "chat",
        "Select a model in Chat and send a message. The conversation is kept with this workflow.",
    ),
    "compare-style": (
        "Compare style",
        "compare",
        "Choose two different images in Lite. Use a model that supports two images per request.",
    ),
    "illustrate-a-card": (
        "Illustrate a card",
        "read_st_card",
        "Load a SillyTavern PNG in Lite. One vision request, then four Anima Turbo images.",
    ),
    "anima-variations": (
        "Anima variations",
        "anima",
        "Edit the seed in Lite. One hosted LLM call, then four Anima images in Gallery.",
    ),
    "image-to-krea": (
        "Image to Krea 2",
        "krea",
        "Choose an image and vision model in Lite. One vision call and one Krea 2 image.",
    ),
    "style-and-content": (
        "Style & content",
        "image",
        "In Lite, add style first and content second. Use a model with two-image support.",
    ),
}


def open_example(key):
    if key not in EXAMPLES:
        raise WorkflowError("Unknown example.")
    path = ROOT / "examples" / (key + ".json")
    if path.resolve() != path or not path.is_file():
        raise WorkflowError("Missing example. Extract the complete NodeWay folder.")
    return {**validate(read_json(path)), "id": uid()}
