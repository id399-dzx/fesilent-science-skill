#!/usr/bin/env python3
"""Rank semantic regions and propose bounded, reviewable translation corrections."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def load_rgba(path: Path) -> np.ndarray:
    with Image.open(path.resolve()) as image:
        return np.asarray(image.convert("RGBA"), dtype=np.uint8)


def load_json(path: Path) -> dict:
    return json.loads(path.resolve().read_text(encoding="utf-8-sig"))


def bbox(item: dict, width: int, height: int) -> tuple[int, int, int, int] | None:
    raw = item.get("bbox")
    if not isinstance(raw, list) or len(raw) != 4:
        return None
    x, y, w, h = (int(round(float(value))) for value in raw)
    x, y = max(0, x), max(0, y); w, h = min(width - x, w), min(height - y, h)
    return (x, y, w, h) if w >= 8 and h >= 8 else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True); parser.add_argument("--render", type=Path, required=True)
    parser.add_argument("--regions", type=Path, required=True); parser.add_argument("--qa-report", type=Path)
    parser.add_argument("--output", type=Path, required=True); parser.add_argument("--max-shift", type=int, default=12)
    parser.add_argument("--min-improvement", type=float, default=0.08); args = parser.parse_args()
    reference, render = load_rgba(args.reference), load_rgba(args.render)
    if reference.shape != render.shape:
        raise ValueError("reference and render dimensions differ")
    height, width = reference.shape[:2]
    reference_gray = cv2.cvtColor(reference[:, :, :3], cv2.COLOR_RGB2GRAY)
    render_gray = cv2.cvtColor(render[:, :, :3], cv2.COLOR_RGB2GRAY)
    reference_edges = cv2.Canny(reference_gray, 70, 150)
    render_edges = cv2.Canny(render_gray, 70, 150)
    region_doc = load_json(args.regions)
    qa_doc = load_json(args.qa_report) if args.qa_report else {}
    qa_by_id = {str(item.get("id")): item for item in qa_doc.get("regions", [])}
    objects = region_doc.get("objects", region_doc.get("regions", []))
    candidates: list[dict] = []
    for item in objects:
        region_id = str(item.get("id", ""))
        if not region_id or str(item.get("type", "")).casefold() == "panel":
            continue
        box = bbox(item, width, height)
        if box is None:
            continue
        x, y, w, h = box
        template = render_edges[y:y + h, x:x + w]
        edge_pixels = int(np.count_nonzero(template))
        if edge_pixels < 12:
            continue
        sx0, sy0 = max(0, x - args.max_shift), max(0, y - args.max_shift)
        sx1, sy1 = min(width, x + w + args.max_shift), min(height, y + h + args.max_shift)
        search = reference_edges[sy0:sy1, sx0:sx1]
        scores = cv2.matchTemplate(search, template, cv2.TM_CCOEFF_NORMED)
        _, best, _, location = cv2.minMaxLoc(scores)
        expected_x, expected_y = x - sx0, y - sy0
        baseline = float(scores[min(expected_y, scores.shape[0] - 1), min(expected_x, scores.shape[1] - 1)])
        dx, dy = int(location[0] - expected_x), int(location[1] - expected_y)
        improvement = float(best - baseline)
        reference_mean = np.mean(reference[y:y + h, x:x + w, :3], axis=(0, 1))
        render_mean = np.mean(render[y:y + h, x:x + w, :3], axis=(0, 1))
        qa_region = qa_by_id.get(region_id, {})
        candidate = {"semantic_object_id": region_id, "bbox": [x, y, w, h], "edge_pixels": edge_pixels,
                     "baseline_alignment": baseline, "best_alignment": float(best), "alignment_improvement": improvement,
                     "suggested_translation": {"dx": dx, "dy": dy},
                     "mean_rgb_delta_reference_minus_render": [float(value) for value in reference_mean - render_mean],
                     "regional_metrics": qa_region.get("metrics", qa_region)}
        candidate["safe_move_candidate"] = bool((dx or dy) and improvement >= args.min_improvement and best >= 0.35)
        candidates.append(candidate)
    candidates.sort(key=lambda item: (not item["safe_move_candidate"], -item["alignment_improvement"], item["semantic_object_id"]))
    output = {"schema_version": "1.0", "automatic_application_allowed": False,
              "policy": {"max_shift_pixels": args.max_shift, "minimum_improvement": args.min_improvement,
                         "stop_after_non_improving_cycles": 2, "requires_rerender_and_qa_after_each_move": True},
              "candidate_count": len(candidates), "safe_move_candidate_count": sum(int(item["safe_move_candidate"]) for item in candidates),
              "candidates": candidates}
    args.output.resolve().parent.mkdir(parents=True, exist_ok=True)
    args.output.resolve().write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(output, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
