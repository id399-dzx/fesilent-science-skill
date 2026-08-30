#!/usr/bin/env python3
"""Fail before Illustrator playback when a required font or glyph is unavailable."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fontTools.ttLib import TTCollection, TTFont


def names(font: TTFont, name_ids: set[int]) -> set[str]:
    result: set[str] = set()
    for record in font["name"].names:
        if record.nameID in name_ids:
            try:
                result.add(record.toUnicode().strip())
            except Exception:
                continue
    return {value for value in result if value}


def font_records() -> list[dict]:
    roots = [Path(r"C:\Windows\Fonts"), Path.home() / "AppData/Local/Microsoft/Windows/Fonts"]
    records: list[dict] = []
    for path in sorted({file for root in roots if root.exists() for file in root.iterdir() if file.suffix.lower() in {".ttf", ".otf", ".ttc"}}):
        try:
            fonts = list(TTCollection(path).fonts) if path.suffix.lower() == ".ttc" else [TTFont(path, lazy=True)]
        except Exception:
            continue
        for font in fonts:
            try:
                families = names(font, {1, 16})
                styles = names(font, {2, 17}) or {"Regular"}
                postscript = names(font, {6})
                cmap = {codepoint for table in font["cmap"].tables for codepoint in table.cmap}
                records.append({"path": str(path), "families": families, "styles": styles, "postscript": postscript, "cmap": cmap})
            except Exception:
                continue
    return records


def wants_style(weight: object, style: object) -> tuple[bool, bool]:
    weight_text = str(weight or "normal").lower()
    style_text = str(style or "normal").lower()
    try:
        numeric_bold = int(weight_text) >= 600
    except ValueError:
        numeric_bold = False
    return "bold" in weight_text or numeric_bold, "italic" in style_text or "oblique" in style_text


def style_matches(record: dict, weight: object, style: object) -> bool:
    wants_bold, wants_italic = wants_style(weight, style)
    labels = " ".join(record["styles"]).lower()
    has_bold = "bold" in labels or "semibold" in labels
    has_italic = "italic" in labels or "oblique" in labels
    return wants_bold == has_bold and wants_italic == has_italic


def runs(element: dict) -> list[dict]:
    if element.get("runs"):
        return element["runs"]
    clone = dict(element)
    clone["content"] = element.get("content", "")
    return [clone]


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate text fonts and glyph coverage.")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--allow-font-missing", action="store_true", help="Leave final font availability to the Illustrator font probe.")
    args = parser.parse_args()
    manifest = json.loads(args.manifest.resolve().read_text(encoding="utf-8-sig"))
    records = font_records()
    failures: list[dict] = []
    resolved: list[dict] = []
    for element in manifest.get("text_elements", []):
        for run_index, run in enumerate(runs(element)):
            family = str(run.get("font_family", element.get("font_family", "Arial")))
            postscript = str(run.get("font_postscript_name", element.get("font_postscript_name", "")))
            candidates = [record for record in records if postscript in record["postscript"]] if postscript else [record for record in records if family.casefold() in {name.casefold() for name in record["families"]} and style_matches(record, run.get("font_weight", element.get("font_weight")), run.get("font_style", element.get("font_style")))]
            if not candidates:
                failures.append({"id": element.get("id"), "run": run_index, "reason": "font-missing", "font_family": family, "font_postscript_name": postscript})
                continue
            selected = candidates[0]
            missing = sorted({character for character in str(run.get("content", "")) if not character.isspace() and ord(character) not in selected["cmap"]})
            if missing:
                failures.append({"id": element.get("id"), "run": run_index, "reason": "glyph-missing", "font_family": family, "glyphs": missing})
                continue
            resolved.append({"id": element.get("id"), "run": run_index, "font_family": family, "font_file": selected["path"]})
    blocking = [failure for failure in failures if failure["reason"] != "font-missing" or not args.allow_font_missing]
    status = "FAIL" if blocking else ("PASS_WITH_WARNINGS" if failures else "PASS")
    report = {"schema_version": "1.1", "status": status, "resolved_runs": len(resolved), "failures": failures, "blocking_failures": blocking}
    args.report.resolve().parent.mkdir(parents=True, exist_ok=True)
    args.report.resolve().write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if not blocking else 2


if __name__ == "__main__":
    raise SystemExit(main())
