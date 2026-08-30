#!/usr/bin/env python3
"""Exercise canonical preparation, routing, text runs, vector QA, and caching."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np


def run(arguments: list[str]) -> str:
    completed = subprocess.run(arguments, capture_output=True, text=True, encoding='utf-8', check=False)
    if completed.returncode != 0:
        raise RuntimeError((completed.stderr or completed.stdout).strip())
    return completed.stdout


def run_failure(arguments: list[str], expected: str) -> None:
    completed = subprocess.run(arguments, capture_output=True, text=True, encoding='utf-8', check=False)
    output = (completed.stderr or completed.stdout).strip()
    if completed.returncode == 0 or expected not in output:
        raise RuntimeError(f"expected failure containing {expected!r}, got: {output}")


def main() -> int:
    scripts = Path(__file__).resolve().parent
    repository = scripts.parent
    locked = json.loads((repository / "runtime-lock.json").read_text(encoding="utf-8-sig"))["pythonDependencies"]
    requirements = dict(line.strip().split("==", 1) for line in (scripts / "requirements.txt").read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#"))
    assert {name.casefold(): version for name, version in locked.items()} == {name.casefold(): version for name, version in requirements.items()}
    for runtime_name in ("cell_lct_cached_runtime.jsx", "reference_fidelity_runtime.jsx", "semantic_editor.jsx"):
        assert "eval(" not in (scripts / runtime_name).read_text(encoding="utf-8"), f"unsafe eval remains in {runtime_name}"
    with tempfile.TemporaryDirectory(prefix='fesilent-science-skill-test-') as temporary:
        root = Path(temporary)
        cleaned = np.full((120, 200, 3), 255, dtype=np.uint8)
        cv2.rectangle(cleaned, (16, 24), (78, 92), (220, 235, 255), thickness=-1)
        cv2.fillPoly(cleaned, [np.array([[142, 24], [180, 92], [104, 92]], dtype=np.int32)], (120, 200, 120))
        cv2.rectangle(cleaned, (80, 56), (112, 60), (45, 45, 45), thickness=-1)
        cv2.fillPoly(cleaned, [np.array([[112, 50], [124, 58], [112, 66]], dtype=np.int32)], (45, 45, 45))
        input_path = root / 'cleaned-reference.png'
        ok, encoded = cv2.imencode('.png', cleaned)
        if not ok:
            raise RuntimeError('could not encode synthetic reference')
        encoded.tofile(input_path)

        manifest = {
            'schema_version': '2.0',
            'text_elements': [{
                'id': 'cell-label', 'bbox': [25, 46, 42, 18],
                'x': 47, 'y': 62, 'font_family': 'Arial', 'font_size': 14,
                'coordinate_space': 'pixel',
                'font_weight': 'normal', 'fill': '#141414', 'text_anchor': 'middle',
                'paint_order': 999,
                'runs': [
                    {'content': 'Cell', 'font_family': 'Arial', 'font_size': 14, 'fill': '#141414'},
                    {'content': '2', 'font_family': 'Arial', 'font_size': 9, 'baselineShift': -3, 'fill': '#141414'},
                ],
            }],
        }
        manifest_path = root / 'text-manifest.json'
        manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
        vector_svg = root / 'vector.svg'
        master_svg = root / 'master.svg'
        preview = root / 'preview.png'
        vector_report = root / 'vector-report.json'
        validation_report = root / 'validation-report.json'
        cache = root / 'cache'
        canonical_root = root / 'canonical'
        mode_report = root / 'mode-report.json'
        qa_report = root / 'qa-report.json'
        font_report = root / 'font-report.json'

        run([
            sys.executable, str(scripts / 'prepare_reference.py'), '--source', str(input_path),
            '--output-dir', str(canonical_root), '--text-manifest', str(manifest_path),
        ])
        run([
            sys.executable, str(scripts / 'route_mode.py'), '--image', str(canonical_root / 'canonical.png'),
            '--mode', 'auto', '--report', str(mode_report),
        ])
        run([
            sys.executable, str(scripts / 'qa_compare.py'), '--reference', str(canonical_root / 'canonical.png'),
            '--render', str(canonical_root / 'canonical.png'), '--report', str(qa_report),
        ])
        run([
            sys.executable, str(scripts / 'validate_text_fonts.py'), '--manifest',
            str(canonical_root / 'text-manifest.json'), '--report', str(font_report),
        ])

        run([
            sys.executable, str(scripts / 'vectorize_local.py'), str(input_path),
            '--output-svg', str(vector_svg), '--preview', str(preview), '--report', str(vector_report),
            '--text-manifest', str(manifest_path), '--no-text-inpaint',
            '--colors', '4', '--min-area', '3', '--simplify', '1.2',
        ])

        missing_coordinate = root / 'missing-coordinate.json'
        missing_coordinate.write_text(json.dumps({
            'schema_version': '2.0',
            'text_elements': [{'id': 'bad', 'content': 'Bad', 'x': 10, 'y': 10, 'bbox': [1, 1, 8, 8]}],
        }), encoding='utf-8')
        run_failure([
            sys.executable, str(scripts / 'prepare_reference.py'), '--source', str(input_path),
            '--output-dir', str(root / 'bad-coordinate'), '--text-manifest', str(missing_coordinate),
        ], 'missing required coordinate_space')

        mismatched_candidate = root / 'mismatched-candidate.png'
        ok, mismatch_encoded = cv2.imencode('.png', np.full((60, 100, 3), 255, dtype=np.uint8))
        if not ok:
            raise RuntimeError('could not encode mismatched candidate')
        mismatch_encoded.tofile(mismatched_candidate)
        run_failure([
            sys.executable, str(scripts / 'prepare_reference.py'), '--source', str(input_path),
            '--output-dir', str(root / 'bad-candidate'), '--text-manifest', str(manifest_path),
            '--candidate-cleaned', str(mismatched_candidate),
        ], 'dimensions must match the canonical canvas exactly')
        run([
            sys.executable, str(scripts / 'validate_vector_svg.py'), '--svg', str(vector_svg),
            '--report', str(validation_report),
        ])
        run([
            sys.executable, str(scripts / 'merge_live_text.py'), '--input-svg', str(vector_svg),
            '--text-manifest', str(manifest_path), '--output-svg', str(master_svg),
        ])
        cache_output = run([
            sys.executable, str(scripts / 'prepare_geometry_cache.py'), '--input', str(master_svg),
            '--output-dir', str(cache), '--job-id', 'self_test', '--min-batch-size', '20',
            '--max-batch-size', '50', '--complex-point-threshold', '320', '--max-batch-points', '2200',
        ])
        first_cache_bytes = (cache / 'geometry-cache.json').read_bytes()
        run([
            sys.executable, str(scripts / 'prepare_geometry_cache.py'), '--input', str(master_svg),
            '--output-dir', str(cache), '--job-id', 'self_test', '--min-batch-size', '20',
            '--max-batch-size', '50', '--complex-point-threshold', '320', '--max-batch-points', '2200',
        ])

        svg_text = master_svg.read_text(encoding='utf-8')
        geometry = json.loads((cache / 'geometry-cache.json').read_text(encoding='utf-8-sig'))
        playback = json.loads((cache / 'playback.json').read_text(encoding='utf-8-sig'))
        live_text = [atom for atom in geometry['atoms'] if atom.get('kind') == 'text' and atom.get('text', {}).get('contents') == 'Cell2']
        cleanup = json.loads((canonical_root / 'cleanup-report.json').read_text(encoding='utf-8-sig'))
        mode = json.loads(mode_report.read_text(encoding='utf-8-sig'))
        qa = json.loads(qa_report.read_text(encoding='utf-8-sig'))
        assert '<image' not in svg_text
        assert '<text' in svg_text
        assert '<path' in svg_text
        assert len(live_text) == 1
        assert len(live_text[0]['text']['runs']) == 2
        assert live_text[0]['text']['runs'][1]['baselineShift'] == -3
        assert cleanup['outside_mask_pixel_invariant'] is True
        assert mode['selected_mode'] == 'flat-science'
        assert qa['status'] == 'PASS' and qa['metrics']['ssim'] == 1.0
        assert qa['metrics']['delta_e2000_mean'] == 0.0
        assert json.loads(font_report.read_text(encoding='utf-8-sig'))['status'] == 'PASS'
        assert (cache / 'geometry-cache.json').read_bytes() == first_cache_bytes
        assert playback['schema_version'] == 5
        assert playback['placement_transform'] is None
        assert playback['batches']
        for batch in playback['batches']:
            count = int(batch['atomic_count'])
            if batch['kind'] == 'complex':
                assert count == 1
            elif geometry['total_atoms'] >= 20:
                assert 20 <= count <= 50

        many_svg = root / 'many-atoms.svg'
        many_svg.write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 620 20">\n'
            + ''.join(
                f'<rect id="atom-{index:03d}" x="{index * 10}" y="0" width="8" height="8" fill="#336699"/>\n'
                for index in range(61)
            )
            + '</svg>\n',
            encoding='utf-8',
        )
        many_cache = root / 'many-cache'
        run([
            sys.executable, str(scripts / 'prepare_geometry_cache.py'), '--input', str(many_svg),
            '--output-dir', str(many_cache), '--job-id', 'many_atoms', '--min-batch-size', '20',
            '--max-batch-size', '50', '--complex-point-threshold', '320', '--max-batch-points', '2200',
        ])
        many_playback = json.loads((many_cache / 'playback.json').read_text(encoding='utf-8-sig'))
        assert len(many_playback['batches']) >= 2
        assert all(batch['kind'] == 'normal' and 20 <= int(batch['atomic_count']) <= 50 for batch in many_playback['batches'])

        semantic_manifest = root / 'semantic-manifest.json'
        mouse_mask = np.zeros((120, 200), dtype=np.uint8)
        mouse_mask[10:60, 10:75] = 255
        ok, encoded_mask = cv2.imencode('.png', mouse_mask)
        if not ok:
            raise RuntimeError('could not encode semantic mask')
        encoded_mask.tofile(root / 'mouse-mask.png')
        semantic_manifest.write_text(json.dumps({
            'schema_version': '1.0',
            'objects': [
                {'id': 'panel_a', 'name': 'Panel_A', 'type': 'panel', 'parent_id': 'figure', 'bbox': [0, 0, 200, 120]},
                {'id': 'panel_a.mouse', 'name': 'Mouse', 'type': 'animal', 'parent_id': 'panel_a', 'bbox': [10, 10, 65, 50], 'mask_ref': 'mouse-mask.png', 'confidence': {'segmentation': 0.95, 'classification': 0.9}},
                {'id': 'panel_a.cell', 'name': 'Main_Cell', 'type': 'cell', 'parent_id': 'panel_a', 'bbox': [100, 30, 80, 70], 'confidence': {'segmentation': 0.9, 'classification': 0.92}},
            ],
            'relations': [{'type': 'points_to', 'source_id': 'panel_a.mouse', 'target_id': 'panel_a.cell'}],
        }), encoding='utf-8')
        native_index = root / 'native-index.json'
        native_index.write_text(json.dumps({
            'schema_version': '2.0',
            'render_nodes': [
                {'render_node_id': 'mouse-fill', 'native_type': 'PathItem', 'bounds': [20, 100, 50, 70], 'paint_order': 0, 'appearance_atomic': True, 'appearance_risk': False},
                {'render_node_id': 'cell-fill', 'native_type': 'PathItem', 'bounds': [120, 80, 160, 40], 'paint_order': 1, 'appearance_atomic': True, 'appearance_risk': False},
                {'render_node_id': 'FESILENT_TEXT_label', 'native_type': 'TextFrame', 'bounds': [30, 30, 60, 15], 'paint_order': 2, 'appearance_atomic': True, 'appearance_risk': False},
            ],
        }), encoding='utf-8')
        scene_path = root / 'semantic-scene.json'
        plan_path = root / 'playback-plan.json'
        run([
            sys.executable, str(scripts / 'build_semantic_scene.py'), '--native-index', str(native_index),
            '--canonical-canvas', str(canonical_root / 'canonical-canvas.json'), '--semantic-manifest', str(semantic_manifest),
            '--scene', str(scene_path), '--playback-plan', str(plan_path), '--batch-size', '2',
        ])
        run([
            sys.executable, str(scripts / 'apply_semantic_qa.py'), '--scene', str(scene_path), '--qa-report', str(qa_report),
        ])
        scene = json.loads(scene_path.read_text(encoding='utf-8-sig'))
        plan = json.loads(plan_path.read_text(encoding='utf-8-sig'))
        assignment = {item['render_node_id']: item['semantic_object_id'] for item in scene['memberships']}
        assert scene['acceptance']['coverage'] == 1.0
        assert scene['acceptance']['unique_non_shared_assignment'] is True
        assert scene['acceptance']['physical_grouping_enabled'] is True
        assert assignment['mouse-fill'] == 'panel_a.mouse'
        assert assignment['cell-fill'] == 'panel_a.cell'
        assert assignment['FESILENT_TEXT_label'] == 'editable_text'
        assert next(item for item in scene['memberships'] if item['render_node_id'] == 'mouse-fill')['evidence']['evidence_source'] == 'mask_bbox_proxy'
        assert all(len(batch['render_node_ids']) <= 2 for batch in plan['batches'])
        regional_qa_report = root / 'regional-qa-report.json'
        run([
            sys.executable, str(scripts / 'qa_compare.py'), '--reference', str(canonical_root / 'canonical.png'),
            '--render', str(canonical_root / 'canonical.png'), '--report', str(regional_qa_report), '--regions', str(scene_path),
        ])
        regional_qa = json.loads(regional_qa_report.read_text(encoding='utf-8-sig'))
        assert regional_qa['metrics']['edge_precision'] == 1.0
        assert regional_qa['metrics']['edge_f1'] == 1.0
        assert any(region['id'] == 'panel_a.mouse' for region in regional_qa['regions'])
        print(json.dumps({
            'ok': True,
            'test': 'canonical-multimode-runtime-contract',
            'network_used': False,
            'regions': json.loads(vector_report.read_text(encoding='utf-8'))['regions'],
            'atoms': geometry['total_atoms'],
            'batches': len(playback['batches']),
            'live_text': len(live_text),
            'text_runs': len(live_text[0]['text']['runs']),
            'auto_mode': mode['selected_mode'],
            'batch_contract_counts': [int(batch['atomic_count']) for batch in many_playback['batches']],
            'semantic_objects': len(scene['objects']),
            'semantic_fragments': len(scene['fragments']),
            'semantic_coverage': scene['acceptance']['coverage'],
            'cache_output': cache_output.strip(),
        }, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
