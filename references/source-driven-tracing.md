# Source-driven tracing and scientific text review

Use when reference reconstruction loses fine contours, bonds or small symbols. Evaluate VTracer alongside color-region tracing for flat graphics. Retain Illustrator reference-fidelity for texture/gradients and native-illustrator for semantic editing. VTracer is a candidate, not an automatic fidelity upgrade.

## Backend

Install `scripts/requirements-vtracer.txt` into the Python selected by `resolve-python.ps1`. Tested package: 0.6.12; newer upstream CLIs have different interfaces. Missing dependencies must not silently change the engine.

Use `run_from_image.ps1 -Mode flat-science -FlatEngine vtracer -TracePreset detail` with the usual required arguments and reviewed text manifest. This retains canonical preparation, text exclusion, live-text merge, renderer and QA. Other modes reject this override. Resume pins the engine/preset through the existing requested-mode contract.

Offline candidates: `vectorize-local.ps1 -Engine vtracer -TracePreset detail -GraphicsOnly` on reviewed canonical `cleaned.png`. `detail` preserves small colored features; `balanced` reduces fragments; `line-art` disables speckle removal. Traces remain filled contours, not chemically verified centerlines. The preview is the **prepared input**, not an SVG render; never use it as candidate QA evidence.

Render candidates at canonical dimensions. Use `compare_trace_candidates.py --reference cleaned.png --candidate vtracer=render.png --candidate current=other-render.png --regions regions.json --report comparison.json`. Regions map stable names to integer `[x,y,width,height]`. Compare graphics-only renders to cleaned input; compare the original only after text restoration. The tool rejects canvas mismatch and reports whole/local SSIM, edge F1 and color difference without declaring a winner or a 1:1 percentage. Inspect path complexity separately through existing geometry caches. Do not replay a whole document simply to try another preset.

For a proposed engine or preset switch, add `--baseline current --gate-region critical_region` (repeat `--gate-region` for every fine-detail region). The `edge_guardrail` report marks a challenger `reject` if any selected region loses more than 0.02 edge F1, 0.02 SSIM, or gains more than 1.0 mean Delta E 2000 against the baseline. These tolerances only screen regressions; `eligible` is **not** proof of scientific/topological correctness or an automatic winner. Include fine contours, thin bonds, tiny symbols, text-adjacent graphics, and a texture/gradient area as applicable. Always visually inspect the same crop at 100% and 200%. A whole-page score can hide a bad local edge.

Measured example: on the blood-clot cover sample, the existing Illustrator trace scored red-cell edge F1 0.836 and local mean Delta E 2000 1.53; VTracer `detail` scored 0.693 and 5.32 on that same region. The web-detail region also regressed (edge F1 0.750 to 0.681). Thus keep Illustrator reference-fidelity as the default for this textured source; do not infer VTracer improves all figures because it gives crisp output on a different flat graphic.

## Scientific text

`prepare_ocr_manifest.py --image canonical.png --ocr-json candidates.json --output text-draft.json` imports records `[quadrilateral, original text, confidence]` (including RapidOCR output). It invokes no OCR engine and performs no spelling correction. Unicode, case, low confidence and repeated occurrences remain intact. Font/color/geometry are provisional.

Inspect each candidate against the source. Correct `text_elements` and use existing `runs` for mixed baselines. Set the candidate's `reviewed: true` and `review_signature` to `text_manifest_contract.review_signature(the_corresponding_text_element)`. Approval covers the entire element. Exclude OCR noise only with `disposition: non_text`, `reviewed: true`, a concrete `reason`, and removal of its text element. The shared loader rejects unresolved, omitted or stale approvals. Existing hand-authored manifests retain their contract. Canonical preparation checks source hash/dimensions and retains approval provenance across deterministic scientific-run expansion.

An OCR quadrilateral supplies a provisional arbitrary angle, not a curved baseline. For arc text measure the baseline from the source and use reviewed positioned live-text elements or a verified native text-on-path adapter. Do not silently flatten it. Arc fitting is not implemented by this importer.

## Existing-work revisions

Keep the current document, artboard, IDs, placement and caches when improving delivered work. Use existing `localize_semantic_differences.py`, semantic editor, and `semantic_edit_qa.py` for affected objects and collateral checks. Identify semantic groups before replacing traced paths; do not regenerate the whole figure as a shortcut. Keep a saved safety copy.

Check chemical connectivity, bond order and stereochemical strokes independently of appearance. Keep protected bond/arrow regions out of text-removal masks and inspect cleanup for accidental erasure. Inpainted pixels are estimates.

## Provenance

Reviewed architecture: `kkok96/quickly-draw-local` commit `4d02e51b5a1a77c6e1ca93d9670e263796ffe1cc`. No project source copied because no explicit license was found. The new adapter calls the separately installed MIT-licensed `visioncortex/vtracer` package directly. Existing local preparation, validation, cache and QA code is reused in place. No external vectorization service is used.
