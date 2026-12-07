"""Measure hide/move/recolor locality on disposable copies of actual AI objects."""
import argparse
from pathlib import Path
import numpy as np
from PIL import Image
from compile_native_illustrator_scene import read_json, atomic_write
from assert_render_equal import compare

def pixels(path):
    with Image.open(path) as im:
        a=im.convert('RGBA'); b=Image.new('RGBA',a.size,'white');b.alpha_composite(a)
        return np.asarray(b,dtype=np.int16)

def check_probes(probes, baseline, edited):
    results = []
    h, w = baseline.shape[:2]
    for probe in probes:
        x, y = probe['point']
        if type(x) is not int or type(y) is not int or not (0 <= x < w and 0 <= y < h):
            raise ValueError('Probe point must be an integer pixel inside the canonical canvas')
        tolerance = probe.get('tolerance', 3)
        if type(tolerance) is not int or not 0 <= tolerance <= 255:
            raise ValueError('Probe tolerance must be an integer in 0..255')
        for phase, image in (('baseline', baseline), ('edited', edited)):
            expected = probe[phase]
            if len(expected) != 3 or any(type(v) is not int or not 0 <= v <= 255 for v in expected):
                raise ValueError('Probe colors must be three integer RGB channels')
            observed = image[y, x, :3].tolist()
            passed = max(abs(a - b) for a, b in zip(observed, expected)) <= tolerance
            results.append(dict(point=[x, y], phase=phase, expected=expected, observed=observed, passed=passed))
    return results

def validate(scene,cases,root):
    base=pixels(root/'baseline.png');objects={o['id']:o for o in scene['objects']}
    for case in cases['cases']:
        if case.get('semantic_id'):
            members=[o for o in scene['objects'] if o['semantic_id']==case['semantic_id']]
            if not members: raise ValueError('explicit semantic object missing')
            left=min(o['bbox'][0] for o in members);top=min(o['bbox'][1] for o in members)
            right=max(o['bbox'][0]+o['bbox'][2] for o in members);bottom=max(o['bbox'][1]+o['bbox'][3] for o in members)
            objects[case['object_id']]={'bbox':[left,top,right-left,bottom-top],
                'style':{'stroke':{'width':max((o['style']['stroke'].get('width',0) for o in members),default=0)}}}
    h,w=base.shape[:2];reports=[]
    for case in cases['cases']:
        obj=objects[case['object_id']]; edited=pixels(root/(case['id']+'.png'))
        if edited.shape!=base.shape: raise ValueError('edit export changed canonical dimensions')
        changed=np.max(abs(base-edited),axis=2)>3
        x,y,bw,bh=obj['bbox']; stroke=obj['style']['stroke']
        pad=(stroke.get('width',0)/2)+2 # declared antialias/stroke footprint only
        dx,dy=(float(case['dx']),float(case['dy'])) if case['kind']=='move' else (0,0)
        x0=max(0,int(np.floor(x-pad+min(0,dx))));x1=min(w,int(np.ceil(x+bw+pad+max(0,dx))))
        y0=max(0,int(np.floor(y-pad+min(0,dy))));y1=min(h,int(np.ceil(y+bh+pad+max(0,dy))))
        region=np.zeros((h,w),dtype=bool);region[y0:y1,x0:x1]=True
        region_source='bbox'
        if case.get('mask_ref'):
            import cv2
            declared=np.asarray(Image.open(case['mask_ref']).convert('L'))>0
            if declared.shape!=(h,w) or not declared.any() or declared.all():
                raise ValueError('edit mask must be a nonempty local canonical mask')
            margin=int(np.ceil(pad))+1
            footprint=cv2.dilate(declared.astype(np.uint8),np.ones((margin*2+1,margin*2+1),np.uint8))
            shifted=cv2.warpAffine(footprint,np.float32([[1,0,dx],[0,1,dy]]),(w,h),flags=cv2.INTER_NEAREST)
            region=(footprint>0)|(shifted>0);region_source='reviewed-mask-with-stroke-AA-margin'
        total=int(changed.sum());outside=int((changed & ~region).sum())
        probes=check_probes(case.get('probes', []), base, edited)
        reports.append(dict(id=case['id'],object_id=case['object_id'],kind=case['kind'],
                            expected_region=[x0,y0,x1-x0,y1-y0],changed_pixels=total,outside_pixels=outside,
                            region_source=region_source, probes=probes,
                            status='PASS' if total>0 and outside==0 and all(p['passed'] for p in probes) else 'FAIL'))
    # A locality pass alone permits a duplicate baked into the old location.
    # Compare moved old-position pixels to the explicitly paired hide export.
    ghosts=[]
    by_object={}
    for case in cases['cases']:
        by_object.setdefault(case['object_id'],{})[case['kind']]=case
    for oid, kinds in by_object.items():
        if 'hide' not in kinds or 'move' not in kinds:
            continue
        hidden=pixels(root/(kinds['hide']['id']+'.png'))
        moved=pixels(root/(kinds['move']['id']+'.png'))
        original=np.max(abs(base-hidden),axis=2)>3
        dx,dy=float(kinds['move']['dx']),float(kinds['move']['dy'])
        x,y,bw,bh=objects[oid]['bbox']
        # Exclude destination footprint: it legitimately paints over old pixels.
        x0=max(0,int(np.floor(x+dx-3)));x1=min(w,int(np.ceil(x+bw+dx+3)))
        y0=max(0,int(np.floor(y+dy-3)));y1=min(h,int(np.ceil(y+bh+dy+3)))
        original[y0:y1,x0:x1]=False
        tested=int(original.sum())
        bad=int((original & (np.max(abs(moved-hidden),axis=2)>3)).sum())
        ghosts.append(dict(object_id=oid,tested_old_position_pixels=tested,ghost_pixels=bad,
                           status='PASS' if tested>0 and bad==0 else 'UNVERIFIED' if tested==0 else 'FAIL'))
    restored=compare(root/'baseline.png',root/'restored.png')
    ghost_failed=any(g['status']=='FAIL' for g in ghosts)
    return dict(status='PASS' if reports and all(r['status']=='PASS' for r in reports) and restored['status']=='PASS' and not ghost_failed else 'FAIL',
                scope='explicitly-tested-native-subparts-only',cases=reports,source_target_unchanged=restored,
                old_position_checks=ghosts,
                no_ghost_status='FAIL' if ghost_failed else 'PASS' if ghosts and all(g['status']=='PASS' for g in ghosts) else 'NOT_VERIFIED',
                source_underlay_reconstruction='NOT_VERIFIED_BY_LOCALITY_TEST')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('scene','cases','renders'):p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();r=validate(read_json(a.scene),read_json(a.cases),a.renders)
    atomic_write(a.renders/'native-edit-qa.json',r);print(r)
    raise SystemExit(0 if r['status']=='PASS' else 2)
