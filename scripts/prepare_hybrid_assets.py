#!/usr/bin/env python3
"""Prepare exact, mutually exclusive fidelity-base and flat-overlay assets."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image


def load_json(path: Path) -> dict:
    return json.loads(path.resolve().read_text(encoding="utf-8-sig"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_png(path: Path, rgba: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba, mode="RGBA").save(path, format="PNG", optimize=False)


def safe_component_name(value: str) -> str:
    result = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._")
    return result[:80] or "component"


def object_mask(item: dict, root: Path, width: int, height: int) -> tuple[np.ndarray, str]:
    mask_ref = item.get("mask_ref")
    if mask_ref:
        relative = Path(str(mask_ref))
        if relative.is_absolute():
            raise ValueError(f"mask_ref must be relative to the semantic manifest for {item['id']}")
        mask_path = (root / relative).resolve()
        try:
            mask_path.relative_to(root.resolve())
        except ValueError as error:
            raise ValueError(f"mask_ref escapes the semantic manifest directory for {item['id']}") from error
        with Image.open(mask_path) as image:
            if image.size != (width, height):
                raise ValueError(f"mask dimensions differ from canonical canvas for {item['id']}")
            mask = np.asarray(image.convert("L"), dtype=np.uint8) >= 128
        return mask, str(mask_path)
    if item.get("mask_policy") != "bbox":
        raise ValueError(f"hybrid object {item['id']} needs mask_ref or explicit mask_policy=bbox")
    raw = item.get("bbox")
    if not isinstance(raw, list) or len(raw) != 4:
        raise ValueError(f"hybrid object {item['id']} needs bbox [x,y,width,height]")
    x, y, box_width, box_height = (int(round(float(value))) for value in raw)
    if x < 0 or y < 0 or box_width <= 0 or box_height <= 0 or x + box_width > width or y + box_height > height:
        raise ValueError(f"bbox is outside the canonical canvas for {item['id']}")
    mask = np.zeros((height, width), dtype=bool)
    mask[y:y + box_height, x:x + box_width] = True
    return mask, "bbox"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cleaned-image", type=Path, required=True)
    parser.add_argument("--channel-plan", type=Path, required=True)
    parser.add_argument("--semantic-manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    output = args.output_dir.resolve(); output.mkdir(parents=True, exist_ok=True)
    plan, semantic = load_json(args.channel_plan), load_json(args.semantic_manifest)
    with Image.open(args.cleaned_image.resolve()) as image:
        rgba = np.asarray(image.convert("RGBA"), dtype=np.uint8)
    height, width = rgba.shape[:2]
    if [width, height] != [int(plan["canvas"]["width"]), int(plan["canvas"]["height"])]:
        raise ValueError("channel plan canvas differs from cleaned image")
    if not plan.get("mixed_routing_detected"):
        raise ValueError("hybrid assets require a mixed channel plan")

    objects = {str(item["id"]): item for item in semantic.get("objects", []) if isinstance(item, dict) and item.get("id")}
    body = [channel for channel in plan.get("channels", []) if channel.get("renderer") in {"flat-science", "native-vector", "reference-fidelity"}]
    flat = [channel for channel in body if channel["renderer"] in {"flat-science", "native-vector"}]
    fidelity = [channel for channel in body if channel["renderer"] == "reference-fidelity"]
    if not flat or not fidelity:
        raise ValueError("hybrid execution requires both flat and fidelity body channels")
    for channel in body:
        item = objects.get(str(channel["id"]))
        if item is None or str(item.get("renderer", item.get("render_mode", ""))) != channel["renderer"]:
            raise ValueError(f"hybrid renderer must be explicit in the semantic manifest for {channel['id']}")
        if not isinstance(channel.get("paint_order"), (int, float)):
            raise ValueError(f"hybrid object {channel['id']} needs numeric paint_order")
    if min(float(item["paint_order"]) for item in flat) <= max(float(item["paint_order"]) for item in fidelity):
        raise ValueError("hybrid overlay is unsafe: every flat/native object must paint after every fidelity object")

    union = np.zeros((height, width), dtype=bool)
    mask_records: list[dict] = []
    components_dir = output / "flat-components"; components_dir.mkdir(parents=True, exist_ok=True)
    for channel in sorted(flat, key=lambda item: (float(item["paint_order"]), str(item["id"]))):
        item = objects[str(channel["id"])]
        mask, source = object_mask(item, args.semantic_manifest.resolve().parent, width, height)
        if not np.any(mask):
            raise ValueError(f"hybrid mask is empty for {channel['id']}")
        overlap = int(np.count_nonzero(union & mask))
        if overlap:
            raise ValueError(f"hybrid flat masks overlap for {channel['id']}: {overlap} pixels")
        union |= mask
        component = np.zeros_like(rgba); component[mask] = rgba[mask]
        component_path = components_dir / f"{len(mask_records) + 1:03d}-{safe_component_name(str(channel['id']))}.png"
        write_png(component_path, component)
        mask_records.append({"id": channel["id"], "paint_order": channel["paint_order"], "mask_source": source,
                             "pixel_count": int(np.count_nonzero(mask)), "overlap_with_earlier_pixels": overlap,
                             "component_png": str(component_path), "component_sha256": sha256(component_path)})

    fidelity_rgba = rgba.copy(); fidelity_rgba[union] = 0
    flat_rgba = np.zeros_like(rgba); flat_rgba[union] = rgba[union]
    recombined = fidelity_rgba.copy(); recombined[union] = flat_rgba[union]
    if not np.array_equal(recombined, rgba):
        raise ValueError("exclusive hybrid recomposition changed canonical RGBA pixels")
    fidelity_path, flat_path, preview_path = output / "fidelity-base.png", output / "flat-overlay.png", output / "recombined-preview.png"
    write_png(fidelity_path, fidelity_rgba); write_png(flat_path, flat_rgba); write_png(preview_path, recombined)

    keep_ids = {str(channel["id"]) for channel in fidelity}
    fidelity_objects = [item for item in semantic.get("objects", []) if str(item.get("id")) in keep_ids or str(item.get("type", "")).casefold() == "panel"]
    allowed_ids = {str(item.get("id")) for item in fidelity_objects}
    fidelity_manifest = dict(semantic)
    fidelity_manifest["objects"] = fidelity_objects
    fidelity_manifest["relations"] = [relation for relation in semantic.get("relations", [])
                                      if str(relation.get("source_id")) in allowed_ids and str(relation.get("target_id")) in allowed_ids]
    fidelity_manifest_path = output / "fidelity-semantic-manifest.json"
    fidelity_manifest_path.write_text(json.dumps(fidelity_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    empty_text_path = output / "empty-text-manifest.json"
    empty_text_path.write_text(json.dumps({"schema_version": "2.0", "text_elements": []}, indent=2) + "\n", encoding="utf-8")
    report = {"schema_version": "1.0", "status": "PASS", "execution_mode": "hybrid-overlay",
              "canvas": {"width": width, "height": height}, "overlay_pixel_count": int(np.count_nonzero(union)),
              "overlay_fraction": float(np.mean(union)), "recomposition_exact": True, "paint_order_safe": True,
              "fidelity_base": str(fidelity_path), "flat_overlay": str(flat_path), "recombined_preview": str(preview_path),
              "fidelity_semantic_manifest": str(fidelity_manifest_path), "empty_text_manifest": str(empty_text_path),
              "sha256": {"fidelity_base": sha256(fidelity_path), "flat_overlay": sha256(flat_path), "recombined_preview": sha256(preview_path)},
              "flat_components": mask_records}
    report_path = output / "hybrid-assets-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
