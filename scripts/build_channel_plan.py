#!/usr/bin/env python3
"""Build a deterministic per-semantic-object rendering route plan."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from route_mode import rgba_metrics, route


FLAT_TYPES = {"arrow", "connector", "frame", "line", "diagram", "flowchart", "chemical_structure", "molecule", "icon", "legend", "scale_bar"}
FIDELITY_TYPES = {"microscopy", "micrograph", "photo", "tissue", "watercolor", "texture", "heatmap", "density", "particle_field"}
RENDERERS = {"flat-science", "reference-fidelity", "native-illustrator", "live-text", "native-vector"}


def load_document(path: Path | None) -> dict:
    return {} if path is None else json.loads(path.resolve().read_text(encoding="utf-8-sig"))


def normalized_bbox(raw: object, width: int, height: int) -> list[int] | None:
    if not isinstance(raw, list) or len(raw) != 4:
        return None
    x, y, w, h = (int(round(float(value))) for value in raw)
    x, y = max(0, min(width, x)), max(0, min(height, y))
    w, h = max(0, min(width - x, w)), max(0, min(height - y, h))
    return [x, y, w, h] if w and h else None


def explicit_renderer(item: dict) -> str | None:
    value = item.get("renderer", item.get("render_mode"))
    if value is None:
        return None
    value = str(value)
    if value not in RENDERERS:
        raise ValueError(f"unsupported renderer {value!r} for semantic object {item.get('id')!r}")
    return value


def plan_renderer(item: dict, crop: np.ndarray, requested_mode: str, profile: dict) -> tuple[str, list[str], dict]:
    forced = explicit_renderer(item)
    if forced:
        return forced, ["semantic-manifest-explicit"], rgba_metrics(crop)
    if requested_mode != "auto":
        return requested_mode, ["explicit-global-mode"], rgba_metrics(crop)
    item_type = str(item.get("type", "")).casefold()
    metrics = rgba_metrics(crop)
    if item_type in FLAT_TYPES:
        return "flat-science", [f"semantic-type:{item_type}"], metrics
    if item_type in FIDELITY_TYPES:
        return "reference-fidelity", [f"semantic-type:{item_type}"], metrics
    selected, reasons, _ = route(metrics, "auto", profile)
    return selected, reasons, metrics


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path, required=True); parser.add_argument("--mode-report", type=Path, required=True)
    parser.add_argument("--text-manifest", type=Path, required=True); parser.add_argument("--semantic-manifest", type=Path)
    parser.add_argument("--profile", type=Path, default=Path(__file__).resolve().parent.parent / "profiles" / "routing.json")
    parser.add_argument("--output", type=Path, required=True); args = parser.parse_args()
    with Image.open(args.image.resolve()) as image:
        rgba = np.asarray(image.convert("RGBA"), dtype=np.uint8)
    height, width = rgba.shape[:2]
    mode_report, text_manifest = load_document(args.mode_report), load_document(args.text_manifest)
    semantic_manifest, profile = load_document(args.semantic_manifest), load_document(args.profile)["auto"]
    requested_mode, global_mode = str(mode_report["requested_mode"]), str(mode_report["selected_mode"])
    channels: list[dict] = []
    for index, item in enumerate(semantic_manifest.get("objects", [])):
        bbox = normalized_bbox(item.get("bbox"), width, height)
        if bbox is None or str(item.get("type", "")).casefold() == "panel":
            continue
        x, y, w, h = bbox
        renderer, reasons, metrics = plan_renderer(item, rgba[y:y + h, x:x + w], requested_mode, profile)
        channels.append({"id": str(item.get("id", f"object-{index + 1}")), "type": str(item.get("type", "unknown")),
                         "bbox": bbox, "renderer": renderer, "reasons": reasons, "metrics": metrics,
                         "paint_order": item.get("paint_order"), "mask_ref": item.get("mask_ref")})
    if not channels:
        channels.append({"id": "whole-figure", "type": "figure", "bbox": [0, 0, width, height], "renderer": global_mode,
                         "reasons": ["whole-figure-fallback"], "metrics": mode_report.get("metrics", {}), "paint_order": 0, "mask_ref": None})
    text_count = len(text_manifest.get("text_elements", []))
    if text_count:
        channels.append({"id": "editable-text", "type": "text", "bbox": [0, 0, width, height], "renderer": "live-text",
                         "reasons": ["text-contract"], "text_element_count": text_count, "paint_order": None, "mask_ref": None})
    body_renderers = sorted({channel["renderer"] for channel in channels if channel["renderer"] in {"flat-science", "reference-fidelity", "native-illustrator", "native-vector"}})
    normalized_body = {"native-illustrator" if renderer == "native-vector" else renderer for renderer in body_renderers}
    mixed = len(normalized_body) > 1
    recommended = next(iter(normalized_body)) if len(normalized_body) == 1 else global_mode
    document = {"schema_version": "1.0", "canvas": {"width": width, "height": height, "coordinate_space": "pixel"},
                "requested_mode": requested_mode, "global_mode": global_mode, "recommended_execution_mode": recommended,
                "mixed_routing_detected": mixed, "mixed_execution_enabled": False,
                "fallback_policy": "reference-fidelity-global" if mixed else "single-renderer", "channels": channels}
    args.output.resolve().parent.mkdir(parents=True, exist_ok=True)
    args.output.resolve().write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(document, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
