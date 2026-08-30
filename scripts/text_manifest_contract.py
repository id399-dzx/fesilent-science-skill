#!/usr/bin/env python3
"""Shared validation and normalization for fesilent text manifests."""

from __future__ import annotations

import json
from pathlib import Path


SUPPORTED_SCHEMA_VERSIONS = {"1.0", "2.0"}
COORDINATE_SPACES = {"pixel", "normalized"}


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
    return normalized


def load_text_manifest(path: Path) -> dict:
    return normalize_text_manifest(json.loads(path.read_text(encoding="utf-8-sig")))
