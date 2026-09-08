# Illustrator runtime reference

## Shared rules

- Preferred runtime: Illustrator 2026 / 30.x / `Illustrator.Application.30`.
- Validated flat fallback: Illustrator 2023 / 27.x / `Illustrator.Application.27`.
- Prepare the visible application and target according to SKILL.md's Runtime and privacy rules; use one COM connection for the whole job.
- Preserve source/native collection order. Illustrator `pageItems[0]` is topmost; never reorder by area or semantic label.
- First create the named live attribution `小红书：费思量` at the active artboard's bottom-right and keep it above this job. Resume reuses it.
- Use stable root, batch, and atom names. On failure, remove only the incomplete job group; never touch prior user artwork.

## Flat runtime

`cell_lct_cached_runtime.jsx` reads the immutable JSON cache and redraws ordinary paths, compound paths, solid RGB/CMYK/Gray/Lab fills and strokes, Bézier handles, open/closed state, path opacity, cap/join, and live text runs.

It intentionally refuses clipping, gradients, patterns, spot colors, raster images, meshes, live effects, symbols, and unsupported import types. Use this refusal to route the source to `reference-fidelity`; do not flatten the target to conceal a compatibility failure.

Placement can proportionally fit the generated group to an existing artboard. The first batch freezes artboard index/rectangle, scale, and origin in playback state; later batches reuse it and reject a changed artboard. This is target composition, not QA rendering. Flat QA is redrawn separately at one-to-one canonical coordinates.

## Reference-fidelity runtime

`reference_fidelity_runtime.jsx` creates a temporary RGB document whose dimensions equal the canonical canvas, places the cleaned image one-to-one, applies a localized High Fidelity Photo Image Trace preset, expands it, and verifies that no raster, placed, or plugin items remain.

The expanded source is saved as an immutable native `.ai` cache. Before technical transfer grouping, native index schema 2.0 records each appearance-atomic render node, bounds, checksum, risk flags, and paint order. Playback duplicates 1–50-node technical transfer groups for performance, then dissolves those containers and exposes only safe contiguous semantic fragments. A separate scene graph carries logical membership; a separate playback plan carries scheduling.

Image Trace can detect linear gradients and overlapping paths in current Illustrator releases. Transparency support does not imply exact reconstruction of internal alpha masks or arbitrary watercolor compositing. Unsupported appearance is a QA concern and may require a future channel-specific trace or manual reconstruction.

Every final top-level fragment receives a stable semantic name, `PageItem.note`, and tag. Non-contiguous fragments retain their real z-order and are selected together through `semantic-editor.ps1`; never move them into one physical parent merely to clean up the Layers panel.

## Native semantic-path runtime

`native_illustrator_runtime.jsx` consumes the compiled final scene and its separate playback plan. It maps canonical top-left pixels to Illustrator coordinates, creates native `PathItem` or `CompoundPathItem` objects, assigns explicit anchor/left/right Bézier directions, and applies solid or gradient fills, strokes, opacity, supported blend modes, and live text.

The first action freezes the active artboard rectangle, scale, origin, target-document name, and scene hash in `native-illustrator-state.json`. Resume rejects a changed scene, target document, or artboard. Action IDs are idempotent; stable object names and notes preserve semantic membership independently of playback order. The runtime uses no PowerPoint or Office API.

## Text runtime

Both modes create live `TextFrame` objects. A frame may contain `runs[]` with separate font/style, size, baseline shift, horizontal/vertical scale, fill, opacity, and tracking. Multiline content remains one frame. Before adding text, the reference runtime asserts that Image Trace produced no live text; afterwards it records a manifest-only live-text contract. `validate_live_text_layer.py` requires one matching frame per manifest ID and rejects missing, duplicate, unmanaged, or content-mismatched frames. File-system glyph preflight is followed by an authoritative `app.textFonts` probe in the connected Illustrator instance; runtime fallback is prohibited.

## Canonical QA export

QA export never uses the dimensions of an unrelated active artboard. It creates a temporary canonical-size document/artboard, copies or redraws only the generated content at canonical coordinates, renders with Illustrator, exports exactly one PNG at source dimensions, and closes the temporary document. The user's target artboard and existing content remain unchanged. Runtime JSON and semantic `PageItem.note` metadata are parsed as strict JSON and are never executed with `eval`.
