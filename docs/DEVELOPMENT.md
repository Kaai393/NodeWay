# Working on NodeWay

## Map of the code

- `nw.py` starts Qt, acquires a per-workspace lock, and owns the isolated `--check` mode. A new workspace is seeded from `starter-banks/` once. `install.py` is independent of normal startup.
- `nodeway/catalog.py` is the source of truth for fields, dial categories, socket types, short help and inspector defaults. `graph.py` translates legacy names, whitelists stored values, checks wires and constructs a stable execution order. Editing a document clones the previous value, checks the candidate and publishes a new snapshot. No shared image arrays are mutated. Undo/redo is bounded.
- `runtime.py` evaluates each planned step once. A chat send takes the predecessor closure of the sole Return Chat Response node. A full run takes the entire DAG. Preview is a separate mode with unavailable downstream values marked explicitly; it never constructs a network client or commits outputs.
- `operations.py`, `cards.py`, `media.py` and `banks.py` are independent of the GUI. `conversation.py` owns selected alternatives and turn limits. `chat_text.py` renders a non-navigable Markdown subset without loading resources. The wire values remain the original strings.
- `providers.py` constructs OpenAI-compatible and AI Horde JSON payloads. The immutable connection snapshot is separate from the graph. The HTTP transport is injectable for tests. No redirects or automatic retries. Workflow IDs and model names are never used as endpoint URLs. Keep secrets out of exceptions, snapshots written to disk and test fixtures.
- `jobs.py` dispatches immutable working copies through a two-thread Qt pool. Signals carry progress, text fragments, images and completion. Only the GUI thread changes the open document, a thread's reply variants or gallery. Chat targets workflow ID + thread ID + optional retry message ID. The shell checks the submitted graph and latest run number before merging output previews.
- `nodeway/ui/` contains the window controller, shared components, the library, chat, inspector, retained-mode canvases, wheel, gallery, task panel and settings. All desktop rendering uses Qt Widgets, Qt Graphics View and small SVG assets. Sound is loaded only when requested. There is no embedded browser or web server.

## Adding a node

1. Register a stable kind, label, group, icon, ELI5 description, typed input and output names and field descriptors in `catalog.py`. Treat kind and socket names as part of the file format. `ports` supports sockets whose names depend on node settings. Update the migration table if changing a name.
2. Prefer a pure operation in the appropriate module. Connect it in `Engine.evaluate`. Text and number outputs must match the advertised names. Never use values as Python source. Number outputs may feed text; other socket families must agree exactly.
3. Use default inspector controls where possible. For a new field style implement validation in `graph._field`, a reader and editor in `ui/inspector.py`, and a settings round trip. If an action writes files, stage the output until the whole run succeeds. Bank writes require a reviewable proposal.
4. Add a minimal offline test, an invalid-input case and, for network nodes, a `httpx.MockTransport` test. Update the starter builder, documentation, node counts and field guide if needed. The wheel supports up to eight choices per ring.

## Bank updates

The text transport has a matching bank header and relative paths without `.txt`. The root is named `wildcards`. A list has one option per line. Start a body line with a backslash to escape a leading `#` or backslash. Omitted lists are untouched.

```text
# NodeWay wildcards bank: Cinematic
## FILE: places/river
wooden footbridge
ferry terminal
## END FILE
## FILE: scene
__places/river__, {mist|drizzle}
## END FILE
```

`## DELETE FILE: name` and `## DELETE FOLDER: path` are separate directives, not body lines. They require explicit permission on the writer. Nested path validation, case checks, symlink refusal, disk snapshot comparison, a stored copy of the previous bank, and rollback of completed per-file operations protect the working tree. Writes are atomic per path, **not** a power-loss-proof filesystem transaction. A process crash during a multi-file commit may require restoring `backups/bank-*.json`. Keep independent backups. Multiple people should not edit the same files concurrently.

`Index` records outgoing edge multiplicity, incoming references, missing targets and cycles. The map limits visible cards to 180 and cables to 2,500 while the complete folder tree remains selectable. The bounded sampler accepts nested alternatives, positive weights, multi-pick, simple assigned variables and list globs. It is not a full implementation of any external dynamic-prompts interpreter.

## Limits and service assumptions

- 300 nodes, 3,000 edges, 500 Combine rows, 64 XML output tags, 2 million characters per text value, 64 MiB per graph, 32 MiB per workflow's conversations. The XML node extracts explicitly named tag pairs; it is not a validating general XML parser. Nested same-name elements are not supported.
- Images up to 13 MB encoded and 25 MP decoded. Full-resolution grading is limited to 16 MP. Card PNG definitions are limited to 720,000 UTF-8 JSON bytes per record. Pictures sent to vision are re-encoded without private metadata. Transparent images retain alpha during adjustment. Metadata parsing is best effort for Automatic1111, common ComfyUI graphs and embedded comments.
- Bank: 3,000 `.txt` files, 2 MiB per file, 16 MiB combined. Prompt recursion and expansion are bounded. Use UTF-8, lower-case `.txt` extensions and portable paths. Empty subfolders are not data. Split very large libraries into self-contained banks.
- Preview history is intentionally not archival storage. Temporary gallery images are bounded by count and size; recent jobs and edit history are also bounded. Always explicitly save important outputs. Long messages are shortened in the transcript; **View full message** and Markdown export use the complete selected text.
- Compatibility targets CPython 3.10–3.13. The release was exercised with CPython 3.11 on Linux offscreen and on a virtual X11 display. API adapters were exercised with mocked responses, not production credentials. Supported model IDs, request fields, rates, output policies and available workers depend on each service. Horde polling stops after ten minutes; outstanding network operations may still take time to return.

## Verify and rebuild

Activate `.venv` or invoke its Python explicitly. No private API keys are required for the test suite.

```sh
python nw.py --check
python -m unittest discover -s tests -v
python tools/build_starters.py
python tools/capture.py --extras ../nodeway-captures
python tools/guide.py ../nodeway-captures
python tools/release.py
```

The starter builder **regenerates** bundled graphs, lists, portrait card and normalized WAVs, never the local workspace. The capture script uses a temporary folder, illustrative dialogue and the existing artwork. For a full popup capture on Linux use a 1920 × 1200 X11 screen: `xvfb-run -a -s '-screen 0 1920x1200x24' env QT_QPA_PLATFORM=xcb python tools/capture.py --extras ../nodeway-captures`. The offscreen fallback captures the editor without the separate top-level menu. The guide crops assume the bundled fonts, 100% display scaling and the supplied capture dimensions. `tools/release.py` writes `dist/NodeWay.zip` unless given another destination. Its allowlist excludes local data, credentials, caches and `.git`.

Use Ruff for formatting and linting; its configuration is in `pyproject.toml`. The runtime does not require development packages.

## Format and API references

- [Qt for Python](https://doc.qt.io/qtforpython-6/) · [Pillow](https://pillow.readthedocs.io/) · [HTTPX](https://www.python-httpx.org/)
- [Character Card V2](https://github.com/malfoyslastname/character-card-spec-v2) · [Character Card V3](https://github.com/kwaroran/character-card-spec-v3/blob/main/SPEC_V3.md)
- [Chat completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create/) · [AI Horde integration](https://github.com/Haidra-Org/AI-Horde/blob/main/README_integration.md) · [Horde API contract](https://aihorde.net/api/swagger.json)
