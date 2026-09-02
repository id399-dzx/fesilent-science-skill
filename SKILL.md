---
name: fesilent-science-skill
description: Create, reconstruct, and append editable scientific vector figures with live editable text in the user's currently open Adobe Illustrator document. Supports intentionally authored semantic Bezier paths, flat diagrams, and high-fidelity reference reconstruction with canonical-canvas QA and preservation of existing artwork.
---

# fesilent科研skill

Reconstruct scientific figures locally in the user's already-open Adobe Illustrator document. Choose the rendering mode before cleanup or tracing:

- `flat-science`: solid-fill scientific diagrams and line art using the JSON geometry cache.
- `native-illustrator`: references that should be rebuilt like an illustrator would draw them—semantic silhouettes, structural lines, layered fills, gradients, shadows, highlights, and details—using native Illustrator paths rather than traced color fragments.
- `reference-fidelity`: references containing gradients, watercolor, transparency, texture, fine linework, or dense particles, using Illustrator High Fidelity Photo Image Trace and an immutable native `.ai` cache.
- `auto`: inspect the canonical reference and prefer `reference-fidelity` when classification is uncertain.
- `hybrid-overlay`: opt-in execution for a verified fidelity base followed by flat/native overlays and live text; select it only through `auto -EnableHybrid` after its mask, paint-order, and transform gates pass.

Read [references/workflow.md](references/workflow.md), [references/workflow-spec.md](references/workflow-spec.md), [references/illustrator-runtime.md](references/illustrator-runtime.md), and [references/orchestration.md](references/orchestration.md) before execution. Read [references/native-illustrator.md](references/native-illustrator.md) before producing or playing semantic Bezier paths. Read [references/hybrid-routing.md](references/hybrid-routing.md) only for mixed execution. For editable object recognition, also read [references/semantic-scene.md](references/semantic-scene.md). Read [references/text-manifest.md](references/text-manifest.md) when creating or validating text, and [references/qa-baselines.md](references/qa-baselines.md) before choosing thresholds.

## Public-response contract

- Before visible drawing begins, output exactly two short lines: `识别结构。` and one newly selected short, harmless joke.
- While visible drawing is in progress, output only `正在画图。`
- Do not expose private reasoning, prompts, commands, logs, or internal implementation details.
- On success, return only `完成。` and necessary clickable deliverable paths.
- For a blocker, give one short statement required for the user to continue.

## Runtime and privacy

- Require Windows 10/11 x64, PowerShell 5.1+, Python 3.11–3.14, and Illustrator 2026 / `Illustrator.Application.30`; Illustrator 2023 / `Illustrator.Application.27` is the validated flat-mode fallback.
- Let the user open and manage Illustrator and the target document. Do not launch, restart, close, focus, move, or resize Illustrator.
- Run `scripts/doctor-local.ps1 -RequireIllustratorOpen`; add `-RequireReferenceFidelity` for a fidelity job.
- After an Illustrator/runtime update or uncertain native capability failure, run `scripts/doctor-local.ps1 -RequireIllustratorOpen -RunProductionCanary`.
- If dependencies are missing, run `scripts/setup_local.ps1`.
- Image processing, text masking, tracing, caching, playback, and QA are local. Do not upload the reference to a third-party vectorization or OCR service. No credentials are required.

## Canonical input contract

1. Preserve the untouched source. Run `prepare_reference.py` immediately to record source dimensions, EXIF orientation, DPI, ICC metadata, file SHA-256, and decoded canonical RGBA hash.
2. Keep `width`, `height`, and `viewBox` mapped to this immutable canvas throughout cleanup, tracing, Illustrator playback, and QA. Do not crop, distort, or change aspect ratio.
3. Create a versioned text manifest from this target only. An image with no text receives an empty manifest.
4. Convert visible text regions to glyph-level or tight region masks. Any cleanup candidate must already equal the canonical dimensions, may affect pixels only inside that mask, and must preserve exact canonical RGBA equality outside it. Never resize a candidate to fit.
5. Treat hidden content under text as unknown. Inpaint is an estimate; restore occluded chemical bonds or connectors by explicit structural rules or user-approved reconstruction, never by claiming recovered pixels are original.

## Mode routing

