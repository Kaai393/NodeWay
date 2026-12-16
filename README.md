# NodeWay 1.4.0

A portable, node-based text editor and LLM client for **Python 3.10 and PyQt6**. Compose a document, extract XML, sample a prompt or resize an image offline. Connect an OpenAI-compatible HTTPS endpoint or Stable Horde when you want generation. There are no local model backends.

![NodeWay Editor with a small text workflow](docs/editor.png)

The screenshots show working sessions. **First launch is empty.** No example workflows or presets are installed. This desktop release continues [NodeWay 1.3.0](https://github.com/LeiLeiMio393/NodeWay/tree/e6e7905da6d83d72b783f2512a90de1d94b9afc1) and reads version 1 workflow JSON. See [changes](CHANGELOG.md).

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

## Workflow Library and navigation

The library shows two independent trees: **Workflows** and **Presets**. Existing top-level JSON files are still recognized. Nothing is migrated or moved on launch.

- Select a folder and click the folder-plus button or press **Ctrl+Shift+N**. Enter a single folder name, not a path. Create subfolders up to 12 levels deep. Right-click a folder to rename it or remove it when empty. The two library roots cannot be removed.
- Click **+** or press **Ctrl+N** for a new workflow. If you have subfolders, choose the destination in the dialog. **Save as** and **Save as preset** offer the same choice. **Ctrl+S** keeps existing files in their original folder. A first save goes into the selected workflow folder, or the root if none is selected.
- Drag a saved file onto a folder, or right-click it and select **Move to folder**. Moves stay within their own tree. The workflow ID and conversation stay with the workflow. Use **F2** in the tree to rename an item. File names on disk use stable IDs, not display titles.
- **Ctrl+F** searches names and paths across both trees, including closed folders. Press Enter to open a result. **Alt+Left** and **Alt+Right**, or the toolbar arrows, revisit saved workflows during this session. You can save, discard or cancel when leaving a changed graph. **F5** rescans the library while keeping the current working copy.
- Store folders directly in `workflows/` and `presets/`. Use portable names without path separators, leading or trailing dots, or reserved device names. Links are not followed. Avoid copying JSON under a second name inside the tree: import it with **Ctrl+O** to give it a new ID instead.

At **800 × 600**, the shorter toolbar and icon-only Add button leave more space for the canvas. Hide the library using the panel button, press **F** to fit, or use **Lite**. Settings scroll with their confirmation buttons kept in view.

## SillyTavern character cards

![A portrait and text connected to Write ST card](docs/cards.png)

### Write ST card

1. Add **Write ST card**. Click **Choose portrait**, or connect the Image port of an Image Input, a card reader, or a generated image. A connected image takes priority. A readable portrait is required.
2. Click **Edit definitions**, then select a field on the left. Text definitions can be left blank. Click **OK** to keep the local values in the workflow. `{{char}}`, `{{user}}` and line breaks remain ordinary text.
3. For dynamic content, wire any text output to a field. Even an empty wired result overrides its local fallback. **More fields** reveals the additional sockets. Connected fields remain visible when the list is shortened.
4. Press **Run**. After the whole graph succeeds, a new `images/ST-card-…png` is saved. The original image is unchanged. Import **that file** into SillyTavern. The **Card PNG** output also carries the embedded definitions to downstream nodes. The image menu can preview, copy pixels or manually save the last result. Clipboard images and resized previews are not a reliable way to transfer card metadata.

### Read ST card

Use **Load card** to open the original character PNG or UTF-8 character JSON. Alternatively connect a **Card PNG** output or a non-resized PNG file via Image Input, then run. Use **View definitions** to read and copy text. Connect an individual field to Text Display, Combine, an LLM message, or a writer. One field can feed several nodes. An absent field returns empty text. The **Portrait** output contains the picture without the card definitions. JSON cards have no portrait. Locally loaded definitions and portrait are embedded in the workflow rather than linked by path. Both card nodes work in **Lite**.

The 17 text sockets are Name, Description, Personality, Scenario, First message, Example dialogue, System prompt, Post-history instructions, Alternate greetings, Tags, Creator notes, Creator, Character version, Nickname, Group greetings, Character book and Extensions. Use commas between tags and one line per alternate or group greeting. For multiline greetings or literal commas, use a JSON array of strings. Character book and Extensions take JSON objects. A character book needs an `entries` array.

**Interoperability:** the reader recognizes legacy V1, [V2](https://github.com/malfoyslastname/character-card-spec-v2) and [V3](https://github.com/kwaroran/character-card-spec-v3) definitions. It prefers the `ccv3` PNG `tEXt` record, with `chara` fallback. The writer replaces old card records with both V2 `chara` and V3 `ccv3` records containing base64-encoded UTF-8 JSON. Nickname and group-only greetings are V3-only. The writer creates a new card from the exposed fields; it does not copy unrecognized metadata, linked assets or CHARX archives. Use static portraits. Keep the original if those extras matter. Card JSON is limited to 2 MiB per record; the avatar limit is approximately 9 MB.

**Privacy:** treat loaded content as untrusted text. Review fields, especially prompts and extensions, before sharing or using in other software. NodeWay does not execute embedded instructions, fetch linked assets or send a card anywhere on load. Text connected to an API node is sent when you authorize the request. The vision path strips hidden PNG text. Saved workflows, recovery files and exports can contain the embedded card.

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
- Old **Image Generation** placeholders open as **Image Input**. The local preview, ID, custom label and outgoing image wires survive. The unused incoming prompt wire is discarded, but its source is kept. This never creates an API request. Save a copy to keep the converted graph.
- **Size Pick** offers landscape and portrait choices near 1 MP, including [Krea 2 Turbo’s 1K anchors](https://www.krea.ai/docs/user-guide/features/krea-2-turbo) and Anima shapes. Swap width and height with the arrows. Wire the numeric outputs to either image request. A wire overrides just its corresponding manual setting. Ports carry native values; the request shows the nearest legal multiple of 64 for Stable Horde, rounding half steps down. For example, 1376 × 768 requests 1344 × 768.

## Hosted models

Set the **API URL** to your hosted OpenAI-compatible HTTPS base (for example `https://api.example.org/v1`) or a full `/chat/completions` or `/completions` URL. NodeWay uses the same base and bearer key for both modes. In **Request settings**, enter a model ID or click **Fetch models** (`GET /models`). A model appearing in this list does not imply that it supports both endpoints. Use only options supported by that provider. Default-valued optional controls are omitted. The request settings are also accessible when a node is marked for Lite.

### LLM Request: chat completion

Connect System, User, structured History and/or a vision image. The chat endpoint receives a `messages` array. Set the token cap and field, temperature, top P, reasoning effort and JSON mode as supported. Reply and Thinking are separate outputs. Thinking is populated only when the provider returns `reasoning_content` or `reasoning`.

**Prefill** is optional. Type the beginning of an answer on the node or in **Request settings**, or wire a text output to Prefill. A connected value takes priority, including an empty string. A nonempty value is sent verbatim as the **final assistant message**, after all system, history, post-history, user and image content. It is not added to the transcript or automatically prepended to Reply. Some providers reject this or treat it as an ordinary turn instead of continuing. Clear or disconnect the input in that case; NodeWay does not retry a paid request automatically.

### Text Completion: raw prompt

1. Wire **Text Input** to **Prompt** on **Text Completion**. Choose a model supporting the [text completion protocol](https://developers.openai.com/api/reference/resources/completions/methods/create/). This is not a chat endpoint. No chat template or history is added.
2. Optionally set **Suffix** for insertion models. A wire overrides the local suffix. Whitespace in the prompt, suffix and returned text is preserved.
3. Set max tokens, temperature, top P, presence and frequency penalties, seed, stops, echo or best of. **Best of** can bill multiple candidates for one result. Enter up to four stop sequences, one per line. Use `\n` for a line break, `\r` for a carriage return and `\\` for a literal backslash. Leave the provider extensions top K, min P and repetition penalty on Default unless your [provider supports them](https://docs.together.ai/reference/completions).
4. Connect **Text** to Text Display and press **Run**. The API receives `POST /completions` and NodeWay uses `choices[0].text`. With log probabilities requested (0 to 5), the **Logprobs** port emits the provider's token data as JSON text, or empty text when absent.

### Stable Horde and samplers

**Anima Turbo** (`Anima-Turbo-v1.1`) and **Krea 2 Turbo** (`Krea2-Turbo_fp8`) each request one image via [Stable Horde](https://aihorde.net/api/). Connect a prompt and, optionally, a negative prompt. Defaults are 1024 × 1024, 8 steps, CFG 1, `er_sde` and `simple`, random seed, slow workers allowed and automatic downgrading enabled. Adjust generation settings on the node. Requests use the service’s SFW settings. Anonymous requests have low priority and are shared. Worker availability, model licenses, costs and limits can change. Cancel stops queued work after the active network operation; completed work may still incur charges. The queue timeout is ten minutes.

Both Turbo defaults match the [Horde recommendations](https://haidra.net/an-image-generation-studio-and-documentation-on-aihorde-net/). [Anima Turbo](https://aihorde.net/details/models/image/Anima-Turbo-v1.1) recommends 8 to 12 steps. [Krea 2 Turbo FP8](https://huggingface.co/AlperKTS/Krea2_FP8) recommends 8. These are recommended settings, not a guarantee of the best result for every prompt.

In **Generation settings**, choose an override or leave **Default (er_sde)**. **Fetch samplers** reads the [public Horde sampler contract](https://aihorde.net/api/v2/status/sampler_constraints) in the background, with no API key or prompt. The list is service-wide, not a promise of model or worker support. Pairs explicitly rejected for `simple` are excluded. The built-in list works offline. Refreshing never silently changes a saved override, and a failed fetch leaves the existing choices usable. **Restore defaults** resets the override and other generation settings. Overrides are per node, not global.

### LoRA

![A prompt and LoRA connected to an Anima Turbo request](docs/requests.png)

1. Add **LoRA**. Enter the exact LoRA name or Civitai model page ID. Check **Version ID** only for a specific numeric Civitai **version** ID. Choose a LoRA compatible with the model's base. NodeWay never downloads weights.
2. Set Model and CLIP strength independently from -5 to 5. Both default to 1. Optional trigger words are literal prompt text, not automatic trigger discovery.
3. Connect the purple output to a numbered LoRA input on either Horde node. An output can feed both nodes. Stable Horde accepts **at most five adapters per generation** ([server validator](https://github.com/Haidra-Org/AI-Horde/blob/469a9b65d3f3e46009fffa6536dc92ce244aea4c/horde/validation.py#L239-L244), [payload specification](https://aihorde.net/api/swagger.json)). Uncheck **Enabled** to bypass an adapter and its triggers without deleting wires.
4. Active adapters go into `params.loras` in socket order. If the prompt is `valley`, the triggers are `soft ink` and `grain`, and the negative input is `fog`, the submitted text is `valley, soft ink, grain###fog`. The source text is unchanged. With no active adapters the LoRA field is omitted. Adapter availability depends on the worker; reported download, format and base-model problems are recorded in **Logs**.

## Chat

Start on the **Chat** tab. **Connect model** lets you choose or configure a request and wire the required nodes into your working copy. Nothing is added to the library until you save. Alternatively, wire **Chat History → LLM Request → Return Chat Response** yourself. Add a Text Input to System for context. The selected replies are sent as structured messages, not a flattened transcript. Optional post-history instructions follow the transcript; a connected Post overrides the text field. You can connect one reply to another request for a second pass. Use exactly one Return Chat Response.

Enter sends, Shift+Enter inserts a line break. Edit, copy, filter or remove messages, or copy the full selected conversation. **Retry** uses the prefix before a reply and adds an alternative. Use the arrows to switch versions without losing later turns. Retry the last user message after a failed call. Declining the initial send confirmation keeps the draft. Send and Retry execute only the return branch. Run in Editor or Lite evaluates the whole workflow and appends any returned answer. Chat is stored separately per workflow ID.

## Portable data and privacy

NodeWay keeps its application data relative to `nw.py`, regardless of your current directory. At startup it creates `workflows/`, `presets/`, `images/`, `exports/`, `wildcards/`, `chats/`, `logs/` and `config/`. These are ignored by Git. The working copy is recovered separately from library saves. JSON writes are atomic. Check **Logs** or the rotating `logs/nodeway.log` for errors. Logs record API status, not provider bodies or authorization headers.

The LLM key is session-only. **The API URL and any entered Stable Horde key are stored as plain text in `config/settings.json`.** To avoid saving keys, leave the fields blank and set `NODEWAY_API_URL`, `NODEWAY_API_KEY` or `STABLE_HORDE_API_KEY` in the environment. Do not share your private data folders. HTTPS verifies certificates and does not follow redirects. Endpoints and API keys cannot be configured by workflow files.

Review imported graphs before running. API requests may cost money and send connected inputs to your provider or community workers. Do not send sensitive data. Exports can include input text, embedded images and cached Text Display results, including chat-derived text. Limits: 16 MiB per JSON file, about 9 MB per embedded image, two million characters per field, 300 nodes, 3,000 connections and 500 Combine rows. Large changes may require a smaller embedded image or a split workflow.

## Publish with GitHub Desktop

1. Sign in to GitHub Desktop. Fully extract **NodeWay.zip** outside another Git repository, preserving hidden files. Select the nested **NodeWay** directory that contains `nw.py`, `nodeway/`, `docs/`, `tests/`, `README.md`, `requirements.txt`, `LICENSE`, `.gitignore`, `.gitattributes` and the hidden `.git/` directory. Do not select the ZIP or its parent folder.
2. For a new repository, use **File → Add Local Repository** in GitHub Desktop. Choose that directory, then **Publish repository**. The archive has one local commit on `main`, no remote and no hooks. A clean Changes tab is expected. Nothing has been published automatically.
3. If you already made a blank remote, use **File → Clone Repository** in GitHub Desktop to clone it into a separate directory. Copy the extracted **source files and folders** into the clone, including `.gitignore` and `.gitattributes`, but **not** the archive’s `.git/`, `.venv/` or runtime folders. Review Changes, commit to `main`, then publish the branch or push origin. Keep the clone’s own `.git/` directory.

Alternatively, for an already-created **empty** remote, open the extracted repository in a terminal, run `git remote add origin https://github.com/OWNER/REPOSITORY.git` with your own names, then `git push -u origin main`. Do not force-push over existing files.

GitHub’s own source snapshots do not include `.git/`. If an extractor skipped dot folders, recover the full ZIP contents first. From the extracted folder, `git rev-parse --show-toplevel` should print that exact folder. If starting from a source snapshot instead, initialize a repository with `git init -b main`, `git add .` and `git commit -m "Initial NodeWay source"` before adding it to Desktop. Confirm that no private files are staged.

## Tests

With the dependencies installed, run `python nw.py --check` for an offscreen first-launch smoke test. It creates and removes a temporary folder beside `nw.py` without touching your library. Run `python -m unittest discover -s tests -v` for the offline suite. HTTP calls are mocked; no API keys or credits are required.

## License

NodeWay source is released under the [MIT License](LICENSE). The archive does not bundle PyQt6 or Qt. PyQt6 is separately available under the GPLv3 or a Riverbank commercial license. Qt and the other dependencies have their own terms. Review these before distributing combined applications or binaries.
