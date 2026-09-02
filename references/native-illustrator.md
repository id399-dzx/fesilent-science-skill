# Native Illustrator semantic-path backend

Read this reference when a reference figure should be rebuilt as intentionally authored Illustrator objects rather than traced color fragments.

## Purpose and boundary

`native-illustrator` borrows the observable production idea of drawing a subject in stages, but implements it only with Adobe Illustrator primitives. It does not use PowerPoint, Office COM, `BuildFreeform`, PPTX files, or PowerPoint shape contracts.

Use it for scientific illustrations that can be decomposed into meaningful silhouettes, color regions, structural lines, shadows, highlights, particles, connectors, and annotations. Continue to use `reference-fidelity` for photographs, microscopy, continuous texture, or visual content whose useful editability would be destroyed by forced semantic path fitting.

## Independent contracts

Keep four concerns separate:

```text
semantic path producer
└─ final paths, roles, semantic membership, paint order and native styles

illustrator-scene.json
└─ validated final Illustrator state only

illustrator-playback-plan.json
└─ transient drafts and observable outline/line/fill/shading sequence

native-illustrator-state.json
└─ completed action IDs, attempts, frozen transform and resume identity
```

Draft guides never enter the final scene. Playback actions never define semantic membership or final z-order.

## Producer schema

The producer uses `illustrator-semantic-paths-1.0` and canonical top-left pixel coordinates:

```json
{
  "schema_version": "illustrator-semantic-paths-1.0",
  "scene_id": "panel_b_main_cell",
  "source": {"kind": "reference-image", "identity": "figure.png"},
  "coordinate_system": {"unit": "pixel", "width": 1279, "height": 1600, "origin": "top-left"},
  "objects": [],
  "transient_objects": []
}
```

Every final object declares a stable `id`, logical `semantic_id`, `role`, unique `paint_order`, path geometry, and native style. Ordinary text is prohibited from the path producer and comes only from the target-specific text manifest.

### Bézier paths

Use SVG-style absolute commands. Cubic curves require both control points:

```json
{
  "id": "mouse.body.base",
  "name": "Mouse_Body",
  "kind": "path",
  "semantic_id": "mouse.01",
  "role": "base_fill",
  "paint_order": 120,
  "closed": true,
  "physical_group_safety": true,
  "path": [
    {"cmd": "M", "x": 120, "y": 240},
    {"cmd": "C", "c1x": 140, "c1y": 170, "c2x": 300, "c2y": 165, "x": 350, "y": 250},
    {"cmd": "L", "x": 150, "y": 300},
    {"cmd": "Z"}
  ],
  "fill": {"type": "solid", "color": "#F8EAE8", "opacity": 1},
  "stroke": {"type": "solid", "color": "#9C6F70", "width": 1.4, "opacity": 1}
}
```

`compound-path` uses `paths[]`, with each subpath independently beginning at `M` and closing at `Z`. Prefer multiple simple paths when Illustrator winding behavior would be ambiguous.

### Native style

Supported fills:

- `none`
- `solid`
- `linear-gradient` with ordered stops and angle
- `radial-gradient` with ordered stops

Supported strokes are solid or none, with width, cap, join, and opacity. Object-level opacity and `normal`, `multiply`, `screen`, `overlay`, or `soft-light` blend modes are supported. If fill and stroke need different opacity, split them into separate paths; Illustrator's basic `PathItem` appearance cannot represent that contract safely as one object.

Shadows and highlights must already be geometrically limited to their owning silhouette unless the producer explicitly emits a verified clipping construction. The first release does not infer or silently fabricate clipping masks.

## Semantic object structure

Prefer medium-granularity objects:

```text
subject
├─ silhouette / base_fill
├─ color_region / secondary_fill
├─ shadow / highlight / gradient_patch
├─ outline / structural_line / internal_line
├─ feature / particle
└─ connector / arrow / annotation
```

The producer may infer a hidden contour only when needed to construct a visible silhouette and must record that decision under `provenance`. Do not claim inferred geometry was present in the source pixels.

Physical grouping is opt-in per path through `physical_group_safety: true`. The compiler still refuses physical grouping unless all members of a semantic object are consecutive in final paint order. Unsafe objects remain logically linked through names and `PageItem.note` without changing z-order.

## Playback

Compile with:

```powershell
python scripts/compile_native_illustrator_scene.py `
  --producer-manifest producer-paths.json `
  --text-manifest text-manifest.json `
  --output-dir compiled-native
```

The plan performs:

```text
optional transient draft guides
→ hidden final-path materialization
→ final paint-order establishment
→ visible object contours
→ structural lines
→ base and secondary fills
→ shadows, highlights and gradients
→ features, particles and annotations
→ draft cleanup
→ safe contiguous semantic grouping
→ live-text restoration
→ native audit
```

The renderer maps canonical coordinates to Illustrator anchors and cubic control handles, freezes the target artboard transform on the first action, resumes by stable action ID, writes only under its named job group, and uses one Illustrator COM connection. It creates `小红书：费思量` before visible content.

## Acceptance

Compilation validates structure, not reference similarity. Completion still requires:

- exact canonical canvas identity;
- every final path present, visible, editable, and free of raster/placed/plugin nodes;
- one text-manifest entry per live `TextFrame`;
- semantic IDs and paint order independent of playback action order;
- no transient draft remaining;
- Illustrator-rendered canonical PNG QA;
- regional metrics when a semantic mask manifest exists;
- physical grouping only after a render-invariance gate.

If the path producer cannot represent a region without excessive nodes, loss of texture, or invented detail, route that region or the whole figure to `reference-fidelity`; do not mislabel an Image Trace result as manually authored semantic paths.