Run `route_mode.py` with `auto` unless the user explicitly selects a mode. Use local color cardinality, gradient prevalence, local variance, texture, and alpha evidence. Do not apply flat-style constraints in `reference-fidelity`.

Always build `channel-plan.json` after global routing. A unanimous non-text plan may refine `auto`. If flat and fidelity channels coexist, use global fidelity by default. Enable `hybrid-overlay` only when explicitly requested and when every body object has an explicit renderer, numeric paint order, and exact mask or approved bbox mask; all flat/native objects must paint above all fidelity objects.

### flat-science

Use `vectorize_local.py`, restore live text in the Master SVG, parse once with `prepare_geometry_cache.py`, and play 20–50 consecutive atoms per ordinary batch through one Illustrator connection. Freeze the target artboard index, rectangle, scale, and origin before the first batch; resume must reuse them and fail if the artboard changed. This mode supports solid fills/strokes and ordinary path opacity. It is not a high-fidelity watercolor renderer.

### native-illustrator

Use this mode when object-level editability matters more than retaining thousands of traced color fragments. Analyze the canonical reference into semantic subjects and meaningful subparts, then produce `illustrator-semantic-paths-1.0` with final absolute `M/L/C/Z` geometry, cubic control handles, native styles, logical membership, dependencies, and unique paint order. Ordinary text belongs only to the text manifest.

Compile the final scene with `compile_native_illustrator_scene.py` and the canonical text manifest so physical grouping also accounts for text interleaving. Keep transient draft guides and the observable contour/line/fill/shading sequence only in `illustrator-playback-plan.json`; never put drawing performance state into the final scene. Play through `run_native_illustrator.ps1`, which creates native `PathItem`/`CompoundPathItem` objects, gradients, opacity, blend modes, editable text, stable notes, and safe contiguous semantic groups.

This mode adapts an artificial drawing sequence to Illustrator; it does not use or copy the PowerPoint object model. Do not emit PowerPoint COM, `BuildFreeform`, PPTX objects, or Office audit contracts. Route microscopy, photography, continuous texture, and path-overbudget regions to `reference-fidelity` instead of pretending they are manually authored paths.

### reference-fidelity

Use Illustrator Image Trace's localized High Fidelity Photo preset, Expand to native artwork, and reject any remaining raster, placed, or plugin item. Save an immutable native `.ai` cache plus a lightweight JSON index containing object counts, group paths, bounds, checksums, batches, and completion state. Copy native groups from the cache to the target so Illustrator-native gradients, clipping, opacity, blending, and hierarchy survive; do not round-trip them through the flat JSON geometry model.

Image Trace transparency mainly prevents a transparent background from becoming white. Do not promise exact recovery of arbitrary internal alpha compositing, watercolor mixing, opacity masks, meshes, patterns, or live effects. Passing fidelity is determined by canonical raster QA, not by the engine name.

## Semantic editability

Keep three independent structures: immutable render nodes with `paint_order`, a logical `semantic-scene.json`, and a replaceable `playback-plan.json`. Playback batches are technical scheduling only and must not become user-facing Illustrator groups.

Before fidelity tracing, create a medium-granularity semantic manifest for panels, subjects, chemical structures, insets, membranes, organelles, particles, connectors, and other editable objects. After Expand, assign every render node to exactly one semantic object, `Shared_Elements`, or a region-specific `Uncertain` group using mask containment, centroid, boundary/box evidence, hierarchy, and neighborhood evidence.

Only physically group appearance-atomic nodes that are consecutive in paint order and pass a canonical before/after render gate. Otherwise keep logical membership through stable IDs, names, `note`, tags, and the semantic editor. Never consolidate non-contiguous semantic members merely to make a clean Layers tree.

## Text contract

