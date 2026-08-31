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
    for runtime_name in ("cell_lct_cached_runtime.jsx", "reference_fidelity_runtime.jsx", "semantic_editor.jsx", "hybrid_qa_runtime.jsx"):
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
            }, {
                'id': 'multiline-label', 'content': 'Line one\nLine two', 'bbox': [128, 68, 58, 36],
                'x': 130, 'y': 82, 'font_family': 'Arial', 'font_size': 12,
                'coordinate_space': 'pixel', 'fill': '#141414', 'paint_order': 1000,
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
        channel_plan = root / 'channel-plan.json'
        qa_report = root / 'qa-report.json'
        font_report = root / 'font-report.json'
        live_text_report = root / 'live-text-report.json'
        job_state = root / 'job-state.json'
        artifact_ledger = root / 'artifact-ledger.json'

        run([
            sys.executable, str(scripts / 'prepare_reference.py'), '--source', str(input_path),
            '--output-dir', str(canonical_root), '--text-manifest', str(manifest_path),
        ])
        run([
            sys.executable, str(scripts / 'route_mode.py'), '--image', str(canonical_root / 'canonical.png'),
            '--mode', 'auto', '--report', str(mode_report),
        ])
        run([
            sys.executable, str(scripts / 'build_channel_plan.py'), '--image', str(canonical_root / 'canonical.png'),
            '--mode-report', str(mode_report), '--text-manifest', str(canonical_root / 'text-manifest.json'),
            '--output', str(channel_plan),
        ])
        run([sys.executable, str(scripts / 'job_contract.py'), 'init', '--state', str(job_state), '--ledger', str(artifact_ledger),
             '--job-id', 'self-test-job', '--source', str(input_path), '--requested-mode', 'auto'])
        run([sys.executable, str(scripts / 'job_contract.py'), 'advance', '--state', str(job_state), '--status', 'INPUT_PREPARED'])
        run([sys.executable, str(scripts / 'job_contract.py'), 'record', '--ledger', str(artifact_ledger), '--role', 'canonical-image',
             '--path', str(canonical_root / 'canonical.png'), '--producer', 'self-test'])
        run([sys.executable, str(scripts / 'job_contract.py'), 'validate', '--ledger', str(artifact_ledger)])
        run_failure([sys.executable, str(scripts / 'job_contract.py'), 'advance', '--state', str(job_state), '--status', 'TEXT_VALIDATED'],
                    'non-adjacent phase transition')
        tamper_target = root / 'tamper-check.txt'; tamper_target.write_text('original', encoding='utf-8')
        run([sys.executable, str(scripts / 'job_contract.py'), 'record', '--ledger', str(artifact_ledger), '--role', 'tamper-check',
             '--path', str(tamper_target), '--producer', 'self-test'])
        tamper_target.write_text('changed', encoding='utf-8')
        run_failure([sys.executable, str(scripts / 'job_contract.py'), 'validate', '--ledger', str(artifact_ledger)], 'sha256-mismatch')
        run([sys.executable, str(scripts / 'job_contract.py'), 'record', '--ledger', str(artifact_ledger), '--role', 'tamper-check',
             '--path', str(tamper_target), '--producer', 'self-test'])
        run([sys.executable, str(scripts / 'job_contract.py'), 'validate', '--ledger', str(artifact_ledger)])
        run([sys.executable, str(scripts / 'job_contract.py'), 'fail', '--state', str(job_state), '--reason', 'synthetic failure'])
        run([sys.executable, str(scripts / 'job_contract.py'), 'resume', '--state', str(job_state)])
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
        run([
            sys.executable, str(scripts / 'validate_live_text_layer.py'), '--manifest', str(manifest_path),
            '--cache', str(cache / 'geometry-cache.json'), '--report', str(live_text_report),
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
        multiline_text = [atom for atom in geometry['atoms'] if atom.get('kind') == 'text' and atom.get('sourceId') == 'multiline-label']
        cleanup = json.loads((canonical_root / 'cleanup-report.json').read_text(encoding='utf-8-sig'))
        knockout = json.loads((canonical_root / 'text-knockout-report.json').read_text(encoding='utf-8-sig'))
        mode = json.loads(mode_report.read_text(encoding='utf-8-sig'))
        whole_channel_plan = json.loads(channel_plan.read_text(encoding='utf-8-sig'))
        qa = json.loads(qa_report.read_text(encoding='utf-8-sig'))
        assert '<image' not in svg_text
        assert '<text' in svg_text
        assert '<path' in svg_text
        assert len(live_text) == 1
        assert len(multiline_text) == 1 and multiline_text[0]['text']['contents'] == 'Line one\nLine two'
        assert len(live_text[0]['text']['runs']) == 2
        assert live_text[0]['text']['runs'][1]['baselineShift'] == -3
        assert cleanup['outside_mask_pixel_invariant'] is True
        assert knockout['status'] == 'PASS'
        assert all(item['safety_padding_pixels'] >= 2 for item in knockout['elements'])
        assert json.loads(live_text_report.read_text(encoding='utf-8-sig'))['one_manifest_entry_per_text_frame'] is True
        assert mode['selected_mode'] == 'flat-science'
        assert whole_channel_plan['recommended_execution_mode'] == 'flat-science'
        assert whole_channel_plan['mixed_routing_detected'] is False
        assert any(channel['renderer'] == 'live-text' for channel in whole_channel_plan['channels'])
        assert json.loads(job_state.read_text(encoding='utf-8-sig'))['status'] == 'INPUT_PREPARED'
        assert len(json.loads(artifact_ledger.read_text(encoding='utf-8-sig'))['artifacts']) == 2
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

        native_text_index = root / 'native-text-index.json'
        native_text_index.write_text(json.dumps({
            'schema_version': '2.0',
            'render_nodes': [
                {'render_node_id': 'FESILENT_TEXT_cell-label', 'native_type': 'TextFrame', 'text_content': 'Cell2'},
                {'render_node_id': 'FESILENT_TEXT_multiline-label', 'native_type': 'TextFrame', 'text_content': 'Line one\rLine two'},
            ],
            'live_text_contract': {'status': 'PASS', 'normal_text_source': 'manifest-only', 'expected_count': 2, 'created_count': 2},
        }), encoding='utf-8')
        run([sys.executable, str(scripts / 'validate_live_text_layer.py'), '--manifest', str(manifest_path),
             '--cache', str(native_text_index), '--report', str(root / 'native-live-text-report.json')])
        duplicate_native = json.loads(native_text_index.read_text(encoding='utf-8'))
        duplicate_native['render_nodes'].append(dict(duplicate_native['render_nodes'][0]))
        duplicate_native_path = root / 'duplicate-native-text-index.json'
        duplicate_native_path.write_text(json.dumps(duplicate_native), encoding='utf-8')
        run_failure([sys.executable, str(scripts / 'validate_live_text_layer.py'), '--manifest', str(manifest_path),
                     '--cache', str(duplicate_native_path), '--report', str(root / 'duplicate-live-text-report.json')],
                    'duplicate live text frames')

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
                {'id': 'panel_a.mouse', 'name': 'Mouse', 'type': 'animal', 'parent_id': 'panel_a', 'bbox': [10, 10, 65, 50], 'mask_ref': 'mouse-mask.png', 'renderer': 'reference-fidelity', 'paint_order': 1, 'confidence': {'segmentation': 0.95, 'classification': 0.9}},
                {'id': 'panel_a.cell', 'name': 'Main_Cell', 'type': 'cell', 'parent_id': 'panel_a', 'bbox': [100, 30, 80, 70], 'mask_policy': 'bbox', 'renderer': 'flat-science', 'paint_order': 2, 'confidence': {'segmentation': 0.9, 'classification': 0.92}},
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
        mixed_channel_plan_path = root / 'mixed-channel-plan.json'
        run([sys.executable, str(scripts / 'build_channel_plan.py'), '--image', str(canonical_root / 'canonical.png'),
             '--mode-report', str(mode_report), '--text-manifest', str(canonical_root / 'text-manifest.json'),
             '--semantic-manifest', str(semantic_manifest), '--output', str(mixed_channel_plan_path)])
        hybrid_assets = root / 'hybrid-assets'
        run([sys.executable, str(scripts / 'prepare_hybrid_assets.py'), '--cleaned-image', str(canonical_root / 'cleaned.png'),
             '--channel-plan', str(mixed_channel_plan_path), '--semantic-manifest', str(semantic_manifest), '--output-dir', str(hybrid_assets)])
        unsafe_order_manifest = root / 'unsafe-order-manifest.json'
        unsafe_order = json.loads(semantic_manifest.read_text(encoding='utf-8'))
        next(item for item in unsafe_order['objects'] if item['id'] == 'panel_a.cell')['paint_order'] = 0
        unsafe_order_manifest.write_text(json.dumps(unsafe_order), encoding='utf-8')
        unsafe_order_plan = root / 'unsafe-order-plan.json'
        run([sys.executable, str(scripts / 'build_channel_plan.py'), '--image', str(canonical_root / 'canonical.png'),
             '--mode-report', str(mode_report), '--text-manifest', str(canonical_root / 'text-manifest.json'),
             '--semantic-manifest', str(unsafe_order_manifest), '--output', str(unsafe_order_plan)])
        run_failure([sys.executable, str(scripts / 'prepare_hybrid_assets.py'), '--cleaned-image', str(canonical_root / 'cleaned.png'),
                     '--channel-plan', str(unsafe_order_plan), '--semantic-manifest', str(unsafe_order_manifest),
                     '--output-dir', str(root / 'unsafe-order-assets')], 'paint after every fidelity object')
        escaping_manifest = root / 'escaping-mask-manifest.json'
        escaping = json.loads(semantic_manifest.read_text(encoding='utf-8'))
        cell_object = next(item for item in escaping['objects'] if item['id'] == 'panel_a.cell')
        cell_object.pop('mask_policy', None)
        cell_object['mask_ref'] = '../outside-mask.png'
        escaping_manifest.write_text(json.dumps(escaping), encoding='utf-8')
        escaping_plan = root / 'escaping-mask-plan.json'
        run([sys.executable, str(scripts / 'build_channel_plan.py'), '--image', str(canonical_root / 'canonical.png'),
             '--mode-report', str(mode_report), '--text-manifest', str(canonical_root / 'text-manifest.json'),
             '--semantic-manifest', str(escaping_manifest), '--output', str(escaping_plan)])
        run_failure([sys.executable, str(scripts / 'prepare_hybrid_assets.py'), '--cleaned-image', str(canonical_root / 'cleaned.png'),
                     '--channel-plan', str(escaping_plan), '--semantic-manifest', str(escaping_manifest),
                     '--output-dir', str(root / 'escaping-mask-assets')], 'escapes the semantic manifest directory')
        transparent_svg = root / 'transparent-overlay.svg'
        run([sys.executable, str(scripts / 'vectorize_local.py'), str(hybrid_assets / 'flat-overlay.png'),
             '--output-svg', str(transparent_svg), '--preview', str(root / 'transparent-preview.png'),
             '--report', str(root / 'transparent-report.json'), '--transparent-background', '--no-text-inpaint',
             '--colors', '4', '--min-area', '3', '--simplify', '1.2'])
        run([sys.executable, str(scripts / 'validate_vector_svg.py'), '--svg', str(transparent_svg),
             '--report', str(root / 'transparent-validation.json')])
        run([
            sys.executable, str(scripts / 'apply_semantic_qa.py'), '--scene', str(scene_path), '--qa-report', str(qa_report),
        ])
        scene = json.loads(scene_path.read_text(encoding='utf-8-sig'))
        plan = json.loads(plan_path.read_text(encoding='utf-8-sig'))
        mixed_channel_plan = json.loads(mixed_channel_plan_path.read_text(encoding='utf-8-sig'))
        hybrid_report = json.loads((hybrid_assets / 'hybrid-assets-report.json').read_text(encoding='utf-8-sig'))
        assignment = {item['render_node_id']: item['semantic_object_id'] for item in scene['memberships']}
        assert scene['acceptance']['coverage'] == 1.0
        assert scene['acceptance']['unique_non_shared_assignment'] is True
        assert scene['acceptance']['physical_grouping_enabled'] is True
        assert assignment['mouse-fill'] == 'panel_a.mouse'
        assert assignment['cell-fill'] == 'panel_a.cell'
        assert assignment['FESILENT_TEXT_label'] == 'editable_text'
        assert next(item for item in scene['memberships'] if item['render_node_id'] == 'mouse-fill')['evidence']['evidence_source'] == 'mask_bbox_proxy'
        assert all(len(batch['render_node_ids']) <= 2 for batch in plan['batches'])
        assert mixed_channel_plan['mixed_routing_detected'] is True
        assert mixed_channel_plan['mixed_execution_enabled'] is False
        assert hybrid_report['recomposition_exact'] is True and hybrid_report['paint_order_safe'] is True
        assert '<rect id="background"' not in transparent_svg.read_text(encoding='utf-8')
        regional_qa_report = root / 'regional-qa-report.json'
        run([
            sys.executable, str(scripts / 'qa_compare.py'), '--reference', str(canonical_root / 'canonical.png'),
            '--render', str(canonical_root / 'canonical.png'), '--report', str(regional_qa_report), '--regions', str(scene_path),
        ])
        regional_qa = json.loads(regional_qa_report.read_text(encoding='utf-8-sig'))
        assert regional_qa['metrics']['edge_precision'] == 1.0
        assert regional_qa['metrics']['edge_f1'] == 1.0
        assert any(region['id'] == 'panel_a.mouse' for region in regional_qa['regions'])
        correction_plan_path = root / 'correction-plan.json'
        run([sys.executable, str(scripts / 'localize_semantic_differences.py'), '--reference', str(canonical_root / 'canonical.png'),
             '--render', str(canonical_root / 'canonical.png'), '--regions', str(semantic_manifest), '--qa-report', str(regional_qa_report),
             '--output', str(correction_plan_path)])
        correction_plan = json.loads(correction_plan_path.read_text(encoding='utf-8-sig'))
        assert correction_plan['automatic_application_allowed'] is False
        alignment_reference = np.full((80, 80, 3), 255, dtype=np.uint8)
        alignment_render = alignment_reference.copy()
        cv2.rectangle(alignment_reference, (20, 22), (36, 42), (20, 20, 20), thickness=-1)
        cv2.rectangle(alignment_render, (25, 22), (41, 42), (20, 20, 20), thickness=-1)
        for path, image in ((root / 'alignment-reference.png', alignment_reference), (root / 'alignment-render.png', alignment_render)):
            ok, payload = cv2.imencode('.png', image)
            if not ok:
                raise RuntimeError('could not encode alignment fixture')
            payload.tofile(path)
        alignment_regions = root / 'alignment-regions.json'
        alignment_regions.write_text(json.dumps({'objects': [{'id': 'shifted-cell', 'type': 'cell', 'bbox': [14, 16, 34, 34]}]}), encoding='utf-8')
        alignment_plan_path = root / 'alignment-plan.json'
        run([sys.executable, str(scripts / 'localize_semantic_differences.py'), '--reference', str(root / 'alignment-reference.png'),
             '--render', str(root / 'alignment-render.png'), '--regions', str(alignment_regions), '--output', str(alignment_plan_path),
             '--max-shift', '8', '--min-improvement', '0.02'])
        alignment_plan = json.loads(alignment_plan_path.read_text(encoding='utf-8-sig'))
        assert alignment_plan['safe_move_candidate_count'] == 1
        assert alignment_plan['candidates'][0]['suggested_translation']['dx'] == -5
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
            'channel_plan_mixed_detection': mixed_channel_plan['mixed_routing_detected'],
            'hybrid_recomposition_exact': hybrid_report['recomposition_exact'],
            'job_state_resume': json.loads(job_state.read_text(encoding='utf-8-sig'))['status'],
            'batch_contract_counts': [int(batch['atomic_count']) for batch in many_playback['batches']],
            'semantic_objects': len(scene['objects']),
            'semantic_fragments': len(scene['fragments']),
            'semantic_coverage': scene['acceptance']['coverage'],
            'cache_output': cache_output.strip(),
        }, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
