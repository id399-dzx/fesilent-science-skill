"""Build the source-bound fold-06 transactional replacement pilot plan."""
import argparse,hashlib,json,sys
from pathlib import Path
import cv2,numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from fit_native_mesh import atomic,geometry_mask

def note(job,obj):
    payload={'job_id':job,'object_id':obj['id'],'semantic_id':obj['semantic_id'],'role':obj['role'],'paint_order':obj['paint_order']}
    return json.dumps(payload,separators=(',',':'),ensure_ascii=False)

def target(job,obj,action):
    value=note(job,obj)
    stroke=obj.get('style',{}).get('stroke',{});padding=3+float(stroke.get('width',0))/2 if stroke.get('type')!='none' else 3
    return {'action':action,'object_id':obj['id'],'expected_name':'FESILENT_NATIVE__'+obj['id'],'expected_note':value,'expected_note_sha256':hashlib.sha256(value.encode()).hexdigest(),'bbox':obj['bbox'],'qa_padding':padding}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('canonical','scene','baseline_ai','output'):p.add_argument('--'+name.replace('_','-'),type=Path,required=True)
    a=p.parse_args();scene=json.loads(a.scene.read_text(encoding='utf-8-sig'));job='shibielujing1'
    objects={o['id']:o for o in scene['objects']};wall=objects['mito.inner_membrane.fold_06.wall'];edge=objects['mito.inner_membrane.fold_06.top_edge'];specular=objects['mito.inner_membrane.fold_06.specular']
    from PIL import Image
    with Image.open(a.canonical) as im:rgba=np.asarray(im.convert('RGBA'))
    canonical_hash=hashlib.sha256(rgba.tobytes()).hexdigest()
    if canonical_hash!='32888101e937b9fa3c51116b0d3c18c1f2d677fc91dc5fb96859973f58b5d584':raise ValueError('Pilot belongs to the reviewed mitochondrion reference only')
    wall_mask=geometry_mask(rgba.shape[:2],{'path':wall['paths'][0]})
    particles=[]
    for obj in scene['objects']:
        if obj.get('role')!='particle' or len(obj.get('paths',[]))!=1:continue
        particle_mask=geometry_mask(rgba.shape[:2],{'path':obj['paths'][0]})
        if np.count_nonzero((particle_mask>0)&(wall_mask>0)):
            particles.append(obj)
    preserve=[edge,specular]+particles
    exclusions=[]
    for obj in [edge,specular]+particles:
        exclusion={'id':obj['id'],'path':obj['paths'][0],'provenance':'inferred-occluded-underlay'}
        stroke=obj.get('style',{}).get('stroke',{})
        if stroke.get('type')!='none':exclusion['stroke_width']=float(stroke.get('width',1))+4
        exclusions.append(exclusion)
    bbox=[float(x) for x in wall['bbox']]
    plan={'schema_version':'native-mesh-plan-2.0','review_status':'reviewed','canonical_pixel_sha256':canonical_hash,
          'baseline_sha256':hashlib.sha256(a.baseline_ai.read_bytes()).hexdigest(),'baseline_job_id':job,
          'spacing':6,'max_patches_per_object':5000,'max_total_patches':5000,
          'shared_boundaries':[{'id':'fold06.top_surface_edge','path':edge['paths'][0],'continuity':'positional','corner_policy':'preserve','consumers':[{'object_id':wall['id'],'direction':'reverse'},{'object_id':edge['id'],'direction':'forward'}]}],
          'preserve_targets':[target(job,obj,'preserve') for obj in preserve],
          'objects':[{'id':wall['id'],'bbox':bbox,'clip_path':wall['paths'][0],'boundary_refs':['fold06.top_surface_edge'],'replacement':target(job,wall,'replace'),'sample_exclusions':exclusions,'inpaint_radius':9,'semantic_scope':'one complete fold wall; source-bound top edge/specular and intersecting particles remain independent native objects'}]}
    atomic(a.output,(json.dumps(plan,ensure_ascii=False,indent=2)+'\n').encode())
    print(json.dumps({'output':str(a.output),'preserved_particles':[o['id'] for o in particles],'shared_boundary':'fold06.top_surface_edge'}))
if __name__=='__main__':main()
