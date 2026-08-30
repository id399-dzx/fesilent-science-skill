#!/usr/bin/env python3
"""Build a semantic scene graph and independent playback plan from render nodes."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np


SYSTEM_OBJECTS = {
    "figure": {"name": "Figure", "type": "figure", "parent_id": None},
    "editable_text": {"name": "Editable_Text", "type": "text_collection", "parent_id": "figure"},
    "shared_elements": {"name": "Shared_Elements", "type": "shared_collection", "parent_id": "figure"},
    "uncertain": {"name": "Uncertain", "type": "uncertain_collection", "parent_id": "figure"},
}


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.resolve().read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def write_json(path: Path, value: dict[str, Any]) -> None:
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.resolve().open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", value.strip()).strip("_.")
    return cleaned[:80] or "Object"


def bbox_xywh(value: Any, canvas_width: float, canvas_height: float) -> list[float]:
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError("Every semantic object requires bbox [x,y,width,height]")
    x, y, width, height = (float(part) for part in value)
    if width < 0 or height < 0:
        raise ValueError("Semantic bbox width and height must be non-negative")
    if x < 0 or y < 0 or x + width > canvas_width + 1e-6 or y + height > canvas_height + 1e-6:
        raise ValueError(f"Semantic bbox is outside canonical canvas: {value}")
    return [x, y, width, height]


def native_bounds_to_xywh(bounds: Any, canvas_height: float) -> list[float]:
    if not isinstance(bounds, list) or len(bounds) != 4:
        raise ValueError("Every render node requires Illustrator bounds [left,top,right,bottom]")
    left, top, right, bottom = (float(part) for part in bounds)
    x = min(left, right)
    width = abs(right - left)
    y = canvas_height - max(top, bottom)
    height = abs(top - bottom)
    return [x, y, width, height]


def intersection(first: list[float], second: list[float]) -> float:
    left = max(first[0], second[0])
    top = max(first[1], second[1])
    right = min(first[0] + first[2], second[0] + second[2])
    bottom = min(first[1] + first[3], second[1] + second[3])
    return max(0.0, right - left) * max(0.0, bottom - top)


def center(box: list[float]) -> tuple[float, float]:
    return box[0] + box[2] / 2.0, box[1] + box[3] / 2.0


def contains_point(box: list[float], point: tuple[float, float]) -> bool:
    return box[0] <= point[0] <= box[0] + box[2] and box[1] <= point[1] <= box[1] + box[3]


def depth(object_id: str, by_id: dict[str, dict[str, Any]]) -> int:
    count = 0
    seen: set[str] = set()
    current = by_id.get(object_id)
    while current and current.get("parent_id"):
        parent = str(current["parent_id"])
        if parent in seen:
            raise ValueError(f"Semantic parent cycle includes {parent}")
        seen.add(parent)
        count += 1
        current = by_id.get(parent)
    return count


def validate_objects(raw_objects: list[Any], width: float, height: float) -> list[dict[str, Any]]:
    objects: list[dict[str, Any]] = []
    ids: set[str] = set()
    for raw in raw_objects:
        if not isinstance(raw, dict):
            raise ValueError("Every semantic object must be an object")
        object_id = str(raw.get("id", "")).strip()
        if not object_id or object_id in ids:
            raise ValueError(f"Semantic object id is missing or duplicated: {object_id!r}")
        ids.add(object_id)
        item = dict(raw)
        item["id"] = object_id
        item["name"] = safe_name(str(raw.get("name", object_id.rsplit(".", 1)[-1])))
        item["type"] = str(raw.get("type", "visual_object"))
        item["parent_id"] = str(raw["parent_id"]) if raw.get("parent_id") else "figure"
        item["bbox"] = bbox_xywh(raw.get("bbox", [0, 0, width, height]), width, height)
        confidence = raw.get("confidence") if isinstance(raw.get("confidence"), dict) else {}
        item["confidence"] = {
            "segmentation": float(confidence.get("segmentation", 0.5)),
            "classification": float(confidence.get("classification", 0.5)),
        }
        objects.append(item)

    for system_id, system in SYSTEM_OBJECTS.items():
        if system_id not in ids:
            item = {"id": system_id, **system, "bbox": [0.0, 0.0, width, height], "confidence": {"segmentation": 1.0, "classification": 1.0}}
            objects.append(item)
            ids.add(system_id)
    by_id = {item["id"]: item for item in objects}
    for item in objects:
        parent = item.get("parent_id")
        if parent and parent not in by_id:
            raise ValueError(f"Unknown semantic parent {parent!r} for {item['id']!r}")
        depth(item["id"], by_id)
    return objects


def is_leaf_candidate(item: dict[str, Any], by_id: dict[str, dict[str, Any]]) -> bool:
    if item["id"] in SYSTEM_OBJECTS:
        return False
    children = [candidate for candidate in by_id.values() if candidate.get("parent_id") == item["id"]]
    return not children or item.get("assign_direct", False)


def load_masks(objects: list[dict[str, Any]], manifest_root: Path | None, width: float, height: float) -> dict[str, np.ndarray]:
    masks: dict[str, np.ndarray] = {}
    if manifest_root is None:
        return masks
    for item in objects:
        if not item.get("mask_ref"):
            continue
        path = (manifest_root / str(item["mask_ref"])).resolve()
        image = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        if image is None or image.shape != (int(round(height)), int(round(width))):
            raise ValueError(f"Semantic mask is missing or has wrong canonical dimensions: {path}")
        masks[item["id"]] = image > 0
    return masks


def membership_scores(node_box: list[float], candidates: list[dict[str, Any]], width: float, height: float, by_id: dict[str, dict[str, Any]], masks: dict[str, np.ndarray]) -> list[dict[str, Any]]:
    node_area = max(1e-6, node_box[2] * node_box[3])
    node_center = center(node_box)
    canvas_area = max(1.0, width * height)
    scored: list[dict[str, Any]] = []
    for candidate in candidates:
        object_box = candidate["bbox"]
        overlap = intersection(node_box, object_box)
        containment = overlap / node_area
        centroid_inside = contains_point(object_box, node_center)
        object_area = object_box[2] * object_box[3]
        evidence_source = "bbox"
        if candidate["id"] in masks:
            mask = masks[candidate["id"]]
            x0 = max(0, int(math.floor(node_box[0])))
            y0 = max(0, int(math.floor(node_box[1])))
            x1 = min(mask.shape[1], int(math.ceil(node_box[0] + node_box[2])))
            y1 = min(mask.shape[0], int(math.ceil(node_box[1] + node_box[3])))
            crop = mask[y0:y1, x0:x1]
            containment = float(np.mean(crop)) if crop.size else 0.0
            cx = min(mask.shape[1] - 1, max(0, int(round(node_center[0]))))
            cy = min(mask.shape[0] - 1, max(0, int(round(node_center[1]))))
            centroid_inside = bool(mask[cy, cx])
            object_area = float(np.count_nonzero(mask))
            evidence_source = "mask_bbox_proxy"
        specificity = 1.0 - min(1.0, object_area / canvas_area)
        hierarchy_bonus = min(1.0, depth(candidate["id"], by_id) / 5.0)
        score = 0.62 * containment + 0.18 * float(centroid_inside) + 0.12 * specificity + 0.08 * hierarchy_bonus
        if overlap > 0 or centroid_inside:
            scored.append({
                "semantic_object_id": candidate["id"],
                "score": score,
                "containment": containment,
                "centroid_inside": centroid_inside,
                "specificity": specificity,
                "evidence_source": evidence_source,
            })
    return sorted(scored, key=lambda item: (-item["score"], -item["containment"], item["semantic_object_id"]))


def unrelated(first: str, second: str, by_id: dict[str, dict[str, Any]]) -> bool:
    def ancestors(value: str) -> set[str]:
        result: set[str] = set()
        current = by_id.get(value)
        while current and current.get("parent_id"):
            parent = str(current["parent_id"])
            result.add(parent)
            current = by_id.get(parent)
        return result
    return first not in ancestors(second) and second not in ancestors(first)


def uncertain_region(node_box: list[float], width: float, height: float) -> str:
    x, y = center(node_box)
    column = min(3, max(0, int(4 * x / max(1.0, width))))
    row = min(3, max(0, int(4 * y / max(1.0, height))))
    return f"uncertain.region_{row * 4 + column + 1:03d}"


def build_scene(index: dict[str, Any], canvas: dict[str, Any], manifest: dict[str, Any] | None, batch_size: int, manifest_root: Path | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    width, height = float(canvas["width"]), float(canvas["height"])
    raw_objects = list((manifest or {}).get("objects") or [])
    objects = validate_objects(raw_objects, width, height)
    by_id = {item["id"]: item for item in objects}
    candidates = [item for item in objects if is_leaf_candidate(item, by_id)]
    masks = load_masks(objects, manifest_root, width, height)
    render_nodes = index.get("render_nodes") or index.get("objects") or []
    if not isinstance(render_nodes, list) or not render_nodes:
        raise ValueError("Native index contains no render_nodes")

    memberships: list[dict[str, Any]] = []
    uncertain_objects: dict[str, dict[str, Any]] = {}
    for position, raw_node in enumerate(render_nodes):
        node = dict(raw_node)
        render_node_id = str(node.get("render_node_id") or node.get("id") or f"render_node_{position:06d}")
        paint_order = int(node.get("paint_order", node.get("paintOrder", position)))
        node_box = native_bounds_to_xywh(node.get("bounds"), height)
        node_type = str(node.get("native_type") or node.get("type") or "PageItem")
        if node_type == "TextFrame" or render_node_id.startswith("FESILENT_TEXT_"):
            assignment = "editable_text"
            evidence = {"rule": "live_text", "score": 1.0}
        else:
            scores = membership_scores(node_box, candidates, width, height, by_id, masks)
            best = scores[0] if scores else None
            competing = scores[1] if len(scores) > 1 else None
            if best and competing and unrelated(best["semantic_object_id"], competing["semantic_object_id"], by_id) and best["containment"] < 0.92 and competing["containment"] < 0.92 and best["containment"] >= 0.25 and competing["containment"] >= 0.25 and abs(best["score"] - competing["score"]) <= 0.08:
                assignment = "shared_elements"
                evidence = {"rule": "cross_object", "score": best["score"], "candidates": scores[:3]}
            elif best and best["score"] >= 0.55:
                assignment = best["semantic_object_id"]
                evidence = {"rule": "spatial_membership", **best, "alternatives": scores[1:3]}
            else:
                assignment = uncertain_region(node_box, width, height)
                if assignment not in uncertain_objects:
                    uncertain_objects[assignment] = {
                        "id": assignment,
                        "name": safe_name(assignment.replace("uncertain.", "Region_")),
                        "type": "uncertain_region",
                        "parent_id": "uncertain",
                        "bbox": [0.0, 0.0, width, height],
                        "confidence": {"segmentation": 0.0, "classification": 0.0},
                    }
                evidence = {"rule": "uncertain", "score": best["score"] if best else 0.0, "candidates": scores[:3]}
        memberships.append({
            "render_node_id": render_node_id,
            "semantic_object_id": assignment,
            "paint_order": paint_order,
            "bounds": node_box,
            "membership_confidence": float(evidence.get("score", 0.0)),
            "evidence": evidence,
            "appearance_atomic": bool(node.get("appearance_atomic", True)),
            "appearance_risk": bool(node.get("appearance_risk", False)),
        })

    objects.extend(uncertain_objects.values())
    by_id = {item["id"]: item for item in objects}
    memberships.sort(key=lambda item: (item["paint_order"], item["render_node_id"]))
    fragments: list[dict[str, Any]] = []
    for member_position, member in enumerate(memberships):
        semantic_id = member["semantic_object_id"]
        crosses_batch_boundary = member_position > 0 and member_position % batch_size == 0
        if not fragments or crosses_batch_boundary or fragments[-1]["semantic_object_id"] != semantic_id or fragments[-1]["paint_order_end"] + 1 != member["paint_order"]:
            fragment_index = sum(1 for item in fragments if item["semantic_object_id"] == semantic_id) + 1
            display_name = by_id.get(semantic_id, {"name": semantic_id})["name"]
            fragments.append({
                "id": f"fragment_{len(fragments):06d}",
                "name": f"{safe_name(display_name)}__fragment_{fragment_index:03d}",
                "semantic_object_id": semantic_id,
                "paint_order_start": member["paint_order"],
                "paint_order_end": member["paint_order"],
                "render_node_ids": [member["render_node_id"]],
                "physical_group_candidate": True,
                "physical_group_safety": 1.0 if not member["appearance_risk"] else 0.0,
            })
        else:
            fragment = fragments[-1]
            fragment["render_node_ids"].append(member["render_node_id"])
            fragment["paint_order_end"] = member["paint_order"]
            if member["appearance_risk"]:
                fragment["physical_group_safety"] = 0.0

    batches = []
    for start in range(0, len(memberships), batch_size):
        selected = memberships[start:start + batch_size]
        batches.append({
            "id": f"playback_batch_{len(batches):06d}",
            "start": start,
            "end": start + len(selected),
            "render_node_ids": [item["render_node_id"] for item in selected],
        })

    assigned_ids = [item["render_node_id"] for item in memberships]
    coverage = len(set(assigned_ids)) / max(1, len(render_nodes))
    uniqueness = len(assigned_ids) == len(set(assigned_ids))
    scene = {
        "schema_version": "1.0",
        "created_at": now(),
        "mode": "semantic-editability",
        "canvas": {"width": width, "height": height},
        "objects": objects,
        "relations": list((manifest or {}).get("relations") or []),
        "memberships": memberships,
        "fragments": fragments,
        "acceptance": {
            "render_node_count": len(render_nodes),
            "assigned_render_node_count": len(assigned_ids),
            "coverage": coverage,
            "unique_non_shared_assignment": uniqueness,
            "unassigned": sorted(set(str(item.get("render_node_id") or item.get("id")) for item in render_nodes) - set(assigned_ids)),
            "physical_grouping_qa": "pending",
        },
    }
    plan = {
        "schema_version": "1.0",
        "created_at": now(),
        "mode": "reference-fidelity",
        "render_node_count": len(render_nodes),
        "batch_size": batch_size,
        "batches": batches,
    }
    if coverage != 1.0 or not uniqueness:
        raise ValueError("Semantic assignment failed coverage or uniqueness invariants")
    return scene, plan


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-index", type=Path, required=True)
    parser.add_argument("--canonical-canvas", type=Path, required=True)
    parser.add_argument("--semantic-manifest", type=Path)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--playback-plan", type=Path, required=True)
    parser.add_argument("--batch-size", type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 50:
        raise ValueError("batch-size must be between 1 and 50")
    index = read_json(args.native_index)
    canvas = read_json(args.canonical_canvas)
    manifest = read_json(args.semantic_manifest) if args.semantic_manifest else None
    scene, plan = build_scene(index, canvas, manifest, args.batch_size, args.semantic_manifest.resolve().parent if args.semantic_manifest else None)
    scene["native_index"] = str(args.native_index.resolve())
    scene["native_index_sha256"] = sha256(args.native_index)
    scene["semantic_manifest"] = str(args.semantic_manifest.resolve()) if args.semantic_manifest else None
    scene["semantic_manifest_sha256"] = sha256(args.semantic_manifest) if args.semantic_manifest else None
    write_json(args.scene, scene)
    write_json(args.playback_plan, plan)
    print(json.dumps({
        "ok": True,
        "scene": str(args.scene.resolve()),
        "playback_plan": str(args.playback_plan.resolve()),
        "objects": len(scene["objects"]),
        "fragments": len(scene["fragments"]),
        "coverage": scene["acceptance"]["coverage"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
