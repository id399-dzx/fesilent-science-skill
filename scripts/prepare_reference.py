#!/usr/bin/env python3
"""Create an immutable canonical canvas and deterministic text-only cleanup."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np
from PIL import Image, ImageOps

SUBSCRIPT_MAP = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎", "0123456789+-=()")
SUPERSCRIPT_MAP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾", "0123456789+-=()")
SUBSCRIPT_CHARS = set("₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎")
SUPERSCRIPT_CHARS = set("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾")


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_canonical(path: Path) -> tuple[Image.Image, dict]:
    with Image.open(path) as source:
        exif = source.getexif()
        orientation = int(exif.get(274, 1) or 1)
        dpi = source.info.get("dpi")
        icc = source.info.get("icc_profile") or b""
        canonical = ImageOps.exif_transpose(source).convert("RGBA")
    rgba = np.asarray(canonical, dtype=np.uint8)
    metadata = {
        "schema_version": "1.0",
        "source_file": str(path.resolve()),
        "source_sha256": sha256_file(path),
        "source_format": source.format if "source" in locals() else path.suffix.lstrip(".").upper(),
        "source_exif_orientation": orientation,
        "width": int(canonical.width),
        "height": int(canonical.height),
        "dpi": [float(value) for value in dpi[:2]] if isinstance(dpi, tuple) and len(dpi) >= 2 else None,
        "icc_profile_present": bool(icc),
        "icc_profile_sha256": sha256_bytes(icc) if icc else None,
        "canonical_mode": "RGBA",
        "canonical_pixel_sha256": sha256_bytes(rgba.tobytes(order="C")),
        "pixel_coordinate_origin": "top-left",
    }
    return canonical, metadata


def load_manifest(path: Path | None) -> tuple[dict, str | None]:
    if path is None:
        return {"schema_version": "2.0", "text_elements": []}, None
    payload = path.read_bytes()
    manifest = json.loads(payload.decode("utf-8-sig"))
    if manifest.get("schema_version") not in {"1.0", "2.0"}:
        raise ValueError("text manifest schema_version must be 1.0 or 2.0")
    if not isinstance(manifest.get("text_elements"), list):
        raise ValueError("text_elements must be an array")
    return manifest, sha256_bytes(payload)


def finite(value: object, field: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{field} must be finite")
    return number


def pixel_box(raw: Iterable[object], coordinate_space: str, width: int, height: int) -> tuple[int, int, int, int]:
    values = list(raw)
    if len(values) != 4:
        raise ValueError("bbox must contain [x, y, width, height]")
    x, y, box_width, box_height = [finite(value, "bbox") for value in values]
    if coordinate_space == "normalized":
        x, y, box_width, box_height = x * width, y * height, box_width * width, box_height * height
    if box_width <= 0 or box_height <= 0:
        raise ValueError("bbox width and height must be positive")
    return (
        max(0, int(math.floor(x))),
        max(0, int(math.floor(y))),
        min(width, int(math.ceil(x + box_width))),
        min(height, int(math.ceil(y + box_height))),
    )


def polygon_points(raw: Iterable[Iterable[object]], coordinate_space: str, width: int, height: int) -> np.ndarray:
    points: list[list[int]] = []
    for raw_point in raw:
        values = list(raw_point)
        if len(values) != 2:
            raise ValueError("mask polygon points must contain [x, y]")
        x, y = finite(values[0], "polygon x"), finite(values[1], "polygon y")
        if coordinate_space == "normalized":
            x, y = x * width, y * height
        points.append([round(x), round(y)])
    if len(points) < 3:
        raise ValueError("mask polygon needs at least three points")
    return np.asarray(points, dtype=np.int32)


def build_text_mask(manifest: dict, width: int, height: int) -> tuple[np.ndarray, dict]:
    mask = np.zeros((height, width), dtype=np.uint8)
    ids: set[str] = set()
    covered_elements = 0
    glyph_regions = 0
    for index, item in enumerate(manifest["text_elements"]):
        if not isinstance(item, dict):
            raise ValueError(f"text_elements[{index}] must be an object")
        item_id = str(item.get("id", "")).strip()
        if not item_id or item_id in ids:
            raise ValueError(f"text element id must be unique and non-empty: {item_id!r}")
        ids.add(item_id)
        coordinate_space = str(item.get("coordinate_space", "pixel"))
        if coordinate_space not in {"pixel", "normalized"}:
            raise ValueError(f"unsupported coordinate_space for {item_id}: {coordinate_space}")
        padding = max(0, int(item.get("inpaint_padding", 1)))
        item_mask = np.zeros_like(mask)
        regions_before = glyph_regions
        polygons = item.get("glyph_polygons") or item.get("mask_polygons") or []
        for polygon in polygons:
            cv2.fillPoly(item_mask, [polygon_points(polygon, coordinate_space, width, height)], 255)
            glyph_regions += 1
        glyph_boxes = item.get("glyph_boxes") or []
        for glyph_box in glyph_boxes:
            left, top, right, bottom = pixel_box(glyph_box, coordinate_space, width, height)
            cv2.rectangle(item_mask, (left, top), (right - 1, bottom - 1), 255, thickness=-1)
            glyph_regions += 1
        if glyph_regions == regions_before and item.get("bbox") is not None:
            left, top, right, bottom = pixel_box(item["bbox"], coordinate_space, width, height)
            cv2.rectangle(item_mask, (left, top), (right - 1, bottom - 1), 255, thickness=-1)
            glyph_regions += 1
        if glyph_regions > regions_before:
            covered_elements += 1
            if padding:
                kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (padding * 2 + 1, padding * 2 + 1))
                item_mask = cv2.dilate(item_mask, kernel, iterations=1)
            mask = cv2.bitwise_or(mask, item_mask)
    return mask, {
        "text_elements": len(manifest["text_elements"]),
        "covered_text_elements": covered_elements,
        "mask_regions": glyph_regions,
        "mask_pixels": int(np.count_nonzero(mask)),
        "mask_fraction": float(np.count_nonzero(mask) / mask.size),
    }


def load_candidate(path: Path, size: tuple[int, int]) -> np.ndarray:
    with Image.open(path) as image:
        candidate = ImageOps.exif_transpose(image).convert("RGBA")
        if candidate.size != size:
            candidate = candidate.resize(size, Image.Resampling.LANCZOS)
        return np.asarray(candidate, dtype=np.uint8)


def local_inpaint(canonical_rgba: np.ndarray, mask: np.ndarray) -> np.ndarray:
    if not np.any(mask):
        return canonical_rgba.copy()
    rgb = canonical_rgba[:, :, :3]
    radius = max(2, min(7, round(min(mask.shape) / 300)))
    repaired_rgb = cv2.inpaint(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), mask, radius, cv2.INPAINT_TELEA)
    repaired = canonical_rgba.copy()
    repaired[:, :, :3] = cv2.cvtColor(repaired_rgb, cv2.COLOR_BGR2RGB)
    return repaired


def expand_scientific_runs(manifest: dict) -> dict:
    normalized = json.loads(json.dumps(manifest, ensure_ascii=False))
    for element in normalized.get("text_elements", []):
        if element.get("runs") or not element.get("content"):
            continue
        base_size = float(element.get("font_size", 12))
        base = {
            "font_family": element.get("font_family", "Arial"),
            "font_postscript_name": element.get("font_postscript_name", ""),
            "font_size": base_size,
            "font_weight": element.get("font_weight", "normal"),
            "font_style": element.get("font_style", "normal"),
            "fill": element.get("fill", "#000000"),
            "tracking": element.get("tracking", 0),
            "opacity": element.get("opacity", 1),
        }
        runs: list[dict] = []
        kind = "base"
        buffer = ""

        def flush() -> None:
            nonlocal buffer
            if not buffer:
                return
            run = dict(base)
            run["content"] = buffer
            if kind == "sub":
                run["font_size"] = base_size * 0.7
                run["baselineShift"] = -base_size * 0.22
            elif kind == "super":
                run["font_size"] = base_size * 0.7
                run["baselineShift"] = base_size * 0.35
            runs.append(run)
            buffer = ""

        for character in str(element["content"]):
            next_kind = "sub" if character in SUBSCRIPT_CHARS else "super" if character in SUPERSCRIPT_CHARS else "base"
            if next_kind != kind:
                flush()
                kind = next_kind
            if next_kind == "sub":
                buffer += character.translate(SUBSCRIPT_MAP)
            elif next_kind == "super":
                buffer += character.translate(SUPERSCRIPT_MAP)
            else:
                buffer += character
        flush()
        if any(run.get("baselineShift") for run in runs):
            element["runs"] = runs
            element["content"] = "".join(run["content"] for run in runs)
    return normalized


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare an immutable canonical canvas and deterministic text cleanup.")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--text-manifest", type=Path)
    parser.add_argument("--candidate-cleaned", type=Path)
    args = parser.parse_args()

    source_path = args.source.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    canonical_image, canonical = load_canonical(source_path)
    canonical_rgba = np.asarray(canonical_image, dtype=np.uint8)
    manifest, manifest_hash = load_manifest(args.text_manifest.resolve() if args.text_manifest else None)
    mask, mask_report = build_text_mask(manifest, canonical_image.width, canonical_image.height)

    candidate_path = args.candidate_cleaned.resolve() if args.candidate_cleaned else None
    if candidate_path:
        candidate_rgba = load_candidate(candidate_path, canonical_image.size)
        repaired = candidate_rgba
        repair_engine = "candidate-inside-mask"
    else:
        repaired = local_inpaint(canonical_rgba, mask)
        repair_engine = "opencv-telea-inside-mask"

    cleaned = canonical_rgba.copy()
    selected = mask.astype(bool)
    cleaned[selected] = repaired[selected]
    outside_equal = bool(np.array_equal(cleaned[~selected], canonical_rgba[~selected]))
    if not outside_equal:
        raise RuntimeError("canonical invariant failed: pixels outside text mask changed")

    canonical_path = output_dir / "canonical.png"
    mask_path = output_dir / "text-mask.png"
    cleaned_path = output_dir / "cleaned.png"
    normalized_manifest_path = output_dir / "text-manifest.json"
    canonical_image.save(canonical_path, format="PNG")
    Image.fromarray(mask, mode="L").save(mask_path, format="PNG")
    Image.fromarray(cleaned, mode="RGBA").save(cleaned_path, format="PNG")
    normalized_manifest = expand_scientific_runs(manifest)
    normalized_manifest["source_sha256"] = canonical["source_sha256"]
    normalized_manifest["canonical_pixel_sha256"] = canonical["canonical_pixel_sha256"]
    normalized_manifest["source_manifest_sha256"] = manifest_hash
    normalized_manifest_path.write_text(json.dumps(normalized_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    canonical.update({
        "canonical_png": str(canonical_path),
        "canonical_png_sha256": sha256_file(canonical_path),
        "text_manifest": str(normalized_manifest_path),
        "text_manifest_sha256": sha256_file(normalized_manifest_path),
        "source_text_manifest": str(args.text_manifest.resolve()) if args.text_manifest else None,
        "source_text_manifest_sha256": manifest_hash,
        "text_mask": str(mask_path),
        "text_mask_sha256": sha256_file(mask_path),
    })
    canvas_path = output_dir / "canonical-canvas.json"
    canvas_path.write_text(json.dumps(canonical, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cleanup = {
        "schema_version": "1.0",
        "ok": True,
        "repair_engine": repair_engine,
        "candidate_cleaned": str(candidate_path) if candidate_path else None,
        "canonical_canvas": str(canvas_path),
        "cleaned": str(cleaned_path),
        "cleaned_pixel_sha256": sha256_bytes(cleaned.tobytes(order="C")),
        "outside_mask_pixel_invariant": outside_equal,
        "hidden_geometry_recovery": "inferred-inside-mask",
        **mask_report,
    }
    cleanup_path = output_dir / "cleanup-report.json"
    cleanup_path.write_text(json.dumps(cleanup, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "canonical": canonical, "cleanup": cleanup}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
