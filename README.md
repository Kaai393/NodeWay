# NodeWay 1.2.0

A portable, node-based text editor and LLM client for **Python 3.10 and PyQt6**. Compose a document, extract XML, sample a prompt or resize an image offline. Connect an OpenAI-compatible HTTPS endpoint or Stable Horde when you want generation. There are no local model backends.

![NodeWay Editor with a small text workflow](docs/editor.png)

The screenshot shows a working session. **First launch is empty.** No example workflows or presets are shipped or installed. Existing user files are not deleted. This release continues [NodeWay 1.1.1](https://github.com/LeiLeiMio393/NodeWay) and reads version 1 workflow JSON.

## Install and run

Extract **NodeWay.zip** completely. Open a terminal in the writable **NodeWay** folder containing `nw.py`. Use CPython 3.10.0 or a newer compatible version with pip and venv. The virtual environment is local to this folder. The source distribution does not include Python or Qt binaries.

### Windows PowerShell

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-cache-dir -r requirements.txt
.\.venv\Scripts\python.exe nw.py
```

### macOS and Linux

```sh
python3.10 -m venv .venv
.venv/bin/python -m pip install --no-cache-dir -r requirements.txt
.venv/bin/python nw.py
```

With an environment that already has the dependencies, run `python nw.py`. A JSON filename can be passed as an argument. On Linux, use a graphical session with the usual Qt libraries, including OpenGL, EGL, D-Bus and xkbcommon. X11 also needs the XCB libraries, including `libxcb-cursor0` on Debian. Use a platform supported by the Qt wheels. When moving machines, recreate `.venv` instead of copying it.

To upgrade, extract to a fresh directory. Back up your old folder. Copy only the portable data directories you want to keep, not old code, `.git` or `.venv`. Do not copy old workflows or presets if you want an empty library. A previous working copy can be restored from `config/session.json` independently of the library.

## First workflow

1. Double-click the empty canvas to add **Text Input**. Enter `Good {morning|evening}!` and enable **Dynamic prompts**.
2. Use the Node Palette or **Ctrl+K** to add **Text Display**. Drag the first node’s right-hand dot to the second node’s left-hand dot. Alternatively, click each dot once.
3. Press **Run** or **Ctrl+Enter**. Copy the result with **Copy**. Run again to draw another choice. A random draw can repeat. Disable the checkbox to send the exact original string.
4. Use the title menu to rename your workflow and **Ctrl+S** to save it to the Workflow Library. **Save as** creates a new ID. **Save as preset** stores a reusable template. Opening a preset creates a working copy; it does not modify the template.

## Editor and Lite

Drag a header to move a node, drag blank space to pan, and scroll to zoom. **F** fits the graph. Use **Add Node**, the palette, or the canvas context menu. Click a text label or use **…** to rename a node. The menu also offers duplication, last-result inspection and deletion. One output can feed multiple inputs. A new connection replaces just that input’s wire. Invalid types and cycles are rejected. Right-click a dot to disconnect; Esc cancels a pending wire.

Mark **Available in Lite Mode** in a node’s menu to include it in **Lite**. The editor and form share inputs, settings, outputs and the Run action. No separate copy of the graph is created.

Use **Ctrl+N** for a new workflow, **Ctrl+O** for JSON import, **Ctrl+D** to duplicate a selected node, **Ctrl+Z** and **Ctrl+Y** for undo and redo. **Ctrl+F** searches the library or Chat. **F1** opens help. Right-click a library item to export or delete it. Deleting a saved workflow also deletes its chat. Import assigns a fresh ID. Export creates a separate JSON file under `exports/`; existing copies are never overwritten.

## Text and prompts

- **Text Input** passes literal Unicode text by default. With **Dynamic prompts** enabled, [dynamicprompts](https://github.com/adieyal/dynamicprompts) samples the multiline field once per execution, before downstream nodes run. All connections from that input receive the same sample. The template remains editable and is saved unchanged. Inspect the last result from the node menu.
- Use `{rain|snow}` for a choice, `{{red|blue} stone|silver}` for nested choices, `{2$$oak|pine|elm}` for multiple choices or `__places__` for a UTF-8 file at `wildcards/places.txt`, one option per line. Variables can span lines. The library’s comment and escape rules apply only when enabled. Use literal mode for code or prose containing syntax that you do not want processed. Keep wildcard files local; they are not embedded in JSON.
- **Combine** preserves row order. Click a row to edit its position, prefix and postfix. Each row identifies its connected node. Add rows as needed; disconnected rows are ignored. Choose a separator or enter a custom one, using `\n` for a line break.
- **XML Parser** accepts well-formed fragments with adjacent roots. Run once to discover tag names, or set outputs in advance with names such as `title, body` or `<title>`. Repeats are joined by newlines. Missing outputs return empty strings. First-level mode skips separate nested outputs but retains their text in the enclosing block. DTDs and custom entities are disabled.
- **Text Display** shows the last completed run and copies plain text.

## Image processing

- **Image Input** accepts a file or a clipboard image. Choose **Resize down** and limit the **longest side** or **shortest side** in pixels, or choose **megapixels** (1 MP = 1,000,000 pixels). The dimensions beside the checkbox show the outgoing size. Rounding uses whole pixels. The app preserves proportions, never enlarges an image and does not crop. Change the target or turn resizing off to return to the embedded source. If a source exceeds the PNG limit, enable resizing before importing and confirm whether to embed only the smaller copy. The original file is never changed.
- The **Image** port supplies pixels to an image viewer, saver or vision-capable LLM. **Caption** is a separate, editable text output. The image menu offers full screen, clipboard copy and manual PNG save.
- **Display Image** previews the result in memory. It writes no file unless you save manually. **Save Image** previews and saves a new PNG in `images/` after a successful run. Neither duplicates the preview in workflow JSON.
- **Image Generation** is deliberately a manual preview placeholder. It accepts a text wire and a local preview image and never contacts a model.
- **Size Pick** offers landscape and portrait choices near 1 MP, including [Krea 2 Turbo’s 1K anchors](https://www.krea.ai/docs/user-guide/features/krea-2-turbo) and Anima shapes. Swap width and height with the arrows. Wire the numeric outputs to either image request. A wire overrides just its corresponding manual setting. Ports carry native values; the request shows the nearest legal multiple of 64 for Stable Horde, rounding half steps down. For example, 1376 × 768 requests 1344 × 768.

## Hosted models

In **API settings**, use an HTTPS OpenAI-compatible base URL ending in e.g. `/v1` or a full `/chat/completions` endpoint. Supply the corresponding bearer key if needed. **LLM Request** accepts a System message alone, a User message alone, both, structured History and/or an image. In **Request settings**, enter a model ID or use **Fetch models** (`GET /models`). Configure the token cap, token field, temperature, top P, reasoning effort and JSON mode as supported. Reply and Thinking are separate outputs. Thinking is populated only when the provider returns `reasoning_content` or `reasoning`.

**Anima Turbo** (`Anima-Turbo-v1.1`) and **Krea 2 Turbo** (`Krea2-Turbo_fp8`) each request one image via [Stable Horde](https://aihorde.net/api/). Connect a prompt and, optionally, a negative prompt. Defaults are 1024 × 1024, 8 steps, CFG 1, `er_sde` and `simple`, random seed, slow workers allowed and automatic downgrading enabled. Adjust generation settings on the node. Requests use the service’s SFW settings. Anonymous requests have low priority and are shared. Worker availability, model licenses, costs and limits can change. Cancel stops queued work after the active network operation; completed work may still incur charges. The queue timeout is ten minutes.

## Chat

Start on the **Chat** tab. **Connect model** lets you choose or configure a request and wire the required nodes into your working copy. Nothing is added to the library until you save. Alternatively, wire **Chat History → LLM Request → Return Chat Response** yourself. Add a Text Input to System for context. The selected replies are sent as structured messages, not a flattened transcript. Optional post-history instructions follow the transcript; a connected Post overrides the text field. You can connect one reply to another request for a second pass. Use exactly one Return Chat Response.

Enter sends, Shift+Enter inserts a line break. Edit, copy, filter or remove messages, or copy the full selected conversation. **Retry** uses the prefix before a reply and adds an alternative. Use the arrows to switch versions without losing later turns. Retry the last user message after a failed call. Declining the initial send confirmation keeps the draft. Send and Retry execute only the return branch. Run in Editor or Lite evaluates the whole workflow and appends any returned answer. Chat is stored separately per workflow ID.

## Portable data and privacy

NodeWay keeps its application data relative to `nw.py`, regardless of your current directory. At startup it creates `workflows/`, `presets/`, `images/`, `exports/`, `wildcards/`, `chats/`, `logs/` and `config/`. These are ignored by Git. The working copy is recovered separately from library saves. JSON writes are atomic. Check **Logs** or the rotating `logs/nodeway.log` for errors. Logs record API status, not provider bodies or authorization headers.

The LLM key is session-only. **The API URL and any entered Stable Horde key are stored as plain text in `config/settings.json`.** To avoid saving keys, leave the fields blank and set `NODEWAY_API_URL`, `NODEWAY_API_KEY` or `STABLE_HORDE_API_KEY` in the environment. Do not share your private data folders. HTTPS verifies certificates and does not follow redirects. Endpoints and API keys cannot be configured by workflow files.

Review imported graphs before running. API requests may cost money and send connected inputs to your provider or community workers. Do not send sensitive data. Exports can include input text, embedded images and cached Text Display results, including chat-derived text. Limits: 16 MiB per JSON file, about 9 MB per embedded image, two million characters per field, 300 nodes, 3,000 connections and 500 Combine rows. Large changes may require a smaller embedded image or a split workflow.

## Publish with GitHub Desktop

1. Fully extract **NodeWay.zip** outside another Git repository. Select the **NodeWay** directory that contains `nw.py`, `nodeway/`, `README.md`, `.gitignore`, `.gitattributes` and the hidden `.git/` directory. Do not select the ZIP or its parent folder.
2. For a new repository, use **File → Add Local Repository** in GitHub Desktop. Choose that directory, then **Publish repository**. The archive has one local commit on `main`, no remote and no hooks. A clean Changes tab is expected. Nothing has been published automatically.
3. If you already made a blank remote, use **File → Clone Repository** in GitHub Desktop to clone it into a separate directory. Copy the extracted **source files and folders** into the clone, including `.gitignore` and `.gitattributes`, but **not** the archive’s `.git/`, `.venv/` or runtime folders. Review Changes, commit to `main`, then publish the branch or push origin. Keep the clone’s own `.git/` directory.

Alternatively, for an already-created **empty** remote, open the extracted repository in a terminal, run `git remote add origin https://github.com/OWNER/REPOSITORY.git` with your own names, then `git push -u origin main`. Do not force-push over existing files.

GitHub’s own source snapshots do not include `.git/`. If an extractor skipped dot folders, recover the full ZIP contents first. From the extracted folder, `git rev-parse --show-toplevel` should print that exact folder. If starting from a source snapshot instead, initialize a repository with `git init -b main`, `git add .` and `git commit -m "Initial NodeWay source"` before adding it to Desktop. Confirm that no private files are staged.

## Tests

With the dependencies installed, run `python nw.py --check` for an offscreen first-launch smoke test. It creates and removes a temporary folder beside `nw.py` without touching your library. Run `python -m unittest discover -s tests -v` for the offline suite. HTTP calls are mocked; no API keys or credits are required.

## License

NodeWay source is released under the [MIT License](LICENSE). The archive does not bundle PyQt6 or Qt. PyQt6 is separately available under the GPLv3 or a Riverbank commercial license. Qt and the other dependencies have their own terms. Review these before distributing combined applications or binaries.
