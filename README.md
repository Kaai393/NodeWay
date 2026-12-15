# NodeWay 1.1.1

A portable, node-based text processor, chat client and Stable Horde image editor. Compose a document or extract XML entirely offline. For generation, connect a hosted OpenAI-compatible API or use Stable Horde. No local models, daemon, database or browser required.

![NodeWay desktop editor](docs/editor.png)

## Fixed in 1.1.1

The previously published 1.1.0 archive tried to read a missing `nodeway/valley.webp` while installing examples. This release includes the preview. A missing preview, broken example, or missing example manifest no longer blocks the library from opening. First launch skips existing files, including work from a partially completed install. `python nw.py --check` opens and closes the editor offscreen against a temporary empty library. It does not contact a model or write to your personal library.

To upgrade, back up the old folder and extract this release to a new folder. Copy only your portable data directories (see below), **not** the old Python files, old .git folder or virtual environment. If an earlier extraction failed before creating a session, simply launch the new copy. Logs are in `logs/nodeway.log`.

## Use GitHub Desktop

1. Fully extract **NodeWay.zip**. Select the **NodeWay** directory containing `nw.py`, `nodeway/`, `README.md` and the hidden `.git/` directory. Do not open the ZIP or select its parent folder. This release already contains one local commit on `main`, with no remote or hooks. Nothing is published automatically.
2. Choose **File → Add Local Repository** in GitHub Desktop and select that directory. For a repository that does not exist on GitHub, choose **Publish repository**. A clean Changes tab is normal: the files are already committed.
3. If you **already created an empty remote**, do not publish a second repository. Use Repository → Open in Terminal, then `git remote add origin https://github.com/OWNER/REPOSITORY.git` (replace both names) and `git push -u origin main`. Use an empty remote without an initial README or license. Do not force push over existing work.

GitHub's normal “Download ZIP” is a source snapshot, not a clone. Some extractors also omit dot folders. Check with `git rev-parse --show-toplevel` from the extracted directory. If `.git` is absent, choose **create a repository here** when Desktop offers it, or run `git init -b main`, `git add .` and `git commit -m "Initial NodeWay source"` in that directory before adding it. Do not nest it inside another Git worktree. Check the files to be shared: runtime folders, API settings and local environments are ignored.

## Run from source

Extract this entire repository into **a writable folder**. Use CPython 3.10.0 (or a newer 3.10+ release) with pip. From the folder containing `nw.py`:

**Windows PowerShell**

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe nw.py
```

**macOS / Linux**

```sh
python3.10 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python nw.py
```

If your Python environment already has the dependencies, run `python nw.py` directly. You can optionally pass a workflow JSON path. Linux requires the usual Qt 6 desktop libraries, including OpenGL and the XCB cursor library when using X11 (e.g. `libgl1`, `libxkbcommon-x11-0`, `libxcb-cursor0` on Debian). Use a matching wheel platform. When moving to a different computer, copy the folder without `.venv` and recreate the environment there.

## First workflow

1. Open **Story Composer**, change Setting or Character and press **Run** (Ctrl+Enter). No internet or key is needed. Copy the result from Text Display.
2. Add nodes from Node Palette, Add Node or the canvas context menu. Move a node by dragging the header. Drag blank space to pan, scroll to zoom, press F to fit. Connect by dragging between dots or clicking two dots. Right-click a dot to disconnect. Esc cancels. An output can feed several nodes; replacing a source affects only that input. Graph loops and type mismatches are rejected.
3. Click the label on a text node or use its `…` menu. Mark **Available in Lite Mode** to include an input or output in **Lite**. Both views use the same graph and Run action.
4. Save with Ctrl+S. The title menu provides rename, Save as, **Save as preset**, import and export. Expand **Presets** in the Workflow Library to see your templates. Opening a preset creates a new working copy without changing the template. Right-click library entries to export or delete. Ctrl+N starts a new workflow, Ctrl+O imports JSON. Ctrl+Z and Ctrl+Y undo/redo. F1 shows help.

## Nodes

- **Text Input** stores free-form Unicode text and an editable label. **Text Display** shows the last run and copies plain text.
- **Combine** preserves row order. Click a source row to set its position, prefix and postfix or remove it. Add as many rows as needed (safety limit: 500); disconnected rows are ignored. Separators include a blank line, newline, space, comma, none and custom text.
- **XML Parser** accepts a well-formed fragment with multiple adjacent roots. A run discovers tag names. Preset output ports can be created ahead of time, with or without angle brackets. Repeated tags are joined by newlines. Text inside nested elements belongs to the enclosing text. First-level mode does not create separate nested outputs. Missing preset tags return empty text. DTDs and custom entities are disabled.
- **Image Input** takes a file or a pasted clipboard image. Its optional Caption output is plain, editable text. Wire it to Combine to compose an illustrated scene entirely offline. Its separate Image output is for vision models. **Image Generation** is a manual preview placeholder; it never makes a request. The separately named Anima and Krea nodes and Chat Assistant remain available for compatibility with 1.1 workflows. Use the image actions menu to view full-screen, copy or save a PNG to `images/`.
- **LLM Request** accepts system and/or user text, a structured History input and an optional image for a vision-capable model. Set a model ID under **Request settings**, or press **Fetch models** to load an editable dropdown from `GET /models`. Optional fields include max tokens (choose `max_tokens` or `max_completion_tokens`), temperature, top P, reasoning effort and JSON object mode. Leave unsupported options on Default. Connect Reply or Thinking to Text Display. Thinking is populated only when the provider returns `reasoning_content` or `reasoning`.

## Chat

Open **Chat Assistant**, configure the LLM endpoint and model, then switch to **Chat**. Enter sends, Shift+Enter inserts a new line. Edit, copy or delete any message. **Retry** on a reply re-runs just the prefix before that answer and adds an alternate. Use the left and right arrows to swipe between variants. Edits and swipes affect future requests without deleting later turns. After a failed request, retry the last user message. **Clear chat** deletes the transcript for this workflow.

**Chat History** emits the selected user/assistant messages, not a flattened prompt. Fan out History to multiple LLM Request nodes. Each node sends its System input first, then History, then its optional User and image inputs. Use **Post-history message** to append a user or system instruction after history; a connected Post input overrides its text. For a second pass, connect the first Reply to the second User input. Connect the final text to one **Return Chat Response**. Send and Retry run only that node's dependencies. Editor and Lite Run evaluate the whole graph and append any returned answer. The chat is local to this workflow ID and is not part of its JSON export.

## Stable Horde

**Scene Illustrator** includes a bundled sample image, not a live API result. Edit its inputs, press **Run** and confirm to replace it. Try the **Krea 2 landscape** preset for an example with a negative prompt. Each node produces one image; route it to an LLM's Image port for a vision pass. Use the image menu beside Generation settings to view, copy, clear or save it.

- **Anima Turbo** uses `Anima-Turbo-v1.1`. **Krea 2 Turbo** uses `Krea2-Turbo_fp8`. Defaults: 1024 x 1024, 8 steps, CFG 1, `er_sde`, `simple`, random seed, slow workers allowed and automatic downgrade enabled. These target the no-upfront-kudos limits; worker availability, costs and limits can change. They do not guarantee free priority or delivery.
- **Generation settings** lets you change dimensions (multiples of 64), steps, guidance, seed, unsafe-word replacement, sharing with LAION, worker options and downgrading. The negative prompt is optional. Generation requests use the service's SFW settings. Anonymous requests use `0000000000`, have low priority and are always shared. Review the model licenses before using images commercially.
- The app submits, polls, then retrieves the result via [AI Horde v2](https://aihorde.net/api/). Cancel stops queued work after the current network operation. A request already processed may still incur costs. Jobs time out after ten minutes.

### API credentials

Under **API settings** enter an HTTPS OpenAI-compatible base URL ending in e.g. `/v1` or a full `/chat/completions` URL and the corresponding bearer key. Only the custom format is supported. Old provider nodes keep their model ID but use this endpoint. The LLM key is session-only. **The URL and Stable Horde key are stored as plain text in `config/settings.json`** for portability. Protect this folder. To avoid saving keys, leave the relevant fields blank and set `NODEWAY_API_URL`, `NODEWAY_API_KEY` and/or `STABLE_HORDE_API_KEY` before launch. URLs and credentials never come from graphs. HTTPS uses certificate verification, no redirects and bounded responses. There is no local model integration.

Review imported graphs before pressing Run or sending a chat. Requests may cost money. Connected inputs go to the configured provider or community workers. Never submit sensitive material. Exports include inputs, embedded images and cached Text Display results, which may contain chat-derived content. The application log records errors and API status, not request/response bodies or authorization headers.

## Portable data

All paths are relative to `nw.py`, independent of the working directory. The first launch creates `workflows/`, `presets/`, `images/`, `chats/`, `logs/` (rotating `nodeway.log`), and `config/` (settings, recovery snapshot and example-installation markers). JSON is UTF-8. The last working copy is restored automatically; **Save** explicitly updates your library. Writes are atomic. Keep a backup before deleting files. Deleting a workflow also removes its chat. Runtime folders are ignored by Git. Example sources live in `nodeway/examples.json` and `nodeway/valley.webp`.

Workflow format v1 uses `name`, `id`, `version`, `nodes` and `links`. Every link has `from`, `port`, `to` and `input`; a Combine input is a stable row ID, not an array position. Files are limited to 16 MiB, graphs to 300 nodes, individual text fields to 2 million characters, and embedded images to about 9 MB each. Use smaller images if a save is too large. Keep the Git-ignored runtime folders out of any source archive.

## Test

Run `python -m unittest discover -s tests -v` from the repository root with the environment active. Window tests use Qt offscreen and cover the graph, Lite, model picker, chat controls and cancellation. API tests mock HTTP and need no credentials.

## License

The original NodeWay source is released under the [MIT License](LICENSE). This source archive does not bundle PyQt6 or Qt. PyQt6 is separately licensed under GPLv3 or a commercial Riverbank license. Qt has its own licenses. Check their terms before redistributing a combined application or binaries.