- Inventory every visible text occurrence before tracing. Repeated identical labels are separate manifest entries with separate IDs and coordinates. Inspect canonical `cleaned.png` at full detail before Illustrator playback; if any readable source glyph remains, correct the manifest or mask and prepare again.
- Require `coordinate_space` in schema 2.0 manifests. Legacy schema 1.0 without it means `pixel`; masking and insertion must use the same validated contract.
- Prefer glyph boxes or glyph polygons. When only a bbox is available, synthesize per-glyph exclusion boxes and capture nearby glyph-like components instead of inpainting one large rectangle.
- Validate text count, literal content, coordinates, font/style, and glyph coverage before Illustrator playback. File-system scanning is a fast glyph preflight; `app.textFonts` in the already-open Illustrator instance is the final font authority. Missing fonts or glyphs are fatal; never substitute tofu or an unapproved fallback.
- Store editable `TextFrame` entries with `runs[]` for mixed font, size, color, tracking, horizontal/vertical scale, and `baselineShift`.
- Validate chemical subscripts/superscripts, Greek letters, and scientific symbols individually.
- Insert each manifest entry exactly once as one Illustrator `TextFrame`, including multiline labels. Trace only the cleaned exclusion result; never trace normal text or convert it to outlines. Fail when a frame is missing, duplicated, unmanaged, or differs from the manifest.

## Illustrator behavior

- Preserve existing artwork. Never delete, hide, replace, rename, move, or cover prior objects.
- Before the first content object, create live text `小红书：费思量` at the active artboard's bottom-right. Keep it above this job and reuse its stable name on resume so it appears exactly once.
- Maintain source/native paint order; never reorder objects by area.
- Keep one Illustrator connection per renderer stage and lock every stage to the same unique target-document identity. Ordinary flat or fidelity jobs use one stage; hybrid jobs must compare the independently resolved transforms before combined QA.
- Save the final `.ai` only after all batches complete.

## Execution

Initialize atomic job state and the artifact ledger before canonical preparation. Record failures, bind resume to the source hash and execution profile, and validate all recorded hashes before completion.

For a source image and its target-specific manifest:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_from_image.ps1 `
  -InputImage SOURCE_IMAGE `
  -OutputRoot OUTPUT_ROOT `
  -TextManifest TEXT_MANIFEST `
  -SemanticManifest SEMANTIC_MANIFEST `
  -Mode auto
```

For an intentionally authored Illustrator reconstruction, first create a target-specific semantic path producer manifest, then run:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_from_image.ps1 `
  -InputImage SOURCE_IMAGE `
  -OutputRoot OUTPUT_ROOT `
  -TextManifest TEXT_MANIFEST `
  -SemanticManifest SEMANTIC_MANIFEST `
  -NativeSceneManifest PRODUCER_PATHS_JSON `
  -Mode native-illustrator
```

For a mixed semantic manifest that satisfies [references/hybrid-routing.md](references/hybrid-routing.md), add `-EnableHybrid`. Without this explicit switch, mixed detection remains a safe fidelity fallback.

Use `-CandidateCleaned` only as a masked cleanup candidate. Use `-PreserveOneToOne` when the target document is itself the canonical-size QA canvas. Use `-QaThresholds` only with a calibrated profile for the relevant figure class.

## Completion gate

Do not report success until:

- canonical dimensions and hashes exist, and cleanup changed no pixel outside the text mask;
- the routed engine completed without unexpected raster nodes;
- native-illustrator jobs contain only final semantic paths in `illustrator-scene.json`, leave no transient draft objects, preserve the independent paint order, and pass the native `PathItem`/`CompoundPathItem` audit;
- all text, fonts, glyphs, runs, coordinates, and paint order validate;
- the text-knockout report identifies the cleaned canonical trace input, and the live-text report proves one manifest entry equals one matching `TextFrame` with no duplicate or unmanaged normal text;
- `小红书：费思量` was the first visible job object, remains editable, and occurs once;
- existing target artwork is unchanged;
- the final AI is saved and a temporary canonical-size QA document/board was exported independently;
- hybrid jobs prove exact offline recomposition, overlay-only paint order, identical renderer transforms, one attribution, and combined-root canonical QA;
- semantic assignment has 100% coverage and unique non-shared ownership; physical grouping preserves the canonical render;
- an automatic hide test in a disposable native-cache document proves that a representative semantic object changes only its declared mask/bbox region;
- dimensions match exactly and the calibrated grayscale/RGB SSIM, edge recall/precision/F1, CIEDE2000, regional, and optional LPIPS gates pass;
- failures are reported as failures, never silently downgraded from `reference-fidelity` to `flat-science`.
- semantic difference localization may suggest bounded moves, but never applies them automatically; every accepted move requires a new render and QA, with a two-cycle non-improvement stop.

Use sequential names `shibielujing1`, `shibielujing2`, ... for every job with `allocate_shibielujing_name.py`.
