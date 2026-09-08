"""Validate an existing vector asset for native Illustrator playback; never vectorize it."""
import argparse
import hashlib
import json
import math
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from compile_native_illustrator_scene import atomic_write, require_id, reject_unknown

ALLOWED = {'svg', 'g', 'defs', 'path', 'rect', 'ellipse', 'circle', 'line', 'polyline',
           'polygon', 'text', 'tspan', 'linearGradient', 'radialGradient', 'stop', 'clipPath'}


def playback_actions(units, contour_ids):
    """Presentation only: never mutate paint order or put text before artwork."""
    actions = []
    owners = list(dict.fromkeys(u['semantic_id'] for u in units if u['role'] != 'text'))
    for owner in owners:
        members = [u for u in units if u['semantic_id'] == owner and u['role'] != 'text']
        for u in members:
            if u['id'] in contour_ids:
                actions.append(dict(id=u['id'], stage='contour'))
            elif u['role'] in {'structure', 'connector'}:
                actions.append(dict(id=u['id'], stage='final'))
        for u in members:
            if u['id'] in contour_ids or u['role'] not in {'structure', 'connector'}:
                actions.append(dict(id=u['id'], stage='final'))
    actions.extend(dict(id=u['id'], stage='final') for u in units if u['role'] == 'text')
    return actions


def contour_candidates(asset, units):
    # AI may carry effects/masks not exposed by the DOM. Do not strip its style.
    if asset.suffix.lower() != '.svg':
        return []
    root = ET.fromstring(asset.read_bytes())
    direct = {e.get('id'): e for e in root}
    candidates = []
    for u in units:
        e = direct.get(u['id'])
        if e is None:
            continue  # Illustrator's exact coverage/name gate remains authoritative.
        has_text = any(n.tag.split('}')[-1] in {'text', 'tspan'} for n in e.iter())
        if has_text != (u['role'] == 'text'):
            raise ValueError('Text-containing units must have role text: ' + u['id'])
        if (e.tag.split('}')[-1] in {'path', 'rect', 'ellipse', 'circle', 'polygon', 'polyline', 'line'}
                and not list(e) and not e.get('clip-path') and not root.get('clip-path')
                and u['role'] in {'body', 'detail', 'structure', 'connector'}):
            candidates.append(u['id'])
    return candidates


def validate_svg(path, width, height):
    raw = path.read_bytes()
    if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('DTD/entities are forbidden')
    root = ET.fromstring(raw)
    if root.tag.split('}')[-1] != 'svg':
        raise ValueError('SVG root required')
    def dim(value):
        if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?(?:px)?', value or ''):
            raise ValueError('SVG width/height must be explicit unitless or px values')
        return float(value.removesuffix('px'))
    if (dim(root.get('width')), dim(root.get('height'))) != (width, height):
        raise ValueError('SVG dimensions must equal canonical dimensions')
    if [float(v) for v in re.split(r'[ ,]+', root.get('viewBox', '').strip())] != [0, 0, width, height]:
        raise ValueError('SVG viewBox must be 0 0 canonical-width canonical-height')
    ids, refs = set(), []
    for e in root.iter():
        if e.tag.split('}')[-1] not in ALLOWED:
            raise ValueError('Unsupported SVG element: ' + e.tag)
        for attr, value in e.attrib.items():
            key = attr.split('}')[-1]
            if key.lower().startswith('on') or key in {'style', 'href', 'filter', 'base'}:
                raise ValueError('Scripts, CSS, href and filters are forbidden')
            if re.search(r'url\s*\(', value, re.I):
                if not re.fullmatch(r'url\(#[A-Za-z_][A-Za-z0-9_.:-]*\)', value):
                    raise ValueError('Only exact local paint references are supported')
                refs.append(value[5:-1])
        if e.get('id'):
            if e.get('id') in ids:
                raise ValueError('Duplicate SVG ID')
            ids.add(e.get('id'))
    if set(refs) - ids:
        raise ValueError('Unresolved SVG paint reference')


def prepare(asset, manifest, output):
    reject_unknown(manifest, {'schema_version', 'source_sha256', 'canvas', 'units', 'fonts'}, 'cache manifest')
    if manifest.get('schema_version') != 'vector-cache-playback-1.0':
        raise ValueError('Unsupported cache manifest')
    asset = Path(asset).resolve()
    if asset.suffix.lower() not in {'.svg', '.ai'}:
        raise ValueError('Only authored SVG or native AI caches are accepted')
    digest = hashlib.sha256(asset.read_bytes()).hexdigest()
    if manifest.get('source_sha256') != digest:
        raise ValueError('Source SHA-256 mismatch')
    canvas = manifest['canvas']
    reject_unknown(canvas, {'width', 'height'}, 'canvas')
    for v in (canvas['width'], canvas['height']):
        if type(v) not in (int, float) or not math.isfinite(v) or v != int(v) or not 1 <= v <= 16383:
            raise ValueError('Canonical size must be finite integer pixels in 1..16383')
    units, ids, orders = manifest['units'], set(), set()
    if not isinstance(units, list) or not units:
        raise ValueError('Explicit nonempty appearance-atomic units required')
    for u in units:
        reject_unknown(u, {'id', 'semantic_id', 'paint_order', 'role'}, 'unit')
        require_id(u['id'], 'unit.id'); require_id(u['semantic_id'], 'semantic_id')
        if u['id'] in ids or type(u['paint_order']) is not int or u['paint_order'] in orders:
            raise ValueError('Duplicate ID/order or noninteger paint order')
        if u['role'] not in {'body', 'structure', 'material', 'detail', 'text', 'connector'}:
            raise ValueError('Unsupported unit role')
        ids.add(u['id']); orders.add(u['paint_order'])
    fonts = manifest.get('fonts', [])
    if not isinstance(fonts, list) or any(not isinstance(f, str) or not f for f in fonts):
        raise ValueError('fonts must be Illustrator PostScript font names')
    if asset.suffix.lower() == '.svg':
        validate_svg(asset, canvas['width'], canvas['height'])
    contour_ids = contour_candidates(asset, units)
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    cached = output / ('source-cache' + asset.suffix.lower())
    shutil.copyfile(asset, cached)
    units = sorted(units, key=lambda u: u['paint_order'])
    owners = list(dict.fromkeys(u['semantic_id'] for u in units))
    config = dict(source=str(cached).replace('\\', '/'), output=str(output).replace('\\', '/'),
                  canvas=canvas, units=units, fonts=fonts, source_sha256=digest,
                  contour_ids=contour_ids, actions=playback_actions(units, contour_ids),
                  reveal_order=[u['id'] for owner in owners for u in units if u['semantic_id'] == owner])
    atomic_write(output / 'cache-plan.json', config)
    return config


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--asset', type=Path, required=True)
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(prepare(a.asset, json.loads(a.manifest.read_text(encoding='utf-8-sig')), a.output)))
