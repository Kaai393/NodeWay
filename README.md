# NodeWay 2.0

A portable **desktop** workspace for conversations, text pipelines, character cards and image prompts. Open a starter and use it as a form, or open the editor to change how it works. Chat, Lite and Editor use the same graph. No browser, database server or local model runtime is required.

**[Install](#install-and-run) · [First five minutes](#first-five-minutes) · [Chat](#chat-with-or-without-a-character) · [Wildcards](#wildcards-manager) · [GitHub Desktop](#replace-the-existing-source-with-github-desktop) · [Development](docs/DEVELOPMENT.md)**

![NodeWay Chat: a conversation with Seo Yuna, the character sidebar, message versions and workflow library](docs/chat.png)

*Actual Qt windows, captured with a temporary workspace. The fictional character, dialogue and artwork illustrate the interface. No model or provider produced the example conversation.*

## Install and run

Extract the ZIP completely. Use a writable folder and **64-bit CPython 3.10–3.13** with `pip` and `venv` on a system supported by the [PySide6 wheels](https://pypi.org/project/PySide6/6.9.3/). Python 3.12 is a good choice. The first installation downloads the pinned desktop libraries from PyPI. No model weights, Qt binaries, virtual environment or credentials are in the source archive.

**Windows** — open PowerShell in the extracted `NodeWay` folder that contains `nw.py`:

```powershell
py -3.12 install.py
.\NodeWay.cmd
```

Choose a different installed Python minor version if needed. Subsequent launches only need `NodeWay.cmd`.

**macOS and Linux** — from the same folder:

```sh
python3 install.py
sh nodeway.sh
```

On Debian-based Linux install `python3-venv`, `libgl1`, `libegl1`, `libdbus-1-3`, `libxkbcommon0`, `libxkbcommon-x11-0`, `libxcb-cursor0`, `libxcb-icccm4`, `libxcb-keysyms1`, `libxcb-render-util0` and the usual Qt desktop libraries if missing. A graphical session is needed for normal use. Install a CJK system font if your OS lacks one. Sound needs a Qt-compatible audio device.

`install.py` creates a local `.venv`, runs pip against [requirements.txt](requirements.txt) and checks the five windows offscreen. Prefer a manual install? Create your own virtual environment, run `python -m pip install -r requirements.txt` there, then `python nw.py`. You can pass a workflow filename to open a working copy or `--data-dir PATH` to keep your data outside the checkout. Recreate `.venv` when moving computers.

## First five minutes

1. **Run offline.** Open **Library → Examples → Prompt builder**. In Lite, press **Run**. Both dynamic fields draw from the included Cinematic bank. Copy the combined prompt, change a field and run again. For an offline Chat path, choose **Local text chat**. It quotes each line you send; it is not a language model.
2. **Look under the hood.** Choose Editor, press **F** to fit, then double-click a node body to edit. Right-click a blank spot for the wheel, or press **Ctrl+K** to search all 56 node types. Click the **?** in the header or press **F1**, then click a control, node or socket for a short explanation. Escape cancels.
3. **Make it yours.** Use **Settings** to choose an accent, font size, spacing, background, animation, speaker volume and notification sounds. The wheel waits for a click by default. Hover selection and its delay are optional. **Ctrl+S** saves an example as your own workflow with its current conversations. Save as creates a separate ID. Presets and bundled starters always open as independent copies.

![NodeWay Editor: a real character workflow with separate coloured sockets, chat history, model, return node and the radial menu](docs/editor.png)

## Chat with or without a character

- **Simple Chat** uses a System text source, structured Chat History, an LLM Request and one Return Chat Response. **Chat with a Character** also includes [Seo Yuna](examples/assets/Yuna.png), an original radio host. Replace her with **Load card** or edit her definitions. Use the original card file, not a screenshot. PNG and JSON support legacy V1, V2 and V3. Basic CHARX import reads `card.json` and an embedded icon in memory, never scripts or linked assets.
- **Read ST Card** has a separate portrait and **17 independent text outputs**. Turn on **Show all 17 fields on canvas** to reveal the extra sockets. The included graph wires name, description, personality, scenario, opening, dialogue examples, system prompt, post-history instructions and alternatives **separately** into Character Prompt. Edit the template to reorder or omit fields. **Insert field** shows all 17 available placeholders and marks connected ones. To use another value, expose its socket, wire it and insert its placeholder. `{{char}}` and `{{user}}` are substituted as names. The opening initializes the thread; post instructions follow the selected history. The portrait, creator notes, extensions and character book are not automatically sent. Lorebook JSON is available as text, not an executable extension system.
- **Write ST Card** can use a chosen portrait and local fields, or accept a wire on each input. Wired values override local ones, even empty text. Run to create a new PNG in `images/` with base64 UTF-8 V2 `chara` and V3 `ccv3` records. Import prefers V3. A normal picture copy, re-encode or grade is not a reliable way to transfer definitions; use the card export or saved PNG.
- **API settings** accepts an OpenAI-compatible HTTPS base **including the version path** (for example `https://api.openai.com/v1`), a supported model ID and a session key. Set different model IDs on individual nodes. Blank IDs use the app default. The inspector can explicitly query the model catalog. Enable streaming, JSON responses, reasoning settings, sampling controls, stops, a request seed or prefill only when supported. Raw Text Completion uses a separate `/completions` request. There are no automatic paid retries.
- **Context** previews the request sources, draft and selected message versions without network traffic or disk writes. Read the messages in role order or switch to the Request JSON tab to inspect the payload. It labels unknown future values instead of guessing them. An unseeded wildcard may draw differently on send. **Reply path** lists the steps executed by Send and Retry. Only ancestors of the single return node run. **Run** in Lite or Editor evaluates the entire graph, including unrelated network nodes.
- **Enter** sends, **Shift+Enter** starts a new line. You can choose Ctrl+Enter instead. The paperclip and pasting a picture add actual image nodes. **Image wires are shared across this workflow’s threads** until disconnected; × leaves the source intact. A vision request accepts up to five images and re-encodes the pixels without embedded records. Check your provider’s vision limits.
- Click **+** for a new thread. Drafts and message alternatives are saved per workflow ID. Use **•••** on a message to edit, keep an alternative, quote, fork, revise in a new thread or send its text to Editor. Retry uses the prefix before the chosen reply and preserves later turns. Arrows choose which version goes to the next request. The title menu renames, copies, exports Markdown to `exports/`, or deletes the thread. Search traverses selected versions even outside the latest 48 rendered messages. A History limit counts recent **user turns**, not the number of visible bubbles.

## Editor, Lite and tasks

Connect right-hand outputs to left-hand inputs by dragging or clicking both dots. A new wire replaces only that input. Wrong types and loops are rejected. Right-click a socket or cable to disconnect it. Drag the background to pan, scroll to zoom, double-click a header to focus, click its type icon to collapse, and drag its lower-right corner to resize. **Show in Lite** makes a node accessible in the form. Ctrl-click multiple cards, then Ctrl+G to move them as a group. The group changes placement, not execution.

The wheel accepts **1–8** clockwise, arrow keys and Enter. The center or Backspace goes back. **Tasks** lets you pause dispatch, move a waiting job forward, inspect results, open a copy of a run or cancel it. Up to two runs execute concurrently, with twelve outstanding at most and one pending reply per thread. Jobs use snapshots. Changing tabs or threads never reroutes an answer. A stop can wait for a network operation to finish and cannot undo a provider charge.

| Shortcut | Action |
| --- | --- |
| Ctrl+1 … Ctrl+5 | Chat, Lite, Editor, Wildcards, Gallery |
| Ctrl+N / Ctrl+O / Ctrl+S | New, import JSON, save the current workflow or bank |
| Ctrl+Shift+S / Ctrl+Shift+N | Save as / new workflow folder |
| Ctrl+K / Ctrl+Shift+F | Add a node / find a node by type, label or content |
| Ctrl+Enter / Ctrl+J | Send, run or draw according to view / tasks |
| Ctrl+F / F5 | Search the current view / rescan the library or bank |
| F / Ctrl+0 | Fit the focused canvas / actual size |
| Ctrl+D / Delete / Ctrl+G | Duplicate / remove / group selected nodes |
| Ctrl+Z / Ctrl+Y | Undo / redo; text fields keep their own edit history |
| Arrows / Shift+arrows / Alt+arrows | Move selected nodes 8 / 40 / 1 pixels |
| Ctrl+, / F1 | Settings / explain the next thing you click |

## Wildcards Manager

A **bank** is `wildcards/` or one of its subdirectories. On a fresh workspace, [starter-banks](starter-banks) is copied there once. Switch to **Cinematic**. Choose `scenes/after-hours`, inspect its outgoing links and type `__scenes/after-hours__, __lens__` in Prompt Lab. Set a seed, draw several variations and inspect **Trace**. Change the seed to explore another path. Choose **Use in workflow** to save the bank and add a dynamic Text Input.

- Each `.txt` file contains one choice per line. Empty lines and lines beginning with `#` are ignored. `__places/river__` resolves a path; a unique filename also works. `__places/*__` samples across matching lists. Paths resolve near the referring file first, then at the root. The map uses thicker lines for repeated references. Large banks show a bounded neighbourhood; the tree and search still cover the bank.
- `{mist|rain}` makes a choice, `{2$$oak|elm|pine}` draws two distinct positions, `{3::blue|amber}` gives blue three times the weight, and `${m={rain|sun}}${m} and ${m}` reuses a draw. Expressions apply only in dynamic inputs or Prompt Lab. A seed is repeatable for the same input and bank.
- Search names and entries, add nested paths, move or rename folders, inspect backlinks, insert a reference, sort, trim or deduplicate. Renaming rewrites matching references **inside the current bank**, not external graphs or other banks. **Validate bank** reports missing or ambiguous references, loops, duplicates and empty lists. A repeated line can intentionally act as a weight.
- The bank menu imports text lists, exports a ZIP, copies a labelled bank document or restores a local backup into the draft. **Save bank** shows a diff before touching files. A changed disk snapshot blocks stale writes. Backups live under `backups/`.
- **Read Wildcards Bank** and **Write Wildcards Bank** also support model-assisted revisions. Omitted files are preserved, explicit deletes are opt-in, and even a successful workflow only **proposes** changes for review. See [the update format](docs/DEVELOPMENT.md#bank-updates).

## Images, text and starters

| Examples | What they exercise |
| --- | --- |
| Local text chat, Prompt builder, Text templates, Alternating drafts | Offline chat path, composition, templates, padding, weaving and slicing |
| Tag cleanup, Text cleanup, Word counts, Random prompt parts, File diff | Local search and replacement, extraction, splitting, filtering, shuffling, counts, normalization and comparison |
| Midnight colour grade | Offline rotation, flips, curves, colour, bloom, detail and PNG preview |
| Simple Chat, Chat with a Character, JSON reply | One chat request per run or reply |
| Compare style | One vision request with two distinct user-supplied images |
| Image to Krea 2, Style & content | One vision request, XML validation and one image request |
| Anima variations, Illustrate a card | One text or vision request, then validation of four prompts before four image jobs |
| Wildcards gardener | One chat request to propose an update to the selected bank |

The palette also includes JSON extraction (`scenes[].title`), Markdown to text, Unicode case conversion, XML / JSON / URL escaping, checksums, file I/O, image metadata tools and more. Local input files are **copied into the workflow**, not tracked by pathname. Checksum nodes compare documents; do not use them for passwords. Save Text and Save Image create new files only after all steps succeed.

**AI Horde** nodes target `Anima-Turbo-v1.1`, `Krea2-Turbo_fp8` and `MOSS-Image-SFT`. They use the service's SFW settings and request one picture at a time. Availability depends on volunteer workers and model support. Anonymous requests are shared. MOSS defaults to the anonymous queue even when you have a personal key. Check workers or fetch the sampler list in the inspector. Use Size Pick to share dimensions. A wire overrides just that dimension. Up to five LoRA nodes can supply adapter IDs, strengths and trigger words. NodeWay never downloads weights.

**Gallery** holds recent previews in memory and can browse the workspace's saved PNGs. Double-click to fit or zoom, inspect metadata, copy full-resolution pixels, save a PNG or reuse it as input. Save important pictures before closing; older previews can be evicted. Writing generation settings to PNG is opt-in. Removing metadata does not remove visible lettering or watermarks.

## Desktop field guide

[Open the original 2048 × 2048 sheet](docs/guide.png) to zoom in.

![A numbered NodeWay guide showing the chat controls, Lite form, node wheel, wildcard dependency map, image viewer, shortcuts and sample prompts](docs/guide.png)

## Data, upgrades and privacy

Personal data lives beside `nw.py` unless you set `--data-dir`. Keep `config/`, `chats/`, `workflows/`, `presets/`, `images/`, `exports/`, `logs/`, `backups/` and `wildcards/` private. These are Git-ignored. Workflows can contain texts, card definitions and pictures. Session recovery is not a substitute for a library save. Logs contain task status, not credentials or provider responses.

Keys are held in process memory. You can set `NODEWAY_API_URL`, `NODEWAY_MODEL`, `NODEWAY_API_KEY` and `STABLE_HORDE_API_KEY` in the environment. The API base and model preferences are saved locally; never put secrets in a URL. Requests use HTTPS with redirect following disabled. A graph cannot supply an API base or secret. Review unknown graphs, cards and bank proposals before use. **Connected data may leave your computer and calls can cost money.**

Back up version 1 data first. Open old workflow JSON using Ctrl+O for a fresh ID; copies of saved workflows with their original IDs can also be placed in `workflows/` alongside matching `chats/` files in a separate data folder. Review the import before saving. Version 2 writes a new schema and does not attempt a lossless conversion of every old setting or cache. Do not copy old code, settings files or virtual environments over the rewrite.

## Replace the existing source with GitHub Desktop

1. Back up your current project and personal data elsewhere. In GitHub Desktop choose **File → Clone Repository** for the existing repository you control, or open a clean checkout and **Fetch origin** / pull. Use a new branch if required by repository rules.
2. Extract `NodeWay.zip` **outside** the checkout. It contains one `NodeWay/` root and deliberately **no `.git` directory**, credentials, local history, dependency binaries or private workspace folders.
3. In the clean checkout, keep its hidden `.git` directory intact. Move the old tracked project files out of the checkout, then copy the **contents** of the extracted `NodeWay/` folder into the checkout root. Include `.gitignore`, `.gitattributes` and `.editorconfig`. `README.md` and `nw.py` should be at the top level, not in another nested folder.
4. Review **Changes** including removals. Ensure no secrets or user data are staged. Enter a summary such as “Replace desktop sources with NodeWay 2.0”, **Commit to branch**, then **Push origin**. This replaces the source tree with a normal commit, preserving history. It does not require force pushing. No remote changes are made by extraction or installation.

## Checks and licensing

With the installed environment active, run `python nw.py --check` and `python -m unittest discover -s tests -v`. The suite uses temporary data folders, simulated services and no live credits. [Development notes](docs/DEVELOPMENT.md) cover architecture, limits and reproducible documentation. Real service availability and audio hardware are not simulated guarantees.

This is a new implementation of the [NodeWay](https://github.com/LeiLeiMio393/NodeWay) concept. Source: [MIT](LICENSE). [Inter](assets/OFL.txt) is distributed under the SIL Open Font License. The original sample artwork was created for this project with generative tools. The vector graphics and synthesized notification cues are included. PySide6, Qt, Pillow and other installed packages have their own terms; review them before redistributing bundled binaries.
