# Changelog

## 3.6.0-local-preview — 2026-12-07

- Stage authored outlines and structural lines before dependency-ordered final styling on the same Illustrator paths.
- Compile reviewed occlusion relationships, whole cuboids and straight or planar curved arrows into native scene paths. Audit Illustrator stacking, verify saved copies, and support targeted RGB probes during hide/move checks.
- Local validation passed 75 offline regressions and the native runner dry run. Illustrator 2026 did not expose a usable window, so live drawing, occlusion edit probes, and save/reopen verification remain pending.

## 3.5.1-local-preview — 2026-09-09

- Cache playback now schedules eligible SVG contours/structure before restoring final fills on the same native objects; text-containing units appear last. Paint order stays immutable.
- Complex/native AI appearances remain atomic reveals, with explicit audit reporting. Temporary style restoration includes exception cleanup. Added Node appearance identity/rollback tests and Python scheduling tests to CI.
- 58 unit regressions, compiler integration, multimode self-test, and skill validation passed locally. Illustrator briefly exposed a window then exited during startup; the new live staging/render/reopen test was NOT executed. No live fidelity claim.

## 3.5.0-local-preview — 2026-09-08

- Native compiler now schedules dependency-aware semantic object stages without changing final paint order; rejects unknown object/path/style fields and unsafe value coercion. Native runner preflights scene/schedule integrity and binds resume to plan and text hashes.
- Added a separately scoped existing-SVG/native-AI progressive transfer adapter, strict source-bound unit manifests, optional frame recording, actual object/curve/text readback and transfer/save-reopen canonical equality gates. No third-party project code was copied.
- Added offline regression tests and an authored SVG gradient/clipping/text canary. New cache adapter remains experimental: real Illustrator test did not reach execution (COM RPC failure; subsequent application launch approval timed out). Transfer success is not photo/material fidelity; automatic anatomy and 1:1 remain unproven.
- Partial cache-copy resume, arbitrary multi-layer appearance and automatic enlarged-cache placement are not implemented. Existing native/fidelity job recovery is retained; legacy native plans need recompilation for the new scheduler.

## 3.4.0-local — 2026-09-07

- Added the assisted `run_image_object.ps1` route: source-bound reviewed object regions generate semantic cubic paths, source-sampled opaque gradients, explicit subpart edit cases and provenance reports without Image Trace or embedded textures.
- Added local-mask edit checks, explicit whole-object hide/move, paired move/hide old-position checks, saved-AI-copy reopen rendering and separate appearance assessment/contact sheets.
- The red-cell pilot validates native structure and editing. It remains a three-region approximation with unverified anatomy/material fidelity and no reconstruction of the original occluded background. It is not automatic arbitrary-image segmentation or a 1:1 release claim.

## 3.3.0-local — 2026-09-07

- Added `native-mesh-plan-2.0` for a single source-bound transactional Illustrator object replacement, bound to the baseline AI hash, stable object name, exact PageItem metadata and explicit preserve targets.
- Added curved native clipping, independent foreground-detail exclusion with disclosed inferred-underlay reconstruction, shared-boundary strip QA, exact hide-to-underlay comparison and moved-object ghost detection.
- Added a source-bound fold-06 pilot. Actual Illustrator validation proved zero old-position ghost, exact save/reopen rendering and independent preserved particles/highlights, but rejected both visual candidates because the shared edge regressed; neither candidate was promoted.

## 3.2.0-local — 2026-09-06

- Added reviewed, source/mask-hash-bound regional material sampling into native linear gradients, with adaptive stop budgets and explicit residual-error reporting. It is a local 1D appearance fitter, not inverse rendering or an Astute plugin adapter.
- Added canonical gradient start/end coordinates to compiler and Illustrator runtime; verified horizontal, vertical, diagonal and reversed gradient rendering plus hide/move/recolor tests in Illustrator 30.x.
- Integrated optional `-MaterialPlan` before native compilation, with material artifacts in the job ledger and plan/producer-bound resume identity.
- Added offline material contracts and an analytic renderer canary. Documented commercial-plugin boundaries, raster-effect restrictions and the distinction between renderer correctness and material fidelity.

## 3.1.0-local — 2026-09-06

- Added a reviewed semantic-landmark producer with explicit cubic fitting, source-specific provenance, complexity budgets and sampled stroke containment diagnostics; no color quantization or area pruning.
- Exercised native Illustrator 30.x with an organelle pilot and corrected ES3 reserved-word parsing, PowerShell JSON escaping, long gradient-swatch names, gradient placement, closed-curve handles and recursive grouped-object lookup.
- Corrected group/child paint order and added actual-target canonical exports, per-group exact RGBA gates and native anchor/control-handle audits. QA no longer redraws a fresh scene recipe.
- Added disposable hide/move/recolor edit probes and target-restoration checks; bound resume to runtime identity and blocked retries after failed grouping invariants.
- Separated refined redraw from reference fidelity in instructions; semantic annotation and material reconstruction still require visual review.

## 3.0.0-local — 2026-09-02

- Added a true Adobe Illustrator `native-illustrator` backend inspired by an artist's contour/structural-line/fill workflow without using any PowerPoint or Office runtime.
- Added the `illustrator-semantic-paths-1.0` producer contract, immutable final scene, separate transient playback plan, and resumable action state.
- Added native `PathItem`/`CompoundPathItem` rendering with explicit Bézier handles, solid and gradient fills, strokes, opacity, supported blend modes, live text, semantic metadata, and safe contiguous grouping.
- Added canonical-size Illustrator QA export, native-structure audit, compiler regression tests, mode routing, orchestration, and documentation.

## 2.5.0-local — 2026-08-31

- Added adaptive per-glyph text knockout with anti-alias halos and bounded nearby-glyph component capture, avoiding both traced text fringes and oversized rectangular inpaint regions.
- Added structural live-text validation: every manifest entry, including multiline labels, must produce exactly one matching Illustrator `TextFrame`; missing, duplicate, unmanaged, or content-mismatched frames now fail the job.
- Added `text-core-mask.png`, `text-knockout-report.json`, and `live-text-report.json` as required, hash-ledgered artifacts.
- Added regression coverage for multiline single-frame text and duplicate native text rejection.

## 2.4.0-local — 2026-08-31

- Added opt-in hybrid overlay execution with exact exclusive-mask recomposition, transparent flat vectorization, explicit paint-order gates, locked target identity, transform equality checks, and combined-root canonical QA.
- Added per-semantic-object difference localization with bounded move suggestions; corrections remain review-only and require rerendered QA.
- Added atomic job states, hash-bound resume, and a SHA-256 artifact ledger linking the delivered AI to its QA render and report.
- Added an opt-in Illustrator production canary for native path, live text, AI save, and PNG export.
- Added tests for tamper detection, recovery, mixed routing, exact hybrid asset recomposition, transparent SVG output, and correction-plan safety.

## 2.2.0-local — 2026-08-30

- Unified and validated text-manifest coordinate contracts.
- Added flat-science Canonical Canvas QA and frozen playback transforms.
- Added strict JSX JSON parsing, Illustrator-authoritative font checks, semantic edit locality QA, and regional fidelity metrics.
- Moved automatic routing thresholds into a versioned profile.
- Added CI, dependency-contract regression tests, and repository hygiene files.
- Removed obsolete direct-playback and legacy-manifest code.

## 2.1.0-local

- Added reference-fidelity native AI cache, semantic scene graph, safe physical grouping, and resumable playback.
- Added canonical reference preparation, editable text runs, and local fidelity QA.

