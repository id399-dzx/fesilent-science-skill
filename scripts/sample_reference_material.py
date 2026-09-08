#!/usr/bin/env python3
"""Fit local, source-bound appearance gradients to reviewed semantic regions.

Not segmentation, inverse rendering, alpha recovery, or an Astute API wrapper.
Only replaces declared opaque normal fills; all geometry/order is preserved.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from compile_native_illustrator_scene import atomic_write, read_json, canonical_hash, normalize_fill


def points(value, count=None):
    p = np.asarray(value, dtype=float)
    if p.ndim != 2 or p.shape[1] != 2 or not np.isfinite(p).all():
        raise ValueError("points must be finite [x,y] pairs")
    if (count is not None and len(p) != count) or (count is None and len(p) < 3):
        raise ValueError("invalid point count")
    return p


def region_mask(polygon, width, height):
    p = points(polygon)
    if (p < 0).any() or (p[:, 0] > width).any() or (p[:, 1] > height).any():
        raise ValueError("region polygon is outside the canonical canvas")
    # Reject self-crossing/degenerate polygons: these are reviewed regions, not
    # arbitrary contours to repair silently. Convexity is not required.
    def orient(a, b, c):
        u, v = b-a, c-a
        return float(u[0]*v[1]-u[1]*v[0])
    for i in range(len(p)):
        for j in range(i+1, len(p)):
            if j == i+1 or (i == 0 and j == len(p)-1):
                continue
            a, b, c, d = p[i], p[(i+1) % len(p)], p[j], p[(j+1) % len(p)]
            if orient(a,b,c)*orient(a,b,d) <= 0 and orient(c,d,a)*orient(c,d,b) <= 0:
                # Bounding boxes must also meet (collinear separated edges).
                if np.all(np.maximum(np.minimum(a,b), np.minimum(c,d)) <= np.minimum(np.maximum(a,b), np.maximum(c,d))):
                    raise ValueError("region polygon self-intersects")
    if abs(cv2.contourArea(p.astype(np.float32))) < 1:
        raise ValueError("region polygon has no usable area")
    mask = np.zeros((height, width), np.uint8)
    cv2.fillPoly(mask, [np.rint(p).astype(np.int32)], 1)
    return mask.astype(bool)


def fit_gradient(rgba, mask, axis, max_stops=12, tolerance=3.0, bins=64):
    axis = points(axis, 2)
    h, w = rgba.shape[:2]
    if (axis < 0).any() or (axis[:, 0] > w).any() or (axis[:, 1] > h).any():
        raise ValueError("gradient sampling axis outside canonical canvas")
    if not 2 <= max_stops <= 32 or not 8 <= bins <= 512 or not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("invalid fitting budget/tolerance")
    vec = axis[1] - axis[0]
    length2 = float(vec @ vec)
    if length2 < 0.01:
        raise ValueError("degenerate sampling axis")
    yy, xx = np.nonzero(mask)
    if len(xx) < max(32, bins):
        raise ValueError("insufficient unmasked region pixels")
    if np.any(rgba[yy, xx, 3] != 255):
        raise ValueError("nonopaque source region: alpha recovery is not supported")
    # Pixel centers and an explicitly declared straight axis. Do not infer a
    # physically meaningful material from composited JPEG colors.
    t_raw = ((xx+.5-axis[0,0])*vec[0] + (yy+.5-axis[0,1])*vec[1])/length2
    if t_raw.min() > .05 or t_raw.max() < .95:
        raise ValueError("sampling region does not cover both ends of the gradient axis")
    t = np.clip(t_raw, 0, 1)
    colors = rgba[yy, xx, :3].astype(float)
    bin_ids = np.minimum((t*bins).astype(int), bins-1)
    positions, means = [], []
    for i in range(bins):
        selected = bin_ids == i
        if selected.any():
            positions.append(float(t[selected].mean()))
            means.append(colors[selected].mean(axis=0))
    if len(positions) < bins*.75:
        raise ValueError("sampling coverage has large gaps; split/review the material region")
    positions = np.asarray(positions)
    means = np.asarray(means)
    positions = np.r_[0., positions, 1.]
    means = np.vstack([means[0], means, means[-1]])
    chosen = [0, len(positions)-1]
    while True:
        approximation = np.column_stack([np.interp(positions, positions[chosen], means[chosen,c]) for c in range(3)])
        error = np.max(np.abs(means-approximation), axis=1)
        worst = int(error.argmax())
        if error[worst] <= tolerance or len(chosen) >= max_stops:
            break
        chosen = sorted(chosen+[worst])
    stop_rgb = np.rint(means[chosen]).clip(0,255).astype(int)
    stops = [{"offset": float(positions[i]), "color": "#"+"".join(f"{c:02X}" for c in rgb), "opacity": 1}
             for i, rgb in zip(chosen, stop_rgb)]
    prediction = np.column_stack([np.interp(t, positions[chosen], stop_rgb[:,c]) for c in range(3)])
    residual = colors-prediction
    lab_a = cv2.cvtColor((colors.astype(np.float32)/255).reshape(1,-1,3), cv2.COLOR_RGB2LAB)
    lab_b = cv2.cvtColor((prediction.astype(np.float32)/255).reshape(1,-1,3), cv2.COLOR_RGB2LAB)
    delta = np.linalg.norm(lab_a-lab_b, axis=2)
    report = {"evaluated_pixels": int(len(xx)), "stops": len(stops),
              "profile_max_channel_error": float(error.max()),
              "profile_budget_status": "PASS" if error.max() <= tolerance else "BUDGET_EXCEEDED",
              "region_rgb_rmse": float(np.sqrt(np.mean(residual**2))),
              "region_delta_e76_mean": float(delta.mean()),
              "unrepresented_detail_rgb_std": [float(x) for x in residual.std(axis=0)],
              "reference_fidelity_status": "NOT_CALIBRATED"}
    return normalize_fill({"type":"linear-gradient", "start":axis[0].tolist(), "end":axis[1].tolist(), "stops":stops}, "material"), report


def apply_plan(canonical_path, canvas_path, text_mask_path, producer, plan):
    canvas = read_json(canvas_path)
    with Image.open(canonical_path) as im:
        rgba = np.asarray(im.convert("RGBA"))
    h, w = rgba.shape[:2]
    pixel_hash = hashlib.sha256(rgba.tobytes()).hexdigest()
    if (w,h) != (canvas["width"],canvas["height"]) or pixel_hash != canvas["canonical_pixel_sha256"]:
        raise ValueError("canonical image identity mismatch")
    if plan.get("schema_version") != "reference-material-plan-1.0" or plan.get("review_status") != "reviewed":
        raise ValueError("a reviewed reference-material-plan-1.0 is required")
    if plan.get("canonical_pixel_sha256") != pixel_hash:
        raise ValueError("material plan belongs to a different source")
    if plan.get("color_interpretation") != "canonical-rgb-as-srgb":
        raise ValueError("explicit canonical-rgb-as-srgb interpretation is required")
    # Current canonical decoder stores ICC metadata but does not transform RGB.
    # Refuse embedded profiles until the shared canonical contract supports a
    # color-managed conversion; never silently reinterpret arbitrary ICC RGB.
    if canvas.get("icc_profile_present"):
        raise ValueError("embedded ICC requires color-managed canonical preparation before material fitting")
    if producer.get("coordinate_system",{}).get("width") != w or producer.get("coordinate_system",{}).get("height") != h:
        raise ValueError("producer canvas mismatch")
    if producer.get("source",{}).get("sha256") not in (canvas.get("source_sha256"), canvas.get("canonical_png_sha256")):
        raise ValueError("producer must be bound to this source SHA-256")
    with Image.open(text_mask_path) as im:
        if im.size != (w,h):
            raise ValueError("text mask dimensions mismatch")
        excluded = np.asarray(im.convert("L")) > 0
    if hashlib.sha256(Path(text_mask_path).read_bytes()).hexdigest() != canvas.get("text_mask_sha256"):
        raise ValueError("text mask identity mismatch")
    result = copy.deepcopy(producer)
    objects = {obj["id"]:obj for obj in result["objects"]}
    if len(objects) != len(result["objects"]):
        raise ValueError("duplicate producer object IDs")
    reports, seen = [], set()
    bindings = plan.get("bindings", [])
    if not bindings:
        raise ValueError("material plan has no bindings")
    for binding in bindings:
        oid = binding["object_id"]
        if oid in seen or oid not in objects:
            raise ValueError("missing or duplicate material object: "+oid)
        seen.add(oid)
        obj = objects[oid]
        old_fill = normalize_fill(obj.get("fill"), oid)
        if (not obj.get("closed") or obj.get("opacity",1) != 1 or obj.get("blend_mode","normal") != "normal"
                or old_fill.get("opacity",1) != 1 or any(s.get("opacity",1) != 1 for s in old_fill.get("stops",[]))):
            raise ValueError("composited RGB fitting requires an opaque normal closed object: "+oid)
        mask = region_mask(binding["region_polygon"],w,h)
        count = int(mask.sum())
        mask &= ~excluded
        if mask.sum() < count*.9:
            raise ValueError("text exclusion removes over 10% of region; review/split it")
        fill, report = fit_gradient(rgba,mask,binding["axis"],int(binding.get("max_stops",12)),float(binding.get("tolerance_rgb",3)),int(binding.get("bins",64)))
        if report["profile_budget_status"] != "PASS":
            raise ValueError("gradient stop budget exceeded for "+oid+"; split/review region, do not claim fidelity")
        obj["fill"] = fill
        obj.setdefault("provenance",{})["material"] = {"method":"local-region-projected-gradient", "canonical_pixel_sha256":pixel_hash,
            "plan_hash":canonical_hash(plan), "scope":"same-background-composited-appearance", "alpha_recovered":False}
        report.update(object_id=oid, region_polygon=binding["region_polygon"], excluded_text_pixels=count-int(mask.sum()))
        reports.append(report)
    return result, {"schema_version":"material-fit-report-1.0", "engine":"local-projected-gradient", "plugin_used":False,
        "plan_hash":canonical_hash(plan), "canonical_pixel_sha256":pixel_hash, "producer_before_hash":canonical_hash(producer),
        "producer_after_hash":canonical_hash(result), "geometry_and_order_unchanged":True, "regions":reports,
        "reference_fidelity_status":"NOT_CALIBRATED", "requires_illustrator_render_qa":True}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("canonical","canvas","text-mask","producer-manifest","plan","output-dir"):
        ap.add_argument("--"+name, required=True, type=Path)
    args = ap.parse_args()
    try:
        result, report = apply_plan(args.canonical,args.canvas,args.text_mask,read_json(args.producer_manifest),read_json(args.plan))
        atomic_write(args.output_dir/"producer-materials.json",result)
        atomic_write(args.output_dir/"material-fit-report.json",report)
        print(json.dumps({"ok":True,"output_dir":str(args.output_dir),"reference_fidelity_status":"NOT_CALIBRATED"}))
        return 0
    except (ValueError,KeyError,TypeError,OSError) as error:
        ap.exit(2,str(error)+"\n")


if __name__ == "__main__":
    main()
