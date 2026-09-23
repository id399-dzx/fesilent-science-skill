"""Optional source-coordinate graphics tracer; live text is handled upstream."""
from __future__ import annotations
import argparse, hashlib, importlib.metadata, json, tempfile
from pathlib import Path
import xml.etree.ElementTree as ET
from PIL import Image
from validate_vector_svg import audit_svg

PRESETS = {
    'detail': dict(filter_speckle=1, color_precision=7, layer_difference=8, length_threshold=3.5),
    'balanced': dict(filter_speckle=4, color_precision=6, layer_difference=16, length_threshold=4.0),
    'line-art': dict(filter_speckle=0, color_precision=8, layer_difference=4, length_threshold=3.5),
}

def trace(source: Path, output: Path, preview: Path, report_path: Path, preset: str) -> dict:
    import vtracer
    version = importlib.metadata.version('vtracer')
    if version != '0.6.12':
        raise ValueError(f'Expected tested vtracer 0.6.12, found {version}; verify API before upgrading')
    paths = [p.resolve() for p in (source, output, preview, report_path)]
    if len(set(paths)) != 4:
        raise ValueError('Source, SVG, prepared-input preview and report must have distinct paths')
    with Image.open(source) as original:
        rgba = original.convert('RGBA')
        if rgba.getextrema()[3][0] != 255:
            raise ValueError('Transparent input needs the existing alpha-aware route; do not flatten silently')
        rgb = rgba.convert('RGB'); width, height = rgb.size
    params = dict(colormode='color', hierarchical='stacked', mode='spline',
                  corner_threshold=60, max_iterations=10, splice_threshold=45,
                  path_precision=6, **PRESETS[preset])
    for p in (output, preview, report_path):p.parent.mkdir(parents=True, exist_ok=True)
    # Conversion happens in isolation: a failed trace cannot replace an existing SVG.
    with tempfile.TemporaryDirectory(prefix='fspp-vtracer-') as tmp:
        clean = Path(tmp)/'graphics.png'; candidate = Path(tmp)/'candidate.svg'
        rgb.save(clean)
        vtracer.convert_image_to_svg_py(str(clean), str(candidate), **params)
        tree = ET.parse(candidate); root = tree.getroot()
        if root.tag.rsplit('}',1)[-1] != 'svg':raise ValueError('Invalid SVG root')
        root.set('viewBox',f'0 0 {width} {height}')
        root.set('width',str(width));root.set('height',str(height))
        geometry = {'path','rect','circle','ellipse','line','polygon','polyline'}
        count=0
        for node in root.iter():
            if node.tag.rsplit('}',1)[-1] in geometry:
                count+=1;node.set('id',f'vt-{count:06d}')
        ET.register_namespace('', 'http://www.w3.org/2000/svg')
        tree.write(candidate,encoding='utf-8',xml_declaration=True)
        validation=audit_svg(candidate,strict_ids=True,allow_raster=False)
        if validation['status']!='PASS':raise ValueError(validation['errors'])
        output.write_bytes(candidate.read_bytes())
    rgb.save(preview)
    report={'ok':True,'engine':'vtracer','version':version,'preset':preset,'parameters':params,
            'network_used':False,'input':str(source.resolve()),'input_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
            'output_svg':str(output.resolve()),'output_sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
            'width':width,'height':height,'regions':count,'preview_role':'prepared_graphics_input_not_render',
            'semantic_topology_verified':False,'visual_qa':'pending'}
    report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input_image',type=Path)
    for key in ('output-svg','preview','report'):p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--preset',choices=PRESETS,default='detail')
    p.add_argument('--graphics-only',action='store_true',help='Declare that readable text was reviewed and removed upstream, or none exists')
    a=p.parse_args()
    if not a.graphics_only:p.error('Use the canonical text-cleanup pipeline first, then --graphics-only')
    print(json.dumps(trace(a.input_image,a.output_svg,a.preview,a.report,a.preset),ensure_ascii=False))
if __name__=='__main__':main()
