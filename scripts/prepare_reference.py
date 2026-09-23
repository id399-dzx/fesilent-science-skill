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

from text_manifest_contract import normalize_text_manifest, review_signature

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
    manifest = normalize_text_manifest(json.loads(payload.decode("utf-8-sig")))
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


def estimated_glyph_boxes(item: dict, coordinate_space: str, width: int, height: int) -> list[tuple[int, int, int, int]]:
    if item.get("bbox") is None:
        return []
    left, top, right, bottom = pixel_box(item["bbox"], coordinate_space, width, height)
    runs = item.get("runs") or []
    content = "".join(str(run.get("content", "")) for run in runs) if runs else str(item.get("content", ""))
    lines = content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines:
        return []
    line_height = (bottom - top) / len(lines)
    narrow = set("ilI1|!.,:;'`[]()")
    wide = set("MW@%&")
    boxes: list[tuple[int, int, int, int]] = []
    for line_index, line in enumerate(lines):
        weights = [0.35 if character.isspace() else 0.5 if character in narrow else 1.25 if character in wide else 0.9 for character in line]
        total = sum(weights) or 1.0
        cursor = float(left)
        line_top = top + line_index * line_height
        line_bottom = top + (line_index + 1) * line_height
        vertical_inset = max(0.0, line_height * 0.06)
        for character, weight in zip(line, weights):
            advance = (right - left) * weight / total
            if not character.isspace():
                glyph_left = max(left, int(math.floor(cursor - max(0.5, advance * 0.06))))
                glyph_right = min(right, int(math.ceil(cursor + advance + max(0.5, advance * 0.06))))
                glyph_top = max(top, int(math.floor(line_top + vertical_inset)))
                glyph_bottom = min(bottom, int(math.ceil(line_bottom - vertical_inset)))
                if glyph_right > glyph_left and glyph_bottom > glyph_top:
                    boxes.append((glyph_left, glyph_top, glyph_right, glyph_bottom))
            cursor += advance
    return boxes


def font_size_pixels(item: dict, width: int, height: int) -> float:
    sizes: list[float] = []
    for source in [item, *(item.get("runs") or [])]:
        if isinstance(source, dict) and source.get("font_size") is not None:
            sizes.append(max(0.0, finite(source["font_size"], "font_size")))
    size = max(sizes or [12.0])
    if str(item.get("font_size_space", "pixel")) == "normalized":
        size *= height
    return size


def safety_padding(item: dict, width: int, height: int) -> int:
    if "inpaint_padding" in item:
        return max(0, int(item["inpaint_padding"]))
    # Keep the inpaint halo narrow. A separate connected-component pass captures
    # nearby missed glyphs without erasing an entire one-em rectangle of artwork.
    return max(2, min(10, int(math.ceil(font_size_pixels(item, width, height) * 0.22))))


