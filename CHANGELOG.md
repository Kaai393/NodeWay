# NodeWay 1.2.0

Changes since 1.1.1:

- Text Input can use Dynamic Prompts. A single sample is shared across outgoing connections, without replacing the source text. Local wildcard lists live in `wildcards/`.
- Image Input supports non-destructive downscaling by long edge, short edge or decimal megapixels. Clipboard and file imports use the same controls.
- Added typed Size Pick, Display Image and Save Image nodes. Both hosted image requests accept wired dimensions. Saving is deferred until graph evaluation succeeds.
- The library starts empty. Removed example installation, bundled presets and startup dependencies on example assets. User workflows and presets remain supported.
- Added a searchable palette, blank-canvas guidance, duplicate shortcut, clearer controls and a more compact Lite form.
- Added explicit chat wiring, conversation filtering and transcript copy. Cancelling a send confirmation preserves the message draft.
- Confined exported JSON, Qt preferences, cache, smoke-test state and user data to the portable folder. Kept the MIT license and version 1 workflow compatibility.
