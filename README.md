# NodeWay 1.18.0

A portable, node-based text editor and LLM client for **Python 3.10 and PyQt6**. Compose a document, extract XML, search and replace, collect matches, filter, split, sort, shuffle, re-case, trim, wrap, number, count, compare, template, slice, indent, join, dedupe, reverse or escape text, load and save text files, or resize an image offline. Connect an OpenAI-compatible HTTPS endpoint or Stable Horde when you want generation. There are no local model backends.

![Two text inputs feed Combine and Text Display in Editor](docs/editor.webp)

**Open Workflow Library → Examples** for twelve editable starters, or double-click the empty canvas to begin from scratch. Your own Workflows and Presets folders start empty. Screenshots show the native interface with illustrative local data, artwork, replies and timings; they are not examples of live model output.

This desktop release continues [NodeWay 1.17.0](https://github.com/LeiLeiMio393/NodeWay/tree/543faf844a20c5853050b1f6b0629db449f316b9). It reads earlier version 1 workflows and existing conversation files. Older releases do not recognize custom node sizes, image checks, Postprocessing or the local text tools. Back up your folder before upgrading. See the [changelog](CHANGELOG.md).

**New in 1.18:** [Split Text, Filter Lines](#text-and-prompts) · [Shortest and Longest orders in Sort Lines](#text-and-prompts) · [Tag cleanup example](#new-workflows) · [An eight-petal Text tools ring](#radial-context-menus-and-groups)

**New in 1.17:** [Join Lines, Dedupe Lines, Reverse Lines](#text-and-prompts) · [Eight root categories with a Lines ring and a Stats & compare ring](#radial-context-menus-and-groups)

**New in 1.16:** [Indent Lines, Escape Text](#text-and-prompts) · [Eight-petal Text and Lines rings](#radial-context-menus-and-groups)

**New in 1.15:** [Fill Template, Slice Lines](#text-and-prompts) · [Text templates example](#new-workflows) · [Node search by everyday words](#radial-context-menus-and-groups)

**New in 1.14:** [Read Text and Save Text](#text-and-prompts) · [A six-node Text ring](#radial-context-menus-and-groups)

**New in 1.13:** [Compare Texts](#text-and-prompts) · [Natural numbers in Sort Lines](#text-and-prompts) · [Skip empty rows in Combine](#text-and-prompts)

**New in 1.12:** [Wrap Text, Number Lines, Word Frequency](#text-and-prompts) · [Word counts example](#new-workflows) · [A Lines & stats ring](#radial-context-menus-and-groups) · [Visible Replaced and Found labels](#text-and-prompts)

**New in 1.11.1:** [Skip empty in Shuffle Lines](#text-and-prompts) · [Random prompt parts example](#new-workflows) · [De-indenting space collapse](#text-and-prompts)

**New in 1.11:** [Normalize Text, Change Case, Shuffle Lines](#text-and-prompts) · [An eight-node Text tools ring](#radial-context-menus-and-groups)

**New in 1.10:** [Sort Lines and Truncate Text](#text-and-prompts) · [Text tools in the radial menu](#radial-context-menus-and-groups)

**New in 1.9:** [Text cleanup example](#new-workflows) · [Replace Text, Extract Matches, Text Statistics](#text-and-prompts)

**New in 1.8:** [Compare style, Illustrate a card, Simple Chat](#new-workflows) · [Resize and focus nodes](#resize-and-focus-nodes) · [Postprocessing](#postprocessing) · [Publish the repository](#publish-with-github-desktop)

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

To upgrade, extract to a fresh directory. Back up your old folder. Copy only the portable data directories you want to keep, not old code, `.git` or `.venv`. Keep your old custom wildcards, but do not overwrite the included `wildcards/artist.txt` unless you intend to replace the sample list. A previous working copy can be restored from `config/session.json` independently of the library.

**Quick navigation:** Editor, Lite, Chat and Gallery are four tabs in the same window. Use **Ctrl+1** through **Ctrl+4**. **Ctrl+J** toggles Tasks without changing tabs. F1 shows the shortcut guide. All tools work with the same active workflow. No provider account is needed to run local text workflows.

## Included examples

Click a name in **Workflow Library → Examples** to open an unsaved copy, or right-click it and choose **Open in Lite**. The originals in `examples/` are never overwritten. **Ctrl+S** saves a new workflow with its own ID. Prompt builder, Text cleanup, Random prompt parts, Word counts, Text templates and Tag cleanup run entirely offline. The other examples need a hosted OpenAI-compatible endpoint, credentials if required and a suitable model ID. Change the model in Lite with **Settings**. The templates that generate pictures also need active Stable Horde workers. Opening a graph never calls a provider.

| Example | What to do | Remote work per run |
| --- | --- | --- |
| [Simple Chat](examples/simple-chat.json) · [diagram](docs/simple-chat.webp) | Edit a short System prompt and send messages from Chat. The history wire passes the conversation and Return delivers the assistant reply. | 1 chat per send or retry |
| [Compare style](examples/compare-style.json) · [diagram](docs/compare-style.webp) | Choose two different works. A multi-image vision model contrasts techniques in one side-by-side analysis. | 1 vision |
| [Illustrate a card](examples/illustrate-a-card.json) · [diagram](docs/illustrate-a-card.webp) | Choose a SillyTavern PNG. Check four XML prompts as a batch, then preview four Anima Turbo scenes. | 1 vision + 4 images |
| [Prompt builder](examples/prompt-builder.json) · [diagram](docs/prompt-builder.webp) | Define the role and project. Enter the writing task. Keep any standing rules in the final memo. Run and copy the assembled instruction from Text Display. | None |
| [Text templates](examples/text-templates.json) | Edit Subject, Medium and Mood. Fill Template assembles a three-part brief in a fixed order, Slice Lines keeps the top two lines for a short list, and Text Statistics measures the brief. | None |
| [Tag cleanup](examples/tag-cleanup.json) | Run offline: Split Text cuts a copied tag line into one tag per line, Filter Lines drops the unwanted tags, Dedupe Lines keeps the first copy of each, Sort Lines orders them and Join Lines rebuilds one clean line. | None |
| [Text cleanup](examples/text-cleanup.json) | Run offline: two Replace Text nodes collapse spacing and mask e-mail addresses, Extract Matches lists every address and Text Statistics measures the cleaned draft. | None |
| [Random prompt parts](examples/random-prompt.json) | Run offline: Normalize Text tidies a messy artist list, Shuffle Lines draws three names (a seed makes it repeatable, empty shuffles fresh each run) and Combine joins them to a subject; Text Statistics measures the assembled prompt. | None |
| [Word counts](examples/word-counts.json) | Run offline: Wrap Text folds the draft to tidy margins, Number Lines adds aligned reference numbers and Word Frequency ranks the most common four-letter words; Text Statistics measures the source. | None |
| [Anima variations](examples/anima-variations.json) · [diagram](docs/anima-variations.webp) | Replace the short seed. An LLM writes four subject-only XML blocks. The parser checks all four; each Combine prefixes its scene with a separate `@` artist draw. One shared Size Pick controls the four sequential Anima previews. | 1 chat + 4 images |
| [Image to Krea 2](examples/image-to-krea.json) · [diagram](docs/image-to-krea.webp) | Choose one reference and a vision-capable model. The VLM describes it in `<prompt>`, which is extracted, shown and sent to Krea 2. | 1 vision + 1 image |
| [Style & content](examples/style-and-content.json) · [diagram](docs/style-and-content.webp) | Put the **style** reference first and the **content** reference second. A multi-image VLM is asked for the medium, palette and lighting of the first with the subjects, action and composition of the second. The extracted prompt goes to Krea 2. | 1 vision + 1 image |

The image starters use **positive prompts only**. They preview rather than auto-save. Click **Gallery** during a run to see results as they arrive. Use **Save PNG** to keep them. The two Krea examples send the original reference pixels (downscaled when needed) to the VLM, not to Horde; the generated text prompt is sent to Horde. Model output and adherence to instructions can vary. Inspect any failed run in Tasks. A provider call may have incurred charges even when a later step fails; nothing is automatically retried.

### New workflows

1. **Text cleanup** — open in Lite and edit **Field notes** with your own text. Run offline: **Collapse spacing** reduces runs of spaces, **Mask addresses** swaps every e-mail for `[address]`, **Collect addresses** extracts the original addresses into one list and **Measure the draft** reports words, characters, lines, sentences, paragraphs and reading time. Rewire the chain to build your own clean-up pipeline, or set **Capture group** to 1 on the extractor to pull only the local part of each address.
2. **Compare style** — open in Lite and set A and B in that order. Try [woodblock.jpg](examples/assets/woodblock.jpg) and [impasto.jpg](examples/assets/impasto.jpg). Select a hosted VLM that accepts two images. Run, then read or copy **Art direction · A vs B**. The request pairs each observation with its contrast: line, shape, light, color, medium, texture, spatial treatment, artistic intent and transferable technique. It instructs the model not to identify or compare the subjects. The two outgoing images are limited to 1,536 pixels on the longest side by default. Missing or pixel-identical references stop the vision request.
3. **Illustrate a card** — in Lite use **Load card** with an original SillyTavern PNG. An example V2/V3 card is included: [Rowan Vale](examples/assets/rowan.png). Use that file from the extracted folder, not a screenshot. Review its definitions before running. A JSON-only card has no portrait and stops this request. The VLM receives the portrait pixels plus Name, Description, Personality, Scenario, First message, Example dialogue and Tags as reference data. Other fields such as System prompt and Extensions are not wired. The directions ask for faithful identity in four **new** compositions, not copies of the portrait. The XML Parser checks `scene1` through `scene4` before the first generation. A shared Size Pick defaults to 896 × 1152; change it in Lite. Only the resulting text prompts go to Anima Turbo, not the portrait. Open Gallery to see each result as it arrives or inspect the four Display Image nodes after completion. These are temporary previews: save the ones you want. Model adherence and character consistency are not guaranteed.
4. **Simple Chat** — a normal click opens the Chat tab directly. Configure **API settings**, select your chat model, type a message and press Enter. Ctrl+1 shows the editable graph. A single System input and one Chat History feed the request, so the latest user turn is not sent twice. The reply, not the thinking output, returns to Chat. Save the workflow to return to the same conversation later.
5. **Word counts** — open in Lite and edit **Field notes** with your own draft. Run offline: **Tidy margins** wraps longer lines to 48 columns (lines already within it pass through unchanged), **Reference lines** numbers every line from 1 with aligned digits, and **Common words** ranks the twelve most frequent words of four letters or more (ties fall back to A → Z); **Measure the draft** reports the source statistics. Rewire the chain to build your own review pipeline, or set **Top** to 0 on the counter to list every word.
6. **Text templates** — open in Lite and edit **Subject**, **Medium** and **Mood** with your own words. Run offline: **Assemble the brief** fills each `{a}`, `{b}` and `{c}` placeholder with the matching input in the exact order of the pattern, **Top two lines** keeps the first two rows for a short list (its Kept port counts them), and **Measure the brief** reports the assembled statistics. Rewire the chain or change the pattern to build your own form; add a fourth input to the `{d}` slot to extend it.

The example art is illustrative, made for this distribution. The two reference files and the fictional character card are local samples; they are **not** attached to a new request automatically. Only open cards you trust. A prompt can ask a provider to ignore instructions in its inputs, but cannot guarantee that it will do so.

### Input and prompt options

- **Text Input** is always editable and may be empty. Its literal text persists in the workflow, recovery, preset and export files along with cached displays. Keep secrets out of workflows. Legacy `required` and `sessionOnly` switches on text sources are discarded; previously omitted values cannot be recovered.
- **Required** on Image Input blocks execution if the picture is missing. Chat checks only its own reply path. **Request settings → Image check** can allow empty sockets, use every image socket or require different pictures across all of them. The check runs before that request. It compares actual pixels, not subject matter.
- **Validate image prompts** on XML Parser requires one nonempty positive value per preset tag, rejects duplicates and the Horde `###` separator, and ignores unrequested outputs. This avoids starting four image jobs with incomplete or repeated subjects. Unchecked parsers retain normal tag discovery and allow repeated or missing tags.
- **Artist wildcard:** `wildcards/artist.txt` contains the first 100 artist-category tags in a [Danbooru count-ranked metadata snapshot](https://danbooru.donmai.us/tags.json?search%5Bcategory%5D=1&search%5Border%5D=count&limit=100&only=name,post_count) retrieved 2026-12-16. Rankings change. Lowercase tag names use spaces in place of underscores for Anima; the Combine row supplies `@` and the comma. The file contains names only. To customize without editing a tracked file, put one name per line in `wildcards/favorites.txt` and change the dynamic inputs to `__favorites__`. Draws are independent, so an artist may repeat.

## First workflow

1. Double-click the empty canvas to add **Text Input**. Enter `Good {morning|evening}!` and enable **Dynamic prompts**.
2. Use the Node Palette or **Ctrl+K** to add **Text Display**. Drag the first node’s right-hand dot to the second node’s left-hand dot. Alternatively, click each dot once.
3. Press **Run** or **Ctrl+Enter**. Copy the result with **Copy**. Run again to draw another choice. A random draw can repeat. Disable the checkbox to send the exact original string.
4. Use the title menu to rename your workflow and **Ctrl+S** to save it to the Workflow Library. **Save as** creates a new ID. **Save as preset** stores a reusable template. Opening a preset creates a working copy; it does not modify the template.

## Editor and Lite

Drag a header to move a node, drag blank space to pan, and scroll to zoom. **F** fits the graph. Use **Add Node**, the palette, or the canvas context menu. Click a text label or use **…** to rename a node. The menu also offers duplication, last-result inspection and deletion. One output can feed multiple inputs. A new connection replaces just that input’s wire. Invalid types and cycles are rejected. Right-click a dot to disconnect; Esc cancels a pending wire.

Choose **Show in Lite** in a node’s menu to make it available in **Lite**. The editor and form share inputs, settings, outputs and the Run action. No separate copy of the graph is created.

![The same working copy in Lite](docs/lite.webp)

Use **Ctrl+N** for a new workflow, **Ctrl+O** for JSON import, **Ctrl+D** to duplicate a selected node, **Ctrl+Z** and **Ctrl+Y** for undo and redo. **Ctrl+F** searches the library or Chat. **F1** opens help. Right-click a library item to export or delete it. Deleting a saved workflow also deletes its chat. Import assigns a fresh ID. Export creates a separate JSON file under `exports/`; existing copies are never overwritten.

### Resize and focus nodes

Drag the **lower-right grip** on an expanded card to change both dimensions. Pull the right or bottom edge for one axis. Socket hit areas take priority. The field or preview grows in place; wires stay attached. Control rows have minimum sizes. Node size does not change generated pixel dimensions. Press **Esc** to cancel, or use **Ctrl+Z** and **Ctrl+Y** after releasing. Double-click the grip or use **Selection → Reset size** to restore automatic sizing. Sizes survive collapse, duplication, reopening, presets and exports. Lite retains its own responsive layout.

On a small display, **double-click the header** of one node to center it at a readable scale. Press **F** for the full graph. Hide the library or use Lite for a stacked view. [Compact overview](docs/compact.webp) · [Focused node](docs/focus.webp)

### Radial context menus and groups

![Radial node groups over the native canvas](docs/radial.webp)

- Right-click empty canvas, choose **Nodes**, then pick a category and a node. The original canvas point is kept even if the wheel has to shift away from an edge. **Add Node** goes straight to the categories and finds space near the center. Choose Text, Text tools, Lines, Stats & compare, Chat & models, Images, Stable Horde or ST cards — eight categories, so the root wheel uses all eight petals. The searchable palette still works with **Ctrl+K**, and it finds nodes by everyday words as well as by title: type **join** for Combine and Join Lines, **parse** for XML Parser, **show** for Text Display, **preview** for Display Image, **character** for the ST cards, **dimensions** for Size Pick, **reply** for Return Chat Response, **cut** for Split Text or **keep** for Filter Lines. The **Text tools** ring uses all eight petals with Replace Text, Extract Matches, Filter Lines, Normalize Text, Truncate Text, Change Case, Wrap Text and Split Text.
- Right-click a header or use **…** to edit that node, duplicate, inspect, collapse, delete or change its Lite visibility. **Show in Lite** and **Hide from Lite** toggle “Available in Lite Mode.” Text fields retain their regular editing menu and sockets retain Disconnect.
- Click the center to go back one level or close the root. **Backspace** goes back, **Esc** closes, arrows move around the ring, Enter selects and number keys **1–8** select clockwise from the top. Outside clicks dismiss the wheel.
- **Ctrl-click headers** to select several nodes. Right-click a selected header → **Selection → Group nodes** and enter a name. **Ctrl+A** on the canvas selects all. Drag any member to move the group. One undo restores the previous positions. Use **Selection** to rename a group or ungroup its members. Grouping is purely visual: it changes no wires or execution order. Delete and Duplicate apply to the primary node, not the whole group.

![A named group in the editor](docs/groups.webp)

## Workflow Library and navigation

The library has two editable trees, **Workflows** and **Presets**, and a read-only **Examples** section. Search includes all three. Existing top-level JSON files are still recognized. Nothing is migrated or moved on launch.

- Select a folder and click the folder-plus button or press **Ctrl+Shift+N**. Enter a single folder name, not a path. Create subfolders up to 12 levels deep. Right-click a folder to rename it or remove it when empty. The two library roots cannot be removed.
- Click **+** or press **Ctrl+N** for a new workflow. If you have subfolders, choose the destination in the dialog. **Save as** and **Save as preset** offer the same choice. **Ctrl+S** keeps existing files in their original folder. A first save goes into the selected workflow folder, or the root if none is selected.
- Drag a saved file onto a folder, or right-click it and select **Move to folder**. Moves stay within their own tree. The workflow ID and conversation stay with the workflow. Use **F2** in the tree to rename an item. File names on disk use stable IDs, not display titles.
- **Ctrl+F** searches names and paths across both trees, including closed folders. Press Enter to open a result. **Alt+Left** and **Alt+Right**, or the toolbar arrows, revisit saved workflows during this session. You can save, discard or cancel when leaving a changed graph. **F5** rescans the library while keeping the current working copy.
- Store folders directly in `workflows/` and `presets/`. Use portable names without path separators, leading or trailing dots, or reserved device names. Links are not followed. Avoid copying JSON under a second name inside the tree: import it with **Ctrl+O** to give it a new ID instead.

At **800 × 600**, the shorter toolbar and icon-only Add button leave more space for the canvas. Hide the library using the panel button, press **F** to fit, or use **Lite**. Settings scroll with their confirmation buttons kept in view.

## SillyTavern character cards

![A portrait and text connected to Write ST card](docs/cards.webp)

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
- **Read Text** loads a UTF-8 text file into the workflow with **Choose file…** — plain text, Markdown, CSV, JSON, XML and YAML filters are offered, and any file can be opened. The contents are **copied, not linked**: the file is embedded in the workflow exactly like a typed Text Input, up to two million characters, and the original file is never changed. Load a fresh file at any time; the preview on the card is read-only, so copy it into a Text Input to edit.
- **Save Text** writes the connected text to a new `exports/Text-…txt` file after a successful run, like **Save Image** does for pictures. The file is written only when the whole workflow succeeds, a new file is created per run and existing files are never overwritten. The node also passes the text through, so one saved report can feed further nodes. Whitespace-only or missing input stops the run locally with a clear message.
- Use `{rain|snow}` for a choice, `{{red|blue} stone|silver}` for nested choices, `{2$$oak|pine|elm}` for multiple choices or `__places__` for a UTF-8 file at `wildcards/places.txt`, one option per line. Variables can span lines. The library’s comment and escape rules apply only when enabled. Use literal mode for code or prose containing syntax that you do not want processed. Keep wildcard files local; they are not embedded in JSON.
- **Combine** preserves row order. Click a row to edit its position, prefix and postfix. Each row identifies its connected node. Add rows as needed; disconnected rows are ignored. Choose a separator or enter a custom one, using `\n` for a line break. **Skip empty rows** leaves out any row whose connected value is blank or only spaces — prefix, postfix and separator included — so optional parts never leave dangling separators.
- **Replace Text** swaps every occurrence of a search with your replacement, completely offline. Literal mode (default) finds exactly what you type; a backslash in the replacement stays data. **Regex** accepts Python regular expressions, so the replacement can re-use groups such as `\\1`. **Ignore case** folds A to a for the search only. **Lines** lets `^` and `$` match at every line start and end instead of only the whole text, so you can prefix or suffix each line in one pass. The card counts the substitutions of the last run, and the separate **Replaced** output port carries that count as text for any downstream node. A missing or uncompilable pattern stops the run before any network work with a clear message.
- **Extract Matches** collects every match of a literal or regex search from the connected text and joins it with your chosen separator (blank line, new line, space, comma or custom). **Capture group** 0 keeps the whole match; 1–9 pick a regex group — an optional group that skipped a match is a position without content, so it joins nothing instead of breaking the run. **Lines** extends `^` and `$` to every line, which collects, for example, the first or last word of each line. The **Matches** output holds the joined list and **Found** reports how many were collected. Matches are capped at 100,000 per run.
- **Filter Lines** keeps the lines that contain a match of a literal or regex search — or removes exactly those lines with **Remove matching lines**. Each line is searched on its own, so `^` and `$` anchor at that line's ends without extra flags, and **Ignore case** folds A to a for the search only. A line is kept or dropped whole; the words are never rewritten, and a trailing newline is preserved when any line survives. The **Kept** output port carries the number of lines left after the filter as text. Use it to pull the TODO items out of a plan, to strip unwanted tags from a list, or to keep only the lines a report needs.
- **Text Statistics** measures the connected text and outputs a plain report: characters, characters without whitespace, words, lines, sentences, paragraphs and an estimated reading time at 200 words per minute. Empty text measures as zeros, so the node also works as a guard. The report is ordinary text: wire it to Text Display, Combine, or a prompt.
- **Sort Lines** reorders whole lines of the connected text **A → Z**, **Z → A**, **Shortest** first or **Longest** first. **Unique lines** keeps only the first copy of each line before sorting; **Ignore case** compares letters without changing them, so the original spelling of every kept line survives. **Natural numbers** compares digit runs as numbers, so `page 2` sorts before `page 10` — leave it off for plain spelling order. Length order compares line length, and equally long lines always fall back to A → Z, never reversed; Natural numbers breaks those ties as numbers. A trailing newline is preserved. Empty lines are ordinary lines.
- **Truncate Text** keeps a prefix of the connected text: a number of **whole words** or an exact number of **characters**, from 1 to 1,000,000. Text within the limit passes through completely unchanged, and word mode keeps the original spacing of the surviving prefix, so paragraph breaks and indentation survive the cut. The end marker (default `…`, at most 20 characters) is appended only when something was actually cut; clear it to cut without a marker. Use it to budget a prompt before an LLM request or to clip a card field.
- **Normalize Text** tidies whitespace without touching a single word. **Fix line endings** turns Windows CRLF and classic Mac CR into plain newlines (on by default). **Trim spaces at line ends** removes trailing spaces and tabs from every line. **Blank lines** collapses runs of empty lines to one, removes them all, or keeps them, with the text's final newline always surviving the pass. **Tabs to spaces** replaces each tab with 1–8 spaces, **Collapse space runs** squeezes repeated spaces and tabs inside a line into one and removes leading indentation (leave it off to keep indentation), **Strip text edges** trims the whole text, and **End with a newline** finishes it with exactly one. A final newline counts as a terminator, not an empty line, so cleaning `a\nb\n` keeps its last break.
- **Change Case** re-letters the connected text without adding or moving a character: **UPPERCASE**, **lowercase**, **Title Case** or **Sentence case**. Title Case capitalizes the first letter of every word but keeps letters after an apostrophe lowercase — straight or curly — so `don't`, `don’t` and `O'BRIEN` become `Don't`, `Don’t` and `O'brien`. Sentence case lowercases everything, then capitalizes after `.`, `!`, `?` and line starts; digits do not open a new sentence, so `3.14` stays quiet. Use it to fix all-caps drafts or reformat a headline.
- **Shuffle Lines** reorders whole lines at random. **Seed** makes the draw reproducible: the same seed shuffles the same way on every run, while an empty seed draws a fresh order each time. **Pick** keeps only the first lines of the shuffled result (0 keeps all), so a list can be sampled without sorting it, and **Unique lines** keeps the first copy of each line before the draw. **Skip empty** leaves blank lines out of the draw — they are spacing, not choices. A trailing newline is preserved, exactly as in Sort Lines. Point it at an artist or wildcard list for varied image prompts.
- **Wrap Text** folds longer lines to a **Width** of 20–200 columns without changing or losing a word. Lines already within the width pass through completely unchanged, so their original spacing survives everywhere else; only re-wrapped lines use single spaces. **Reflow paragraphs** joins consecutive nonblank lines into paragraphs before wrapping, with blank lines kept as paragraph breaks. **Break long words** splits a word longer than the width across lines; leave it off and the word stands whole on its own row. A trailing newline is preserved. Use it to prepare prompts or drafts for a narrow reader.
- **Number Lines** prefixes every line with its running number. **Start** sets the first number (0–1,000,000), **Separator** is printed after each number (default `. `), and **Align numbers** pads them with spaces so the digits line up in a column. The padding width comes from the highest number actually printed, so 9 → 10 rolls the column over cleanly. Blank lines keep their place, the original spelling of every line is untouched and a trailing newline is preserved.
- **Word Frequency** counts every word in the connected text and outputs one `word: count` line per ranking. **Ignore case** (on by default) folds The and the into one word; **Min letters** skips shorter filler; **Top** lists only the first rows (0 lists all), and **Order** ranks **Most frequent** first — ties always fall back to A → Z — or alphabetically. A word is a run of letters and digits with optional inner apostrophes, so `don't` and `O'Brien` count as single words and underscores never join one. The **Distinct** output port carries the number of distinct counted words as text, like the other tool counters.
- **Compare Texts** connects two texts to **A** and **B** and reports what changed as a unified, line-by-line diff: `-` lines were cut, `+` lines were added and `@@` marks the position. **Context** (0–9, default 1) keeps that many unchanged lines around each change; 0 lists only the changes. Identical texts produce an empty report, the **Changed** port carries the number of added and cut lines as text, and the whole comparison runs offline — useful for two drafts of one document.
- **Fill Template** assembles text from a pattern written with `{a}`, `{b}`, `{c}` and `{d}`. Each placeholder is filled with the text of the input with the same letter, on every repeat, so one input can appear in several places — a fixed sentence with movable parts, no rows or separator needed. An unwired input becomes empty; **Keep unwired placeholders** prints the placeholder as written instead, so a missing part stays visible in a draft. Braces that are not one of the four placeholders are data and are never touched, and a wired value is never rescanned, so a value that itself contains `{b}` prints as written. The pattern is edited on the card and in Lite, holds up to two million characters and runs completely offline. Point it at short inputs to build prompts, forms or briefs with a guaranteed order.
- **Slice Lines** keeps part of the connected lines: the **First lines**, the **Last lines**, the rest **After skipping** the first lines, or **Every Nth** line counting from the first (1st, 1+Nth, 1+2Nth…). **Count** (0–1,000,000) is how many lines to keep, skip or step by — First and Last keep nothing at 0, a skip of 0 keeps everything, and a step of 0 or 1 keeps every line. **Skip empty lines** leaves blanks out before slicing, because they are spacing, not content. A trailing newline is preserved, as in the other line tools, and the **Kept** output port carries the number of lines actually kept as text. Use it after Shuffle Lines or Sort Lines to keep a sample, or on any list to trim it to a budget.
- **Indent Lines** adds or removes leading spaces on every line. **Spaces** (1–16) is how far to shift, and **Remove indentation** takes the spaces back off instead of adding them — a line with less indentation than requested loses only what it has, and other characters are never touched. Blank lines keep their place and never gain trailing spaces, and a trailing newline survives as in the other line tools. Use it to format XML Parser output, nested lists or code blocks without editing the text by hand.
- **Join Lines** merges every line of the connected text into one assembled string with the chosen **Separator** (blank line, new line, space, comma, none or custom — default `, `), so a list becomes a single tag line, a comma sentence or one flowing row. **Skip empty lines** leaves blanks out of the join, and **Trim line ends** removes spaces and tabs from the ends of every line before joining, without touching the words. The result is exactly the joined parts: the source's trailing newline belongs to the line structure the join replaces. The **Parts** output port carries the number of lines joined as text. Point it at a wildcard draw or any list to build a one-line prompt.
- **Dedupe Lines** keeps the first copy of each line and drops later repeats, without reordering anything — the kept line keeps its original spelling. **Ignore case** compares letters without changing them, so `The`, `the` and `THE` count as one line. Blank lines are ordinary lines: the first blank survives and later same-width blanks are repeats. A trailing newline is preserved, and the **Removed** port carries the number of lines dropped as text. Use it after Combine or Shuffle Lines to clean repeated tags before a request.
- **Reverse Lines** flips the order of the connected lines: the last line comes first and the first comes last. **Skip empty lines** leaves blanks out before flipping, because they are spacing, not content. A trailing newline is preserved as in the other line tools, and the **Lines** port carries the number of lines flipped as text. Use it to read a chronological log newest first, or to turn a best-last ranking into best-first.
- **Escape Text** rewrites the characters that break markup, in one pass over the source so nothing is escaped twice. **XML entities** writes `&amp;` `&lt;` `&gt;` for & < > — and with **Escape quotes**, `&quot;` `&apos;` for " and '. **JSON string** adds the quotes, backslashes and `\n`-style escapes a JSON value needs, including `\u00XX` for control characters; quotes are always escaped there, so the switch changes nothing in JSON mode. The **Characters** port carries the number of characters that were rewritten. Use it before XML Parser when the text may contain & or <, or to embed a reply in a JSON payload. The full tool runs offline.
- **Split Text** cuts the connected text into lines wherever the **Separator** appears — comma (the default, bare so a list without spaces still splits), semicolon, new line, blank line, space or any custom text — the inverse of Join Lines. **Trim parts** (on by default) removes spaces, tabs and line breaks from the ends of every part, and **Keep empty parts** keeps the gaps between neighboring separators as blank lines instead of dropping them. A final newline is a terminator, not an empty part, so it never survives into the result, and the **Parts** output port carries the number of pieces as text. The empty separator cannot cut anything, so the run stops locally with a clear message. Point it at a copied tag line or CSV row to give every part its own line.
- The **Replaced** and **Found** port labels on Replace Text and Extract Matches are drawn in their own row again: the search editor no longer covers them, so every socket keeps its visible name.
- **XML Parser** accepts well-formed fragments with adjacent roots. Run once to discover tag names, or set outputs in advance with names such as `title, body` or `<title>`. Repeats are joined by newlines. Missing outputs return empty strings. First-level mode skips separate nested outputs but retains their text in the enclosing block. DTDs and custom entities are disabled.
- **Text Display** shows the last completed run and copies plain text. The Text Input and Text Display cards both show a live character and word count.

## Image processing

- **Image Input** accepts a file or a clipboard image. Choose **Resize down** and limit the **longest side** or **shortest side** in pixels, or choose **megapixels** (1 MP = 1,000,000 pixels). The dimensions beside the checkbox show the outgoing size. Rounding uses whole pixels. The app preserves proportions, never enlarges an image and does not crop. Change the target or turn resizing off to return to the embedded source. If a source exceeds the PNG limit, enable resizing before importing and confirm whether to embed only the smaller copy. The original file is never changed.
- The **Image** port supplies pixels to an image viewer, saver or vision-capable LLM. **Caption** is a separate, editable text output. The image menu offers full screen, clipboard copy and manual PNG save.
- **Display Image** previews the result in memory. It writes no file unless you save manually. **Save Image** previews and saves a new PNG in `images/` after a successful run. Neither duplicates the preview in workflow JSON.
- Old **Image Generation** placeholders open as **Image Input**. The local preview, ID, custom label and outgoing image wires survive. The unused incoming prompt wire is discarded, but its source is kept. This never creates an API request. Save a copy to keep the converted graph.
- **Size Pick** offers landscape and portrait choices near 1 MP, including [Krea 2 Turbo’s 1K anchors](https://www.krea.ai/docs/user-guide/features/krea-2-turbo) and Anima shapes. Swap width and height with the arrows. Wire the numeric outputs to any image request. A wire overrides just its corresponding manual setting. Ports carry native values; the request shows the nearest legal multiple of 64 for Stable Horde, rounding half steps down. For example, 1376 × 768 requests 1344 × 768.

Click the size field in Editor or Lite to browse all 35 shapes. Filter by model and orientation, use the arrow keys to move, then choose **Use size** or double-click. The diagrams use real proportions. The footer compares the native output and the rounded request before any changes are made.

![Visual 1 MP size picker](docs/sizes.webp)

### Postprocessing

![Local adjustments with the original-image toggle](docs/adjust.webp)

- Connect **Image Input → Postprocessing → Display Image** for a fully offline [grading workflow](docs/postprocessing.webp). Find it under **Nodes → Images**, or search for “bloom”. It accepts any image output, including a generated picture. The original source is not overwritten.
- In Editor or Lite click **Adjust**. Try a preset or set brightness, contrast, highlights, shadows, saturation, vibrance, hue, temperature, HDR effect, bloom and sharpness. Positive shadow/highlight values lighten that range; negative values deepen it. Hue is a rotation in degrees. HDR is simulated single-exposure tone mapping with local contrast, not a multi-exposure merge. Bloom diffuses bright pixels.
- The local preview uses a reduced copy of the wired input or its last result. It never requests generation. Use **Show original**, **Reset**, **Cancel** or **OK**. OK changes settings as one undo step. **Run** evaluates the graph at the input resolution. Running a graph with upstream paid requests submits those requests again. To grade a finished generation offline, save it, load it into an Image Input in a new graph and run the local chain above.
- Zero settings pass the original through unchanged. Adjustments produce 8-bit PNG pixels, preserve dimensions and transparency, and do not pass on embedded text or character definitions. Use a separate original for metadata. Processing is limited to 16 MP and approximately 9 MB encoded PNG; use Resize down before processing larger inputs. No automatic save unless a Save Image node is connected.

### Recent images and full-resolution copy

![Recent images in the Gallery](docs/gallery.webp)

- Open the **Gallery tab** with **Ctrl+G**. It lists recent generated images even if no Save Image node is attached. Filter by **Temporary** or **Saved**. Use **Ctrl+F** to search by node label, date or filename. Labels for saved images are session-only. Use the previous/next buttons to step through results. The last selected image is remembered while switching tabs. Saved images are read from the latest 120 `NodeWay-*.png` files in `images/`; refresh after making changes outside NodeWay. ST card exports have their own naming convention.
- Temporary images are held only in memory (up to 36 or 64 MiB of encoded data, oldest first to expire). **Forget** removes the selected temporary entry; **Clear temporary** removes all of them from Gallery, not from other open views or previous task results. Close the application to release session data. New generation previews are never written into workflow, preset or recovery JSON unless explicitly reused as an input.
- Double-click for full screen. Use **Fit** or **100%** and scroll. **Copy image** or **Ctrl+C** in the viewer copies the full pixel dimensions, not the scaled thumbnail, without embedded metadata. For a resized Image Input, its menu offers **Copy original image** and **Copy resized output** separately. A downstream preview gets the actual wire resolution. **Paste** or **Ctrl+V** on a selected Image Input accepts a clipboard bitmap, supported encoded image or local image file.
- **Save PNG** writes a new file; **Use as input** creates an embedded Image Input in the active graph. The latter becomes part of the workflow when you save it. A full PNG save, not clipboard transfer, is the way to retain embedded text.

### Generation metadata

![Image Input feeding Read Metadata and Remove Metadata](docs/metadata.webp)

1. Open **Generation settings** on an image request and enable **Write prompts and settings to PNG (Automatic1111)**. This is off by default. The output PNG carries a `parameters` text record with the sent prompts, requested sampler, scheduler, steps and CFG, returned seed if available, actual dimensions, model and requested LoRAs. Worker substitutions or a downgrade can change the settings actually used. API keys, the chat transcript and the graph are not added. Review the prompts before sharing.
2. Connect an image to **Read Metadata** and run, or choose **Metadata** in Gallery. The node has separate **Prompt**, **Negative Prompt** and **Metadata** text outputs. Wire a prompt back to a request, Combine, or Text Display. The reader supports PNG text including `iTXt` and `zTXt`, EXIF comments in JPEG/WebP, Automatic1111 parameters, and common ComfyUI API prompt and workflow graphs. Custom conditioning nodes may not yield separate prompts. Unrecognized text stays inspectable. Absent values are empty. Reading never runs embedded code or workflows.
3. **Remove Metadata** outputs a new static PNG with only image samples, palette and transparency. Original PNG pixel chunks are reused. Other formats are decoded first. The original file is not modified. This also removes color profiles and character definitions. It does not erase visible text or watermarks. Connect **Save Image** if you need a file.

## Tasks and history

![Task queue and history](docs/tasks.webp)

The **Tasks** button or **Ctrl+J** toggles the right panel, hidden on launch. It stays with you across all four tabs. On small screens the library steps aside and returns when you close Tasks. Choose **All tasks**, **Active**, **History** or **Failed**. Double-click an entry to inspect it in the panel, or select it and press **Details**. **Back** returns to the queue. Closing the panel never cancels jobs. Clearing finished history releases its snapshots but does not delete saved files.

Search by workflow name, mode, status, date or exact `#number`. The selected task shows its current node, image count and any worker queue estimate. The bar measures completed nodes, not elapsed time. The up arrow moves a waiting task to the front without interrupting running work. The Gallery button filters to the selected task’s generated images.

Up to two independent workflow runs can execute concurrently. Further runs wait in submission order unless promoted (12 total outstanding). Nodes within each run still execute once in dependency order. Every task uses its own workflow snapshot, active chat and API settings. Keep editing, switch workflows, inspect progress, pause dispatch, cancel a specific task, or clear finished history. Pausing does not interrupt running tasks. In-flight network calls may need to finish before cancellation takes effect, and the provider may still charge for work already submitted. No task is automatically retried.

Results merge only into a compatible working copy. A late task cannot revert newer edits or a more recent result. **Details** inspects an individual run. **Load copy** opens a new unsaved workflow with the captured results. **Run again** opens a fresh copy and runs with current credentials, including the usual consent check. For conversations use **Retry** in Chat instead. Recent snapshots are held in memory (up to 10 with a 64 MiB target; the newest is retained). The last 100 status summaries, including workflow names and timing but not inputs, outputs, errors or API keys, are stored in `config/tasks.json`. Older sessions have summaries only.

## Hosted models

Set the **API URL** to your hosted OpenAI-compatible HTTPS base (for example `https://api.example.org/v1`) or a full `/chat/completions` or `/completions` URL. NodeWay uses the same base and bearer key for both modes. In **Request settings**, enter a model ID or click **Fetch models** (`GET /models`). A model appearing in this list does not imply that it supports both endpoints. Use only options supported by that provider. Default-valued optional controls are omitted. The request settings are also accessible when a node is marked for Lite.

### LLM Request: chat completion

![Text and an image supplied to the same LLM Request](docs/journal.webp)

Use **+** / **-** on the node, or **Image inputs** in Request settings, to expose one to five optional image sockets. The original `image` port stays first. Wired sockets cannot be removed until disconnected. Click **After text** to switch to **Before text**, or select placement in the dialog. Connected images are sent in numbered order around the user text as parts of one message. When Chat History supplies the user text, the images are attached to the user turn for this request only, before any post-history instructions. Missing sockets are skipped. An image-only message also works on supporting models. More images can incur higher charges and providers impose their own limits.

Connect System, User, structured History or up to five vision images. The chat endpoint receives a `messages` array. Set the token cap and field, temperature, top P, reasoning effort and JSON mode as supported. Reply and Thinking are separate outputs. Thinking is populated only when the provider returns `reasoning_content` or `reasoning`.

**Prefill** is optional. Type the beginning of an answer on the node or in **Request settings**, or wire a text output to Prefill. A connected value takes priority, including an empty string. A nonempty value is sent verbatim as the **final assistant message**, after all system, history, post-history, user and image content. It is not added to the transcript or automatically prepended to Reply. Some providers reject this or treat it as an ordinary turn instead of continuing. Clear or disconnect the input in that case; NodeWay does not retry a paid request automatically.

### Text Completion: raw prompt

1. Wire **Text Input** to **Prompt** on **Text Completion**. Choose a model supporting the [text completion protocol](https://developers.openai.com/api/reference/resources/completions/methods/create/). This is not a chat endpoint. No chat template or history is added.
2. Optionally set **Suffix** for insertion models. A wire overrides the local suffix. Whitespace in the prompt, suffix and returned text is preserved.
3. Set max tokens, temperature, top P, presence and frequency penalties, seed, stops, echo or best of. **Best of** can bill multiple candidates for one result. Enter up to four stop sequences, one per line. Use `\n` for a line break, `\r` for a carriage return and `\\` for a literal backslash. Leave the provider extensions top K, min P and repetition penalty on Default unless your [provider supports them](https://docs.together.ai/reference/completions).
4. Connect **Text** to Text Display and press **Run**. The API receives `POST /completions` and NodeWay uses `choices[0].text`. With log probabilities requested (0 to 5), the **Logprobs** port emits the provider's token data as JSON text, or empty text when absent.

### Stable Horde and samplers

![Text Input and Size Pick connected to Krea 2 Turbo and Display Image](docs/requests.webp)

Use **Check workers** in Generation settings for a snapshot of how many workers report serving this model. This optional check reads only the [public image catalog](https://aihorde.net/api/v2/status/models?type=image); it never sends your key or prompt or submits a job. Zero workers means generation may time out. If workers are available, their supported sizes and other settings can still vary.

**Anima Turbo** (`Anima-Turbo-v1.1`) and **Krea 2 Turbo** (`Krea2-Turbo_fp8`) each request one image via [Stable Horde](https://aihorde.net/api/). Connect a prompt and, optionally, a negative prompt. Defaults are 1024 × 1024, 8 steps, CFG 1, `er_sde` and `simple`, random seed, slow workers allowed and automatic downgrading enabled. Adjust generation settings on the node. Requests use the service’s SFW settings. Anonymous requests have low priority and are shared. Worker availability, model licenses, costs and limits can change. Cancel stops queued work after the active network operation; completed work may still incur charges. The queue timeout is ten minutes.

Both Turbo defaults match the [Horde recommendations](https://haidra.net/an-image-generation-studio-and-documentation-on-aihorde-net/). [Anima Turbo](https://aihorde.net/details/models/image/Anima-Turbo-v1.1) recommends 8 to 12 steps. [Krea 2 Turbo FP8](https://huggingface.co/AlperKTS/Krea2_FP8) recommends 8. These are recommended settings, not a guarantee of the best result for every prompt.

In **Generation settings**, choose an override or leave **Default (er_sde)**. **Fetch samplers** reads the [public Horde sampler contract](https://aihorde.net/api/v2/status/sampler_constraints) in the background, with no API key or prompt. The list is service-wide, not a promise of model or worker support. Pairs explicitly rejected for `simple` are excluded. The built-in list works offline. Refreshing never silently changes a saved override, and a failed fetch leaves the existing choices usable. **Restore defaults** resets the override and other generation settings. Overrides are per node, not global.

### MOSS-SFT and anonymous generation

**MOSS-SFT** uses the Horde identifier [`MOSS-Image-SFT`](https://stablehorde.net/details/models/image/MOSS-Image-SFT/). Defaults follow the lower end of the published 25 to 50 steps: **25 steps, CFG 2.5, `er_sde`, `simple`, 1024 x 1024, one image**, slow workers and automatic downgrade enabled. Restore defaults returns to these values, not the Turbo defaults. A connected dimension still overrides the corresponding local setting.

The **Use anonymous queue** switch is on by default for MOSS. This uses the public anonymous key, even if you have configured a personal key. Anonymous requests are shared and do not spend account kudos. Turn it off to use your configured key. Without a key the service remains anonymous. [Free-tier limits](https://github.com/Haidra-Org/AI-Horde/blob/main/horde/classes/stable/waiting_prompt.py) vary with queue pressure and model policy. The service can reduce the job or reject it, and a compatible worker must be available. No completion time or free quota is guaranteed.

### LoRA

1. Add **LoRA**. Enter the exact LoRA name or Civitai model page ID. Check **Version ID** only for a specific numeric Civitai **version** ID. Choose a LoRA compatible with the model's base. NodeWay never downloads weights.
2. Set Model and CLIP strength independently from -5 to 5. Both default to 1. Optional trigger words are literal prompt text, not automatic trigger discovery.
3. Connect the purple output to a numbered LoRA input on any Horde node. An output can feed multiple requests. Stable Horde accepts **at most five adapters per generation** ([server validator](https://github.com/Haidra-Org/AI-Horde/blob/469a9b65d3f3e46009fffa6536dc92ce244aea4c/horde/validation.py#L239-L244), [payload specification](https://aihorde.net/api/swagger.json)). Uncheck **Enabled** to bypass an adapter and its triggers without deleting wires.
4. Active adapters go into `params.loras` in socket order. If the prompt is `valley`, the triggers are `soft ink` and `grain`, and the negative input is `fog`, the submitted text is `valley, soft ink, grain###fog`. The source text is unchanged. With no active adapters the LoRA field is omitted. Adapter availability depends on the worker; reported download, format and base-model problems are recorded in **Logs**.

## Chat

![A conversation connected to a workflow](docs/chat.webp)

Start on the **Chat** tab. **Connect model** lets you choose or configure a request and wire the required nodes into your working copy. Nothing is added to the library until you save. Alternatively, wire **Chat History → LLM Request → Return Chat Response** yourself. Add a Text Input to System for context. The selected replies are sent as structured messages, not a flattened transcript. Optional post-history instructions follow the transcript; a connected Post overrides the text field. You can connect one reply to another request for a second pass. Use exactly one Return Chat Response.

**Offline text path.** Click **Local text** on an unconnected Chat tab to build **Chat Input → Combine → Return Chat Response** in the editor. This deliberately simple example wraps each message in quotation marks. Change the prefix/postfix, add text rows, or route the message through XML Parser. It does not invent answers. The Chat Input text port returns the latest user message in the active thread, or empty text if there is none. It works with any text socket, including Text Completion. Use Chat History instead when the provider needs structured conversation turns. Wiring both to one request can send the latest message twice.

**Review the path.** Click **Reply path** to inspect dependencies in execution order. Choose a node to jump to it in Editor. Send needs a connected Chat History or Chat Input on the return path. If a connected LLM has no source, use **Connect Chat History** to add one, or edit the wires. A static return is still valid for an ordinary Editor/Lite Run. Chat does not silently replace existing wiring, run unrelated paid branches or join unrelated chat threads. The model control chooses which existing request to edit, not a different route.

Enter sends, Shift+Enter inserts a line break. Edit, copy, filter or remove messages, or copy the full selected conversation. **Retry** uses the prefix before a reply and adds an alternative. Use the arrows to switch versions without losing later turns. Retry the last user message after a failed call. Declining the initial send confirmation keeps the draft. Send and Retry execute only the return branch. Run in Editor or Lite evaluates the whole workflow and appends any returned answer. Conversations are stored separately per workflow ID.

The **Conversations** section beneath the library lists threads for this workflow, their message counts and pending replies. Filter by name or click a row to switch. The transcript initially renders the latest 48 turns; use **Load older messages** for more. **Ctrl+F** searches selected versions across the entire thread. Paging and filtering never change what goes into a request.

Use **+** next to the conversation name to start another thread in the same workflow. Use the title menu to switch, rename, export the selected transcript to `exports/`, or delete a thread. The message menu can **Fork conversation here** (copies the prefix including reply variants) or add the selected message as a Text Input in Editor. Drafts are retained in memory while switching threads. Only one reply per thread can be pending. Start a different conversation while waiting; a reply returns to its original thread. **Stop** cancels that task, and a failed call leaves the user turn available for Retry.

The **T** button edits the actual System input. If it is empty it can create a wired Text Input; if a processing node supplies it, edit that node instead. Attach files using the paperclip or paste an image into the composer. Each creates an Image Input in Editor and connects the next free socket. These are **workflow inputs shared by all threads**, not private per-turn attachments. They remain connected on subsequent requests until disconnected via the paperclip or Editor. Disconnecting leaves the source node intact. With multiple LLMs, choose the active request from the model button. Chat never sends through a separate hidden model.

### Check context and try another draft

Use **Context** next to **Reply path** to inspect the active branch, selected conversation versions, unsent draft, input connections and attached image names. It previews source data, not guessed model output. There is no extra inference request. Select **History settings** to limit a Chat History node to the most recent user turns, including the new message. Zero means all turns. Assistant replies stay with their user turn. Post-history instructions still come after that selection. The transcript itself is never trimmed. This setting lives on the actual node in Editor and affects Editor and Lite runs too. Plain Chat Input always uses only the latest user text.

![Conversation sources with unsent draft](docs/context.webp)

The attachment strip mirrors real image wires. Click a thumbnail to find its source or **×** to disconnect it for all threads. The message menu offers **Quote in draft**, **Edit as a new version** (keep the original), and **Revise in new conversation** on a user turn. Revise forks the preceding history into a new thread, puts the selected text in the composer and waits for you to choose Send. Normal Edit still updates the selected version in place.

## Portable data and privacy

NodeWay keeps its application data relative to `nw.py`, regardless of your current directory. At startup it creates `workflows/`, `presets/`, `images/`, `exports/`, `wildcards/`, `chats/`, `logs/` and `config/`. These are ignored by Git except the shipped `wildcards/artist.txt`. The working copy is recovered separately from library saves. JSON writes are atomic. Check **Logs** or the rotating `logs/nodeway.log` for errors. Logs record API status, not provider bodies or authorization headers.

The LLM key is session-only. **The API URL and any entered Stable Horde key are stored as plain text in `config/settings.json`.** To avoid saving keys, leave the fields blank and set `NODEWAY_API_URL`, `NODEWAY_API_KEY` or `STABLE_HORDE_API_KEY` in the environment. Do not share your private data folders. HTTPS verifies certificates and does not follow redirects. Endpoints and API keys cannot be configured by workflow files.

Review imported graphs before running. API requests may cost money and send connected inputs to your provider or community workers. Do not send sensitive data. Exports can include input text, embedded images and cached Text Display results, including chat-derived text. Limits: 64 MiB per workflow or preset, 16 MiB per chat collection, about 9 MB per embedded image, two million characters per field, 300 nodes, 3,000 connections and 500 Combine rows. Large changes may require a smaller embedded image or a split workflow.

## Publish with GitHub Desktop

1. Sign in to GitHub Desktop. Fully extract **NodeWay.zip** outside another Git repository, preserving hidden files. Select the nested **NodeWay** directory that contains `nw.py`, `nodeway/`, `docs/`, `examples/`, `wildcards/artist.txt`, `tests/`, `README.md`, `requirements.txt`, `LICENSE`, `.gitignore`, `.gitattributes` and the hidden `.git/` directory. Do not select the ZIP or its parent folder.
2. For a new repository, use **File → Add Local Repository** in GitHub Desktop. Choose that directory, then **Publish repository**. The archive has one local commit on `main`, no remote and no hooks. A clean Changes tab is expected. Nothing has been published automatically.
3. For an **already-created empty remote** with no README, license or initial commit, keep the extracted repository intact. From that directory use `git remote add origin https://github.com/OWNER/REPOSITORY.git` with your own names. Then use **Publish branch** in Desktop, or `git push -u origin main`. Do not force-push over existing files. Git uses `.git/` locally to push the tracked source, not the `.git/` folder itself.

GitHub’s own source snapshots do not include `.git/`. If an extractor skipped dot folders, recover the full ZIP contents first. From the extracted folder, `git rev-parse --show-toplevel` should print that exact folder. If starting from a source snapshot instead, initialize a repository with `git init -b main`, `git add .` and `git commit -m "Initial NodeWay source"` before adding it to Desktop. Confirm that no private files are staged.

## Tests

With the dependencies installed, run `python nw.py --check` for an offscreen first-launch smoke test. It creates and removes a temporary folder beside `nw.py` without touching your library. Run `python -m unittest discover -s tests -v` for the offline suite. HTTP calls are mocked; no API keys or credits are required. Tests cover both legacy storage and current workflows, including radial navigation, grouped drag and undo, task cancellation, full-resolution clipboard copies, individual temporary image removal, threaded chat, reply-path repair and retries. The suite loads all twelve shipped graphs and exercises the new vision requirements, an embedded character card, XML batch order, four Anima previews, the actual Chat tab, zoomed drag/undo, geometry and socket hit testing for every node type, grade controls, alpha preservation, PNG output, and the twenty-one offline text tools end to end, including the new line-boundary searches, spacing-preserving truncation, fold-only wrap, aligned numbering, ranked word counts, natural ordering, skipped Combine rows, the unified comparison, real exported text files, filled templates, sliced, shifted, escaped, joined, deduped and reversed lines, split parts, filtered lines, both length orders, and the optional capture group and curly apostrophe corners. **185 tests passed on CPython 3.10.0** with the pinned packages. All four tabs were also checked on a virtual 800 × 600 X11 display. Paid provider calls were not exercised. Access, quotas, model output and worker availability depend on the services configured by the user.

## License

NodeWay source is released under the [MIT License](LICENSE). The archive contains the desktop source, local Git repository, examples, documentation and tests. No interpreter, model weights or Qt binaries are bundled. PyQt6, Qt and Pillow are installed separately. PyQt6 is separately available under the GPLv3 or a Riverbank commercial license. Qt and the other dependencies have their own terms. Review these before distributing combined applications or binaries.
