# NodeWay

A portable, node-based text processor and optional remote LLM client. Compose a document, build prompts, extract XML blocks or connect a vision API. No local models, daemon, database or browser required.

![NodeWay desktop editor with the Story Composer workflow](docs/editor.png)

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
3. Click the label on a text node or use its `…` menu. Mark **Available in Lite Mode** to include an input or output in **Lite**. Both views use the same graph and Run action. The Chat tab is reserved and does not initiate requests.
4. Save with Ctrl+S. The title menu provides rename, Save as, **Save as preset**, import and export. Expand **Presets** in the Workflow Library to see your templates. Opening a preset creates a new working copy without changing the template. Right-click library entries to export or delete. Ctrl+N starts a new workflow, Ctrl+O imports JSON. Ctrl+Z and Ctrl+Y undo/redo. F1 shows help.

## Nodes

- **Text Input** stores free-form Unicode text and an editable label. **Text Display** shows the last run and copies plain text.
- **Combine** preserves row order. Click a source row to set its position, prefix and postfix or remove it. Add as many rows as needed (safety limit: 500); disconnected rows are ignored. Separators include a blank line, newline, space, comma, none and custom text.
- **XML Parser** accepts a well-formed fragment with multiple adjacent roots. A run discovers tag names. Preset output ports can be created ahead of time, with or without angle brackets. Repeated tags are joined by newlines. Text inside nested elements belongs to the enclosing text. First-level mode does not create separate nested outputs. Missing preset tags return empty text. DTDs and custom entities are disabled.
- **Image Input** takes a file or a pasted clipboard image. **Image Generation** is intentionally a placeholder: a prompt can connect, but nothing is generated. Load a preview image manually to test the output. Use `…` next to Paste to view full-screen, copy or save a PNG to `images/`.
- **LLM Request** accepts system and/or user text, plus an optional image for a vision-capable model. Choose a provider and model ID in Request settings. Optional fields include maximum tokens, temperature, top P, reasoning effort and JSON object mode. Support depends on the provider. Only explicit Run sends a request. Connect Reply or Thinking to a Text Display; Thinking is populated only when the provider returns `reasoning_content` or `reasoning`. The node menu also lets you inspect the most recent run.

### API credentials

Under **API settings**, enter keys for this session, or set environment variables before launch. Supported: `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `DEEPSEEK_API_KEY`. For a different OpenAI-compatible hosted service, use **Custom**, `NODEWAY_API_KEY` and `NODEWAY_API_URL` (the full HTTPS chat-completions endpoint). URLs and credentials are not taken from imported graphs. Keys are never written to workflow files or the recovery file. Requests use HTTPS with certificate verification, no redirect and a 120-second socket timeout. There is no local model integration.

Review imported graphs before pressing Run. Requests may cost money. Connected text and images go to the selected provider. JSON exports include inputs, embedded images and cached Text Display results; review them before sharing. Avoid putting secrets in text nodes. The desktop log records errors and API status, not request/response bodies or authorization headers.

## Portable data

All paths are relative to `nw.py`, independent of the working directory. The first launch creates `workflows/`, `presets/`, `images/`, `logs/` (rotating `nodeway.log`), and `config/` (recovery snapshot and example-installation marker). JSON is UTF-8. The last working copy is restored automatically; **Save** explicitly updates your library. Workflow files and recovery snapshots are written atomically. Keep a backup before deleting files. Runtime folders are ignored by Git. Example sources live in `nodeway/examples.json`.

Workflow format v1 uses `name`, `id`, `version`, `nodes` and `links`. Every link has `from`, `port`, `to` and `input`; a Combine input is a stable row ID, not an array position. The browser editor can import/export this format. Custom HTTPS endpoint configuration is desktop-only. Files are limited to 16 MiB, graphs to 300 nodes, individual text fields to 2 million characters, and embedded images to about 9 MB each. Use smaller images if a save is too large.

## Test

Run `python -m unittest discover -s tests -v` from the repository root with the environment active. Window tests use Qt offscreen, including dragging nodes, connecting sockets, pasting an image and editing in Lite. API tests mock HTTP and need no credentials.

## License

The original NodeWay source is released under the [MIT License](LICENSE). This source archive does not bundle PyQt6 or Qt. PyQt6 is separately licensed under GPLv3 or a commercial Riverbank license. Qt has its own licenses. Check their terms before redistributing a combined application or binaries.
