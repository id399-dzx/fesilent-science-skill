# Hybrid overlay execution

Read this only when a channel plan contains both flat/native and reference-fidelity objects.

Hybrid execution is opt-in with `-EnableHybrid`. It supports the safe overlay topology: every fidelity object paints first, followed by every flat/native object, followed by live text. Interleaved renderer order is rejected.

## Required semantic fields

Every body object must declare:

- an explicit `renderer`;
- a numeric `paint_order`;
- a relative, manifest-local `mask_ref` at exact canonical dimensions, or an explicit `mask_policy: "bbox"` with a valid bbox.

`prepare_hybrid_assets.py` rejects path traversal and overlapping flat-object masks, converts accepted masks to binary ownership, and produces mutually exclusive `fidelity-base.png` and `flat-overlay.png`. Their recomposition must equal the cleaned canonical RGBA byte-for-byte. Component masks and hashes are recorded in `hybrid-assets-report.json`.

The fidelity base is traced first without text. The transparent flat overlay is vectorized without a background rectangle, then live text is merged. The target document name is locked before either stage, must be unique among open documents, and is passed explicitly to each stage.

Both stages must resolve the same scale and origin within 0.001 points. Combined QA copies only the two job roots—excluding attribution—into a disposable canonical-size document, normalizes them back to canonical coordinates, exports PNG, closes it, and restores the target document. Exactly one attribution remains in the target.

Any missing mask, ambiguous document identity, unsafe paint order, transform mismatch, raster contamination, or canonical QA failure stops the job. Do not silently switch to mixed execution. Without `-EnableHybrid`, retain the recorded global fidelity fallback.
