"""Source-bound, reviewed object regions -> native Beziers and sampled gradients.

An assisted producer: the reviewer identifies anatomical regions. The algorithm
fits their boundaries and appearance; it does NOT infer anatomy from arbitrary RGB.
Masks are evidence/QA assets, never embedded into the Illustrator drawing.
"""
import argparse
import hashlib
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from compile_native_illustrator_scene import atomic_write, read_json, compile_document
from produce_semantic_landmarks import fit, sample


def region_mask(points, size):
    p = np.asarray(points, dtype=float)
    w, h = size
    if p.ndim != 2 or p.shape[1] != 2 or len(p) < 3 or not np.isfinite(p).all():
        raise ValueError('region requires finite polygon vertices')
    if (p < 0).any() or (p[:, 0] >= w).any() or (p[:, 1] >= h).any():
        raise ValueError('region leaves canonical canvas')
    mask = np.zeros((h, w), np.uint8)
    cv2.fillPoly(mask, [np.round(p).astype(np.int32)], 255)
    if np.count_nonzero(mask) < 16:
        raise ValueError('region too small for appearance fitting')
    return mask


def gradient(rgb, mask, axis):
    a, b = np.asarray(axis, dtype=float)
    vector = b-a
    if not np.isfinite(vector).all() or np.dot(vector, vector) < 1:
        raise ValueError('invalid gradient axis')
    y, x = np.nonzero(mask)
    if len(x) < 16:
        raise ValueError('insufficient unoccluded material samples')
    t = np.clip(((np.column_stack((x, y))-a) @ vector)/np.dot(vector, vector), 0, 1)
    knots = np.linspace(0, 1, 7)
    # Piecewise linear RGB fit. Excluded foreground is never sampled into the base.
    weights = np.maximum(0, 1-np.abs(t[:, None]-knots[None, :])*6)
    smooth = np.diff(np.eye(7), n=2, axis=0)
    strength = max(1, len(x)/100)
    matrix = np.vstack((weights, smooth*strength**.5))
    values = np.vstack((rgb[y, x].astype(float), np.zeros((5, 3))))
    colors = np.clip(np.linalg.lstsq(matrix, values, rcond=None)[0], 0, 255)
    residual = np.abs(weights@colors-rgb[y, x]).mean()
    stops = [dict(offset=float(k), color='#'+''.join(f'{v:02X}' for v in c.round().astype(int)), opacity=1)
             for k, c in zip(knots, colors)]
    return dict(type='linear-gradient', start=a.tolist(), end=b.tolist(), stops=stops), float(residual)


