#!/usr/bin/env python3
"""Measure whether a semantic hide/move edit changes only its declared region."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def load_rgb(path: Path) -> np.ndarray:
    with Image.open(path.resolve()) as image:
        return np.asarray(image.convert("RGB"), dtype=np.int16)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--edited", type=Path, required=True)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--semantic-object-id", required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--pixel-tolerance", type=int, default=3)
    parser.add_argument("--collateral-max", type=float, default=0.02)
    args = parser.parse_args()
    baseline = load_rgb(args.baseline)
    edited = load_rgb(args.edited)
    scene = json.loads(args.scene.resolve().read_text(encoding="utf-8-sig"))
    manifest_root = Path(scene["semantic_manifest"]).resolve().parent if scene.get("semantic_manifest") else args.scene.resolve().parent
    objects = {item["id"]: item for item in scene.get("objects") or []}
    target = objects.get(args.semantic_object_id)
    dimensions_equal = baseline.shape == edited.shape
    if target is None:
        raise ValueError(f"Unknown semantic object: {args.semantic_object_id}")
    changed = np.zeros(baseline.shape[:2], dtype=bool)
    if dimensions_equal:
        changed = np.max(np.abs(baseline - edited), axis=2) > args.pixel_tolerance
    expected = np.zeros(baseline.shape[:2], dtype=np.uint8)
    bbox = target.get("bbox") or [0, 0, 0, 0]
    x, y, width, height = (int(round(float(value))) for value in bbox)
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(expected.shape[1], x + width), min(expected.shape[0], y + height)
    expected[y0:y1, x0:x1] = 255
    mask_ref = target.get("mask_ref")
    if mask_ref:
        mask_path = (manifest_root / str(mask_ref)).resolve()
        mask = cv2.imdecode(np.fromfile(mask_path, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        if mask is None or mask.shape != expected.shape:
            raise ValueError(f"Semantic mask is missing or has wrong dimensions: {mask_path}")
        expected = mask
    changed_count = int(np.count_nonzero(changed))
    inside = int(np.count_nonzero(changed & (expected > 0)))
    outside = changed_count - inside
    collateral = outside / max(1, changed_count)
    checks = {
        "dimensions_equal": dimensions_equal,
        "observable_effect": changed_count > 0,
        "collateral_change_ratio": collateral <= args.collateral_max,
    }
    report = {
        "schema_version": "1.0",
        "semantic_object_id": args.semantic_object_id,
        "baseline": str(args.baseline.resolve()),
        "edited": str(args.edited.resolve()),
        "region_source": "mask" if mask_ref else "bbox",
        "bbox": bbox,
        "changed_pixels": changed_count,
        "inside_changed_pixels": inside,
        "outside_changed_pixels": outside,
        "inside_change_fraction": inside / max(1, changed_count),
        "collateral_change_ratio": collateral,
        "checks": checks,
        "status": "PASS" if all(checks.values()) else "FAIL",
    }
    args.report.resolve().parent.mkdir(parents=True, exist_ok=True)
    args.report.resolve().write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
