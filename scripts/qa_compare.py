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


def ssim_gray(a: np.ndarray, b: np.ndarray) -> float:
    a_gray = cv2.cvtColor(a[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float64)
    b_gray = cv2.cvtColor(b[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float64)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu_a = cv2.GaussianBlur(a_gray, (11, 11), 1.5)
    mu_b = cv2.GaussianBlur(b_gray, (11, 11), 1.5)
    sigma_a = cv2.GaussianBlur(a_gray * a_gray, (11, 11), 1.5) - mu_a * mu_a
    sigma_b = cv2.GaussianBlur(b_gray * b_gray, (11, 11), 1.5) - mu_b * mu_b
    sigma_ab = cv2.GaussianBlur(a_gray * b_gray, (11, 11), 1.5) - mu_a * mu_b
    score = ((2 * mu_a * mu_b + c1) * (2 * sigma_ab + c2)) / ((mu_a * mu_a + mu_b * mu_b + c1) * (sigma_a + sigma_b + c2))
    return float(np.mean(score))


def edge_recall(reference: np.ndarray, candidate: np.ndarray) -> float:
    ref = cv2.Canny(cv2.cvtColor(reference[:, :, :3], cv2.COLOR_RGB2GRAY), 80, 160)
    got = cv2.Canny(cv2.cvtColor(candidate[:, :, :3], cv2.COLOR_RGB2GRAY), 80, 160)
    ref_count = int(np.count_nonzero(ref))
    if ref_count == 0:
        return 1.0 if not np.any(got) else 0.0
    dilated = cv2.dilate(got, np.ones((3, 3), np.uint8), iterations=1)
    return float(np.count_nonzero((ref > 0) & (dilated > 0)) / ref_count)


def delta_e76(reference: np.ndarray, candidate: np.ndarray) -> tuple[float, float]:
    ref_lab = cv2.cvtColor(reference[:, :, :3], cv2.COLOR_RGB2LAB).astype(np.float32)
    got_lab = cv2.cvtColor(candidate[:, :, :3], cv2.COLOR_RGB2LAB).astype(np.float32)
    delta = np.linalg.norm(ref_lab - got_lab, axis=2)
    return float(np.mean(delta)), float(np.percentile(delta, 95))


def delta_e2000(reference: np.ndarray, candidate: np.ndarray) -> tuple[float, float]:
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
    return float(np.mean(de)), float(np.percentile(de, 95))


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure canonical visual fidelity.")
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--render", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--thresholds", type=Path)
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
        mean_delta, p95_delta = delta_e76(reference, rendered)
        mean_delta_2000, p95_delta_2000 = delta_e2000(reference, rendered)
        report["metrics"] = {
            "ssim": ssim_gray(reference, rendered),
            "edge_recall": edge_recall(reference, rendered),
            "delta_e76_mean": mean_delta,
            "delta_e76_p95": p95_delta,
            "delta_e2000_mean": mean_delta_2000,
            "delta_e2000_p95": p95_delta_2000,
        }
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
        if "delta_e76_mean_max" in thresholds:
            checks["delta_e76_mean"] = metrics.get("delta_e76_mean", float("inf")) <= float(thresholds["delta_e76_mean_max"])
        if "delta_e2000_mean_max" in thresholds:
            checks["delta_e2000_mean"] = metrics.get("delta_e2000_mean", float("inf")) <= float(thresholds["delta_e2000_mean_max"])
        if "delta_e2000_p95_max" in thresholds:
            checks["delta_e2000_p95"] = metrics.get("delta_e2000_p95", float("inf")) <= float(thresholds["delta_e2000_p95_max"])
    report["checks"] = checks
    report["status"] = "PASS" if all(checks.values()) else "FAIL"
    args.report.resolve().parent.mkdir(parents=True, exist_ok=True)
    args.report.resolve().write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