def produce(source, plan, output):
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if plan.get('schema_version') != 'image-object-plan-1.0' or plan.get('review_status') != 'reviewed':
        raise ValueError('requires reviewed image-object-plan-1.0')
    if digest != plan.get('source_sha256'):
        raise ValueError('object plan belongs to another source')
    contract = plan.get('delivery', {})
    if contract != {'target': 'native-vector', 'whole_image_trace_allowed': False, 'raster_texture_allowed': False}:
        raise ValueError('this producer requires the explicit native-vector contract')
    with Image.open(source) as im:
        rgba = ImageOps.exif_transpose(im).convert('RGBA')
    if list(rgba.size) != plan['canvas']:
        raise ValueError('canonical dimensions differ')
    rgb = np.asarray(rgba)[:, :, :3]
    parts = plan['parts']
    if not parts or len({p['id'] for p in parts}) != len(parts):
        raise ValueError('parts must have unique IDs')
    masks = {p['id']: region_mask(p['polygon'], rgba.size) for p in parts}
    output.mkdir(parents=True, exist_ok=True)
    objects, evidence, cases = [], [], []
    for order, part in enumerate(parts):
        if not part.get('observed_structure') or not part.get('inferred_structure'):
            raise ValueError('declare observed and inferred structure for each part')
        mask = masks[part['id']]
        parent = part.get('inside')
        if parent and (parent not in masks or np.any((mask > 0) & (masks[parent] == 0))):
            raise ValueError('subpart lies outside reviewed parent mask')
        exclusion = np.zeros(mask.shape, bool)
        for excluded in part.get('exclude_samples', []):
            if excluded not in masks or excluded == part['id']:
                raise ValueError('invalid material exclusion')
            exclusion |= masks[excluded] > 0
        fitting = (mask > 0) & ~exclusion
        fill, mae = gradient(rgb, fitting, part['gradient_axis'])
        path = fit(part['polygon'], True, tension=0.45, corners=part.get('corners', []))
        curve_mask = region_mask(sample(path, 16), rgba.size)
        if parent and np.any((curve_mask > 0) & (masks[parent] == 0)):
            raise ValueError('fitted subpart curve leaves parent; revise reviewed region')
        mask_path = output/(part['id']+'.mask.png')
        Image.fromarray(mask).save(mask_path)
        area = int(np.count_nonzero(mask))
        provenance = dict(method='reviewed-image-region-to-native-bezier', renderer='semantic-path',
                          source_sha256=digest, mask_sha256=hashlib.sha256(mask.tobytes()).hexdigest(),
                          observed=part['observed_structure'], inferred=part['inferred_structure'],
                          excluded_foreground=part.get('exclude_samples', []),
                          material='opaque-composited-RGB-piecewise-linear-fit')
        objects.append(dict(id=part['id'], name=part['id'], kind='path', closed=True,
                            semantic_id=plan['object_id'], role=part['role'], paint_order=order,
                            physical_group_safety=True, path=path, fill=fill, stroke='none',
                            provenance=provenance))
        evidence.append(dict(object_id=part['id'], renderer='semantic-path', mask_ref=str(mask_path.resolve()),
                             mask_area=area, material_sample_count=int(fitting.sum()),
                             material_sample_mae_rgb=mae, path_anchor_count=len(part['polygon']),
                             mask_curve_iou=float(np.count_nonzero((mask>0)&(curve_mask>0))/np.count_nonzero((mask>0)|(curve_mask>0)))))
        for kind in ('hide', 'move', 'recolor'):
            cases.append(dict(id=part['id'].replace('.', '_')+'_'+kind, object_id=part['id'],
                              kind=kind, dx=30, dy=0, color='#00A0CC',mask_ref=str(mask_path.resolve())))
    union = np.logical_or.reduce([m > 0 for m in masks.values()])
    for kind in ('hide','move'):
        cases.append(dict(id='whole_object_'+kind,object_id=plan['object_id'],semantic_id=plan['object_id'],
                          kind=kind,dx=220,dy=0,mask_ref=str((output/(parts[0]['id']+'.mask.png')).resolve())))
    scene = dict(schema_version='illustrator-semantic-paths-1.0', scene_id=plan['object_id'],
                 coordinate_system=dict(unit='pixel', origin='top-left', width=rgba.width, height=rgba.height),
                 source=dict(kind='reference-image', identity=str(source), sha256=digest,
                             scope='single-object-pilot', benchmark_region=plan['evaluation_bbox']), objects=objects)
    report = dict(status='PRODUCED_NOT_ACCEPTED', scope='single-object-pilot', automatic_anatomy_inference=False,
                  source_sha256=digest, canonical_rgba_sha256=hashlib.sha256(rgba.tobytes()).hexdigest(),
                  delivery=contract, objects=evidence,
                  renderer_counts={'semantic-path': len(objects), 'native-mesh': 0, 'image-trace': 0, 'raster-texture': 0},
                  renderer_union_mask_area={'semantic-path':int(union.sum()), 'image-trace':0, 'raster-texture':0},
                  source_canvas_coverage=float(union.mean()),
                  foreground_removal_from_source='NOT_PERFORMED',
                  underlay_reconstruction='NOT_VERIFIED', no_ghost_status='NOT_VERIFIED',
                  save_reopen_status='NOT_VERIFIED', visual_fidelity_status='NOT_CALIBRATED')
    atomic_write(output/'producer-paths.json', scene)
    atomic_write(output/'production-report.json', report)
    atomic_write(output/'edit-cases.json', dict(cases=cases))
    text = dict(schema_version='2.0', text_elements=[], scope='single-object-no-text')
    atomic_write(output/'text-manifest.json', text)
    compile_document(scene, output/'producer-paths.json', text, output)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source', 'plan', 'output-dir'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    report = produce(args.source, read_json(args.plan), args.output_dir)
    print(report['status'])