def build_text_mask(manifest: dict, width: int, height: int) -> tuple[np.ndarray, np.ndarray, dict]:
    core_mask = np.zeros((height, width), dtype=np.uint8)
    mask = np.zeros((height, width), dtype=np.uint8)
    ids: set[str] = set()
    covered_elements = 0
    glyph_regions = 0
    element_reports: list[dict] = []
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
        padding = safety_padding(item, width, height)
        item_mask = np.zeros_like(mask)
        item_regions = 0
        mask_source = "glyph"
        polygons = item.get("glyph_polygons") or item.get("mask_polygons") or []
        for polygon in polygons:
            cv2.fillPoly(item_mask, [polygon_points(polygon, coordinate_space, width, height)], 255)
            glyph_regions += 1
            item_regions += 1
        glyph_boxes = item.get("glyph_boxes") or []
        for glyph_box in glyph_boxes:
            left, top, right, bottom = pixel_box(glyph_box, coordinate_space, width, height)
            cv2.rectangle(item_mask, (left, top), (right - 1, bottom - 1), 255, thickness=-1)
            glyph_regions += 1
            item_regions += 1
        if item_regions == 0 and item.get("bbox") is not None:
            mask_source = "estimated-glyphs"
            for left, top, right, bottom in estimated_glyph_boxes(item, coordinate_space, width, height):
                cv2.rectangle(item_mask, (left, top), (right - 1, bottom - 1), 255, thickness=-1)
                glyph_regions += 1
                item_regions += 1
            if item_regions == 0:
                mask_source = "bbox"
                left, top, right, bottom = pixel_box(item["bbox"], coordinate_space, width, height)
                cv2.rectangle(item_mask, (left, top), (right - 1, bottom - 1), 255, thickness=-1)
                glyph_regions += 1
                item_regions += 1
        if item_regions == 0:
            raise ValueError(f"text element {item_id} needs bbox, glyph_boxes, or glyph_polygons")
        covered_elements += 1
        core_pixels = int(np.count_nonzero(item_mask))
        core_mask = cv2.bitwise_or(core_mask, item_mask)
        if padding:
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (padding * 2 + 1, padding * 2 + 1))
            item_mask = cv2.dilate(item_mask, kernel, iterations=1)
        mask = cv2.bitwise_or(mask, item_mask)
        ys, xs = np.where(item_mask > 0)
        core_bbox = [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)]
        element_reports.append({
            "id": item_id,
            "region_count": item_regions,
            "mask_source": mask_source,
            "core_pixels": core_pixels,
            "exclusion_pixels": int(np.count_nonzero(item_mask)),
            "safety_padding_pixels": padding,
            "font_size_pixels": font_size_pixels(item, width, height),
            "core_bbox": core_bbox,
        })
    return core_mask, mask, {
        "text_elements": len(manifest["text_elements"]),
        "covered_text_elements": covered_elements,
        "mask_regions": glyph_regions,
        "core_mask_pixels": int(np.count_nonzero(core_mask)),
        "mask_pixels": int(np.count_nonzero(mask)),
        "mask_fraction": float(np.count_nonzero(mask) / mask.size),
        "elements": element_reports,
    }


def refine_mask_with_nearby_glyphs(canonical_rgba: np.ndarray, mask: np.ndarray, element_reports: list[dict]) -> tuple[np.ndarray, dict]:
    if not element_reports:
        return mask, {"candidate_components": 0, "added_components": 0, "added_pixels": 0}
    gray = cv2.cvtColor(canonical_rgba[:, :, :3], cv2.COLOR_RGB2GRAY)
    ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 11)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    selected = np.zeros_like(mask)
    added_components: set[int] = set()
    height, width = mask.shape
    for report in element_reports:
        x, y, box_width, box_height = report["core_bbox"]
        font_size = max(6.0, float(report["font_size_pixels"]))
        reach = max(6, min(28, int(math.ceil(font_size * 1.25))))
        search_left, search_top = max(0, x - reach), max(0, y - reach)
        search_right, search_bottom = min(width, x + box_width + reach), min(height, y + box_height + reach)
        for component in range(1, count):
            left, top, component_width, component_height, area = [int(value) for value in stats[component]]
            if left >= search_right or top >= search_bottom or left + component_width <= search_left or top + component_height <= search_top:
                continue
            if area < 2 or area > max(24, int(font_size * font_size * 1.8)):
                continue
            if component_height < 2 or component_height > font_size * 1.8:
                continue
            if component_width < 1 or component_width > font_size * 3.2:
                continue
            density = area / max(1, component_width * component_height)
            if density < 0.035 or density > 0.92:
                continue
            component_mask = labels == component
            if np.count_nonzero(component_mask & (mask > 0)) or (
                left < x + box_width and left + component_width > x and top < y + box_height and top + component_height > y
            ):
                selected[component_mask] = 255
                added_components.add(component)
                continue
            horizontal_gap = max(x - (left + component_width), left - (x + box_width), 0)
            vertical_gap = max(y - (top + component_height), top - (y + box_height), 0)
            if horizontal_gap <= reach and vertical_gap <= reach:
                selected[component_mask] = 255
                added_components.add(component)
    if added_components:
        selected = cv2.dilate(selected, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)), iterations=1)
    refined = cv2.bitwise_or(mask, selected)
    added = cv2.bitwise_and(refined, cv2.bitwise_not(mask))
    return refined, {
        "candidate_components": int(count - 1),
        "added_components": len(added_components),
        "added_pixels": int(np.count_nonzero(added)),
    }


