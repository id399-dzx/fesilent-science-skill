#!/usr/bin/env python3
"""Compile semantic Bezier paths into an Illustrator-native scene and playback plan.

The producer document contains only final artwork. Observable draft contours and
the outline/line/fill/shading sequence are derived into a separate playback plan.
No PowerPoint or Office object model is used by this compiler.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import tempfile
from pathlib import Path
from typing import Any
from semantic_playback import visible_actions
from semantic_occlusion import resolve_order


SCHEMA = "illustrator-semantic-paths-1.0"
SCENE_SCHEMA = "native-illustrator-scene-1.0"
PLAN_SCHEMA = "native-illustrator-playback-1.0"
SUPPORTED_KINDS = {"path", "compound-path"}
SUPPORTED_COMMANDS = {"M", "L", "C", "Z"}
FINAL_ROLES = {
    "silhouette", "base_fill", "color_region", "secondary_fill", "accent_fill",
    "shadow", "highlight", "gradient_patch", "outline", "structural_line",
    "internal_line", "feature", "particle", "connector", "arrow", "annotation",
}
FILL_ROLES = {"silhouette", "base_fill", "color_region", "secondary_fill", "accent_fill"}
SHADE_ROLES = {"shadow", "highlight", "gradient_patch"}
LINE_ROLES = {"outline", "structural_line", "internal_line", "connector", "arrow"}
FEATURE_ROLES = {"feature", "particle", "annotation"}
SAFE_ID = re.compile(r"^[A-Za-z_][A-Za-z0-9_.:-]*$")


def reject_unknown(raw, allowed, label):
    if not isinstance(raw, dict):
        raise ValueError(f"{label} must be an object")
    unknown = set(raw) - set(allowed)
    if unknown:
        raise ValueError(f"{label}: unknown fields {sorted(unknown)}")


def atomic_write(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"{path}: root must be an object")
    return value


def canonical_number(value: Any) -> float | int:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("coordinates and style numbers must be finite")
    rounded = round(number, 6)
    return int(rounded) if rounded.is_integer() else rounded


def canonical_hash(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def require_id(value: Any, label: str) -> str:
    text = str(value or "")
    if not SAFE_ID.fullmatch(text):
        raise ValueError(f"{label} must be a stable SVG-compatible identifier")
    return text


def normalize_color(value: Any, label: str) -> str:
    text = str(value or "").upper()
    if not re.fullmatch(r"#[0-9A-F]{6}", text):
        raise ValueError(f"{label} must be #RRGGBB")
    return text


def normalize_opacity(value: Any, label: str) -> float | int:
    opacity = float(value)
    if not 0 <= opacity <= 1:
        raise ValueError(f"{label} must be between 0 and 1")
    return canonical_number(opacity)


def normalize_fill(raw: Any, label: str) -> dict[str, Any]:
    if raw in (None, "none"):
        return {"type": "none"}
    if isinstance(raw, str):
        return {"type": "solid", "color": normalize_color(raw, label), "opacity": 1}
    if not isinstance(raw, dict):
        raise ValueError(f"{label} must be a fill object, #RRGGBB, or none")
    fill_type = str(raw.get("type", "solid"))
    reject_unknown(raw, {'type', 'color', 'opacity', 'stops', 'angle', 'start', 'end', 'aspect_ratio'}, label)
    if fill_type == "none":
        return {"type": "none"}
    if fill_type == "solid":
        return {
            "type": "solid",
            "color": normalize_color(raw.get("color"), f"{label}.color"),
            "opacity": normalize_opacity(raw.get("opacity", 1), f"{label}.opacity"),
        }
    if fill_type not in {"linear-gradient", "radial-gradient"}:
        raise ValueError(f"{label}.type is unsupported: {fill_type}")
    stops = raw.get("stops")
    if not isinstance(stops, list) or len(stops) < 2:
        raise ValueError(f"{label}.stops requires at least two stops")
    normalized_stops: list[dict[str, Any]] = []
    previous = -1.0
    for index, stop in enumerate(stops):
        if not isinstance(stop, dict):
            raise ValueError(f"{label}.stops[{index}] must be an object")
        reject_unknown(stop, {'offset', 'color', 'opacity'}, label + '.stop')
        offset = float(stop.get("offset"))
        if not 0 <= offset <= 1 or offset < previous:
            raise ValueError(f"{label}.stops offsets must be ordered between 0 and 1")
        previous = offset
        normalized_stops.append({
            "offset": canonical_number(offset),
            "color": normalize_color(stop.get("color"), f"{label}.stops[{index}].color"),
            "opacity": normalize_opacity(stop.get("opacity", 1), f"{label}.stops[{index}].opacity"),
        })
    result: dict[str, Any] = {
        "type": fill_type,
        "stops": normalized_stops,
        "opacity": normalize_opacity(raw.get("opacity", 1), f"{label}.opacity"),
    }
    if fill_type == "linear-gradient":
        result["angle"] = canonical_number(raw.get("angle", 0))
        if "start" in raw or "end" in raw:
            for key in ("start", "end"):
                point = raw.get(key)
                if not isinstance(point, list) or len(point) != 2:
                    raise ValueError(f"{label}.{key} requires [x,y] canonical pixels")
                result[key] = [canonical_number(v) for v in point]
            dx = result["end"][0] - result["start"][0]
            dy = result["end"][1] - result["start"][1]
            if math.hypot(dx, dy) < 0.01:
                raise ValueError(f"{label}: gradient axis is degenerate")
            # Illustrator is y-up; the producer is canonical y-down.
            result["angle"] = canonical_number(math.degrees(math.atan2(-dy, dx)))
    else:
        result["aspect_ratio"] = canonical_number(raw.get("aspect_ratio", 100))
    return result


def normalize_stroke(raw: Any, label: str) -> dict[str, Any]:
    if raw in (None, "none"):
        return {"type": "none"}
    if isinstance(raw, str):
        raw = {"color": raw}
    if not isinstance(raw, dict):
        raise ValueError(f"{label} must be a stroke object, #RRGGBB, or none")
    stroke_type = str(raw.get("type", "solid"))
    reject_unknown(raw, {'type', 'color', 'width', 'opacity', 'cap', 'join'}, label)
    if raw.get('cap', 'round') not in {'round', 'butt', 'square'} or raw.get('join', 'round') not in {'round', 'miter', 'bevel'}:
        raise ValueError(f'{label}: unsupported cap/join')
    if stroke_type == "none":
        return {"type": "none"}
    if stroke_type != "solid":
        raise ValueError(f"{label}.type currently supports only solid or none")
    width = float(raw.get("width", 1))
    if width <= 0:
        raise ValueError(f"{label}.width must be positive")
    return {
        "type": "solid",
        "color": normalize_color(raw.get("color"), f"{label}.color"),
        "width": canonical_number(width),
        "opacity": normalize_opacity(raw.get("opacity", 1), f"{label}.opacity"),
        "cap": str(raw.get("cap", "round")),
        "join": str(raw.get("join", "round")),
    }


def normalize_path(raw: Any, label: str, closed: bool) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or len(raw) < 2:
        raise ValueError(f"{label} requires at least M and one drawing command")
    output: list[dict[str, Any]] = []
    saw_move = False
    saw_close = False
    for index, command in enumerate(raw):
        if not isinstance(command, dict):
            raise ValueError(f"{label}[{index}] must be an object")
        cmd = str(command.get("cmd", "")).upper()
        reject_unknown(command, {'cmd'} | ({'x', 'y'} if cmd != 'Z' else set()) |
                       ({'c1x', 'c1y', 'c2x', 'c2y'} if cmd == 'C' else set()), label)
        if cmd not in SUPPORTED_COMMANDS:
            raise ValueError(f"{label}[{index}].cmd must be M, L, C, or Z")
        if index == 0 and cmd != "M":
            raise ValueError(f"{label} must begin with M")
        if cmd == "M":
            if saw_move:
                raise ValueError(f"{label} must describe one continuous subpath")
            saw_move = True
        normalized: dict[str, Any] = {"cmd": cmd}
        for field in ("x", "y"):
            if cmd != "Z":
                if field not in command:
                    raise ValueError(f"{label}[{index}] missing {field}")
                normalized[field] = canonical_number(command[field])
        if cmd == "C":
            for field in ("c1x", "c1y", "c2x", "c2y"):
                if field not in command:
                    raise ValueError(f"{label}[{index}] missing cubic control {field}")
                normalized[field] = canonical_number(command[field])
        if cmd == "Z":
            saw_close = True
            if index != len(raw) - 1:
                raise ValueError(f"{label}: Z must be the final command")
        output.append(normalized)
    if closed and not saw_close:
        output.append({"cmd": "Z"})
    if not closed and saw_close:
        raise ValueError(f"{label}: an open path cannot contain Z")
    return output


def path_bbox(paths: list[list[dict[str, Any]]]) -> list[float | int]:
    xs: list[float] = []
    ys: list[float] = []
    for path in paths:
        for command in path:
            for field in ("x", "c1x", "c2x"):
                if field in command:
                    xs.append(float(command[field]))
            for field in ("y", "c1y", "c2y"):
                if field in command:
                    ys.append(float(command[field]))
    if not xs or not ys:
        raise ValueError("path geometry contains no coordinates")
    minimum_x, maximum_x = min(xs), max(xs)
    minimum_y, maximum_y = min(ys), max(ys)
    return [canonical_number(minimum_x), canonical_number(minimum_y), canonical_number(maximum_x - minimum_x), canonical_number(maximum_y - minimum_y)]


def normalize_object(raw: Any, index: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError(f"objects[{index}] must be an object")
    reject_unknown(raw, {'id', 'name', 'kind', 'semantic_id', 'parent_semantic_id', 'role',
                       'closed', 'path', 'paths', 'dependency_ids', 'dependencies', 'fill',
                       'stroke', 'line', 'opacity', 'blend_mode', 'paint_order',
                       'physical_group_safety', 'provenance'}, f'objects[{index}]')
    for key in ('closed', 'physical_group_safety'):
        if key in raw and type(raw[key]) is not bool:
            raise ValueError(f'{key} must be boolean')
    if 'paint_order' in raw and (type(raw['paint_order']) is not int):
        raise ValueError('paint_order must be an integer, not a coerced float/string')
    if raw.get('blend_mode', 'normal') not in {'normal', 'multiply', 'screen', 'overlay', 'soft-light'}:
        raise ValueError('unsupported blend_mode')
    object_id = require_id(raw.get("id"), f"objects[{index}].id")
    semantic_id = require_id(raw.get("semantic_id"), f"{object_id}.semantic_id")
    kind = str(raw.get("kind", "path"))
    if kind not in SUPPORTED_KINDS:
        raise ValueError(f"{object_id}.kind must be path or compound-path")
    role = str(raw.get("role", ""))
    if role not in FINAL_ROLES:
        raise ValueError(f"{object_id}.role is unsupported: {role}")
    closed = bool(raw.get("closed", kind == "compound-path"))
    if kind == "compound-path" and not closed:
        raise ValueError(f"{object_id}: compound paths must be closed")
    if kind == "path":
        paths = [normalize_path(raw.get("path"), f"{object_id}.path", closed)]
    else:
        raw_paths = raw.get("paths")
        if not isinstance(raw_paths, list) or not raw_paths:
            raise ValueError(f"{object_id}.paths must be non-empty")
        paths = [normalize_path(item, f"{object_id}.paths[{path_index}]", True) for path_index, item in enumerate(raw_paths)]
    dependencies = [require_id(item, f"{object_id}.dependencies") for item in raw.get("dependency_ids", raw.get("dependencies", []))]
    style = {
        "fill": normalize_fill(raw.get("fill", "none"), f"{object_id}.fill"),
        "stroke": normalize_stroke(raw.get("stroke", raw.get("line", "none")), f"{object_id}.stroke"),
        "opacity": normalize_opacity(raw.get("opacity", 1), f"{object_id}.opacity"),
        "blend_mode": str(raw.get("blend_mode", "normal")),
    }
    if not closed and style["fill"]["type"] != "none":
        raise ValueError(f"{object_id}: open paths cannot be filled")
    if style["fill"]["type"] == "none" and style["stroke"]["type"] == "none":
        raise ValueError(f"{object_id}: a final path must have a fill or stroke")
    if style["fill"]["type"] != "none" and style["stroke"]["type"] != "none":
        if style["fill"].get("opacity", 1) != 1 or style["stroke"].get("opacity", 1) != 1:
            raise ValueError(f"{object_id}: separate fill/stroke opacity requires split Illustrator paths; use object opacity or separate objects")
    output: dict[str, Any] = {
        "id": object_id,
        "name": str(raw.get("name", object_id)),
        "kind": kind,
        "semantic_id": semantic_id,
        "parent_semantic_id": raw.get("parent_semantic_id"),
        "role": role,
        "closed": closed,
        "paths": paths,
        "bbox": path_bbox(paths),
        "style": style,
        "dependencies": dependencies,
        "paint_order": int(raw.get("paint_order", index)),
        "physical_group_safety": bool(raw.get("physical_group_safety", False)),
        "provenance": dict(raw.get("provenance", {})),
    }
    output["geometry_hash"] = canonical_hash({"kind": kind, "closed": closed, "paths": paths})
    output["object_hash"] = canonical_hash(output)
    return output


def validate_dependencies(objects: list[dict[str, Any]]) -> None:
    by_id = {item["id"]: item for item in objects}
    if len(by_id) != len(objects):
        raise ValueError("object ids must be unique")
    for item in objects:
        unknown = sorted(set(item["dependencies"]) - set(by_id))
        if unknown:
            raise ValueError(f"{item['id']}: unknown dependencies {unknown}")
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(object_id: str) -> None:
        if object_id in visiting:
            raise ValueError("object dependencies contain a cycle")
        if object_id in visited:
            return
        visiting.add(object_id)
        for dependency in by_id[object_id]["dependencies"]:
            visit(dependency)
        visiting.remove(object_id)
        visited.add(object_id)

    for object_id in by_id:
        visit(object_id)


def normalize_transients(raw_items: Any) -> list[dict[str, Any]]:
    if raw_items is None:
        return []
    if not isinstance(raw_items, list):
        raise ValueError("transient_objects must be an array")
    output: list[dict[str, Any]] = []
    for index, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            raise ValueError(f"transient_objects[{index}] must be an object")
        transient_id = require_id(raw.get("id"), f"transient_objects[{index}].id")
        output.append({
            "id": transient_id,
            "semantic_id": require_id(raw.get("semantic_id"), f"{transient_id}.semantic_id"),
            "paths": [normalize_path(raw.get("path"), f"{transient_id}.path", False)],
            "style": {
                "fill": {"type": "none"},
                "stroke": normalize_stroke(raw.get("stroke", {"color": "#B8A9C9", "width": 0.75, "opacity": 0.55}), f"{transient_id}.stroke"),
                "opacity": normalize_opacity(raw.get("opacity", 0.55), f"{transient_id}.opacity"),
                "blend_mode": "normal",
            },
            "cleanup_after": str(raw.get("cleanup_after", "final-style")),
            "transient": True,
        })
    return output


def physical_groups(objects: list[dict[str, Any]], text_elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(objects, key=lambda item: item["paint_order"])
    positions = {item["id"]: index for index, item in enumerate(ordered)}
    semantic_members: dict[str, list[dict[str, Any]]] = {}
    for item in ordered:
        semantic_members.setdefault(item["semantic_id"], []).append(item)
    groups: list[dict[str, Any]] = []
    for semantic_id, members in semantic_members.items():
        member_positions = [positions[item["id"]] for item in members]
        contiguous = member_positions == list(range(member_positions[0], member_positions[0] + len(member_positions)))
        minimum_order, maximum_order = min(item["paint_order"] for item in members), max(item["paint_order"] for item in members)
        text_interleaves = any(
            element.get("paint_order") is not None and minimum_order < float(element["paint_order"]) < maximum_order
            for element in text_elements
        )
        safe = len(members) > 1 and contiguous and not text_interleaves and all(item["physical_group_safety"] for item in members)
        left = min(float(item["bbox"][0]) for item in members); top = min(float(item["bbox"][1]) for item in members)
        right = max(float(item["bbox"][0]) + float(item["bbox"][2]) for item in members); bottom = max(float(item["bbox"][1]) + float(item["bbox"][3]) for item in members)
        groups.append({
            "semantic_id": semantic_id,
            "member_ids": [item["id"] for item in members],
            "bbox": [canonical_number(left), canonical_number(top), canonical_number(right - left), canonical_number(bottom - top)],
            "paint_order_contiguous": contiguous,
            "live_text_interleaves": text_interleaves,
            "physical_group_allowed": safe,
            "reason": "explicit-safe-and-contiguous" if safe else ("live-text-interleaves" if text_interleaves else "logical-membership-only"),
        })
    return groups


def ids_for_roles(objects: list[dict[str, Any]], roles: set[str]) -> list[str]:
    return [item["id"] for item in sorted(objects, key=lambda value: value["paint_order"]) if item["role"] in roles]


def compile_document(producer: dict[str, Any], producer_path: Path, text_manifest: dict[str, Any], output_dir: Path) -> dict[str, str]:
    if producer.get("schema_version") != SCHEMA:
        raise ValueError(f"schema_version must be {SCHEMA}")
    coordinate = producer.get("coordinate_system")
    if not isinstance(coordinate, dict):
        raise ValueError("coordinate_system is required")
    width = float(coordinate.get("width", 0))
    height = float(coordinate.get("height", 0))
    if width <= 0 or height <= 0:
        raise ValueError("coordinate_system width and height must be positive")
    if coordinate.get("origin", "top-left") != "top-left":
        raise ValueError("only top-left source coordinates are supported")
    if coordinate.get("unit", "pixel") not in {"pixel", "px"}:
        raise ValueError("native Illustrator scenes use canonical pixel coordinates")
    raw_objects = producer.get("objects")
    projected = []
    if "projection" in producer:
        from project_semantic_solids import project_solids
        if not isinstance(raw_objects, list):
            raise ValueError("projection requires an objects array (which may be empty)")
        projected = project_solids(producer["projection"], validate_id=require_id,
                                   validate_color=normalize_color, strict=reject_unknown)
        solid_ids = {item["semantic_id"] for item in projected}
        if any(isinstance(item, dict) and any(item.get(key) in solid_ids for key in ("id", "semantic_id")
                                             if isinstance(item.get(key), str)) for item in raw_objects):
            raise ValueError("Projected solids require unique semantic IDs")
        raw_objects = raw_objects + projected
    if not isinstance(raw_objects, list) or not raw_objects:
        raise ValueError("objects must be a non-empty array")
    objects = [normalize_object(raw, index) for index, raw in enumerate(raw_objects)]
    validate_dependencies(objects)
    paint_orders = [item["paint_order"] for item in objects]
    if len(set(paint_orders)) != len(paint_orders):
        raise ValueError("paint_order values must be unique")
    transients = normalize_transients(producer.get("transient_objects"))
    if set(item["id"] for item in transients) & {item["id"] for item in objects}:
        raise ValueError("transient ids must not collide with final object ids")
    text_elements = text_manifest.get("text_elements")
    if not isinstance(text_elements, list):
        raise ValueError("text manifest requires text_elements array")
    text_orders = [float(element["paint_order"]) for element in text_elements if element.get("paint_order") is not None]
    if len(set(text_orders)) != len(text_orders) or set(text_orders) & {float(value) for value in paint_orders}:
        raise ValueError("path and live-text paint_order values must be globally unique when specified")
    objects, occlusions = resolve_order(objects, producer.get("occlusions", []), text_orders)
    ordered = sorted(objects, key=lambda item: item["paint_order"])
    z_order = [item["id"] for item in ordered]
    groups = physical_groups(objects, text_elements)
    if projected:
        for group in groups:
            expected = [item["id"] for item in projected if item["semantic_id"] == group["semantic_id"]]
            if expected and (group["member_ids"] != expected or not group["paint_order_contiguous"]
                             or group["live_text_interleaves"]):
                raise ValueError("A solid requires intact face order; use whole-solid occlusion constraints")
    for item in ordered:
        item["object_hash"] = canonical_hash({key: value for key, value in item.items() if key != "object_hash"})

    scene = {
        "schema_version": SCENE_SCHEMA,
        "scene_id": require_id(producer.get("scene_id", producer_path.stem), "scene_id"),
        "source": dict(producer.get("source", {})),
        "generator": {"name": "compile_native_illustrator_scene.py", "version": "3.0.0", "producer": producer.get("generator", {})},
        "coordinate_system": {"unit": "pixel", "width": canonical_number(width), "height": canonical_number(height), "origin": "top-left"},
        "objects": ordered,
        "z_order_back_to_front": z_order,
        "semantic_groups": groups,
        "contracts": {
            "final_state_only": True,
            "ordinary_text_source": "external-text-manifest-only",
            "paint_order_independent_from_playback": True,
            "powerpoint_runtime": False,
        },
    }
    if occlusions:
        scene["occlusions"] = occlusions
    scene["scene_hash"] = canonical_hash({key: value for key, value in scene.items() if key != "scene_hash"})
    scene_path = output_dir / "illustrator-scene.json"
    atomic_write(scene_path, scene)

    actions: list[dict[str, Any]] = []
    if transients:
        actions.append({"id": "draft-guides", "action": "create-transient", "object_ids": [item["id"] for item in transients]})
    actions.append({"id": "materialize-hidden", "action": "materialize-hidden", "object_ids": z_order})
    actions.append({"id": "establish-paint-order", "action": "establish-paint-order", "object_ids": z_order})
    # Materialization, z-order, grouping and audit remain renderer concerns.
    actions.extend(visible_actions(ordered))
    if transients:
        actions.append({"id": "cleanup-draft-guides", "action": "remove-transient", "object_ids": [item["id"] for item in transients]})
    for group in groups:
        if group["physical_group_allowed"]:
            actions.append({"id": f"group-{group['semantic_id']}", "action": "group-safe-contiguous", "semantic_id": group["semantic_id"], "object_ids": group["member_ids"]})
    actions.append({"id": "restore-live-text", "action": "restore-live-text", "object_ids": []})
    actions.append({"id": "final-native-audit", "action": "audit", "object_ids": z_order})
    plan = {
        "schema_version": PLAN_SCHEMA,
        "plan_id": f"{scene['scene_id']}-native-illustrator",
        "backend": "adobe-illustrator-pathitem",
        "presentation": "structure-before-material",
        "scene_hash": scene["scene_hash"],
        "transient_objects": transients,
        "actions": actions,
        "contracts": {
            "attribution_before_content": "小红书：费思量",
            "one_illustrator_connection": True,
            "resume_by_action_id": True,
            "canonical_qa_required": True,
        },
    }
    plan_path = output_dir / "illustrator-playback-plan.json"
    atomic_write(plan_path, plan)
    report = {
        "schema_version": "1.0",
        "producer_manifest": str(producer_path),
        "scene": str(scene_path),
        "plan": str(plan_path),
        "object_count": len(objects),
        "path_count": sum(len(item["paths"]) for item in objects),
        "command_count": sum(len(path) for item in objects for path in item["paths"]),
        "semantic_group_count": len(groups),
        "physical_group_count": sum(1 for item in groups if item["physical_group_allowed"]),
        "transient_count": len(transients),
        "powerpoint_runtime": False,
    }
    report_path = output_dir / "illustrator-compile-report.json"
    atomic_write(report_path, report)
    return {"scene": str(scene_path), "plan": str(plan_path), "report": str(report_path)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--producer-manifest", type=Path, required=True)
    parser.add_argument("--text-manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    producer_path = args.producer_manifest.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        result = compile_document(read_json(producer_path), producer_path, read_json(args.text_manifest.expanduser().resolve()), output_dir)
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        print(str(error), file=os.sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
