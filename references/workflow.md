# fesilent科研skill workflow

## 1. Freeze the canonical canvas

Read the untouched source once. Apply EXIF orientation and convert it to canonical RGBA. Record source size, DPI, ICC metadata/hash, file SHA-256, and canonical pixel hash. Every derivative must retain the exact canonical dimensions and coordinate system.

Build a target-specific text manifest before cleanup. Inventory every visible occurrence, including repeated labels. Render glyph masks when available; a bbox-only entry is converted to estimated glyph boxes and augmented with nearby glyph-like connected components so text fringes are excluded without erasing a large rectangle. Lock pixels outside the final exclusion mask. A cleaned candidate is advisory only: copy its pixels inside the mask and copy canonical pixels everywhere else. Assert the outside-mask invariant and inspect `cleaned.png` at full detail for readable residual glyphs before tracing.

## 2. Route the rendering mode

- `flat-science`: sparse colors, hard edges, solid fills, ordinary line art.
- `native-illustrator`: semantically decomposable scientific illustrations that should be rebuilt as intentionally authored Illustrator contours, structural lines, fills, gradients, shadows, highlights, and features.
- `reference-fidelity`: gradients, watercolor, alpha, texture, fine lines, or dense particles.
- `auto`: measure the canonical source and choose; uncertainty goes to fidelity.

Never impose flat-science styling on a fidelity reference.

## 3. Build a mode-specific immutable cache

### Flat cache

Vectorize the complete cleaned image locally, merge live `<text>/<tspan>` entries, validate that the Master SVG contains no raster, then parse exactly once into immutable `geometry-cache.json`. Store batch scheduling separately in `playback-plan.json`. Preserve original paint order; do not sort by area.

### Native fidelity cache

Place the cleaned canonical image in a temporary canonical-size Illustrator document. Apply the localized High Fidelity Photo preset, Expand, reject remaining raster/placed/plugin objects, and save the expanded artwork as immutable `.ai`. Write a lightweight native index and playback state; do not serialize native styling into the flat JSON model.

Before transfer, build `semantic-scene.json` and `playback-plan.json` independently. The native index owns render nodes and paint order; the scene owns logical objects and relations; the plan owns only batching and resume state.

### Authored native Illustrator scene

For `native-illustrator`, produce final semantic Bézier objects in canonical top-left pixel coordinates. Compile them into immutable `illustrator-scene.json`; compile draft contours and the visible outline/line/fill/shading sequence separately into `illustrator-playback-plan.json`. The Illustrator runtime materializes `PathItem`/`CompoundPathItem` geometry with explicit anchors and control handles, then restores live text from the text manifest. Never introduce PowerPoint or Office runtime objects.

## 4. Validate and restore text

Validate every `TextFrame` and `runs[]` entry before playback: content, coordinates, font/style, glyph coverage, size, baseline shift, scale, fill, and tracking. Missing font or glyph is fatal. Keep all text live and place it at canonical coordinates and recorded paint order. One manifest entry must produce exactly one live frame, including multiline labels; cache validation rejects missing, duplicate, unmanaged, or content-mismatched frames.

## 5. Play through one Illustrator connection

Prepare the visible application and safe target document under SKILL.md's Runtime and privacy rules, launching Illustrator if necessary. Create live attribution `小红书：费思量` at bottom-right before content, then copy/draw batches in preserved order. Ordinary batches contain 20–50 objects. Dissolve technical transfer groups and expose only safe contiguous semantic fragments. Stable names and completion state make resume idempotent. Existing artwork must remain unchanged.

## 6. Save and independently render QA

Save the completed `.ai`. For comparison, create a separate temporary QA document or artboard with the exact canonical dimensions, copy only the generated group in canonical coordinates, export with Illustrator, and close the temporary QA document. Do not resize or disturb the user's target artboard.

Check dimensions, text/font/glyph invariants, raster contamination, outside-mask equality, semantic coverage/uniqueness, physical-grouping visual invariance, representative edit locality, grayscale/RGB SSIM, edge recall/precision/F1, regional CIEDE2000, and optional LPIPS. Threshold profiles are calibrated separately for flat, line-art, and watercolor baselines; no profile means only hard invariants can pass or fail.