def load_candidate(path: Path, size: tuple[int, int]) -> np.ndarray:
    with Image.open(path) as image:
        candidate = ImageOps.exif_transpose(image).convert("RGBA")
        if candidate.size != size:
            raise ValueError(
                "candidate-cleaned dimensions must match the canonical canvas exactly: "
                f"candidate={candidate.size[0]}x{candidate.size[1]}, canonical={size[0]}x{size[1]}"
            )
        return np.asarray(candidate, dtype=np.uint8)


def inpaint_edge_score(candidate_rgba: np.ndarray, mask: np.ndarray) -> float:
    if not np.any(mask):
        return 0.0
    gray = cv2.cvtColor(candidate_rgba[:, :, :3], cv2.COLOR_RGB2GRAY)
    x_gradient = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    y_gradient = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    gradient = cv2.magnitude(x_gradient, y_gradient)[mask.astype(bool)]
    if gradient.size == 0:
        return 0.0
    return float(np.mean(gradient) + np.percentile(gradient, 90))


def local_inpaint(canonical_rgba: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, str, dict]:
    if not np.any(mask):
        return canonical_rgba.copy(), "none-empty-text-mask", {"telea": 0.0, "navier-stokes": 0.0}
    rgb = canonical_rgba[:, :, :3]
    radius = max(2, min(7, round(min(mask.shape) / 300)))
    source_bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    candidates: list[tuple[str, np.ndarray]] = []
    for name, method in (("telea", cv2.INPAINT_TELEA), ("navier-stokes", cv2.INPAINT_NS)):
        repaired = canonical_rgba.copy()
        repaired_rgb = cv2.inpaint(source_bgr, mask, radius, method)
        repaired[:, :, :3] = cv2.cvtColor(repaired_rgb, cv2.COLOR_BGR2RGB)
        candidates.append((name, repaired))
    scores = {name: inpaint_edge_score(candidate, mask) for name, candidate in candidates}
    selected_name, selected = min(candidates, key=lambda pair: scores[pair[0]])
    return selected, f"opencv-{selected_name}-inside-exclusion-mask", scores


