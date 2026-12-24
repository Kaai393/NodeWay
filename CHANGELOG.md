# NodeWay 1.28.0

Changes since [1.27.0](https://github.com/LeiLeiMio393/NodeWay/tree/37dc348):

- Add **Search nodes**: **Ctrl+Shift+F** or the new **Search** button on the status strip opens a dialog that filters every node by the text it carries — inputs, patterns, replacements, separators, prompts, prefill and system messages, JSON key paths, XML tags, wildcard banks, LoRA names, chat post messages and labels — plus the node kind, so a query such as `llm` finds every request at once and `mood` finds the input that carries it. The match is casefolded plain text, never a pattern, so a fragment is found wherever it sits. Every row names the node's title and label, the field that matched and a one-line preview cut close around the hit with ellipses on either side, and the footer counts `N of M nodes`. **Enter**, a double click or a click on **OK** closes the dialog and centers the chosen node in the view at reading zoom, selected; **Esc** closes without moving anything. An empty query lists the whole graph in canvas order, which doubles as an index of a workflow you have forgotten. The search reads the node's own data: ids, coordinates, sizes and booleans are structure, not content, and never match, and numbers are skipped the same way. The dialog follows the house rules — a modal native dialog, no nested event loops — and works from any tab, returning to the Editor to center the pick.
- Extend help, the README and the offline suite (313 tests, up from 299) with the searchable-field walk over nested entries, tag lists and stop sequences, the structural exclusions for ids, coordinates and numbers, close-cut previews on long lines, plain-text matching without pattern semantics, the dialog's live filter and typed pick, the reject path that keeps the canvas untouched, the jump back from another tab, and the status-strip button that opens the search.

# NodeWay 1.27.0

Changes since [1.26.0](https://github.com/LeiLeiMio393/NodeWay/tree/a864b7a):

- Add **Markdown to Text**, a twenty-ninth offline text tool and the plain-text companion to the JSON pair. It rewrites the Markdown of a model reply into plain text in one pass: headings lose their hashes and optional closing marks, bold, italic, bold-italic, strikethrough and inline code lose their markers, links keep their words and images keep their alt text, angle autolinks are unwrapped, blockquotes lose the angle, list markers disappear — or stay with **Keep list markers**, so an assembled list keeps its shape — table rows keep their cells with the pipes replaced by two spaces, and the `| --- |` separator row plus horizontal rules are spacing, not content, and leave no line behind. Fenced code is real code: the lines between two fences pass through untouched while the fence lines themselves are removed, so a `# comment` or a `**template**` inside code is never rewritten. Escaped characters such as `\*` resolve to their literal mark. The pass is a straight rewriting, not a full Markdown reader: inline constructs are rewritten in one fixed order — images, links, bold-italic, bold, italic, strikethrough, inline code, escapes — so bold spans may hold italic inside, `2 * 3 * 4` is never emphasis, and `snake_case_word` keeps its underscores. A link can keep its address with **Keep link URLs**, printed as `words (url)`. Empty text passes through with a zero count, exactly as in Escape Text, and the **Marks** port counts every rewritten construct. The node joins **Chat & models** beside Format JSON and JSON Extract, because its job is cleaning replies beside the request nodes — the ring now fills all eight petals — and the searchable palette finds it with **markdown**, **plain**, **strip**, **bold** or **clean**.
- Rewrite block prefixes outside-in, one per line: the quote angle goes first, then the heading hashes, then the list marker, so a quoted heading such as `> # Title` unwraps to `Title` in a single run, and an indented bullet keeps its indentation when its marker leaves. Bold spans reach past inner italics, `2 * 3 * 4` is never emphasis, and `snake_case_word` keeps its underscores, exactly as Markdown itself reads them.
- Extend help, the README and the offline suite (299 tests, up from 283) with headings and closing marks, every emphasis form and its arithmetic and snake-case corners, inline code and escapes, links with and without their URLs, images and autolinks, quotes, list markers in both modes, rules, tables with and without a trailing pipe, fenced and unclosed code, empty and CRLF terminators, the end-to-end run with a wired Marks port, and the field-leak rejections for the two new switches.

# NodeWay 1.26.0

Changes since [1.25.1](https://github.com/LeiLeiMio393/NodeWay/tree/af43f5f):

- Add **JSON Extract**, a twenty-eighth offline text tool. It reads one value out of the connected JSON along a **Key path** — object keys joined by dots, array positions as plain numbers, so `scenes.0.name` reaches the first scene's name and an empty path hands over the whole document. Strings print without quotes, numbers, booleans and null print in their JSON form, and an object prints as compact JSON. **Array items as lines** prints every element of an array on its own line, so a batch of scenes becomes one prompt per row. A key that is not there, or a position past the end of an array, stops the run with the missing part and the place named — or, with **Leave empty**, returns blank text and a zero count, so an optional field can branch instead of failing. Walking into a value that cannot hold the next part — naming a key in an array, or stepping inside a string — always stops the run and names the part, because an empty result would only hide a mistyped path. The document is fully parsed first with the same strict grammar as Format JSON: a broken file stops the run at the line and column of the first mistake, and the JavaScript constants `NaN` and `Infinity` are refused. The **Values** port counts the printed lines. The node lives in the **Chat & models** ring beside Format JSON, now seven petals, and the searchable palette finds it with **extract**, **json** or **path**.
- Both JSON tools now share one parser. Format JSON keeps its exact behavior and messages; the reading code is no longer written twice.
- Fix four unused imports the test suite carried since the 1.24 releases. Nothing changes at runtime.

# NodeWay 1.25.1

Changes since [1.25.0](https://github.com/LeiLeiMio393/NodeWay/tree/491aa4b):

- Fix **separator dialogs**: choosing **Custom…** in Replace Text, Extract Matches, Join Lines, Split Text, Repeat Text or Format JSON and then cancelling the input dialog left the row showing the bare `Custom…` label while the accepted form silently kept the previous separator. The row now restores exactly the choice it showed before the ask — the named separator or the earlier custom value — so what the dialog displays is always what an OK will apply.
- Add **Ctrl+0**: the canvas zoom returns to exactly 100%, keeping the view's center, instead of relying on repeated zoom steps that round to 98% or 102%. The zoom label reads the exact value and the shortcut guide lists the key.

# NodeWay 1.25.0

Changes since [1.24.1](https://github.com/LeiLeiMio393/NodeWay/tree/b32645c):

- Add **Hash Text**, a twenty-seventh offline text tool. It digests the connected text into a hexadecimal checksum with **SHA-256** (the default), **SHA-1** or **MD5** — the last two exist for legacy checksum lists and must not guard secrets, and MD5 is requested as non-security where the platform supports it, so FIPS-mode systems still open legacy lists. The same text always produces the same digest, so two digests that match prove two texts are identical and a digest that changes proves the text changed. The digest covers every character — spaces, line breaks and a final newline included — and characters are UTF-8 encoded before hashing. **Uppercase letters** prints A to F in capitals, the **Characters** port counts the hashed characters, and an empty input stops the run locally with a clear message, because a hash of nothing is almost always a wire that was meant to carry something.
- Add **URL percent** mode to **Escape Text**, a third mode beside XML entities and JSON string. It percent-encodes every space, symbol and letter outside A to Z — `two & three` becomes `two%20%26%20three` — so a value can ride inside a link or a query string. The same mode can instead **Decode % escapes**, turning every `%XX` escape back into its character in one pass, exactly like the XML pass: a decoded `%` is data and is never read again, while a percent sign that is not a complete escape (`50%`) or an escape whose bytes are not valid UTF-8 stops the run with the offending text named instead of a silent replacement. The **Characters** port carries the number of characters rewritten, or the number of escapes decoded; the new switch stays on Escape Text, is disabled outside URL mode on the card, and older files keep their meaning.
- Regroup the radial **Nodes** menu: **Format JSON** moves from Utilities to **Chat & models**, where its job lives — checking model replies beside the request nodes — and **Hash Text** takes the freed Utilities petal, keeping the ring at eight petals. The searchable palette finds the new tool by everyday words (checksum, digest, sha, md5, fingerprint, verify…), and Escape Text is found by url, percent, encode and decode as well.
- Add **Seed** to LLM Request. A signed 64-bit integer typed in Request settings is sent in the request's `seed` field: the same seed, prompt and settings tend to produce the same reply on models that support seeding, which makes a template reproducible while tuning it. The field is omitted from the request while blank, the seed is validated to the signed 64-bit range exactly like the Text Completion seed, and the field stays on the chat node — Text Completion keeps its own.
- Add **Export graph image**: the status strip gains a **Graph image** button and **Ctrl+Shift+E** a shortcut, and both write the whole graph — cards, wires, grid dots and group frames — as one `exports/Graph-…png` file at twice the scene resolution, in the same never-overwrite style as the other exports. Rendering goes through the view rather than the scene, so the grid dots and the group frames the view paints behind the cards travel with the picture; the longest edge is capped at 8192 pixels and the whole image at roughly 33 megapixels, and an empty canvas reports that there is nothing to export.
- Fix **Format JSON**: the reader accepted the two JavaScript constants `NaN` and `Infinity` — and numbers so large they overflow to an infinity, such as `1e999` — and printed them back, so a document the node called valid was not valid JSON at all. All three now stop the run with a clear message, exactly like a syntax mistake, while ordinary numbers, including huge integers, keep working unchanged.
- Fix the minimum widths of the Pad Lines, Interleave Lines, Format JSON and Repeat Text cards: the four cards could not shrink below the generic minimum, so their design widths were unreachable when zooming out. They now shrink exactly to their designed widths.
- The engine's Text Display passthrough is now an explicit branch, and any kind that reaches the dispatcher without a handler stops the run with a clear internal message instead of silently behaving like a display node.
- Add the **File diff** example, a sixteenth starter that runs fully offline: two Read Text nodes hold a short scene brief in an original and a revised copy, Compare Texts reports every changed line as a unified diff, and Text Display shows the changes. Load your own files to compare any two documents.
- Extend help, the README and the offline suite (270 tests, up from 252) with known vectors and UTF-8 rules for all three digests, field-leak rejections, percent-encoding and strict decoding in both directions with their error paths, the rejected JSON constants, the request seed in the payload and validation, the graph image export round trip with a non-blank pixel check, the Utilities ring regrouping, and the new starter graph end to end.

# NodeWay 1.24.1

Changes since [1.24.0](https://github.com/LeiLeiMio393/NodeWay/tree/61fc512):

- Fix **Write Wildcards Bank**: a bank text that writes a wildcard inside a folder marked with `## DELETE FOLDER` crashed the run with an internal NameError instead of the intended message. The check now names the folder — `'name' is written inside folder 'colors', which is marked for deletion.` — and nothing is written, exactly as the other path conflicts behave. A regression test covers the message, and the sweep for the same scoping mistake elsewhere came up empty.

# NodeWay 1.24.0

Changes since [1.23.0](https://github.com/LeiLeiMio393/NodeWay/tree/0b30266):

- Add **Interleave Lines**, a twenty-sixth offline text tool. It weaves two connected texts line by line: the first line of **Text**, then the first line of **With**, then the second of Text, and so on — and when one side runs out, the remaining lines of the other follow, so nothing is ever dropped. **Skip empty lines** leaves the blank rows of both sides out of the weave first, the **Lines** port counts the woven lines, and a final newline on the first input terminates the result, exactly as in the other line tools. A run without a second wire stops locally with a clear message, and the field stays off every other node kind because the second text always travels on a wire. The **Utilities** radial ring fills to eight petals with the new node beside Pad Lines.
- Add **Center** to Pad Lines. The third alignment splits the fill around the text so a short line sits in the middle of the width, and a gap that cannot split evenly puts the extra character on the right, so columns keep lining up on the left edge. Long lines and blank lines still pass through untouched, and the Padded port counts centered rows like any other. Both new alignments live on the card, in the Lite Settings dialog and in validation.
- Add the **Alternating drafts** example, a fifteenth starter that runs fully offline: a title is centered with Pad Lines in dots, two drafts — scenes and moods — are woven line by line with Interleave Lines, Combine assembles the header and the weave, and Text Statistics measures the result.
- Extend help, the README and the offline suite (252 tests, up from 245) with alternation, remainders, blank-line skipping and terminators, missing-wire errors, centered padding with odd gaps, field-leak rejections for the new port name, and the new starter graph.

# NodeWay 1.23.0

Changes since [1.22.0](https://github.com/LeiLeiMio393/NodeWay/tree/f28e62f):

- Add **Pad Lines**, a twenty-fifth offline text tool. It widens every short line to a **Width** of 1–200 columns with one **Fill** character: **Pad end** keeps the text at the left and closes the gap on the right, **Pad start** fills the left for right-aligned number columns. Lines already at or beyond the width pass through untouched, blank lines stay blank so they never gain trailing spaces, nothing is ever cut, a trailing newline survives, and the **Padded** port counts the lines that actually received fill characters. A fill that is not exactly one printable character (a new line or empty text) stops the run locally with a clear message. The **Utilities** radial ring grows to seven petals with the new node beside Format JSON and Repeat Text.
- Add a **local System prompt to LLM Request**: type standing instructions in Request settings instead of wiring a Text Input. A connected System input overrides the local value — even when the wire carries an empty string, exactly like Prefill — the card notes a locally set prompt with its text in the tooltip, the message stays the first system entry in the payload, and the field is validated to two million characters. Text Completion and every other node kind reject the field, so older files keep their meaning.
- Extend help, the README and the offline suite (245 tests, up from 240) with both padding alignments and fill characters, validation bounds and field leaks, the local system prompt in the payload, override and validation paths, and the seven-petal Utilities ring.

# NodeWay 1.22.0

Changes since [1.21.0](https://github.com/LeiLeiMio393/NodeWay/tree/d415623):

- Add **Format JSON**, a twenty-third offline text tool. It checks the connected JSON and prints it again: **Compact** prints one line with the shortest separators, **2 spaces** and **4 spaces** put every key on its own row, and **Sort keys** prints object keys in A → Z order. The rewrite is a full parse, not a cosmetic pass — a broken document stops the run with the line and column of the first mistake instead of a raw parser error, and a valid document comes back with exactly the same values, duplicate object keys keeping the last value as every JSON reader does. The **Keys** port counts the top-level keys of an object or the items of an array, a result beyond two million characters stops the run locally, and Unicode stays readable (`ensure_ascii=False`). Use it after a JSON-mode LLM reply or before Save Text.
- Add **Repeat Text**, the twenty-fourth offline tool. It prints the connected text again the chosen number of **Times** (1–1,000) joined by the chosen **Separator** — the separator stands between the copies, so the result never ends with a dangling separator, and one copy passes the text through unchanged. An empty input, a zero count or a result beyond two million characters stops the run locally with a clear message, and the **Copies** port carries the count as text. Point it at one scene prompt to build a batch for several image requests.
- Regroup the radial **Nodes** menu: the **Stats & compare** ring becomes **Utilities** and now holds Text Statistics, Word Frequency, Compare Texts, Filter By List and the two new tools on six petals. The searchable palette finds them by everyday words (json, pretty, minify, validate, duplicate, copies, batch…) and in Lite both tools appear with a Settings dialog.
- Add **stop sequences to LLM Request**: up to four, one per line in Request settings with the same `\n`, `\r` and `\\` escapes as Text Completion. The reply ends before the matched text, which is never printed, and an empty list is omitted from the request. Validation rejects more than four, empty or oversized sequences, and the other completion-only fields still stay on Text Completion.
- Add **rotate and flip to Postprocessing**: the Adjust dialog gains an **Orientation** section with quarter-turns clockwise (90°, 180°, 270°) and horizontal or vertical mirroring. Flips apply before the turn, both after the tonal changes, and the alpha plane follows so transparency stays in place — a turned 16 MP portrait keeps every clear pixel. A neutral grade with no orientation remains a lossless bypass, presets leave the orientation alone, Reset clears it, and the card's note shows the current turn and flips. Changing any of the three clears cached previews of the node and its downstream chain.
- Replace the chat transcript export: the conversation toolbar gains an export button and the thread menu's **Export transcript** now writes the same readable **Markdown** file — workflow and thread name on top, one `## You` / `## Assistant` section per turn — as `exports/Chat-….md` with a timestamp, so every export keeps its own copy and unsafe names are reduced to letters. The old plain-text `Chat-….txt` export is gone.
- Add the **JSON reply** example, a fourteenth starter: one Text Input asks for a strict JSON object, the LLM Request runs with **Request JSON object** on, Format JSON checks and pretty-prints the reply for Text Display, and Text Statistics measures it.
- Extend help, the README and the offline suite (240 tests, up from 221) with JSON styles, sorted keys and located errors, repeated copies and separators, stop sequences in the payload and validation, quarter-turn and flip orientation with alpha preservation, the Markdown export round trip, the Utilities ring coverage and the new starter graph.

# NodeWay 1.21.0

Changes since [1.20.0](https://github.com/LeiLeiMio393/NodeWay/tree/7f694a0):

- Add the **Wildcards Manager**, a fifth tab (Ctrl+5) that maps one bank — the `wildcards/` folder or a chosen subfolder bank — as an editable graph. Every `.txt` file, subfolders included with the relative name on the card, becomes a node. Cards are layered left to right with the reference-graph depth algorithm: wildcards that other wildcards refer to form the core on the left, inner leaves sit on the right, and within a layer the most connected files come first. Each reference between two files draws a wire whose opacity and thickness grow with the number of references, so heavily used chains stand out and incidental ones fade.
- Every card edits its wildcard in place: entries type directly on the card body, **Add entry** appends a line and **Delete line** removes the line at the cursor, each card shows an unsaved dot and its entry count, and **Save** commits every changed, added or deleted file through the same strict bank pipeline as Write Wildcards Bank — paths checked, header matched, deletions applied after the run of checks. Folders whose every wildcard is deleted are removed as `## DELETE FOLDER`, while folders holding stray non-wildcard files stay. `__wildcard__` links render in mint, `{a|b|c}` randomization in amber (nested braces included, via the same segment parser as the prompts), and references that resolve to nothing wave in red with a broken count on the card footer and the missing names in the tooltip.
- The manager keeps power users fast: a **Bank** selector for the root and every subfolder bank, a filter that dims every card not matching in name or entry text, zoom and fit controls, pan by dragging blank space, hover and selection highlight of the touched wires with arrowheads, column captions (Core wildcards → Layer → Inner leaves), per-card radial menus (focus, add entry, copy `__name__`, references report, delete wildcard, new wildcard, fit, save), a bank radial menu on empty space, an unsaved indicator in the toolbar and status strip with files · entries · broken references, and F5 to rescan from disk behind a confirmation when edits would be lost. Both bank nodes gained an **Open Manager** button that opens the same bank in the tab.
- Add the **Wildcards gardener** example, a thirteenth starter: Read Wildcards Bank dumps the whole bank, Combine appends the user's task notes, one LLM call receives a system prompt specifying the bank format and update protocol in full detail — file sections, escaping, reference integrity, randomization, deletion markers, what never to do — and Write Wildcards Bank saves the reply back, applying `## DELETE FILE` and `## DELETE FOLDER` markers. Pick the same bank in both nodes to garden a subfolder bank.
- Extend help, the README and the offline suite (221 tests, up from 203) with bank-model editing, revival, save roundtrips, emptied-folder deletion, stray-file retention, resolution and broken-reference coverage, manager tab and map tests with card commits, filters and bank switching, and the gardener round trip with a mocked reply.

# NodeWay 1.20.0

Changes since [1.19.1](https://github.com/LeiLeiMio393/NodeWay/tree/9592097):

- Add **wildcards banks**: the `wildcards/` folder — or any subfolder of it, used as a separate bank — can now be exported as one portable, line-oriented bank text. Each file becomes a `## FILE: name … ## END FILE` section with one entry per line (relative names include subfolders, so `colors/warm` matches `__colors/warm__`), and `## DELETE FILE:` / `## DELETE FOLDER:` markers remove obsolete items. A line that starts with `#` or `\` is escaped with one leading backslash, so entries can never be mistaken for directives; the header names the bank and is checked before writing.
- Add **Read Wildcards Bank**: exports the whole bank as structured text with a **Files** count port, ready to hand to an LLM for review or rewriting. A **Bank** selector switches between the root folder and any subfolder bank.
- Add **Write Wildcards Bank**: parses connected bank text strictly — every path is checked (no escaping the bank, no links, no case-only collisions, no writing inside a folder marked for deletion) — then rewrites the bank only after the rest of the run succeeds. **Allow deleting files and folders** (on by default) gates the `## DELETE` markers, and the **Report**, **Files** and **Deleted** ports describe what changed. Only one writer per bank per run is allowed.
- Regroup the radial **Nodes** menu: **Images & cards** now collects Display Image, Save Image, Read/Remove Metadata, Postprocessing and both ST card tools on eight petals, and a new **Wildcards** root category holds the two bank nodes. The searchable palette finds them by everyday words (bank, folder, dump, rewrite…); both appear in Lite with a bank selector.
- Extend the offline suite (203 tests, up from 189) with scan, reference-graph, layered-column layout, format roundtrip, escaping, deletion, conflict, validation and engine coverage for both nodes.

# NodeWay 1.19.1

Changes since [1.19.0](https://github.com/LeiLeiMio393/NodeWay/tree/64d8877):

- Add a coarse nudge step: **Ctrl+arrow** moves the selection by fifty units, completing the keyboard trio — Shift+arrow for a single unit, plain arrows for ten, Ctrl+arrow for fifty. The steps coalesce into one undo entry exactly as before, and the arrows keep editing text whenever a field has the focus.
- Extend the offline suite (189 tests, plus the coarse-step subtest) and the shortcut guide.

# NodeWay 1.19.0

Changes since [1.18.0](https://github.com/LeiLeiMio393/NodeWay/tree/be60044e523503e4d0a84347d5a4f10a1c726ad1):

- Add **Filter By List**: connect a text and a second **List** input, then keep the lines that appear in the list — **Shared lines** — or remove exactly those lines — **Not in list**. Each line is compared whole, optionally without case with **Ignore case**, and the list's blank lines are never entries. Blank lines of the text are ordinary lines: they cannot be listed, so Shared drops them and Not in list keeps them. A missing list input stops the run locally with a clear message, the **Kept** port carries the number of lines left after the filter, and a trailing newline survives when any line does. Point it at a blocklist to strip unwanted tags, or at an allowlist to keep only approved entries.
- Add **Distinct words** to **Text Statistics**: the report now counts how many different words the text contains, compared without case, so The and the count once. The figure sits between Words and Lines, and existing tests and examples keep working.
- Add **arrow-key nudging**: the selected node — or a whole Ctrl-clicked selection, group included — moves by ten units with the arrow keys, and **Shift+arrow** slows the step to a single unit. Repeated presses coalesce into one undo entry, the cards glide without rebuilding, and the arrows keep editing text whenever a field has the focus.
- Fix **Wrap Text**: a whitespace-only line longer than the width vanished from the output entirely. A line with no words is blank spacing: it now keeps its place unchanged, exactly like a blank line, instead of disappearing.
- The **Stats & compare** ring gains its fourth petal with Filter By List, beside Text Statistics, Word Frequency and Compare Texts. The new tool also appears in the searchable palette with aliases (list, blocklist, allowlist, intersect, membership…), on the canvas with inline controls, and in Lite with a Settings dialog. No new runtime dependencies. Existing version 1 workflows and chats remain readable; older releases cannot open the new node kind.
- Extend help, the README and the offline suite (189 tests, up from 185), including operation, engine, wiring, validation, card, Lite and dialog coverage for the new node, the distinct-words figure, the fixed whitespace-only wrap corner, and keyboard nudging with multi-selection and grouped undo.

# NodeWay 1.18.0

Changes since [1.17.0](https://github.com/LeiLeiMio393/NodeWay/tree/543faf844a20c5853050b1f6b0629db449f316b9):

- Add **Split Text**: cut the connected text into lines wherever the **Separator** appears — comma (the default, bare so a list without spaces still splits), semicolon, new line, blank line, space or any custom text — the inverse of Join Lines. **Trim parts** (on by default) removes spaces, tabs and line breaks from the ends of every part, and **Keep empty parts** keeps the gaps between neighboring separators as blank lines instead of dropping them. A final newline is a terminator, not an empty part, so it never survives into the result, and the **Parts** port carries the number of pieces as text. The empty separator cannot cut anything, so the run stops locally with a clear message.
- Add **Filter Lines**: keep the lines that contain a match of a literal or regex search — or remove exactly those lines with **Remove matching lines**. Each line is searched on its own, so `^` and `$` anchor at that line's ends without extra flags, and **Ignore case** folds A to a for the search only. A line is kept or dropped whole, a trailing newline survives when any line does, and the **Kept** port carries the number of lines left after the filter as text. Useful for pulling TODO items out of a plan or stripping unwanted tags from a list.
- Add **Shortest** and **Longest** orders to **Sort Lines**: line length now ranks the list, and equally long lines always fall back to A → Z, never reversed — **Ignore case** compares the tiebreak and **Natural numbers** breaks ties as numbers, so `a1`, `a2`, `bb`, `a10` keeps that exact order by length. Works with **Unique lines**, which keeps the first copy before sorting, and old `A → Z` / `Z → A` files open unchanged.
- Add the **Tag cleanup** example, a twelfth editable starter: Split Text cuts a copied tag line into one tag per line, Filter Lines drops the unwanted tags, Dedupe Lines keeps the first copy of each, Sort Lines orders them and Join Lines rebuilds one clean line. The whole graph runs offline.
- Fix **Extract Matches**: an optional capture group that skipped a match — for example group 2 of `(a)(x)?` on plain `a` — crashed the run with a raw joining error. A group that did not take part is a position without content: it now joins nothing, exactly like a zero-width match, instead of breaking the run.
- Fix **Change Case** Title mode: a curly apostrophe no longer counts as a word boundary, so `don’t` and `o’brien` become `Don’t` and `O’brien` exactly like their straight-apostrophe forms.
- The **Text tools** ring grows to eight petals with Filter Lines between Extract Matches and Normalize Text, and Split Text after Wrap Text. Both new tools also appear in the searchable palette with aliases (cut, break, separate, csv… / keep, remove, exclude, sieve…), on the canvas with inline controls, and in Lite with Settings dialogs. No new runtime dependencies. Existing version 1 workflows and chats remain readable; older releases cannot open the two new node kinds or the new Sort orders.
- Extend help, the README and the offline suite (185 tests, up from 178), including operation, engine, wiring, validation, card, Lite, dialog and example coverage for the new nodes, both length orders with their tiebreaks, a split → filter chain with count ports, the fixed optional-group and curly-apostrophe corners, and the new starter graph end to end.

# NodeWay 1.17.0

Changes since [1.16.0](https://github.com/LeiLeiMio393/NodeWay/tree/a422052b47003945dc2b6d6c8c2a0252f57778e6):

- Add **Join Lines**: merge every line of the connected text into one assembled string with the chosen **Separator** — blank line, new line, space, comma, none or custom, default `, ` — so a list becomes a single tag line, a comma sentence or one flowing row. **Skip empty lines** leaves blanks out of the join, and **Trim line ends** removes spaces and tabs from the ends of every line before joining without touching the words. The output is exactly the joined parts, so the source's trailing newline does not survive into the result, and the **Parts** port carries the number of lines joined as text. Useful after a wildcard draw or Sort Lines to build one-line prompts.
- Add **Dedupe Lines**: keep the first copy of each line and drop later repeats, without reordering anything. **Ignore case** compares letters without changing them, so The, the and THE count as one line. Blank lines are ordinary lines — the first blank survives — and a trailing newline is preserved as in the other line tools. The **Removed** port carries the number of lines dropped as text. Useful after Combine or Shuffle Lines to clean repeated tags before a request.
- Add **Reverse Lines**: flip the order of the connected lines, the last line first. **Skip empty lines** leaves blanks out before flipping. A trailing newline is preserved, and the **Lines** port carries the number of lines flipped as text. Useful for reading a chronological log newest first, or turning a best-last ranking into best-first.
- Regroup the radial **Nodes** menu into eight root categories: the **Lines** ring collects Sort, Shuffle, Number, Slice, Indent, Join, Dedupe and Reverse Lines on all eight petals, and the new **Stats & compare** ring holds Text Statistics, Word Frequency and Compare Texts. The root wheel now uses all eight petals for its categories. The searchable palette finds the new tools by everyday words (merge, duplicates, flip…).
- Fix a corner shared by Shuffle Lines, Slice Lines and Reverse Lines: when every line was dropped — a blank-only list with **Skip empty**, or a First/Last slice of zero — a lone trailing newline could survive as the entire output. A final newline terminates the last line; with no lines kept, nothing is terminated and the output is now empty.
- All three new tools run completely offline, appear in the palette with aliases, in the radial menu, on the canvas with inline controls, and in Lite with Settings dialogs. Their fields validate on load and stay on their own node kinds. No new runtime dependencies. Existing version 1 workflows and chats remain readable; older releases cannot open the three new node kinds.
- Extend help, the README and the offline suite (178 tests, up from 174), including operation, engine, wiring, validation, card, Lite and dialog coverage for the new nodes, a dedupe → reverse → join chain with count ports, and the fixed lone-newline corner for the shuffle, slice and flip paths.

# NodeWay 1.16.0

Changes since [1.15.0](https://github.com/LeiLeiMio393/NodeWay/tree/32ef59177ee0ec83c25d9e5e55479804c56df42e):

- Add **Indent Lines**: add leading spaces to every line, or take them back off with **Remove indentation**. **Spaces** (1–16) is how far to shift; a line with less indentation than requested loses only what it has, and no other character is touched. Blank lines keep their place and never gain trailing spaces, and a trailing newline survives as in the other line tools. Useful for formatting XML Parser output, nested lists or code blocks.
- Add **Escape Text**: rewrite the characters that break markup, in one pass over the source so nothing is escaped twice. **XML entities** writes `&amp;` `&lt;` `&gt;` for & < > — plus `&quot;` `&apos;` with **Escape quotes**. **JSON string** adds the quotes, backslashes and `\n`-style escapes a JSON value needs, including `\u00XX` for control characters; quotes are always escaped in JSON mode. The **Characters** output port carries the number of characters rewritten. Useful before XML Parser, or when embedding a reply in a JSON payload.
- Both tools run completely offline, appear in the searchable palette with aliases, in the radial menu — the **Text** ring gains Escape Text and **Lines & stats** gains Indent Lines, both now using all eight petals — and in Lite with Settings dialogs. Their fields validate on load and stay on their own node kinds. No new runtime dependencies. Existing version 1 workflows and chats remain readable; older releases cannot open the two new node kinds.
- Rename the Text Statistics line **Without spaces** to **Without whitespace**: the figure always counted tabs and line breaks as well, and the label now says so.
- Extend help, the README and the offline suite (174 tests, up from 171), including operation, engine, wiring, validation, card, Lite and dialog coverage for the new nodes, and a round trip from escaped text through XML Parser back to the original characters.

# NodeWay 1.15.0

Changes since [1.14.0](https://github.com/LeiLeiMio393/NodeWay/tree/e4c0c5cc0dd97ca1df3f60beced36fd67d171874):

- Add **Fill Template**: assemble text from a pattern written with `{a}`, `{b}`, `{c}` and `{d}`. Each placeholder is filled with the text of the input with the same letter, on every repeat, so one input can appear in several places. An unwired input becomes empty, or prints its placeholder as written with **Keep unwired placeholders** — handy for drafts where the missing part stays visible. Braces that are not one of the four placeholders are data and are never touched, and a wired value is never rescanned, so a value that itself contains `{b}` prints as written. The pattern lives on the card and in Lite, with up to two million characters like any text field. The whole node runs offline.
- Add **Slice Lines**: keep part of the connected lines — the **First** lines, the **Last** ones, the rest **After skipping** the first lines, or **Every Nth** line counting from the first. **Count** is how many lines to keep, skip or step by (0 keeps nothing for First and Last, keeps everything after no skip, and steps like 1 for Every). **Skip empty lines** leaves blank lines out before slicing, because they are spacing, not content. A trailing newline survives as in the other line tools, and the **Kept** port carries the number of lines actually kept.
- Add the **Text templates** example, an eleventh editable starter: Fill Template assembles a three-part brief in a fixed order, Slice Lines keeps the top two lines for a short list, and Text Statistics measures the assembled brief. The whole graph runs offline.
- The **Text** radial ring grows to seven nodes with Fill Template, and **Lines & stats** grows to seven with Slice Lines; both stay within the eight-petal wheel. Both new tools appear in the searchable palette with aliases and in Lite — Fill Template with an inline pattern editor and a Settings dialog, Slice Lines with a Settings dialog.
- Improve node search: the palette now finds Combine, XML Parser, Text Display, Image Input, Display Image, Save Image, both ST card nodes, Size Pick, Chat Input, Chat History and Return Chat Response by their everyday words (join, merge, parse, show, preview, export, character, dimensions, reply…), not only by their exact titles.
- Remove a dead duplicate branch in the workflow defaults that could never run. No new runtime dependencies. Existing version 1 workflows and chats remain readable; older releases cannot open the two new node kinds.
- Extend help, the README and the offline suite (171 tests, up from 166), including operation, engine, wiring, validation, card, Lite, dialog, example and release coverage for the new nodes.

# NodeWay 1.14.0

Changes since [1.13.0](https://github.com/LeiLeiMio393/NodeWay/tree/9bbea192341bf3a1922380c810d78b6e6753fa5a):

- Add **Read Text**: load a UTF-8 text file into the workflow with **Choose file…** on the card or in Lite. Plain text, Markdown, CSV, JSON, XML and YAML filters are offered, and any file can be opened. The contents are **copied, not linked** — embedded exactly like a typed Text Input, up to two million characters — so the workflow stays portable and the original file is never changed. Non-UTF-8 and oversized files stop with a clear message.
- Add **Save Text**: write the connected text to a new `exports/Text-…txt` file after a successful run, mirroring **Save Image**. The file is written only when the whole workflow succeeds, a new file is created per run, existing files are never overwritten, and the node passes the text through for further nodes. Missing or whitespace-only input stops the run locally before any network work.
- The **Text** radial ring grows to six nodes: Text Input, Read Text, Combine, XML Parser, Save Text, Text Display. Both new nodes also appear in the searchable palette with aliases and in Lite — Read Text with a Choose file button, Save Text with its exports/ location. No new runtime dependencies. Existing version 1 workflows and chats remain readable; older releases cannot open the new node kinds.
- Extend help, the README and the offline suite (166 tests, up from 164), including engine writes of real exported files, passthrough wiring, failure paths and desktop card coverage.

# NodeWay 1.13.0

Changes since [1.12.0](https://github.com/LeiLeiMio393/NodeWay/tree/5e788b4a0227ec4d7ccdb255dcee020e410bfb22):

- Add **Compare Texts**: connect two texts to **A** and **B** and get a unified, line-by-line diff — `-` lines were cut, `+` lines were added, `@@` marks the position. **Context** (0–9, default 1) keeps that many unchanged lines around each change; 0 lists only the changes. Identical texts produce an empty report, the **Changed** port carries the number of added and cut lines as text, and the whole comparison runs offline. The first text tool with two inputs.
- Add **Natural numbers** to **Sort Lines**: digit runs compare as numbers, so `page 2` sorts before `page 10`. Works with both orders, with **Ignore case** and with **Unique lines**; leave it off for plain spelling order.
- Add **Skip empty rows** to **Combine**: rows whose connected value is blank or only spaces are left out entirely — prefix, postfix and separator included — so optional parts never leave dangling separators. The checkbox sits under the separator on the card; disconnected rows remain ignored as before.
- Compare Texts appears in the searchable palette with aliases, in the **Lines & stats** ring (now six nodes) and in Lite with a Settings dialog. No new runtime dependencies. Existing version 1 workflows and chats remain readable; older releases cannot open the new node kind or the new optional flags.
- Extend help, the README and the offline suite (164 tests, up from 160), including operation, engine, wiring, validation, card and Lite coverage for the new node and flags.

# NodeWay 1.12.0

Changes since [1.11.1](https://github.com/LeiLeiMio393/NodeWay/tree/4c4aa3610481bc298531b57fd431cf77be6a5dd4):

- Add **Wrap Text**: fold longer lines to a width of 20–200 columns without changing or losing a word. Lines already within the width pass through completely unchanged, so their original spacing survives everywhere else. **Reflow paragraphs** joins consecutive nonblank lines before wrapping (blank lines stay as paragraph breaks) and **Break long words** splits an overlong word across rows; off, it stands whole on its own row. A trailing newline survives, as in the other line tools.
- Add **Number Lines**: prefix every line with its running number. **Start** (0–1,000,000), an editable **Separator** (default `. `) and **Align numbers**, which pads labels with spaces so the digits line up — the padding width comes from the highest number actually printed. Blank lines keep their place and the original spelling of every line is untouched.
- Add **Word Frequency**: count every word and rank the counts. **Ignore case** (on by default) folds The and the into one word, **Min letters** skips shorter filler, **Top** keeps the first rows (0 lists all) and **Order** ranks most frequent first — ties always fall back to A → Z — or alphabetically. A word is a run of letters and digits with optional inner apostrophes, so `don't` counts as one word and underscores never join one. The **Distinct** port carries the number of distinct counted words as text.
- Add the **Word counts** example, a tenth editable starter: Wrap Text tidies margins, Number Lines adds aligned references and Word Frequency ranks the most common four-letter words; Text Statistics measures the source. The whole graph runs offline.
- Regroup the radial **Nodes** menu: the eight-node **Text tools** ring becomes six editors — Replace Text, Extract Matches, Normalize Text, Truncate Text, Change Case, Wrap Text — and a new **Lines & stats** ring collects Sort Lines, Shuffle Lines, Number Lines, Text Statistics and Word Frequency.
- Fix a 1.9 display glitch: the **Replaced** and **Found** port labels on Replace Text and Extract Matches were painted underneath the full-width search editor and were invisible. The editor block now starts below the label row, so every socket keeps its visible name.
- Tighten load validation: **Ignore case** must be a boolean on the nodes that accept it (a non-boolean previously slipped through Sort Lines), and the search-only **Lines** flag is rejected on other node kinds.
- All three new tools run completely offline, appear in the searchable palette with aliases, in both radial rings, in Lite with a Settings dialog, and their fields validate on load and stay on their own node kinds. No new runtime dependencies. Existing version 1 workflows and chats remain readable; older releases cannot open the new node kinds.
- Extend help, the README and the offline suite (160 tests, up from 153), including operation, engine, validation, example, card, Lite and radial coverage for the new nodes.

# NodeWay 1.11.1

Changes since [1.11.0](https://github.com/LeiLeiMio393/NodeWay/tree/d38bdc5a644437f5f99523f4ff70e5a2fc83c91b):

- Add **Skip empty** to **Shuffle Lines**: blank lines are spacing, not choices, so they can be left out of the draw. Pasted lists with gaps no longer waste picks on empty lines. The checkbox sits next to Unique lines on the card and in the Lite dialog, and validates on load.
- Add the **Random prompt parts** example, a ninth editable starter: Normalize Text tidies a messy artist list, Shuffle Lines draws three names (seeded for a repeatable draw, empty for a fresh one each run) and Combine joins them to a subject before Text Statistics measures the assembled prompt. The whole chain runs offline.
- **Collapse spaces** in Normalize Text now removes leading indentation as well: a collapsed run no longer leaves a half-indented line. Leave the option off to keep indentation untouched.
- No new runtime dependencies. Existing version 1 workflows and chats remain readable; older releases cannot open the new optional field. The offline suite grows to 153 tests.

# NodeWay 1.11.0

Changes since [1.10.1](https://github.com/LeiLeiMio393/NodeWay/tree/4d43c35925a4dd3e3ddea550237f293819e178fc):

- Add **Normalize Text**: tidy whitespace without touching a word. Fix line endings (CRLF and CR become plain newlines, on by default), trim spaces at line ends, and choose how blank lines behave — collapse runs to one, remove them all, or keep them. Tabs become 1–8 spaces, space runs inside a line collapse to one, the text's edges can be stripped and the result can end with exactly one newline. A final newline counts as a terminator, not an empty line, so cleaning never eats the last break.
- Add **Change Case**: re-letter the text as UPPERCASE, lowercase, Title Case or Sentence case without adding or moving a character. Title Case keeps apostrophes lowercase (`don't` stays `Don't`, `O'BRIEN` becomes `O'brien`); Sentence case capitalizes after `.`, `!`, `?` and line starts while digits never open a new sentence, so `3.14` stays quiet.
- Add **Shuffle Lines**: reorder whole lines at random. A text **seed** makes the draw reproducible across runs and restarts; an empty seed draws fresh every time. **Pick** keeps only the first lines of the shuffled result (0 keeps all) for quick sampling, and **Unique lines** keeps the first copy of each line before the draw. A trailing newline survives, exactly as in Sort Lines — useful for randomized artist or wildcard lists.
- All three run completely offline, appear in the searchable palette with aliases, in the **Text tools** ring — now eight nodes — and in Lite with a Settings dialog. Their fields validate on load and stay on their own node kinds. No new runtime dependencies. Existing version 1 workflows and chats remain readable; older releases cannot open the new node kinds.
- Extend help, the README and the offline suite (152 tests, up from 148 at 1.10.1), including operation, engine, validation, card, Lite and radial coverage for the new nodes.

# NodeWay 1.10.1

Changes since [1.10.0](https://github.com/LeiLeiMio393/NodeWay/tree/2bd3b92976028c2312b48834d106567b77d8a3a0):

- Add a **Lines** flag to **Replace Text** and **Extract Matches**: regular-expression anchors `^` and `$` can now match at every line start and end instead of only the whole text. One node can prefix or suffix every line, or collect the first or last word of each line. The flag sits next to Regex and Ignore case on the card and in the Lite settings dialog.
- Word-limited **Truncate Text** keeps the original spacing of the surviving prefix. Paragraph breaks, line breaks and repeated spaces survive the cut instead of collapsing to single spaces; text within the limit still passes through completely unchanged.
- The optional flag validates on load and stays on the two search nodes. No new runtime dependencies. Existing version 1 workflows and chats remain readable; older releases simply ignore the new flag. The offline suite grows to 148 tests.

# NodeWay 1.10.0

Changes since [1.9.0](https://github.com/LeiLeiMio393/NodeWay/tree/9b1998bb10260a95519b1abb1733034584a7e480):

- Add **Sort Lines**: reorder whole lines of the connected text A → Z or Z → A, optionally keeping only the first copy of each line and comparing letters without case. The original spelling of every kept line is preserved, and a trailing newline survives the sort. All settings are inline on the card and in a Lite dialog.
- Add **Truncate Text**: keep a prefix of the connected text — whole words or an exact number of characters, up to 1,000,000. Text within the limit passes through completely unchanged; a short end marker (default `…`) is appended only when something was actually cut, and may be emptied.
- Regroup the radial **Nodes** menu: a new **Text tools** ring collects Replace Text, Extract Matches, Text Statistics, Sort Lines and Truncate Text, next to the base Text, Chat & models, Images, Stable Horde and ST cards branches.
- Both new tools run completely offline, appear in the searchable palette with aliases, expose a single text output and validate their fields on load. No new runtime dependencies. Older releases cannot open the new node kinds; existing version 1 workflows and chats remain readable.
- Extend help, the README and the offline suite (146 tests, up from 130 at 1.8.0), including engine, validation, card, Lite and chained-run coverage for the new nodes.

# NodeWay 1.9.0

Changes since [1.8.0](https://github.com/LeiLeiMio393/NodeWay/tree/8950fbba3894be3fdb342ed599b7dd9dce44bfb6):

- Add **Replace Text**: swap every occurrence of a literal or regular-expression search with optional case folding. The replacement counts substitutions on the card and exposes them on a separate text port. Literal mode keeps backslashes and groups as data; regex mode supports group references such as `\1`. Invalid or missing patterns stop the run locally with a clear message before any network work.
- Add **Extract Matches**: collect every match of a literal or regex search, joined by a chosen or custom separator, with an optional capture group 0–9. The Matches port carries the joined list; the Found port reports how many were collected. Zero-width regex matches are skipped and a 100,000-match bound protects memory.
- Add **Text Statistics**: measure the connected text and output a plain report of characters, characters without spaces, words, lines, sentences, paragraphs and an estimated reading time. Empty input measures as zeros, so the node doubles as a guard.
- All three tools run completely offline, appear under Nodes → Text, in the searchable palette and in Lite with a Settings dialog. Their fields validate on load: search fields stay on their own node kinds and are rejected elsewhere.
- Add the **Text cleanup** example: an offline chain that collapses spacing, masks e-mail addresses, collects the original addresses and measures the cleaned draft. Existing examples are unchanged.
- Show a live character and word count on Text Input, and thousands-separated words plus a character count on Text Display. Use `splitlines` for the statistics line count.
- Extend help, the README and the node palette with the new tools. Keep the pinned desktop dependencies unchanged; no new runtime requirements. Existing version 1 workflows and chats remain readable. Older releases cannot open the new node kinds.

# NodeWay 1.8.0

Changes since [1.7.0](https://github.com/LeiLeiMio393/NodeWay/tree/c0061b33c0e12c4745848533c42a8d8d4c288b53):

- Add **Compare style**: send two different images to one vision model for subject-independent A vs B art direction. Add image checks in request settings.
- Add **Illustrate a card**: read a SillyTavern portrait and selected definitions, check an XML batch of four distinct prompts and generate four Anima Turbo previews. Include a fictional V2/V3 card and two sample reference images.
- Add **Simple Chat**: start directly on the Chat tab with a minimal editable system message, structured history and a single response path.
- Resize all expanded node types from the lower-right grip or edges, with live reflow, moving sockets, logical size persistence, cancel, reset and undo. Double-click a header to focus one node, even on a compact display. Refresh the native graphite theme.
- Simplify Text Input in both Editor and Lite. Text may be blank and persists normally. When loading older graphs, discard the two retired flags on text sources. Image Input retains its optional check. Review templates before sharing them.
- Add **Postprocessing** under Images: eleven non-destructive local controls, presets, reduced live preview, original toggle, alpha preservation and a full-resolution output. Invalidate dependent image previews on source changes. Count shared preview buffers only once in the execution budget.
- Restore the documentation images. Add offline and native Qt regression coverage. The pinned desktop dependencies are unchanged.

# NodeWay 1.7.0

Changes since [1.6.0](https://github.com/LeiLeiMio393/NodeWay/tree/c04c8a71c14c22a424049923eb4ce25db25d5e44):

- Add a searchable, read-only Examples section and four portable JSON graphs. New workflows can require inputs, omit session-only text from saved documents and validate an entire XML prompt batch before generating images. Supply 100 ranked artist tags for the independent Anima wildcard draws.
- Refine radial menus with animated beveled spokes, drag selection, intentional hover submenus, backtracking, letter and scroll navigation. Keep the keyboard shortcuts and the original click position.
- Replace the size list with a model- and orientation-filtered visual browser. Show both native pixel anchors and actual Horde dimensions.
- Add quick search, priority changes, live node progress and Gallery navigation to the hidden Tasks sidebar. Stream completed images into the Gallery tab before a workflow finishes. Compare previews, sort by time, filter by task, and save or forget a selection without changing saved files.
- Add a source inspector, user-turn limits, workflow attachment thumbnails, quotes, alternative edits and draft forks to Chat. Preserve post-history ordering when the active conversation is trimmed and images are attached.
- Keep all prior node types and existing file readers. New optional flags require this release. Add native screenshots and 14 offline regression cases. No new runtime dependencies.

# NodeWay 1.6.0

Changes since [1.5.0](https://github.com/LeiLeiMio393/NodeWay/tree/2c59ad91015ced5ee65ca3b523dab18a7603c0e9):

- Restore radial canvas and node-header menus. The **Nodes** branch groups all 21 node types. Keyboard navigation, monitor-edge clamping, and original scene position work at any zoom. Ctrl-select and name groups, drag together, undo and ungroup without changing the graph's data flow.
- Replace the Tasks window with a hidden-by-default right panel (**Ctrl+J**). Inspect details and queue state inline, pause dispatch, cancel individual jobs, recover snapshots and retry compatible workflows. On compact displays Tasks and the library share space.
- Move Gallery into its own tab (**Ctrl+G**). Filter, search, navigate and remember the selection. Save, forget or reuse the selected temporary render, even when another render has identical pixels. Temporary results remain memory-only until explicitly saved or embedded.
- Add a conversation list, draft and pending indicators, a navigable reply path and paged message rendering with whole-thread search. Prevent sends without a connected conversational input. Repair a missing Chat History socket without replacing other wires. The new Chat Input node supports plain-text and offline chat workflows through the same queue, graph and return node.
- Preserve version 1 JSON and existing chat files. Back up before upgrading; older builds cannot load the new node type or group field. No new runtime dependencies. Include native screenshots, publishing instructions and offline UI regression tests.

# NodeWay 1.5.0

Changes since [1.4.0](https://github.com/LeiLeiMio393/NodeWay/tree/e3d42de8107f5bcd5990edf2d4a0929a3ea60487):

- Gallery (Ctrl+G) combines a bounded session buffer with saved PNGs. Filter, inspect, copy at original resolution, save or reuse an image as a graph input.
- Read Metadata and Remove Metadata nodes. Optional Automatic1111-compatible PNG parameters on Horde requests. Extract prompts from common ComfyUI graphs and EXIF comments. Preserve original image files.
- Add MOSS-SFT alongside both Turbo models, with anonymous mode, recommended sampling settings and model-specific reset. Check current worker availability without sending a prompt or key.
- Tasks (Ctrl+J) provides parallel workflow runs, pause, per-task cancellation, result inspection, snapshot recovery, re-run and persistent summaries. Late results no longer overwrite newer edits.
- Named conversation threads, forks, in-session drafts, transcript export, Stop and direct editing of connected system and image inputs. Up to five ordered image inputs before or after user text. API consent and the return branch are shared with the existing workflow engine.
- Socket drawing and hit testing now follow the node stack. Improve compact menus, full-screen preview, paste and clipboard handling, including encoded images and original versus resized pixels.
- Increase the workflow file budget to 64 MiB to accommodate five embedded inputs. New generation previews stay out of workflow files. Older version 1 workflows and single-thread transcripts open without conversion on launch. Back up data before saving with this release.
- Add Pillow for metadata reading. Reinstall `requirements.txt` in a local Python 3.10 environment. Add real desktop screenshots and offline tests for the new behavior.

# NodeWay 1.4.0

Changes since [1.3.0](https://github.com/LeiLeiMio393/NodeWay/tree/e6e7905da6d83d72b783f2512a90de1d94b9afc1):

- Add a LoRA node with name or Civitai ID, explicit version selection, model and CLIP strengths, trigger words and bypass. Both Horde nodes accept five typed inputs in numbered order.
- Keep the recommended `er_sde` sampler and `simple` scheduler for both Turbo models. Add optional per-request overrides, asynchronous public sampler discovery and offline fallback choices.
- Remove the manual Image Generation placeholder. Older graphs load it as a local Image Input, preserving the preview and outgoing wires. The unused incoming text wire is removed.
- Add optional assistant prefill to LLM Request and an overriding Prefill input. Include prefill after history, text and vision parts without changing chat storage.
- Add a separate Text Completion node for raw `/completions` prompts, insertion suffixes, stops, penalties, seed, best of, echo, token log probabilities and provider-specific sampling. Both LLM modes accept either full endpoint or the API base in settings.
- Add Lite controls, compact settings, search aliases, API consent for text completions and regression tests. No new runtime dependencies. Back up workflows before upgrading; older versions cannot open the new fields or nodes.

# NodeWay 1.3.0

Changes since 1.2.0:

- Organize workflows and presets in nested folders. Search names and paths, navigate back and forward, drag files between folders, rename items, rescan the library and remove empty folders. Moves retain chat and file identity.
- **Read ST card** opens SillyTavern PNG or character JSON and exposes 17 text outputs plus a portrait. Legacy definitions, V2 and V3 are supported.
- **Write ST card** combines a portrait with optional local fields and text wires. Run writes both `chara` and `ccv3` metadata in one new PNG after successful evaluation. Both nodes support Lite.
- Preserve PNG metadata on save, strip hidden PNG text from vision inputs and identify individual source ports in Combine.
- Improve small-screen controls at 800 × 600. Reduce graph copying while typing, avoid drawing offscreen sockets, and index connected wire colors.
- Add tests for real PNG metadata, malformed inputs, portable folder operations, history and compact UI. Include screenshots and an updated setup and publishing guide.
- Existing version 1 workflows remain readable. Older releases do not recognize new node types or nested library folders. Back up portable data before upgrading.

# NodeWay 1.2.0

Changes since 1.1.1:

- Text Input can use Dynamic Prompts. A single sample is shared across outgoing connections, without replacing the source text. Local wildcard lists live in `wildcards/`.
- Image Input supports non-destructive downscaling by long edge, short edge or decimal megapixels. Clipboard and file imports use the same controls.
- Added typed Size Pick, Display Image and Save Image nodes. Both hosted image requests accept wired dimensions. Saving is deferred until graph evaluation succeeds.
- The library starts empty. Removed example installation, bundled presets and startup dependencies on example assets. User workflows and presets remain supported.
- Added a searchable palette, blank-canvas guidance, duplicate shortcut, clearer controls and a more compact Lite form.
- Added explicit chat wiring, conversation filtering and transcript copy. Cancelling a send confirmation preserves the message draft.
- Confined exported JSON, Qt preferences, cache, smoke-test state and user data to the portable folder. Kept the MIT license and version 1 workflow compatibility.
