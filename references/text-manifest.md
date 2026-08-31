# Text manifest schema 2.0

Use UTF-8 JSON. The manifest belongs to one canonical source and must not reuse text from another target.

```json
{
  "schema_version": "2.0",
  "source": {
    "width": 1279,
    "height": 1600,
    "canonical_rgba_sha256": "..."
  },
  "text_elements": [
    {
      "id": "calcium-label",
      "content": "Ca2+",
      "bbox": [620, 512, 58, 22],
      "glyph_boxes": [[620, 512, 18, 22], [639, 512, 17, 22], [657, 505, 9, 13], [668, 505, 10, 13]],
      "x": 620,
      "y": 532,
      "coordinate_space": "pixel",
      "font_family": "Arial",
      "font_style": "Regular",
      "font_size": 18,
      "fill": "#202020",
      "opacity": 1,
      "text_anchor": "start",
      "rotation": 0,
      "paint_order": 1000,
      "runs": [
        {"content": "Ca", "font_family": "Arial", "font_style": "Regular", "font_size": 18},
        {"content": "2+", "font_family": "Arial", "font_style": "Regular", "font_size": 11, "baselineShift": 6}
      ]
    }
  ]
}
```

## Frame fields

Required per schema 2.0 entry: unique SVG-compatible `id`, literal `content`, baseline anchor `x/y`, a tight `bbox` or `glyph_boxes` for deterministic masking, and an explicit `coordinate_space`. Every visible occurrence needs its own ID even when the same text is repeated elsewhere. Use `pixel` or `normalized`; normalized coordinates are fractions of canonical width/height. Missing `coordinate_space` is fatal in schema 2.0. Legacy schema 1.0 entries without it are interpreted as `pixel` only for backward compatibility.

Also record font family/style, size, fill/stroke, opacity, rotation, alignment/anchor, parent/layer, z-index, and paint order when available. `inpaint_padding` may extend a tight mask by a small number of pixels.

`font_size_space` is optional and accepts `pixel` or `normalized`. It defaults to `pixel`; set it to `normalized` only when `font_size` is a fraction of canonical canvas height.

Prefer actual `glyph_boxes` or `glyph_polygons`. When only `bbox` exists, preparation estimates per-glyph boxes from the known content and searches a bounded neighborhood for missed glyph-like components. This fallback does not replace the required full-detail inspection of `cleaned.png`; any readable residual character means the manifest or mask is incomplete.

## Text runs

`runs[]` partitions the entire frame content without omission or overlap. Each run may set:

- `content`
- `font_family`, `font_style`, or PostScript font name
- `font_size`
- `baselineShift`
- `horizontalScale`, `verticalScale`
- `fill`, `opacity`
- `tracking`

Use runs for chemical subscripts/superscripts, mixed sizes, Greek letters, and mixed styles. Unicode sub/superscript characters may be normalized into ASCII digits/signs plus baseline shift to avoid unavailable glyphs while preserving appearance and editability.

## Validation

Before playback, require that frame contents equal concatenated run contents, coordinates are within the canonical canvas, text count and paint order match this target, and every requested font/style and glyph exists. Missing fonts or glyphs are fatal; do not substitute a different family or a box character.

An image with no visible text uses:

```json
{"schema_version":"2.0","text_elements":[]}
```
