#!/usr/bin/env python3
"""Compare a canonical reference with an Illustrator QA render."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def load_rgba(path: Path) -> np.ndarray:
    with Image.open(path) as image:
        return np.asarray(image.convert("RGBA"), dtype=np.uint8)


def ssim_channel(a_gray: np.ndarray, b_gray: np.ndarray, mask: np.ndarray | None = None) -> float:
    a_gray = a_gray.astype(np.float64)
    b_gray = b_gray.astype(np.float64)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu_a = cv2.GaussianBlur(a_gray, (11, 11), 1.5)
    mu_b = cv2.GaussianBlur(b_gray, (11, 11), 1.5)
    sigma_a = cv2.GaussianBlur(a_gray * a_gray, (11, 11), 1.5) - mu_a * mu_a
    sigma_b = cv2.GaussianBlur(b_gray * b_gray, (11, 11), 1.5) - mu_b * mu_b
    sigma_ab = cv2.GaussianBlur(a_gray * b_gray, (11, 11), 1.5) - mu_a * mu_b
    score = ((2 * mu_a * mu_b + c1) * (2 * sigma_ab + c2)) / ((mu_a * mu_a + mu_b * mu_b + c1) * (sigma_a + sigma_b + c2))
    values = score[mask] if mask is not None else score.reshape(-1)
    return float(np.mean(values)) if values.size else 1.0


def ssim_gray(a: np.ndarray, b: np.ndarray, mask: np.ndarray | None = None) -> float:
    return ssim_channel(cv2.cvtColor(a[:, :, :3], cv2.COLOR_RGB2GRAY), cv2.cvtColor(b[:, :, :3], cv2.COLOR_RGB2GRAY), mask)


def ssim_rgb(a: np.ndarray, b: np.ndarray, mask: np.ndarray | None = None) -> float:
    return float(np.mean([ssim_channel(a[:, :, channel], b[:, :, channel], mask) for channel in range(3)]))


def edge_metrics(reference: np.ndarray, candidate: np.ndarray, mask: np.ndarray | None = None) -> tuple[float, float, float]:
    ref = cv2.Canny(cv2.cvtColor(reference[:, :, :3], cv2.COLOR_RGB2GRAY), 80, 160)
    got = cv2.Canny(cv2.cvtColor(candidate[:, :, :3], cv2.COLOR_RGB2GRAY), 80, 160)
    if mask is not None:
        ref = np.where(mask, ref, 0).astype(np.uint8)
        got = np.where(mask, got, 0).astype(np.uint8)
    ref_count = int(np.count_nonzero(ref))
    got_count = int(np.count_nonzero(got))
    kernel = np.ones((3, 3), np.uint8)
    recall = 1.0 if ref_count == 0 and got_count == 0 else (0.0 if ref_count == 0 else float(np.count_nonzero((ref > 0) & (cv2.dilate(got, kernel, iterations=1) > 0)) / ref_count))
    precision = 1.0 if got_count == 0 and ref_count == 0 else (0.0 if got_count == 0 else float(np.count_nonzero((got > 0) & (cv2.dilate(ref, kernel, iterations=1) > 0)) / got_count))
    f1 = 0.0 if precision + recall == 0 else 2.0 * precision * recall / (precision + recall)
    return recall, precision, f1


def delta_e76(reference: np.ndarray, candidate: np.ndarray, mask: np.ndarray | None = None) -> tuple[float, float]:
    ref_lab = cv2.cvtColor(reference[:, :, :3], cv2.COLOR_RGB2LAB).astype(np.float32)
    got_lab = cv2.cvtColor(candidate[:, :, :3], cv2.COLOR_RGB2LAB).astype(np.float32)
    delta = np.linalg.norm(ref_lab - got_lab, axis=2)
    values = delta[mask] if mask is not None else delta.reshape(-1)
    return (float(np.mean(values)), float(np.percentile(values, 95))) if values.size else (0.0, 0.0)


def delta_e2000(reference: np.ndarray, candidate: np.ndarray, mask: np.ndarray | None = None) -> tuple[float, float]:
    """Return mean and p95 CIEDE2000 using OpenCV's D65 Lab conversion."""
    ref_bgr = cv2.cvtColor(reference[:, :, :3], cv2.COLOR_RGB2BGR).astype(np.float32) / 255.0
    got_bgr = cv2.cvtColor(candidate[:, :, :3], cv2.COLOR_RGB2BGR).astype(np.float32) / 255.0
    lab1 = cv2.cvtColor(ref_bgr, cv2.COLOR_BGR2LAB).astype(np.float64)
    lab2 = cv2.cvtColor(got_bgr, cv2.COLOR_BGR2LAB).astype(np.float64)
    l1, a1, b1 = np.moveaxis(lab1, -1, 0)
    l2, a2, b2 = np.moveaxis(lab2, -1, 0)

    c1 = np.hypot(a1, b1)
    c2 = np.hypot(a2, b2)
    c_bar = (c1 + c2) / 2.0
    c_bar7 = c_bar**7
    g = 0.5 * (1.0 - np.sqrt(c_bar7 / (c_bar7 + 25.0**7)))
    a1p = (1.0 + g) * a1
    a2p = (1.0 + g) * a2
    c1p = np.hypot(a1p, b1)
    c2p = np.hypot(a2p, b2)
    h1p = np.mod(np.degrees(np.arctan2(b1, a1p)), 360.0)
    h2p = np.mod(np.degrees(np.arctan2(b2, a2p)), 360.0)

    delta_lp = l2 - l1
    delta_cp = c2p - c1p
    hue_delta = h2p - h1p
    hue_delta = np.where(hue_delta > 180.0, hue_delta - 360.0, hue_delta)
    hue_delta = np.where(hue_delta < -180.0, hue_delta + 360.0, hue_delta)
    hue_delta = np.where((c1p * c2p) == 0.0, 0.0, hue_delta)
    delta_hp = 2.0 * np.sqrt(c1p * c2p) * np.sin(np.radians(hue_delta / 2.0))

    l_bar = (l1 + l2) / 2.0
    c_bar_p = (c1p + c2p) / 2.0
    hue_sum = h1p + h2p
    h_bar = np.where(np.abs(h1p - h2p) <= 180.0, hue_sum / 2.0, (hue_sum + 360.0) / 2.0)
    h_bar = np.where((np.abs(h1p - h2p) > 180.0) & (hue_sum >= 360.0), (hue_sum - 360.0) / 2.0, h_bar)
    h_bar = np.where((c1p * c2p) == 0.0, hue_sum, h_bar)

    t = (
        1.0
        - 0.17 * np.cos(np.radians(h_bar - 30.0))
        + 0.24 * np.cos(np.radians(2.0 * h_bar))
        + 0.32 * np.cos(np.radians(3.0 * h_bar + 6.0))
        - 0.20 * np.cos(np.radians(4.0 * h_bar - 63.0))
    )
    delta_theta = 30.0 * np.exp(-((h_bar - 275.0) / 25.0) ** 2)
    r_c = 2.0 * np.sqrt(c_bar_p**7 / (c_bar_p**7 + 25.0**7))
    s_l = 1.0 + (0.015 * (l_bar - 50.0) ** 2) / np.sqrt(20.0 + (l_bar - 50.0) ** 2)
    s_c = 1.0 + 0.045 * c_bar_p
    s_h = 1.0 + 0.015 * c_bar_p * t
    r_t = -np.sin(np.radians(2.0 * delta_theta)) * r_c
    de = np.sqrt(
        (delta_lp / s_l) ** 2
        + (delta_cp / s_c) ** 2
        + (delta_hp / s_h) ** 2
        + r_t * (delta_cp / s_c) * (delta_hp / s_h)
    )
    values = de[mask] if mask is not None else de.reshape(-1)
    return (float(np.mean(values)), float(np.percentile(values, 95))) if values.size else (0.0, 0.0)


