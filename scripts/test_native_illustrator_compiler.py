#!/usr/bin/env python3
"""Regression tests for the semantic native Illustrator compiler."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parent
COMPILER = SCRIPTS / "compile_native_illustrator_scene.py"


def run(arguments: list[str], expected_code: int = 0) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(arguments, capture_output=True, text=True, encoding="utf-8", check=False)
    if completed.returncode != expected_code:
        raise AssertionError(f"expected {expected_code}, got {completed.returncode}: {completed.stderr or completed.stdout}")
    return completed


def producer() -> dict:
    return {
        "schema_version": "illustrator-semantic-paths-1.0",
        "scene_id": "mouse_cell_test",
        "source": {"kind": "reference-image", "identity": "fixture.png"},
        "coordinate_system": {"unit": "pixel", "width": 400, "height": 300, "origin": "top-left"},
        "objects": [
            {
                "id": "mouse.body", "name": "Mouse Body", "kind": "path", "semantic_id": "mouse.01",
                "role": "base_fill", "closed": True, "paint_order": 10, "physical_group_safety": True,
                "path": [
                    {"cmd": "M", "x": 40, "y": 120},
                    {"cmd": "C", "c1x": 55, "c1y": 55, "c2x": 170, "c2y": 50, "x": 205, "y": 125},
                    {"cmd": "L", "x": 55, "y": 155}, {"cmd": "Z"},
                ],
                "fill": {"type": "linear-gradient", "angle": 20, "stops": [
                    {"offset": 0, "color": "#FBEFEB", "opacity": 1},
                    {"offset": 1, "color": "#E6B8B8", "opacity": 1},
                ]},
                "stroke": {"color": "#8F5F63", "width": 1.2},
            },
            {
                "id": "mouse.shadow", "kind": "path", "semantic_id": "mouse.01", "role": "shadow",
                "closed": True, "paint_order": 11, "physical_group_safety": True, "dependency_ids": ["mouse.body"],
                "path": [{"cmd": "M", "x": 55, "y": 132}, {"cmd": "L", "x": 185, "y": 125}, {"cmd": "L", "x": 75, "y": 151}, {"cmd": "Z"}],
                "fill": {"color": "#B66C78", "opacity": 0.32}, "stroke": "none", "blend_mode": "multiply",
            },
            {
                "id": "mouse.eye", "kind": "compound-path", "semantic_id": "mouse.01.eye", "role": "feature",
                "closed": True, "paint_order": 12,
                "paths": [
                    [{"cmd": "M", "x": 165, "y": 91}, {"cmd": "L", "x": 174, "y": 91}, {"cmd": "L", "x": 174, "y": 100}, {"cmd": "Z"}],
                    [{"cmd": "M", "x": 168, "y": 94}, {"cmd": "L", "x": 171, "y": 94}, {"cmd": "L", "x": 171, "y": 97}, {"cmd": "Z"}],
                ],
                "fill": "#242126", "stroke": "none",
            },
            {
                "id": "mouse.tail", "kind": "path", "semantic_id": "mouse.01", "role": "structural_line",
                "closed": False, "paint_order": 13,
                "path": [{"cmd": "M", "x": 48, "y": 136}, {"cmd": "C", "c1x": 15, "c1y": 145, "c2x": 12, "c2y": 185, "x": 35, "y": 198}],
                "fill": "none", "stroke": {"color": "#A56B73", "width": 2.4, "cap": "round"},
            },
        ],
        "transient_objects": [{
            "id": "draft.mouse", "semantic_id": "mouse.01", "cleanup_after": "final-style",
            "path": [{"cmd": "M", "x": 35, "y": 118}, {"cmd": "C", "c1x": 60, "c1y": 45, "c2x": 180, "c2y": 45, "x": 212, "y": 128}],
        }],
    }


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="fesilent-native-illustrator-test-") as temporary:
        root = Path(temporary)
        source = root / "producer.json"
        source.write_text(json.dumps(producer(), ensure_ascii=False), encoding="utf-8")
        text_manifest = root / "text-manifest.json"
        text_manifest.write_text(json.dumps({"schema_version": "2.0", "text_elements": []}), encoding="utf-8")
        output = root / "compiled"
        run([sys.executable, str(COMPILER), "--producer-manifest", str(source), "--text-manifest", str(text_manifest), "--output-dir", str(output)])
        scene = json.loads((output / "illustrator-scene.json").read_text(encoding="utf-8"))
        plan = json.loads((output / "illustrator-playback-plan.json").read_text(encoding="utf-8"))
        report = json.loads((output / "illustrator-compile-report.json").read_text(encoding="utf-8"))

        assert scene["schema_version"] == "native-illustrator-scene-1.0"
        assert scene["contracts"]["powerpoint_runtime"] is False
        assert "transient_objects" not in scene
        assert scene["z_order_back_to_front"] == ["mouse.body", "mouse.shadow", "mouse.eye", "mouse.tail"]
        assert scene["objects"][0]["style"]["fill"]["type"] == "linear-gradient"
        assert scene["objects"][2]["kind"] == "compound-path" and len(scene["objects"][2]["paths"]) == 2
        mouse_group = next(item for item in scene["semantic_groups"] if item["semantic_id"] == "mouse.01")
        assert mouse_group["physical_group_allowed"] is False  # eye interrupts the logical mouse members.
        action_names = [item["action"] for item in plan["actions"]]
        assert action_names[:3] == ["create-transient", "materialize-hidden", "establish-paint-order"]
        for obj in scene['objects']:
            style_index = next(i for i,a in enumerate(plan['actions']) if a['action']=='apply-final-style' and obj['id'] in a['object_ids'])
            if obj['closed']:
                contour_index = next(i for i,a in enumerate(plan['actions']) if a['action']=='reveal-contours' and obj['id'] in a['object_ids'])
                assert contour_index < style_index
        assert action_names[-2:] == ["restore-live-text", "audit"]
        assert plan["transient_objects"][0]["cleanup_after"] == "final-style"
        assert report["powerpoint_runtime"] is False and report["object_count"] == 4

        invalid = producer()
        del invalid["objects"][0]["path"][1]["c2x"]
        invalid_path = root / "invalid-control.json"
        invalid_path.write_text(json.dumps(invalid), encoding="utf-8")
        failed = run([sys.executable, str(COMPILER), "--producer-manifest", str(invalid_path), "--text-manifest", str(text_manifest), "--output-dir", str(root / "bad")], 2)
        assert "missing cubic control c2x" in failed.stderr

        runtime_text = (SCRIPTS / "native_illustrator_runtime.jsx").read_text(encoding="utf-8")
        runner_text = (SCRIPTS / "run_native_illustrator.ps1").read_text(encoding="utf-8")
        forbidden = ("PowerPoint.Application", "BuildFreeform", "TargetPptx", "pptx")
        assert all(token not in runtime_text for token in forbidden)
        assert all(token not in runner_text for token in forbidden)
        for required in ("pathItems.add", "compoundPathItems.add", "leftDirection", "rightDirection", "GradientColor", "textFrames.pointText"):
            assert required in runtime_text
        print(json.dumps({"ok": True, "test": "native-illustrator-semantic-path-compiler", "objects": report["object_count"], "actions": len(plan["actions"]), "powerpoint_runtime": False}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
