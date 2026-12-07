# Semantic progressive playback and immutable native caches

This is a presentation/transfer layer, not image recognition or material inference.
Keep final geometry, semantic membership, paint order and playback schedule separate.
An existing SVG is useful input; it is not evidence that its originating JPG was
reconstructed faithfully. Do not copy unlicensed third-party implementations.

## Authored paths: integrated semantic stages

`compile_native_illustrator_scene.py` uses `semantic_playback.py` to reveal closed
contours and open structural lines first, by semantic subject. After the line
stage, final colors and materials are restored to the SAME native paths. Final
styles respect object dependencies. Live text appears after artwork and grouping.
Final paths are first materialized hidden and put in their immutable paint order.
Presentation order never rearranges them or forces unsafe physical grouping.

`validate_native_playback.py` runs before the native runner connects to Illustrator.
It verifies the scene hash, exact semantic/dependency style schedule, unique action
IDs and paint-order initialization. Resume additionally binds both the playback-plan
file hash and text-manifest file hash. Previously compiled semantic-object plans
still validate with their original schedule. Compile a new plan for the new
presentation, and start a fresh job if the plan or runtime hash changed.

## Existing SVG / AI cache: experimental transfer adapter

Use `scripts/run_vector_cache.ps1 -Asset vector.svg -Manifest cache.json
-OutputDir NEW_DIRECTORY -Mode progressive -DelayMs 300 -RecordFrames`.
`-Mode instant` uses the same final native objects without stage delays.
`-ValidateOnly` checks/copies inputs without connecting to Illustrator.

`cache.json` uses `vector-cache-playback-1.0`, source SHA-256, integer canonical
`canvas.width/height`, Illustrator PostScript `fonts[]`, and `units[]` containing
unique `id`, `semantic_id`, integer `paint_order`, and `role` (body, structure,
material, detail, text, connector). The canary example shows this contract.

Each unit must already be an appearance-atomic direct item in the source's ONLY
layer. Names and order must exactly match the manifest, back to front. Grouping,
clipping and compound paths within a unit remain intact. The layer must be visible,
unlocked, ordinary blend mode and 100% opacity, on one canonical RGB artboard.
Unsupported layer structure is rejected, not flattened. Multi-layer assets must
be explicitly authored/validated into compatible appearance units first.

SVG input supports basic paths/shapes/text, linear/radial gradients, clipping and
local paint references. Reject images, scripts, CSS, filters, DTD/entities, href,
unresolved references and external resources. Source SVG dimensions/viewBox must
already be canonical. Native AI input bypasses SVG conversion and is audited after
opening a PRIVATE COPY; no source file or previously open user document is edited.
Raster, placed, plugin and symbol items, hidden/locked items and undeclared fonts
are rejected. Mesh compatibility is not certified by this adapter's SVG canary.

The adapter saves a native AI cache, creates a separate target, places attribution
first and materializes hidden native copies in final order. Progressive mode then
shows eligible SVG primitives as contours and structural lines per semantic owner,
restores final fill/stroke on the SAME object, reveals material/detail units, and
shows all text-containing units last. The immutable cache stores final appearance
only; `cache-plan.json.actions` stores the performance schedule. Instant mode skips
contour actions. Neither mode rearranges geometry or creates a second filled copy.

Only direct, unclipped SVG primitives with body/detail/structure/connector roles
are contour candidates. A runtime `PathItem` check further limits temporary styling
to filled, non-clipping paths. Native AI units, groups, compound paths, material
patches and complex appearances remain atomic reveals, not simulated manual drawing.
Text-containing units must declare role `text`; a mixed group is deferred as a whole.
Use authored separate text units when labels must appear independently.

Temporary styling disables fill and, only if needed, adds a 0.65 pt neutral stroke.
It restores the original native color objects (including gradients), stroke flags
and width, without changing opacity, blend mode, geometry or z-order. Failure cleanup
attempts to restore every pending temporary style; partial jobs are never accepted.
The audit records stages and atomic units. This does not infer missing object anatomy.
The ES3 helper has offline identity/rollback tests; actual Illustrator visual equality
and save/reopen gates remain mandatory before this staging adapter is live-qualified.
Technical batches do not become semantic groups. Optional frames include attribution;
canonical comparison exports exclude ONLY that added attribution.

Required transfer checks: actual native type counts, path anchors/control handles,
live text contents and per-character font/size/baseline, exact decoded RGBA between
source and final canonical exports, and exact save/reopen render equality. These
measure transfer fidelity, NOT source-JPG fidelity or anatomical editing behavior.
SVG import fidelity against a different SVG renderer is also outside this check.

This adapter currently uses one native call for playback. It requires a fresh output
directory, has NO partial-copy resume, and leaves failed new documents inspectable.
Never automatically retry copying into the partial target. Existing main runners'
resume mechanisms are unchanged. `TRANSFER_PASSED` is distinct from reference QA.
The real-Illustrator canary must pass before treating this experimental route as
validated. Do not advertise arbitrary-material/mesh/mask compatibility from static
code checks. It currently uses canonical 1 pt/px delivery; larger readability-scaled
cache delivery requires a separately validated transform and is not automatic.
