# Changelog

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

