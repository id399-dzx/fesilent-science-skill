#!/usr/bin/env python3
"""Enforce one manifest entry == one live Illustrator TextFrame."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from text_manifest_contract import load_text_manifest


def normalized_content(value: object) -> str:
    return str(value or "").replace("\r\n", "\n").replace("\r", "\n")


def expected_text(manifest: dict[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in manifest["text_elements"]:
        runs = item.get("runs") or []
        content = "".join(str(run.get("content", "")) for run in runs) if runs else str(item.get("content", ""))
        result[str(item["id"])] = normalized_content(content)
    return result


def native_actual(index: dict[str, Any]) -> tuple[list[str], dict[str, list[str]], dict[str, Any]]:
    ids: list[str] = []
    contents: dict[str, list[str]] = {}
    for node in index.get("render_nodes", []):
        if str(node.get("native_type")) != "TextFrame":
            continue
        name = str(node.get("render_node_id", ""))
        if not name.startswith("FESILENT_TEXT_"):
            ids.append(f"<unmanaged:{name}>")
            continue
        item_id = name[len("FESILENT_TEXT_"):]
        ids.append(item_id)
        contents.setdefault(item_id, []).append(normalized_content(node.get("text_content")))
    contract = index.get("live_text_contract") or {}
    return ids, contents, contract


def flat_actual(cache: dict[str, Any]) -> tuple[list[str], dict[str, list[str]], dict[str, Any]]:
    ids: list[str] = []
    contents: dict[str, list[str]] = {}
    for atom in cache.get("atoms", []):
        if atom.get("kind") != "text":
            continue
        item_id = str(atom.get("sourceId", ""))
        ids.append(item_id)
        contents.setdefault(item_id, []).append(normalized_content((atom.get("text") or {}).get("contents")))
    return ids, contents, {"normal_text_source": "master-svg-manifest-only"}


def validate(manifest_path: Path, cache_path: Path) -> dict[str, Any]:
    manifest = load_text_manifest(manifest_path)
    expected = expected_text(manifest)
    cache = json.loads(cache_path.read_text(encoding="utf-8-sig"))
    if isinstance(cache.get("render_nodes"), list):
        mode = "reference-fidelity"
        actual_ids, contents, runtime_contract = native_actual(cache)
    elif isinstance(cache.get("atoms"), list):
        mode = "flat-science"
        actual_ids, contents, runtime_contract = flat_actual(cache)
    else:
        raise ValueError("cache must contain render_nodes or atoms")

    counts = Counter(actual_ids)
    missing = sorted(item_id for item_id in expected if counts[item_id] == 0)
    duplicates = sorted(item_id for item_id, count in counts.items() if count > 1)
    extras = sorted(item_id for item_id in counts if item_id not in expected)
    content_mismatches: list[dict[str, Any]] = []
    for item_id, expected_content in expected.items():
        values = contents.get(item_id, [])
        if len(values) == 1 and values[0] != expected_content:
            content_mismatches.append({"id": item_id, "expected": expected_content, "actual": values[0]})

    failures: list[str] = []
    if missing:
        failures.append("missing live text frames")
    if duplicates:
        failures.append("duplicate live text frames")
    if extras:
        failures.append("unmanaged live text frames")
    if content_mismatches:
        failures.append("live text content mismatch")
    if len(actual_ids) != len(expected):
        failures.append("live text count mismatch")
    if mode == "reference-fidelity":
        if runtime_contract.get("status") != "PASS":
            failures.append("native runtime live-text contract is missing or failed")
        if runtime_contract.get("normal_text_source") != "manifest-only":
            failures.append("native runtime did not attest manifest-only normal text")

    return {
        "schema_version": "1.0",
        "status": "FAIL" if failures else "PASS",
        "mode": mode,
        "manifest": str(manifest_path.resolve()),
        "cache": str(cache_path.resolve()),
        "expected_text_frame_count": len(expected),
        "actual_text_frame_count": len(actual_ids),
        "one_manifest_entry_per_text_frame": not missing and not duplicates and not extras and len(actual_ids) == len(expected),
        "normal_text_is_live_only": not failures,
        "missing_ids": missing,
        "duplicate_ids": duplicates,
        "extra_ids": extras,
        "content_mismatches": content_mismatches,
        "failures": failures,
        "runtime_contract": runtime_contract,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate live-text uniqueness and manifest fidelity.")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = validate(args.manifest.resolve(), args.cache.resolve())
    args.report.resolve().parent.mkdir(parents=True, exist_ok=True)
    args.report.resolve().write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
