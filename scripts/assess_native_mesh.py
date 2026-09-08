"""Read-only native mesh candidate evaluation; never promotes artwork."""
import argparse,json,hashlib
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from evaluate_material_candidate import assess,load_rgba
from fit_native_mesh import atomic,geometry_mask,flatten_path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('reference','plan','renders'):p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args();plan=json.loads(a.plan.read_text(encoding='utf-8-sig'))
    ref=load_rgba(a.reference);before=load_rgba(a.renders/'before.png');after=load_rgba(a.renders/'after.png');reopen=load_rgba(a.renders/'reopened.png')
    if hashlib.sha256(ref.tobytes()).hexdigest()!=plan['canonical_pixel_sha256']:raise ValueError('Reference does not match reviewed plan')
    if ref.shape!=before.shape or ref.shape!=after.shape:raise ValueError('Canonical dimensions differ')
    version=plan.get('schema_version');union=np.zeros(ref.shape[:2],np.uint8);regions=[];masks=[]
    for o in plan['objects']:
        mask=geometry_mask(union.shape,{'path':o['clip_path']}) if version=='native-mesh-plan-2.0' else geometry_mask(union.shape,{'polygon':o['clip_polygon']})
        # Declared antialias support; never inferred from candidate differences.
        mask=cv2.dilate(mask,np.ones((5,5),np.uint8));masks.append(mask>0);union|=mask
        regions.append(dict(id=o['id'],assessment=assess(ref,before,after,mask>0,reopen)))
    report=assess(ref,before,after,union>0,reopen)
    # Per-region assessment sees other regions changing; report appearance
    # metrics but use the union, not each individual mask, for admission locality.
    report['regions']=[dict(id=r['id'],before=r['assessment']['before'],after=r['assessment']['after']) for r in regions]
    for r in regions:
        for reason in r['assessment']['reasons']:
            if reason.startswith('REGRESSION_'):
                report['reasons'].append(r['id']+':'+reason);report['decision']='REJECT'
    if version=='native-mesh-plan-2.0':
        # Evaluate a narrow two-sided rendered boundary strip separately. The
        # real fold edge may intentionally change color, but it may not regress.
        raw=np.zeros_like(union)
        for boundary in plan.get('shared_boundaries',[]):
            points=np.rint(flatten_path(boundary['path'])).astype(np.int32)
            cv2.polylines(raw,[points],False,255,9)
        if not raw.any():raw=geometry_mask(union.shape,{'path':plan['objects'][0]['clip_path']})
        band=raw>0 if plan.get('shared_boundaries') else (cv2.dilate(raw,np.ones((9,9),np.uint8))!=cv2.erode(raw,np.ones((9,9),np.uint8)))
        band_after=before.copy();band_after[band]=after[band]
        boundary=assess(ref,before,band_after,band,None)
        report['boundary_band']=dict(before=boundary['before'],after=boundary['after'],reasons=[x for x in boundary['reasons'] if x.startswith('REGRESSION_')])
        for reason in report['boundary_band']['reasons']:
            report['reasons'].append('BOUNDARY_'+reason);report['decision']='REJECT'
    edits=[]
    for o,mask in zip(plan['objects'],masks):
        hidden=load_rgba(a.renders/('hide-'+o['id']+'.png'))
        changed=np.any(hidden!=after,axis=2)
        edits.append(dict(id=o['id'],kind='hide',changed_pixels=int(changed.sum()),outside_pixels=int(np.count_nonzero(changed&~mask))))
    moved=load_rgba(a.renders/'move.png');changed=np.any(moved!=after,axis=2)
    shifted=np.zeros_like(masks[0]);shifted[:,8:]=masks[0][:,:-8]
    allowed=masks[0]|shifted
    edits.append(dict(id=plan['objects'][0]['id'],kind='move',changed_pixels=int(changed.sum()),outside_pixels=int(np.count_nonzero(changed&~allowed))))
    if version=='native-mesh-plan-2.0':
        underlay=load_rgba(a.renders/'underlay.png')
        hidden=load_rgba(a.renders/('hide-'+plan['objects'][0]['id']+'.png'))
        hide_matches_underlay=bool(np.array_equal(hidden,underlay))
        core=cv2.erode(masks[0].astype(np.uint8),np.ones((5,5),np.uint8)).astype(bool)&~shifted
        ghost_pixels=int(np.count_nonzero(np.any(moved!=underlay,axis=2)&core))
        report['replacement_qa']=dict(hide_matches_underlay=hide_matches_underlay,ghost_pixels_at_old_location=ghost_pixels,baseline_sha256=plan['baseline_sha256'],replacement_object_id=plan['objects'][0]['replacement']['object_id'])
        if not hide_matches_underlay or ghost_pixels:
            report['decision']='REJECT';report['reasons'].append('REPLACEMENT_GHOST_QA_FAILED')
        preserved=[]
        for keep in plan.get('preserve_targets',[]):
            hidden_keep=load_rgba(a.renders/('hide-preserved-'+keep['object_id']+'.png'))
            delta=np.any(hidden_keep!=after,axis=2);x,y,w,h=keep['bbox'];pad=float(keep.get('qa_padding',3));allowed_keep=np.zeros_like(delta);allowed_keep[max(0,int(np.floor(y-pad))):min(delta.shape[0],int(np.ceil(y+h+pad))),max(0,int(np.floor(x-pad))):min(delta.shape[1],int(np.ceil(x+w+pad)))]=True
            entry=dict(object_id=keep['object_id'],changed_pixels=int(delta.sum()),outside_pixels=int(np.count_nonzero(delta&~allowed_keep)))
            preserved.append(entry)
            if not entry['changed_pixels'] or entry['outside_pixels']:
                report['decision']='REJECT';report['reasons'].append('PRESERVE_EDIT_QA_FAILED:'+keep['object_id'])
        report['preserve_qa']=preserved
    restored=load_rgba(a.renders/'restored.png')
    report['edits']=edits;report['edit_restore_equal']=bool(np.array_equal(restored,after))
    if not report['edit_restore_equal'] or any(e['outside_pixels'] or not e['changed_pixels'] for e in edits):
        report['decision']='REJECT';report['reasons'].append('EDIT_QA_FAILED')
    report['scope']='two-dimensional-composited-appearance; not independent recovery of internal features or physical alpha'
    report['input_hashes']={str(path.name):hashlib.sha256(path.read_bytes()).hexdigest() for path in [a.reference,a.plan,a.renders/'before.png',a.renders/'after.png',a.renders/'reopened.png']}
    atomic(a.renders/'assessment.json',(json.dumps(report,indent=2)+'\n').encode())
    Image.fromarray(union).save(a.renders/'allowed-mask.png')
    print(json.dumps(report))
    return 2 if report['decision']=='REJECT' else 0
if __name__=='__main__':raise SystemExit(main())
