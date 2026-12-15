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