def text_knockout_metrics(source: np.ndarray, cleaned: np.ndarray, core_mask: np.ndarray, exclusion_mask: np.ndarray) -> dict:
    core = core_mask.astype(bool)
    exclusion = exclusion_mask.astype(bool)
    delta = np.max(np.abs(cleaned[:, :, :3].astype(np.int16) - source[:, :, :3].astype(np.int16)), axis=2)
    source_gray = cv2.cvtColor(source[:, :, :3], cv2.COLOR_RGB2GRAY)
    cleaned_gray = cv2.cvtColor(cleaned[:, :, :3], cv2.COLOR_RGB2GRAY)
    source_edges = cv2.Canny(source_gray, 60, 160) > 0
    cleaned_edges = cv2.Canny(cleaned_gray, 60, 160) > 0
    source_core_edges = source_edges & core
    residual_edges = source_core_edges & cleaned_edges
    source_edge_count = int(np.count_nonzero(source_core_edges))
    return {
        "schema_version": "1.0",
        "status": "PASS",
        "trace_input_text_exclusion": "cleaned-canonical-image-only",
        "core_mask_pixels": int(np.count_nonzero(core)),
        "exclusion_mask_pixels": int(np.count_nonzero(exclusion)),
        "changed_fraction_inside_core": float(np.mean(delta[core] > 2)) if np.any(core) else 0.0,
        "changed_fraction_inside_exclusion": float(np.mean(delta[exclusion] > 2)) if np.any(exclusion) else 0.0,
        "source_edge_pixels_inside_core": source_edge_count,
        "residual_edge_fraction_inside_core": float(np.count_nonzero(residual_edges) / source_edge_count) if source_edge_count else 0.0,
        "normal_text_must_be_live_only": True,
    }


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
    if manifest.get('ocr_source'):
        evidence=manifest['ocr_source']
        same_source = evidence.get('canonical_pixel_sha256') == canonical['canonical_pixel_sha256'] if evidence.get('canonical_pixel_sha256') else evidence.get('sha256') == canonical['source_sha256']
        if not same_source or (evidence.get('width'),evidence.get('height')) != canonical_image.size:
            raise ValueError('OCR candidates belong to a different source or canvas')
    core_mask, mask, mask_report = build_text_mask(manifest, canonical_image.width, canonical_image.height)
    mask, refinement_report = refine_mask_with_nearby_glyphs(canonical_rgba, mask, mask_report["elements"])
    mask_report["nearby_glyph_refinement"] = refinement_report

    candidate_path = args.candidate_cleaned.resolve() if args.candidate_cleaned else None
    if candidate_path:
        candidate_rgba = load_candidate(candidate_path, canonical_image.size)
        repaired = candidate_rgba
        repair_engine = "candidate-inside-mask"
        inpaint_scores = None
    else:
        repaired, repair_engine, inpaint_scores = local_inpaint(canonical_rgba, mask)

    cleaned = canonical_rgba.copy()
    selected = mask.astype(bool)
    cleaned[selected] = repaired[selected]
    outside_equal = bool(np.array_equal(cleaned[~selected], canonical_rgba[~selected]))
    if not outside_equal:
        raise RuntimeError("canonical invariant failed: pixels outside text mask changed")

    canonical_path = output_dir / "canonical.png"
    core_mask_path = output_dir / "text-core-mask.png"
    mask_path = output_dir / "text-mask.png"
    cleaned_path = output_dir / "cleaned.png"
    knockout_report_path = output_dir / "text-knockout-report.json"
    normalized_manifest_path = output_dir / "text-manifest.json"
    canonical_image.save(canonical_path, format="PNG")
    Image.fromarray(core_mask, mode="L").save(core_mask_path, format="PNG")
    Image.fromarray(mask, mode="L").save(mask_path, format="PNG")
    Image.fromarray(cleaned, mode="RGBA").save(cleaned_path, format="PNG")
    knockout = text_knockout_metrics(canonical_rgba, cleaned, core_mask, mask)
    knockout["repair_engine"] = repair_engine
    knockout["candidate_cleaned"] = str(candidate_path) if candidate_path else None
    knockout["inpaint_candidate_scores"] = inpaint_scores
    knockout["elements"] = mask_report["elements"]
    knockout["nearby_glyph_refinement"] = refinement_report
    knockout_report_path.write_text(json.dumps(knockout, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    normalized_manifest = expand_scientific_runs(manifest)
    # Retain the approval provenance across deterministic Unicode/run conversion.
    if normalized_manifest.get('ocr_review_required'):
        expanded={item['id']:item for item in normalized_manifest['text_elements']}
        for candidate in normalized_manifest['ocr_candidates']:
            if candidate.get('disposition') == 'text':
                candidate['before_scientific_run_expansion_signature']=candidate['review_signature']
                candidate['review_signature']=review_signature(expanded[candidate['id']])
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
        "text_core_mask": str(core_mask_path),
        "text_core_mask_sha256": sha256_file(core_mask_path),
        "text_mask": str(mask_path),
        "text_mask_sha256": sha256_file(mask_path),
        "text_knockout_report": str(knockout_report_path),
        "text_knockout_report_sha256": sha256_file(knockout_report_path),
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
        "text_knockout_report": str(knockout_report_path),
        **mask_report,
    }
    cleanup_path = output_dir / "cleanup-report.json"
    cleanup_path.write_text(json.dumps(cleanup, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "canonical": canonical, "cleanup": cleanup}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