def measure(reference: np.ndarray, rendered: np.ndarray, mask: np.ndarray | None = None) -> dict:
    mean_delta, p95_delta = delta_e76(reference, rendered, mask)
    mean_delta_2000, p95_delta_2000 = delta_e2000(reference, rendered, mask)
    recall, precision, f1 = edge_metrics(reference, rendered, mask)
    return {
        "ssim": ssim_gray(reference, rendered, mask),
        "ssim_rgb": ssim_rgb(reference, rendered, mask),
        "edge_recall": recall,
        "edge_precision": precision,
        "edge_f1": f1,
        "delta_e76_mean": mean_delta,
        "delta_e76_p95": p95_delta,
        "delta_e2000_mean": mean_delta_2000,
        "delta_e2000_p95": p95_delta_2000,
    }


def region_masks(scene_path: Path, shape: tuple[int, int]) -> list[tuple[dict, np.ndarray, str]]:
    scene = json.loads(scene_path.resolve().read_text(encoding="utf-8-sig"))
    manifest_root = Path(scene["semantic_manifest"]).resolve().parent if scene.get("semantic_manifest") else scene_path.resolve().parent
    height, width = shape
    result: list[tuple[dict, np.ndarray, str]] = []
    for item in scene.get("objects") or []:
        mask = np.zeros((height, width), dtype=bool)
        source = "bbox"
        mask_ref = item.get("mask_ref")
        if mask_ref:
            path = (manifest_root / str(mask_ref)).resolve()
            loaded = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_GRAYSCALE) if path.exists() else None
            if loaded is not None and loaded.shape == mask.shape:
                mask = loaded > 0
                source = "mask"
        if not np.any(mask):
            bbox = item.get("bbox") or []
            if len(bbox) != 4:
                continue
            x, y, box_width, box_height = (int(round(float(value))) for value in bbox)
            x0, y0, x1, y1 = max(0, x), max(0, y), min(width, x + box_width), min(height, y + box_height)
            if x1 <= x0 or y1 <= y0:
                continue
            mask[y0:y1, x0:x1] = True
        result.append((item, mask, source))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure canonical visual fidelity.")
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--render", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--thresholds", type=Path)
    parser.add_argument("--regions", type=Path, help="semantic-scene.json used for per-object metrics")
    args = parser.parse_args()
    reference = load_rgba(args.reference.resolve())
    rendered = load_rgba(args.render.resolve())
    dimensions_equal = reference.shape == rendered.shape
    report = {
        "schema_version": "1.0",
        "reference": str(args.reference.resolve()),
        "render": str(args.render.resolve()),
        "reference_size": [int(reference.shape[1]), int(reference.shape[0])],
        "render_size": [int(rendered.shape[1]), int(rendered.shape[0])],
        "dimensions_equal": dimensions_equal,
        "threshold_profile": str(args.thresholds.resolve()) if args.thresholds else None,
        "lpips": None,
        "lpips_status": "optional-runtime-not-installed",
    }
    if dimensions_equal:
        report["metrics"] = measure(reference, rendered)
        if args.regions:
            report["regions_source"] = str(args.regions.resolve())
            report["regions"] = [{
                "id": item.get("id"), "name": item.get("name"), "type": item.get("type"),
                "region_source": source, "pixel_count": int(np.count_nonzero(mask)),
                "metrics": measure(reference, rendered, mask),
            } for item, mask, source in region_masks(args.regions, reference.shape[:2])]
    else:
        report["metrics"] = None

    checks = {"dimensions_equal": dimensions_equal}
    if args.thresholds:
        thresholds = json.loads(args.thresholds.resolve().read_text(encoding="utf-8-sig"))
        metrics = report["metrics"] or {}
        if "ssim_min" in thresholds:
            checks["ssim"] = metrics.get("ssim", -1) >= float(thresholds["ssim_min"])
        if "edge_recall_min" in thresholds:
            checks["edge_recall"] = metrics.get("edge_recall", -1) >= float(thresholds["edge_recall_min"])
        if "edge_precision_min" in thresholds:
            checks["edge_precision"] = metrics.get("edge_precision", -1) >= float(thresholds["edge_precision_min"])
        if "edge_f1_min" in thresholds:
            checks["edge_f1"] = metrics.get("edge_f1", -1) >= float(thresholds["edge_f1_min"])
        if "ssim_rgb_min" in thresholds:
            checks["ssim_rgb"] = metrics.get("ssim_rgb", -1) >= float(thresholds["ssim_rgb_min"])
        if "delta_e76_mean_max" in thresholds:
            checks["delta_e76_mean"] = metrics.get("delta_e76_mean", float("inf")) <= float(thresholds["delta_e76_mean_max"])
        if "delta_e2000_mean_max" in thresholds:
            checks["delta_e2000_mean"] = metrics.get("delta_e2000_mean", float("inf")) <= float(thresholds["delta_e2000_mean_max"])
        if "delta_e2000_p95_max" in thresholds:
            checks["delta_e2000_p95"] = metrics.get("delta_e2000_p95", float("inf")) <= float(thresholds["delta_e2000_p95_max"])
    report["checks"] = checks
    report["status"] = "PASS" if all(checks.values()) else "FAIL"
    # A dimensions-only pass is not a calibrated visual-fidelity pass.
    report["status_scope"] = "configured-checks" if args.thresholds else "hard-invariants-only"
    report["reference_fidelity_status"] = report["status"] if args.thresholds else "NOT_CALIBRATED"
    args.report.resolve().parent.mkdir(parents=True, exist_ok=True)
    args.report.resolve().write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
