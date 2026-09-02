# Semantic scene and editable-object model

## Three independent dimensions

- Native/flat cache: immutable `render_node_id`, appearance unit, bounds, checksum, and `paint_order`.
- `semantic-scene.json`: logical object hierarchy, relations, memberships, contiguous fragments, confidence, and QA state.
- `playback-plan.json`: transfer batches and recovery state only.

Never use playback batch IDs as Illustrator object hierarchy. Never reorder render nodes to consolidate a semantic object.

For `native-illustrator`, the semantic path producer declares logical membership before rendering. Final path objects keep independent `semantic_id`, `paint_order`, and playback action IDs. Only members with explicit `physical_group_safety`, consecutive paint order, and passing canonical render invariance may become a physical Illustrator group.

## Semantic manifest

Create this before tracing from the canonical reference. Default to medium granularity: panels and functional modules, subjects such as mouse/cell/tissue/hydrogel, meaningful subparts such as membrane/organelles/particles, chemical structures, insets, connectors, and editable text.

```json
{
  "schema_version": "1.0",
  "canvas": {"width": 1279, "height": 1600},
  "objects": [
    {
      "id": "panel_b.main_cell.membrane",
      "name": "Cell_Membrane",
      "type": "membrane",
      "parent_id": "panel_b.main_cell",
      "bbox": [420, 610, 530, 520],
      "mask_ref": "masks/cell-membrane.png",
      "confidence": {"segmentation": 0.94, "classification": 0.91}
    }
  ],
  "relations": [
    {"type": "magnifies", "source_id": "inset_endocytosis", "target_id": "panel_b.main_cell.membrane"}
  ]
}
```

Masks are canonical-size binary PNGs. Bboxes use canonical top-left pixel coordinates. Use `assign_direct: true` when both a parent object and its children may directly own render nodes.

## Render-node membership

The native index schema 2.0 records each appearance-atomic node before technical transfer grouping:

```json
{
  "render_node_id": "FESILENT_NATIVE_ITEM_000120",
  "native_type": "GroupItem",
  "bounds": [420, 990, 530, 870],
  "paint_order": 120,
  "appearance_atomic": true,
  "appearance_risk": false
}
```

`build_semantic_scene.py` combines mask/bbox containment, centroid evidence, specificity, hierarchy, and competing-object evidence. A node crossing two unrelated objects may enter `shared_elements`. Unresolved nodes enter spatially organized `uncertain.region_NNN`; never leave paths unassigned.

Membership confidence belongs to each semantic-object/render-node relation, not only to the object. The generated scene stores evidence and alternatives for audit.

## Physical fragments

A logical object may contain many non-contiguous paint-order runs. Each continuous run becomes `Object_Name__fragment_NNN`. A fragment is physically grouped only when:

- its members are consecutive in paint order;
- every member remains an appearance-atomic unit;
- no detected group-level appearance risk forbids grouping;
- the canonical semantic QA render passes.

`apply_semantic_qa.py` disables all candidate physical grouping if the before/after comparison fails. Logical membership remains available through object names, `PageItem.note`, tags, and `semantic-editor.ps1`.

## Semantic editor

Use the local wrapper against the active Illustrator document:

```powershell
scripts/semantic-editor.ps1 -Action List
scripts/semantic-editor.ps1 -Action Select -SemanticObjectId panel_b.main_cell
scripts/semantic-editor.ps1 -Action Hide -SemanticObjectId panel_a.mouse
scripts/semantic-editor.ps1 -Action Move -SemanticObjectId panel_b.main_cell -Dx 20 -Dy 0
```

Supported actions are `List`, `Select`, `Hide`, `Show`, `Lock`, `Unlock`, and `Move`. Operations target every physical fragment with the same semantic ID while preserving their relative z-order.

## Acceptance

- coverage is exactly 1.0;
- each non-shared render node has one owner;
- physical grouping canonical QA passes or falls back to logical-only mode;
- an automatic representative hide edit in a disposable native-cache document has an observable effect inside the declared mask/bbox and collateral change below the calibrated limit;
- technical transfer batch names are absent from the final user-facing content group.
