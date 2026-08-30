#!/usr/bin/env python3
"""Deterministic, network-free color-region tracing for flat raster figures."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from text_manifest_contract import load_text_manifest


def read_image(path: Path) -> tuple[np.ndarray, np.ndarray | None]:
    payload = np.fromfile(path, dtype=np.uint8)
    image = cv2.imdecode(payload, cv2.IMREAD_UNCHANGED)
    if image is None:
        raise ValueError(f"cannot decode image: {path}")
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR), None
    if image.shape[2] == 4:
        bgr = image[:, :, :3].astype(np.float32)
        alpha = image[:, :, 3:4].astype(np.float32) / 255.0
        flattened = np.clip(bgr * alpha + 255.0 * (1.0 - alpha), 0, 255).astype(np.uint8)
        return flattened, image[:, :, 3]
    return image[:, :, :3], None


def write_png(path: Path, image: np.ndarray) -> None:
    ok, encoded = cv2.imencode('.png', image)
    if not ok:
        raise ValueError(f"cannot encode preview: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded.tofile(path)


def load_manifest(path: Path | None) -> dict | None:
    if path is None:
        return None
    return load_text_manifest(path)


def box_in_pixels(item: dict, width: int, height: int) -> tuple[int, int, int, int] | None:
    raw = item.get('bbox')
    if raw is None:
        return None
    if not isinstance(raw, list) or len(raw) != 4:
        raise ValueError(f"bbox for {item.get('id', '(unknown)')} must be [x,y,width,height]")
    values = [float(value) for value in raw]
    if not all(math.isfinite(value) for value in values):
        raise ValueError('bbox values must be finite')
    if item.get('coordinate_space', 'pixel') == 'normalized':
        values = [values[0] * width, values[1] * height, values[2] * width, values[3] * height]
    x, y, box_width, box_height = values
    padding = max(0, int(item.get('inpaint_padding', 2)))
    left = max(0, int(math.floor(x)) - padding)
    top = max(0, int(math.floor(y)) - padding)
    right = min(width, int(math.ceil(x + box_width)) + padding)
    bottom = min(height, int(math.ceil(y + box_height)) + padding)
    if right <= left or bottom <= top:
        return None
    return left, top, right, bottom


def remove_manifest_text(image: np.ndarray, manifest: dict | None) -> tuple[np.ndarray, int]:
    if not manifest:
        return image.copy(), 0
    height, width = image.shape[:2]
    mask = np.zeros((height, width), dtype=np.uint8)
    count = 0
    for item in manifest['text_elements']:
        if not isinstance(item, dict):
            raise ValueError('every text element must be an object')
        box = box_in_pixels(item, width, height)
        if box is None:
            continue
        left, top, right, bottom = box
        cv2.rectangle(mask, (left, top), (right - 1, bottom - 1), 255, thickness=-1)
        count += 1
    if count == 0:
        return image.copy(), 0
    radius = max(2, min(7, round(min(width, height) / 300)))
    return cv2.inpaint(image, mask, radius, cv2.INPAINT_TELEA), count


def quantize(image_bgr: np.ndarray, colors: int) -> tuple[np.ndarray, list[tuple[int, int, int]]]:
    rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    source = Image.fromarray(rgb, mode='RGB')
    quantized = source.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    labels = np.asarray(quantized, dtype=np.uint8)
    palette_raw = quantized.getpalette() or []
    palette: list[tuple[int, int, int]] = []
    for index in range(colors):
        offset = index * 3
        if offset + 2 < len(palette_raw):
            palette.append(tuple(int(value) for value in palette_raw[offset:offset + 3]))
        else:
            palette.append((0, 0, 0))
    return labels, palette


def quantize_masked(image_bgr: np.ndarray, foreground: np.ndarray, colors: int) -> tuple[np.ndarray, list[tuple[int, int, int]]]:
    if foreground.shape != image_bgr.shape[:2] or not np.any(foreground):
        raise ValueError('transparent input has no visible foreground pixels')
    rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    pixels = rgb[foreground].reshape(1, -1, 3)
    source = Image.fromarray(pixels, mode='RGB')
    quantized = source.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    foreground_labels = np.asarray(quantized, dtype=np.int16).reshape(-1)
    labels = np.full(foreground.shape, -1, dtype=np.int16)
    labels[foreground] = foreground_labels
    palette_raw = quantized.getpalette() or []
    palette: list[tuple[int, int, int]] = []
    for index in range(colors):
        offset = index * 3
        palette.append(tuple(int(value) for value in palette_raw[offset:offset + 3]) if offset + 2 < len(palette_raw) else (0, 0, 0))
    return labels, palette


def border_background(labels: np.ndarray) -> int:
    border = np.concatenate((labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1]))
    return int(Counter(int(value) for value in border).most_common(1)[0][0])


def contour_path(contour: np.ndarray, simplify: float) -> tuple[str, int]:
    points = cv2.approxPolyDP(contour, simplify, True) if simplify > 0 else contour
    coordinates = points.reshape(-1, 2)
    if len(coordinates) < 3:
        return '', 0
    first_x, first_y = coordinates[0]
    chunks = [f'M {int(first_x)} {int(first_y)}']
    chunks.extend(f'L {int(x)} {int(y)}' for x, y in coordinates[1:])
    chunks.append('Z')
    return ' '.join(chunks), len(coordinates)


def descendant_indices(hierarchy: np.ndarray, parent: int) -> list[int]:
    result: list[int] = []
    child = int(hierarchy[parent][2])
    while child >= 0:
        result.append(child)
        result.extend(descendant_indices(hierarchy, child))
        child = int(hierarchy[child][0])
    return result


def trace_regions(labels: np.ndarray, palette: list[tuple[int, int, int]], background: int | None,
                  min_area: float, simplify: float) -> list[dict]:
    regions: list[dict] = []
    for color_index, rgb in enumerate(palette):
        if color_index == background or not np.any(labels == color_index):
            continue
        mask = np.where(labels == color_index, 255, 0).astype(np.uint8)
        contours, hierarchy_raw = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
        if hierarchy_raw is None:
            continue
        hierarchy = hierarchy_raw[0]
        for outer_index, contour in enumerate(contours):
            if int(hierarchy[outer_index][3]) >= 0:
                continue
            area = abs(float(cv2.contourArea(contour)))
            if area < min_area:
                continue
            pieces: list[str] = []
            node_count = 0
            for contour_index in [outer_index, *descendant_indices(hierarchy, outer_index)]:
                piece, nodes = contour_path(contours[contour_index], simplify)
                if piece:
                    pieces.append(piece)
                    node_count += nodes
            if pieces:
                regions.append({
                    'area': area,
                    'fill': '#%02X%02X%02X' % rgb,
                    'd': ' '.join(pieces),
                    'nodes': node_count,
                })
    regions.sort(key=lambda item: (-item['area'], item['fill'], item['d'][:80]))
    return regions


def svg_document(width: int, height: int, background_rgb: tuple[int, int, int] | None, regions: list[dict]) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
    ]
    if background_rgb is not None:
        lines.append(f'  <rect id="background" x="0" y="0" width="{width}" height="{height}" fill="#{background_rgb[0]:02X}{background_rgb[1]:02X}{background_rgb[2]:02X}"/>')
    lines.append('  <g id="local-vector-regions">')
    for index, region in enumerate(regions, 1):
        lines.append(
            f'    <path id="region-{index:05d}" d="{region["d"]}" fill="{region["fill"]}" fill-rule="evenodd" stroke="none"/>'
        )
    lines.extend(('  </g>', '</svg>', ''))
    return '\n'.join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description='Local color-region raster-to-SVG tracing.')
    parser.add_argument('input_image', type=Path)
    parser.add_argument('--output-svg', type=Path, required=True)
    parser.add_argument('--preview', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--text-manifest', type=Path)
    parser.add_argument('--no-text-inpaint', action='store_true')
    parser.add_argument('--transparent-background', action='store_true')
    parser.add_argument('--colors', type=int, default=12)
    parser.add_argument('--min-area', type=float, default=8.0)
    parser.add_argument('--simplify', type=float, default=0.8)
    args = parser.parse_args()

    if not 2 <= args.colors <= 64:
        parser.error('--colors must be between 2 and 64')
    if args.min_area < 0 or args.simplify < 0:
        parser.error('--min-area and --simplify must be non-negative')

    image_path = args.input_image.resolve()
    image, source_alpha = read_image(image_path)
    manifest = load_manifest(args.text_manifest.resolve() if args.text_manifest else None)
    cleaned, inpainted = (image.copy(), 0) if args.no_text_inpaint else remove_manifest_text(image, manifest)
    if args.transparent_background:
        if source_alpha is None:
            raise ValueError('--transparent-background requires an input image with an alpha channel')
        foreground = source_alpha > 0
        preview_rgba = cv2.cvtColor(cleaned, cv2.COLOR_BGR2BGRA)
        preview_rgba[:, :, 3] = source_alpha
        write_png(args.preview.resolve(), preview_rgba)
        labels, palette = quantize_masked(cleaned, foreground, args.colors)
        background = None
    else:
        write_png(args.preview.resolve(), cleaned)
        labels, palette = quantize(cleaned, args.colors)
        background = border_background(labels)
    regions = trace_regions(labels, palette, background, args.min_area, args.simplify)
    if not regions:
        raise ValueError('no vector regions survived; lower --min-area or increase --colors')

    height, width = cleaned.shape[:2]
    output_svg = args.output_svg.resolve()
    output_svg.parent.mkdir(parents=True, exist_ok=True)
    background_rgb = palette[background] if background is not None else None
    output_svg.write_text(svg_document(width, height, background_rgb, regions), encoding='utf-8')

    report = {
        'ok': True,
        'engine': 'local-color-region-tracer',
        'network_used': False,
        'input': str(image_path),
        'output_svg': str(output_svg),
        'width': width,
        'height': height,
        'requested_colors': args.colors,
        'background_color': '#%02X%02X%02X' % background_rgb if background_rgb is not None else None,
        'transparent_background': bool(args.transparent_background),
        'regions': len(regions),
        'nodes': sum(int(item['nodes']) for item in regions),
        'text_boxes_inpainted': inpainted,
        'min_area': args.min_area,
        'simplify': args.simplify,
    }
    report_path = args.report.resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
