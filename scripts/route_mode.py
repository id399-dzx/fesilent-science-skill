#!/usr/bin/env python3
"""Deterministically route a canonical reference to flat or fidelity mode."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def rgba_metrics(rgba: np.ndarray) -> dict:
    if rgba.ndim != 3 or rgba.shape[2] != 4 or rgba.shape[0] < 1 or rgba.shape[1] < 1:
        raise ValueError("RGBA input must be a non-empty HxWx4 array")
    rgb = rgba[:, :, :3]
    alpha = rgba[:, :, 3]
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    sample = rgb[:: max(1, rgb.shape[0] // 512), :: max(1, rgb.shape[1] // 512)]
    quantized = (sample // 8).reshape(-1, 3)
    unique_colors = int(np.unique(quantized, axis=0).shape[0])
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    gradient = np.sqrt(gx * gx + gy * gy)
    local_mean = cv2.GaussianBlur(gray, (0, 0), 3)
    local_sq_mean = cv2.GaussianBlur(gray * gray, (0, 0), 3)
    local_variance = np.maximum(0.0, local_sq_mean - local_mean * local_mean)
    high_frequency = np.abs(gray - cv2.GaussianBlur(gray, (0, 0), 1.2))
    return {
        "width": int(rgb.shape[1]),
        "height": int(rgb.shape[0]),
        "sampled_quantized_unique_colors": unique_colors,
        "intermediate_alpha_fraction": float(np.mean((alpha > 0) & (alpha < 255))),
        "gradient_area_fraction": float(np.mean((gradient > 0.08) & (gradient < 0.45))),
        "strong_edge_fraction": float(np.mean(gradient >= 0.45)),
        "local_variance_mean": float(np.mean(local_variance)),
        "texture_fraction": float(np.mean(high_frequency > 0.025)),
        "rgb_standard_deviation": [float(value) for value in np.std(sample.reshape(-1, 3), axis=0)],
    }


def image_metrics(path: Path) -> dict:
    with Image.open(path) as image:
        rgba = np.asarray(image.convert("RGBA"), dtype=np.uint8)
    return rgba_metrics(rgba)


def route(metrics: dict, requested: str, profile: dict) -> tuple[str, list[str], bool]:
    if requested != "auto":
        return requested, ["explicit-mode"], False
    fidelity_signals: list[str] = []
    if metrics["intermediate_alpha_fraction"] > float(profile["intermediate_alpha_fraction_min"]):
        fidelity_signals.append("intermediate-alpha")
    if metrics["sampled_quantized_unique_colors"] > int(profile["high_color_cardinality_min"]):
        fidelity_signals.append("high-color-cardinality")
    if metrics["gradient_area_fraction"] > float(profile["gradient_area_fraction_min"]):
        fidelity_signals.append("large-gradient-area")
    if metrics["local_variance_mean"] > float(profile["local_variance_mean_min"]):
        fidelity_signals.append("local-color-variance")
    if metrics["texture_fraction"] > float(profile["texture_fraction_min"]):
        fidelity_signals.append("texture")
    flat_confident = (
        metrics["sampled_quantized_unique_colors"] <= int(profile["flat_unique_colors_max"])
        and metrics["gradient_area_fraction"] <= float(profile["flat_gradient_area_fraction_max"])
        and metrics["texture_fraction"] <= float(profile["flat_texture_fraction_max"])
        and metrics["intermediate_alpha_fraction"] <= float(profile["flat_intermediate_alpha_fraction_max"])
    )
    if flat_confident:
        return "flat-science", ["low-color-low-texture"], False
    if fidelity_signals:
        return "reference-fidelity", fidelity_signals, False
    return "reference-fidelity", ["uncertain-biased-to-fidelity"], True


def main() -> int:
    parser = argparse.ArgumentParser(description="Route a reference to flat-science or reference-fidelity.")
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--mode", choices=("auto", "flat-science", "reference-fidelity", "native-illustrator"), default="auto")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--profile", type=Path, default=Path(__file__).resolve().parent.parent / "profiles" / "routing.json")
    args = parser.parse_args()
    metrics = image_metrics(args.image.resolve())
    profile_document = json.loads(args.profile.resolve().read_text(encoding="utf-8-sig"))
    profile = profile_document["auto"]
    selected, reasons, uncertain = route(metrics, args.mode, profile)
    report = {
        "schema_version": "1.0",
        "requested_mode": args.mode,
        "selected_mode": selected,
        "uncertain": uncertain,
        "reasons": reasons,
        "metrics": metrics,
        "routing_profile": str(args.profile.resolve()),
    }
    args.report.resolve().parent.mkdir(parents=True, exist_ok=True)
    args.report.resolve().write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
