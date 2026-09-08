# Astute-assisted material candidates

This is a supervised candidate workflow, not an automatic material inverse renderer or a new fully supported playback backend. Do not promise 1:1 from a plugin name.

## Probe the actual installation

Record plugin file versions and the observed Window > Astute Graphics menu. Distinguish file-present, panel-visible, operation-tested, saved/reopened-tested and reference-improved. A panel does not prove licensing, API availability or fidelity. Older SubScribe versions can lack Gradient From Art and Gradient Forge even when SubScribe.aip exists. Do not install, replace or upgrade a user's plugins merely because the current online manual describes newer features.

Use Gradient From Art only if its panel/tool is actually observed. Sample reviewed, source-bound local axes with auto-cropping disabled when exact endpoints matter. Export the resulting native gradient stops and coordinates only after validating the actual artwork. Do not invent scripting APIs: the official scripting list exposes selected operations, not all UI functions.

Use Phantasm for bounded color/tone candidates. Color correction cannot restore lost reflections or texture. Texturino Texture uses raster textures and requires explicit agreement to mixed raster/vector deliverables. Opacity Brush requires a separately tested native AI appearance-preservation path. Never send these live effects through the existing ordinary JSON path cache, which does not encode arbitrary masks or plugin appearances. A zero RasterItem count alone does not exclude raster content hidden in a live effect.

## Non-destructive trial and admission

1. Use a copy of the current result, not the user's source document. Keep the original canonical image, dimensions, ICC interpretation and source-specific binary region mask immutable. Record baseline AI and Illustrator-rendered PNG before using the plugin. No local image crop may be stretched to hide a mismatch.
2. Apply one documented operation to one named semantic component. Store the plugin version, UI settings, object ID and allowed region. Preserve original geometry, text and paint order; audit them separately from raster metrics.
3. Export the actual candidate at the same canonical size. Run `scripts/evaluate_material_candidate.py --reference SOURCE --before BEFORE --after AFTER --mask MASK --report REPORT`. It rejects no-ops, any outside-mask RGBA change, worsening mean/p95 DeltaE2000, RGB SSIM, edge F1 or high-frequency residual. These are conservative relative gates, not calibrated absolute similarity thresholds.
4. Save the candidate AI, close only the test copy, reopen and export again. Re-run with `--reopened REOPENED`. Reopen must have exactly identical RGBA. Missing-plugin portability is a different test and remains unverified until actually tested.
5. `ELIGIBLE_FOR_REVIEW` means eligible for structural and visual review, never automatic promotion or 1:1 acceptance. `REVIEW_PENDING_REOPEN` is incomplete. `REJECT` retains the baseline. After two non-improving candidates, stop tuning that operation and report the remaining limitation rather than adding more fragments.

This helper is a standalone supervised gate; it is not silently invoked by `run_from_image.ps1`. Ordinary authored-native production continues to use its existing renderer until a tested plugin-native-cache adapter exists. Declare that boundary in handoffs.

Official references: [Gradient From Art](https://docs.astutegraphics.com/subscribe/gradient-from-art), [scriptable operations](https://docs.astutegraphics.com/scripts/scriptable-plugins), [Texturino raster textures](https://docs.astutegraphics.com/texturino/texture-overview).
