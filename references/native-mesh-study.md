# Experimental native 2D appearance study

Use when a local region cannot be represented by one-dimensional gradients. This is an implemented, explicitly invoked study entrypoint, not an automatic full-figure material recovery mode. Keep authored semantic geometry as the editing scaffold. A sampled mesh fits the visible composited color field; it does not infer hidden geometry, physical transparency, refraction or illumination.

## Actual supported route

`reviewed canonical region → 2D RGB samples → native Cartesian mesh → Illustrator MeshItem → native AI cache → clipped semantic unit → actual export → candidate gate`

The bridge uses Illustrator's legacy AI8 native mesh reader, not a raster image and not the ordinary JSON path compiler. A PDF Type 5 probe imported as NonNativeItem on the tested runtime; reject that outcome. Generic PDF shading support does not prove editable Illustrator mesh import.

Create the compatibility scaffold locally: in a NEW small RGB document create one rectangle, select it, use Object > Create Gradient Mesh, then save a copy as Illustrator 8 EPS. Preserve the user's open documents. `fit_native_mesh.py` replaces the old mesh and its raster fallback preview; the resulting import must contain the expected MeshItems and no RasterItem, PlacedItem, NonNativeItem or PluginItem. Do not ship the machine-specific EPS scaffold or assume another Illustrator version behaves identically. Reject damaged-file recovery warnings rather than accepting recovered artwork.

## Plan and explicit execution

`native-mesh-plan-1.0` requires `review_status: reviewed`, `canonical_pixel_sha256`, `spacing` (>=2 source pixels), per-object `id`, `[x,y,width,height]` bbox, a reviewed `clip_polygon`, and honest `semantic_scope`. Set numeric per-object and total patch budgets. Spacing controls fitting resolution, not a fidelity threshold. Every fitting bbox must be opaque and completely text-free, including its sampling fringe. No image resizing is allowed.

Run `scripts/run_native_mesh_study.ps1 -Canonical canonical.png -TextMask text-mask.png -Plan plan.json -LocalMeshTemplate native8.eps -BaselineAi baseline.ai -OutputDirectory NEW_DIRECTORY`.

The runner fits, imports into a disposable baseline copy, pins cross-document coordinates back to the canonical bounds, clips each mesh, exports before/after, performs hide/move/restore tests and saves/reopens the candidate. It then invokes `assess_native_mesh.py`; it does not automatically replace the baseline. The copy-then-move sequence matters: direct MeshItem duplication into a GroupItem raised PARM on the tested runtime. Cross-document duplication also changed origin; never trust implicit placement.

Use at most two reviewed density candidates before revisiting representation. Never silently increase node count without reporting it. Two MeshItems can still contain thousands of patches and be cumbersome to edit. Individual points may be edited in Illustrator, but this bridge does not provide a DOM mesh-point editing API.

## Transactional semantic replacement pilot

`native-mesh-plan-2.0` is an implemented single-object replacement contract. It requires the baseline AI SHA-256 and job ID, exactly one replacement, stable `FESILENT_NATIVE__...` name, exact expected PageItem note and its SHA-256, explicit preserve targets, a curved `clip_path`, and reviewed directed `shared_boundaries`. The runtime must find exactly one target with matching metadata. It first exports an underlay with that target hidden, then inserts the clipped native mesh at the target's actual parent/z-position and removes the old target in the disposable copy. An error closes the copy without saving; it never mutates the baseline file.

Use `sample_exclusions` for particles, highlights, and other foreground objects that remain independently editable. Each exclusion must say `provenance: inferred-occluded-underlay`; the fitter locally inpaints those samples before material fitting and saves `fitting-source.png` plus `sample-exclusion-mask.png`. These are inferred pixels, not recovered truth. Preserve targets remain native objects and receive independent hide/locality tests.

The admission gate additionally requires: hiding the replacement equals the pre-insertion underlay exactly; moving it leaves zero changed pixels at the old core after excluding the translated overlap; preserved details remain present and local; and the shared-boundary render strip does not regress. The current runtime deliberately rejects multiple replacements, cross-boundary deletion/splitting, missing IDs, checksum mismatches, and bbox-based guessing. `examples/build_mito_fold_replacement.py` is source-hash-bound to the reviewed mitochondrion benchmark and must not be reused as a generic organelle template.

## Acceptance and limits

- Require a nonzero actual render change, exact canonical dimensions and zero exterior changes outside the predeclared clip plus two-pixel antialias support.
- Reject regression in mean/p95 color error, RGB SSIM, edge F1 or high-frequency error, both globally within the combined mask and per region. A global average must not hide a regional regression.
- Require exact saved/reopened and edit-restored RGBA equality; each tested edit must visibly affect only its declared region (plus translated region for move).
- `ELIGIBLE_FOR_REVIEW` is NOT automatic approval. Visually reject seams, wrong boundaries, lost thin features, blur, excessive complexity or misleading semantic ownership even if metrics improve.
- A mesh of a cutaway region may contain visible particles/reflections within its color field. These are NOT separately editable semantic objects unless explicitly rebuilt. State this limitation; do not call a composite appearance mesh a recovered material or an independently editable membrane/particle hierarchy.
- Do not silently replace the native-illustrator main renderer. `run_from_image.ps1` does not call this experimental bridge. Agents must explicitly use the study entrypoint and its reports when claiming a mesh improvement.

Only extend to a whole figure after a real semantic unit passes visual and structural review. Boundary fitting, independent highlighter paths, soft-mask native adapters and physically editable material decomposition remain separate work, not features implied by this study.
