# Complete paths, explicit occlusion, and projected solids

Use a single path for a continuous semantic outline. Retain its hidden segment when the visual evidence supports continuity and record that evidence under `provenance`. For ambiguous crossings retain only measured visible geometry until reviewed. Never infer a connection from proximity or color alone.

Optional fields on a normal `illustrator-semantic-paths-1.0` producer:

- `occlusions[]` contains `back`, `front`, and optional `evidence`. An endpoint identifies a single path ID or every path with the given semantic ID. The compiler produces stable back-to-front paint order, rejects cycles and fails if resolving a relation would move a path through explicitly stacked live text. It keeps all anchors of the authored paths. Declare unrelated paint order as usual.
- `projection` contains `camera`, `lighting` and `solids[]`. Each solid has a unique `id`, `kind` (`cuboid` or `arrow`), local `origin` at its back-face center along the length axis (centered across width and thickness), `axis`, optional `normal`, `length`, `width`, `thickness`, RGB `fill` and starting `paint_order`. An arrow also has `head_length`, `head_width`, and optional `turn_degrees` from -150 to 150. Each visible face occupies one consecutive order slot starting at that value. Allow room between slots for multiple face paths.
- Camera `kind` selects `orthographic` or `perspective`. Define shared `eye`, `target`, optional `up`, and canonical-pixel `center`. Positive `scale` is pixels per model unit for orthographic projection and focal length in pixels for perspective. A positive `near` defaults to 0.01 model unit. Lighting uses the direction toward the light and an `ambient` fraction in [0, 1].

The ordinary compiler expands solids before normal path validation, grouping and playback. Use the same `-NativeSceneManifest` entry for reference jobs. A material plan may target authored 2D paths in `objects[]`. Solid faces use the shared light. Keep the input JSON to adjust the camera, dimensions or light later. The saved AI contains editable projected 2D faces. Projected arrow bends are planar and sampled at up to 5-degree intervals. Cross-object stacking is declared at whole-solid level. Intersecting, interleaved, translucent or smoothly curved surfaces need a separately reviewed construction.

The [sample producer](../examples/projected-occlusion.json) keeps one uninterrupted connector behind a block. Compile it using [empty text](../examples/projected-occlusion-text.json). Render on a new 400 × 250 RGB artboard with `-PreserveOneToOne` and use the [edit cases](../examples/projected-occlusion-edit-cases.json). The existing edit QA accepts optional `probes[]` in each case with a canonical pixel `point: [x,y]`, expected `baseline` and `edited` RGB triplets and per-channel `tolerance`. Choose points on both sides of important boundaries and away from antialiased edges. For this fixture, hiding or moving the foreground must expose the expected blue connector at the center without moving it. Pair locality checks with those probes. Scope the result to the supplied cases.

From the skill root, in a fresh test directory:

```powershell
py -3 scripts/compile_native_illustrator_scene.py `
  --producer-manifest examples/projected-occlusion.json `
  --text-manifest examples/projected-occlusion-text.json --output-dir test-build
# Open a new 400 × 250 RGB Illustrator artboard for this test and then run:
& scripts/run_native_illustrator.ps1 -Scene test-build/illustrator-scene.json `
  -PlaybackPlan test-build/illustrator-playback-plan.json `
  -TextManifest examples/projected-occlusion-text.json -WorkDir test-build/runtime `
  -OutputAi test-build/projected-occlusion.ai -QaPng test-build/projected-occlusion.png `
  -PreserveOneToOne -EditCases examples/projected-occlusion-edit-cases.json
```

The Illustrator audit reads back anchors and actual stacking and rejects extra or duplicate paths under the job group. Jobs with declared occlusion or projected faces reopen a private saved AI copy, audit it and compare canonical decoded RGBA to the pre-save render. If Illustrator cannot open, record the desktop test as blocked. Offline projection and scheduling checks establish only the data contract.
