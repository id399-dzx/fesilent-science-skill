"""Build a reviewed, source-bound organelle pilot, not a general image recognizer.

Reference image is user-owned and deliberately NOT bundled. Output stays on the
1080 x 608 parent canvas; bbox is a benchmark region, never a replacement canvas.
"""
import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from compile_native_illustrator_scene import atomic_write, compile_document
from produce_semantic_landmarks import produce


def annotation(source):
    objects = []
    def part(name, role, pts, closed, fill='none', stroke='none', inside=None, semantic=None):
        objects.append(dict(id='healthy_mito.'+name, semantic_id=semantic or 'healthy_mito.membranes',
                            name=name.replace('_',' ').title(), role=role, closed=closed,
                            landmarks=[[655+x,247+y] for x,y in pts], paint_order=len(objects)+1,
                            physical_group_safety=True, fill=fill, stroke=stroke,
                            provenance={'method':'visually-reviewed-reference-landmarks',
                                        'inferred':'subpixel curvature and material shading; no recovered hidden pixels'}))
        if inside: objects[-1]['inside']='healthy_mito.'+inside
    def gradient(colors, angle=70):
        return dict(type='linear-gradient',angle=angle,
                    stops=[dict(offset=i/(len(colors)-1),color=c) for i,c in enumerate(colors)])
    outer=[(9,43),(9,29),(17,17),(31,9),(49,6),(66,8),(79,16),(86,28),(86,40),(77,50),(62,58),(44,62),(26,59),(15,52)]
    inner=[(14,41),(15,29),(23,19),(36,13),(51,11),(65,13),(76,20),(81,30),(80,39),(71,47),(58,54),(43,57),(29,54),(20,48)]
    part('outer_membrane','base_fill',outer,True,gradient(['#DCE7EB','#A5B6D0','#647A9C']),dict(color='#647590',width=.85))
    part('matrix','secondary_fill',inner,True,gradient(['#A9BFD1','#8BA1C0','#B8C7D8']),dict(color='#DDE6EB',width=1.2),'outer_membrane')
    part('lower_rim','shadow',[(17,48),(31,55),(45,58),(61,54),(76,45)],False,
         stroke=dict(color='#506A91',width=1.25,opacity=.55),inside='outer_membrane')
    part('upper_rim','highlight',[(14,31),(21,20),(36,12),(52,10),(67,13),(77,21)],False,
         stroke=dict(color='#F0F3F2',width=1.1,opacity=.85),inside='outer_membrane')
    # Each fold is two editable strokes: membrane edge and membrane lumen.
    # They are structural curves, not fragments extracted by their color.
    folds=[[(22,24),(25,29),(23,34),(25,39),(30,40),(31,36),(28,30),(30,23),(29,20)],
           [(37,17),(36,24),(40,29),(39,34),(37,38),(41,43),(45,41),(46,36),(43,30),(45,24),(43,17)],
           [(53,16),(50,22),(54,28),(54,33),(51,38),(54,44),(60,42),(61,36),(58,30),(60,24),(58,17)],
           [(68,19),(65,24),(68,29),(68,34),(64,39),(67,43),(72,39),(74,33),(71,27),(72,24)]]
    for i, pts in enumerate(folds,1):
        sem=f'healthy_mito.crista_{i:02d}'
        part(f'crista_{i:02d}_edge','structural_line',pts,False,
             stroke=dict(color='#5F7698',width=4.5,cap='round',join='round'),inside='matrix',semantic=sem)
        part(f'crista_{i:02d}_lumen','structural_line',pts,False,
             stroke=dict(color='#D9E1E7',width=2.5,cap='round',join='round'),inside='matrix',semantic=sem)
    part('matrix_glint','highlight',[(27,47),(36,50),(46,50),(56,47)],False,
         stroke=dict(color='#E5ECEF',width=.75,opacity=.7),inside='matrix',semantic='healthy_mito.highlights')
    return dict(schema_version='semantic-landmarks-1.0',scene_id='healthy_mito_pilot',
                intent='refined-redraw',review_status='reviewed',
                source=dict(kind='reference-image',identity=source.name,sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                            benchmark_region=[655,247,94,68],scope='single-organelle-pilot-not-full-figure'),
                coordinate_system=dict(unit='pixel',width=1080,height=608,origin='top-left'),
                budget=dict(max_paths=30,max_anchors=250),parts=objects)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',type=Path,required=True); p.add_argument('--output-dir',type=Path,required=True)
    a=p.parse_args()
    # Compare the complete known identity, never apply this target-specific annotation to another image.
    expected='d8e90b1d887ab53b348f869ecfc9fd35f23f6fb438eb31e8f6ca669dc0e4d716'
    if hashlib.sha256(a.source.read_bytes()).hexdigest()!=expected:
        from PIL import Image, ImageOps
        with Image.open(a.source) as im:
            rgba=ImageOps.exif_transpose(im).convert('RGBA')
            if rgba.size!=(1080,608) or hashlib.sha256(rgba.tobytes()).hexdigest()!='440d44b5b5fe3096f4b5081cd9fae72c63675348727c3cf9e9dff694e3cdc4a1':
                raise ValueError('pilot annotation belongs to the reviewed lactate/aging reference only')
    doc=annotation(a.source); scene,report=produce(doc)
    text=dict(schema_version='2.0',coordinate_space='pixel',text_elements=[])
    atomic_write(a.output_dir/'landmarks.json',doc)
    atomic_write(a.output_dir/'producer-paths.json',scene)
    atomic_write(a.output_dir/'landmark-production-report.json',report)
    atomic_write(a.output_dir/'text-manifest.json',text)
    print(compile_document(scene,a.output_dir/'producer-paths.json',text,a.output_dir))


if __name__=='__main__': main()
