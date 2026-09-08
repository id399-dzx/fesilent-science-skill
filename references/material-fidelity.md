# Reference material appearance: local gradient fitting and plugin boundaries

Use when the user means matching material color, light/shadow, translucency and texture, not merely filling closed outlines. Current implementation fits **one-dimensional composited color variation within reviewed regions**. It does not recover hidden surfaces, physical alpha/refraction, 2D meshes, opacity masks, procedural textures or lighting from a single image. Visible user-controlled playback does not itself improve appearance fidelity.

## Production

1. Keep semantic contour, wall, structural line, highlight and shadow decisions independent. Review boundaries and the sampled region against this source, not an example file. Do not place one giant material fit over unrelated subparts.
2. Prepare the canonical image and exact text-exclusion mask normally. The material sampler reads the untouched canonical pixels, never inpainted text. It rejects a changed source/mask, text exclusion over 10% of a region, nonopaque source samples and unsupported embedded ICC interpretation.
3. Author `reference-material-plan-1.0` with `review_status: reviewed`, `canonical_pixel_sha256`, `color_interpretation: canonical-rgb-as-srgb` and `bindings[]`. Every binding has `object_id`, `region_polygon` (canonical `[x,y]` pairs), `axis: [[x0,y0],[x1,y1]]`, optional `bins` (8–512, default 64), `max_stops` (2–32, default 12) and `tolerance_rgb` (default 3). These are numeric fitting budgets, NOT fidelity thresholds.
4. Pass `-MaterialPlan plan.json` together with `-NativeSceneManifest producer.json` and `-Mode native-illustrator` to `run_from_image.ps1`. The producer is source-hash-bound and uses the exact canonical canvas. The added stage runs before drawing, records the material plan, generated producer and fit report in the artifact ledger, and binds resume to plan/producer identity.
5. The sampler projects region pixels onto the reviewed straight axis, computes a binned RGB profile, adaptively selects gradient stops, and replaces only the named object's fill and material provenance. It preserves paths, strokes, IDs, grouping decisions and paint order. Only closed, opaque, normal-blend objects are supported; applying sampled JPEG RGB again with inferred alpha would double-composite the appearance.
6. Render with Illustrator and evaluate only the declared material regions plus the complete composition when producing a complete figure. Compare color error, gradient/highlight placement, edge shape and residual texture. If the 1D fit leaves material error, review/split the semantic region or escalate to explicitly supported native styling. Do not simply increase path counts and claim recovered texture.

Direct offline entrypoint:

```powershell
python scripts/sample_reference_material.py --canonical canonical.png --canvas canonical-canvas.json --text-mask text-mask.png --producer-manifest producer.json --plan material-plan.json --output-dir materials
```

Outputs: `producer-materials.json` and `material-fit-report.json`. The report separates profile tolerance/budget from region RGB RMSE, Delta E76 and unresolved detail. `reference_fidelity_status` remains `NOT_CALIBRATED` until real Illustrator reference QA with a suitable calibrated profile. A regional rectangle pilot is a material study, NOT reconstruction of the full organelle or its anatomical contour.

## Installed plugin capability checks

Check installed files and the actual Illustrator interface; directory presence alone does not prove loaded/licensed functionality. An install manager is not the plugin. Never execute arbitrary bundled scripts just to enumerate their features. Preserve the user's installed tools and active artwork.

- **SubScribe / Gradient From Art** can help sample raster/vector colors into editable gradients. The local sampler provides a limited offline alternative, not that plugin's implementation or an API adapter. Do not claim direct scripting support without testing the exact operation.
- **Gradiator / Gradient Forge** help edit linear/radial gradients; they do not automatically recover a material field or gradient mesh.
- **Texturino** uses raster-based texture live effects. Do not enable those in strict no-raster jobs. Its opacity tools require a separately verified native-cache/appearance-preservation path; the current authored-path JSON runtime does not serialize arbitrary opacity masks.
- **Phantasm** helps color/tone correction, not semantic geometry or recovery of missing reflections.
- Layout/path utility script collections and 3D bridges are not drop-in replacements for a reference-gradient extractor. Do not silently switch the user to another application or flatten a 3D render into the final AI.

Plugin login, licensing, payment and restart are separate installation states, not permission to bypass authentication or purchase. Continue independent local work when optional authorization is unavailable; report what was and was not tested. Retain native gradients without third-party live effects where portability matters, and verify saved/reopened AI output.

Official capability references (verify current compatibility before installation):
[Gradient From Art](https://docs.astutegraphics.com/subscribe/gradient-from-art),
[Texturino texture overview](https://docs.astutegraphics.com/texturino/texture-overview),
[Phantasm](https://docs.astutegraphics.com/phantasm/phantasm-plugin-overview),
[selected scriptable functions](https://docs.astutegraphics.com/scripts/scriptable-plugins).

## Validation

`test_reference_material.py` is the offline contract suite. `material_canary.py build --root DIR` produces a four-direction analytic fixture; run it through the main entrypoint with its generated producer, plan, text and edit cases, then use `material_canary.py verify --root DIR --render GENERATED_PNG`. It tests source-axis placement and color interpolation, not texture fidelity. Use a new job after runtime changes. Keep actual-target canonical export, group invariance and disposable edit probes enabled. Any renderer failure remains a failure.
