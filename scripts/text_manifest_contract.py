#!/usr/bin/env python3
"""Shared validation and normalization for fesilent text manifests."""

from __future__ import annotations

import json
import hashlib
from pathlib import Path


SUPPORTED_SCHEMA_VERSIONS = {"1.0", "2.0"}
COORDINATE_SPACES = {"pixel", "normalized"}


def review_signature(item: dict) -> str:
    """Bind approval to the reviewed content AND its geometry/style, not a checkbox."""
    return hashlib.sha256(json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()


def validate_ocr_review(manifest: dict) -> None:
    if not manifest.get('ocr_review_required'):
        return
    candidates=manifest.get('ocr_candidates')
    if not isinstance(candidates,list):raise ValueError('OCR review requires retained candidates')
    elements={item['id']:item for item in manifest['text_elements']}
    seen=set()
    for candidate in candidates:
        key=candidate.get('id')
        if not key or key in seen:raise ValueError('OCR candidate IDs must be unique')
        seen.add(key)
        if candidate.get('reviewed') is not True:raise ValueError(f'Unreviewed OCR candidate: {key}')
        if candidate.get('disposition')=='non_text':
            if key in elements or not str(candidate.get('reason','')).strip():raise ValueError(f'Non-text exclusion needs a reason and no live text: {key}')
        elif candidate.get('disposition')=='text':
            item=elements.get(key)
            if item is None or not item.get('content','').strip():raise ValueError(f'OCR text silently omitted: {key}')
            if candidate.get('review_signature')!=review_signature(item):raise ValueError(f'OCR approval is missing or stale: {key}')
        else:raise ValueError(f'Unresolved OCR candidate: {key}')


def normalize_text_manifest(manifest: object) -> dict:
    if not isinstance(manifest, dict):
        raise ValueError("text manifest root must be an object")
    schema = str(manifest.get("schema_version", ""))
    if schema not in SUPPORTED_SCHEMA_VERSIONS:
        raise ValueError("text manifest schema_version must be 1.0 or 2.0")
    items = manifest.get("text_elements")
    if not isinstance(items, list):
        raise ValueError("text_elements must be an array")

    normalized = json.loads(json.dumps(manifest, ensure_ascii=False))
    ids: set[str] = set()
    for index, item in enumerate(normalized["text_elements"]):
        if not isinstance(item, dict):
            raise ValueError(f"text_elements[{index}] must be an object")
        item_id = str(item.get("id", "")).strip()
        if not item_id or item_id in ids:
            raise ValueError(f"text element id must be unique and non-empty: {item_id!r}")
        ids.add(item_id)

        if schema == "2.0" and "coordinate_space" not in item:
            raise ValueError(f"text element {item_id} is missing required coordinate_space")
        coordinate_space = str(item.get("coordinate_space", "pixel"))
        if coordinate_space not in COORDINATE_SPACES:
            raise ValueError(f"unsupported coordinate_space for {item_id}: {coordinate_space}")
        item["coordinate_space"] = coordinate_space

        if "font_size_space" in item and str(item["font_size_space"]) not in COORDINATE_SPACES:
            raise ValueError(f"unsupported font_size_space for {item_id}: {item['font_size_space']}")
    validate_ocr_review(normalized)
    return normalized


def load_text_manifest(path: Path) -> dict:
    return normalize_text_manifest(json.loads(path.read_text(encoding="utf-8-sig")))
