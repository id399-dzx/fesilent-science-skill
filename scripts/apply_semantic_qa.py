#!/usr/bin/env python3
"""Apply canonical render QA as the physical semantic-grouping safety gate."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def read(path: Path) -> dict:
    value = json.loads(path.resolve().read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def sha256(path: Path) -> str:
    return hashlib.sha256(path.resolve().read_bytes()).hexdigest()


def write(path: Path, value: dict) -> None:
    temporary = path.resolve().with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path.resolve())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--qa-report", type=Path, required=True)
    parser.add_argument("--ssim-min", type=float, default=0.999)
    parser.add_argument("--edge-recall-min", type=float, default=0.995)
    parser.add_argument("--delta-e2000-mean-max", type=float, default=0.1)
    parser.add_argument("--delta-e2000-p95-max", type=float, default=0.5)
    args = parser.parse_args()
    scene = read(args.scene)
    report = read(args.qa_report)
    metrics = report.get("metrics") or {}
    checks = {
        "dimensions_equal": report.get("dimensions_equal") is True,
        "ssim": float(metrics.get("ssim", -1)) >= args.ssim_min,
        "edge_recall": float(metrics.get("edge_recall", -1)) >= args.edge_recall_min,
        "delta_e2000_mean": float(metrics.get("delta_e2000_mean", float("inf"))) <= args.delta_e2000_mean_max,
        "delta_e2000_p95": float(metrics.get("delta_e2000_p95", float("inf"))) <= args.delta_e2000_p95_max,
    }
    passed = all(checks.values())
    disabled = 0
    if not passed:
        for fragment in scene.get("fragments") or []:
            if fragment.get("physical_group_candidate"):
                fragment["physical_group_candidate"] = False
                disabled += 1
    acceptance = scene.setdefault("acceptance", {})
    acceptance["physical_grouping_qa"] = "PASS" if passed else "FALLBACK_LOGICAL_ONLY"
    acceptance["physical_grouping_enabled"] = passed
    acceptance["physical_grouping_checks"] = checks
    acceptance["physical_grouping_qa_report"] = str(args.qa_report.resolve())
    acceptance["physical_grouping_qa_report_sha256"] = sha256(args.qa_report)
    acceptance["disabled_fragment_count"] = disabled
    write(args.scene, scene)
    print(json.dumps({"ok": True, "physical_grouping_enabled": passed, "checks": checks, "disabled_fragments": disabled}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
