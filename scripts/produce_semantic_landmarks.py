#!/usr/bin/env python3
"""Reviewed semantic landmarks -> editable cubic paths, not color quantization.

This is a deterministic fitting stage, NOT an image segmentation model. Coordinates
must already describe the subject's meaningful parts. Reject unsupported geometry
instead of silently falling back to a whole-image trace.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

from compile_native_illustrator_scene import (
    atomic_write, canonical_hash, normalize_object, read_json,
)


def fit(points, closed, tension=0.65, corners=()):
    """Interpolating cubic Hermite spline with local chord-limited handles.

    One landmark is one final anchor. Open endpoints use one-sided tangents;
    closed endpoints share a tangent. Explicit corners keep collapsed handles.
    No RDP/area pruning: small structures are never removed automatically.
    """
    pts = [tuple(float(v) for v in p) for p in points]
    if any(len(p) != 2 or not all(math.isfinite(v) for v in p) for p in pts):
        raise ValueError('landmarks must be finite [x,y] pairs')
    if closed and len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    if len(pts) < (3 if closed else 2):
        raise ValueError('too few landmarks')
    if not math.isfinite(tension) or not 0 <= tension <= 1:
        raise ValueError('tension must be within [0,1]')
    if any(pts[i] == pts[i-1] for i in range(1, len(pts))):
        raise ValueError('consecutive duplicate landmarks')
    if any(not isinstance(i, int) or i < 0 or i >= len(pts) for i in corners):
        raise ValueError('corner index out of range')
    tangents = []
    for i, p in enumerate(pts):
        prev = pts[(i-1) % len(pts)] if closed or i else p
        nxt = pts[(i+1) % len(pts)] if closed or i < len(pts)-1 else p
        vx, vy = nxt[0]-prev[0], nxt[1]-prev[1]
        length = math.hypot(vx, vy)
        chords = [math.dist(p, q) for q in (prev, nxt) if q != p]
        reach = min(length*tension/6, min(chords)/3) if length and i not in corners else 0
        tangents.append((vx/length*reach, vy/length*reach) if length else (0, 0))
    result = [{'cmd': 'M', 'x': pts[0][0], 'y': pts[0][1]}]
    for i in range(len(pts) if closed else len(pts)-1):
        j = (i+1) % len(pts)
        result.append({'cmd': 'C', 'c1x': pts[i][0]+tangents[i][0],
                       'c1y': pts[i][1]+tangents[i][1],
                       'c2x': pts[j][0]-tangents[j][0], 'c2y': pts[j][1]-tangents[j][1],
                       'x': pts[j][0], 'y': pts[j][1]})
    if closed:
        result.append({'cmd': 'Z'})
    return result


def sample(path, subdivisions=32):
    """Samples used for a conservative diagnostic, not a clipping proof."""
    p = (path[0]['x'], path[0]['y'])
    output = [p]
    for c in path[1:]:
        if c['cmd'] == 'Z':
            continue
        q = (c['x'], c['y'])
        if c['cmd'] == 'C':
            for step in range(1, subdivisions+1):
                t = step/subdivisions
                output.append(tuple((1-t)**3*p[k]+3*(1-t)**2*t*c[['c1x','c1y'][k]]+
                                    3*(1-t)*t*t*c[['c2x','c2y'][k]]+t**3*q[k] for k in range(2)))
        else:
            output.append(q)
        p = q
    return output


def produce(doc):
    if doc.get('schema_version') != 'semantic-landmarks-1.0':
        raise ValueError('unsupported landmark schema')
    if doc.get('review_status') != 'reviewed':
        raise ValueError('review landmarks, semantic membership and inferred parts first')
    if doc.get('intent') not in ('refined-redraw', 'faithful-reconstruction'):
        raise ValueError('declare refined-redraw or faithful-reconstruction intent')
    canvas = doc['coordinate_system']
    if canvas.get('unit') != 'pixel' or canvas.get('origin') != 'top-left':
        raise ValueError('canonical top-left pixel coordinates required')
    width, height = float(canvas['width']), float(canvas['height'])
    if not all(math.isfinite(v) and v > 0 for v in (width, height)):
        raise ValueError('invalid canvas')
    budget = doc.get('budget', {})
    max_paths, max_anchors = int(budget.get('max_paths', 200)), int(budget.get('max_anchors', 3000))
    if max_paths < 1 or max_anchors < 3:
        raise ValueError('invalid complexity budget')
    objects, ids, order, anchors = [], set(), set(), 0
    for part in doc.get('parts', []):
        if part['id'] in ids or part['paint_order'] in order:
            raise ValueError('duplicate object id or paint order')
        ids.add(part['id']); order.add(part['paint_order'])
        if not part.get('semantic_id') or not part.get('provenance'):
            raise ValueError('every part requires semantic membership and provenance')
        path = fit(part['landmarks'], part['closed'], float(part.get('tension', .65)), part.get('corners', []))
        anchors += len(path)-2*int(part['closed'])
        # Use the complete Bezier control hull: no off-canvas geometry is silently cropped.
        for c in path:
            for x, y in (('x','y'), ('c1x','c1y'), ('c2x','c2y')):
                if x in c and not (0 <= c[x] <= width and 0 <= c[y] <= height):
                    raise ValueError(f"{part['id']}: curve leaves canonical canvas")
        obj = {k:v for k,v in part.items() if k not in ('landmarks','tension','corners','inside')}
        obj.update(kind='path', path=path)
        normalize_object(obj, len(objects))
        objects.append(obj)
    if not objects or len(objects) > max_paths or anchors > max_anchors:
        raise ValueError('empty scene or complexity budget exceeded; review region, do not silently flatten')
    # Samples catch obvious spill. They are NOT an analytic intersection guarantee.
    # Illustrator render/edit QA remains required, including stroke footprints.
    import cv2
    import numpy as np
    by_id = {o['id']: o for o in objects}
    containment = []
    for part, obj in zip(doc['parts'], objects):
        parent_id = part.get('inside')
        if not parent_id:
            continue
        parent = by_id.get(parent_id)
        if parent is None or not parent['closed'] or parent_id == obj['id']:
            raise ValueError('inside must reference another closed silhouette')
        boundary = np.asarray(sample(parent['path']), dtype=np.float32)
        distances = [cv2.pointPolygonTest(boundary, p, True) for p in sample(obj['path'])]
        stroke = obj.get('stroke') or {}
        margin = float(stroke.get('width', 0))/2 if isinstance(stroke, dict) else 0
        minimum = min(distances)
        if minimum < margin + .1:
            raise ValueError(f"{obj['id']}: sampled stroke/fill spills outside {parent_id}; revise landmarks")
        containment.append({'object_id': obj['id'], 'inside': parent_id, 'minimum_sampled_clearance': minimum,
                            'test': 'sampled-only-not-exact-clipping'})
    scene = {'schema_version':'illustrator-semantic-paths-1.0', 'scene_id':doc['scene_id'],
             'source':doc['source'], 'coordinate_system':canvas, 'objects':objects}
    report = {'schema_version':'1.0', 'status':'STRUCTURE_READY', 'intent':doc['intent'],
              'annotation_hash':canonical_hash(doc), 'object_count':len(objects), 'anchor_count':anchors,
              'color_quantization':False, 'automatic_segmentation':False, 'containment':containment,
              'requires_illustrator_visual_and_edit_qa':True, 'reference_similarity_pass':False}
    return scene, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--landmarks', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    scene, report = produce(read_json(args.landmarks))
    atomic_write(args.output_dir/'producer-paths.json', scene)
    atomic_write(args.output_dir/'landmark-production-report.json', report)
    print(f"Produced {report['object_count']} semantic paths; Illustrator QA required.")


if __name__ == '__main__':
    main()
