"""Read-only regional candidate gate; improvement is not absolute 1:1 acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import cv2
import numpy as np
from qa_compare import load_rgba, delta_e2000, ssim_rgb, edge_metrics

def rgba_hash(a):
    return hashlib.sha256(a.tobytes()).hexdigest()

def assess(reference, before, after, mask, reopened=None):
    if reference.shape != before.shape or before.shape != after.shape:
        raise ValueError('Canonical dimensions differ; resizing is prohibited')
    if mask.shape != reference.shape[:2] or not mask.any():
        raise ValueError('Expected a nonempty canonical-size region mask')
    if not all(np.isfinite(a).all() for a in (reference,before,after)):
        raise ValueError('Nonfinite pixels')
    # Comparison uses the same white viewing background; locality still uses raw RGBA.
    def composite(a):
        out=a.copy(); alpha=a[:,:,3:4].astype(float)/255
        out[:,:,:3]=np.rint(a[:,:,:3]*alpha+255*(1-alpha)).astype(np.uint8)
        out[:,:,3]=255
        return out
    ref,bef,aft=map(composite,(reference,before,after))
    def metrics(a):
        de,p95=delta_e2000(ref,a,mask)
        gray_ref=cv2.cvtColor(ref[:,:,:3],cv2.COLOR_RGB2GRAY).astype(float)
        gray_a=cv2.cvtColor(a[:,:,:3],cv2.COLOR_RGB2GRAY).astype(float)
        # Compare high-frequency residual, not texture energy alone.
        residual=(gray_ref-cv2.GaussianBlur(gray_ref,(0,0),1.5))-(gray_a-cv2.GaussianBlur(gray_a,(0,0),1.5))
        return dict(delta_e2000_mean=de,delta_e2000_p95=p95,ssim_rgb=ssim_rgb(ref,a,mask),edge_f1=edge_metrics(ref,a,mask)[2],texture_rmse=float(np.sqrt(np.mean(residual[mask]**2))))
    bm,am=metrics(bef),metrics(aft)
    changed=np.any(before!=after,axis=2)
    outside=int(np.count_nonzero(changed & ~mask))
    reasons=[]
    if outside:reasons.append('OUTSIDE_REGION_CHANGED')
    if not changed[mask].any():reasons.append('NO_OBSERVABLE_EFFECT')
    for key in ('delta_e2000_mean','delta_e2000_p95','texture_rmse'):
        if am[key]>bm[key]+1e-6:reasons.append('REGRESSION_'+key)
    for key in ('ssim_rgb','edge_f1'):
        if am[key]<bm[key]-1e-6:reasons.append('REGRESSION_'+key)
    improved=am['delta_e2000_mean']<bm['delta_e2000_mean']-1e-6 or am['texture_rmse']<bm['texture_rmse']-1e-6
    if not improved:reasons.append('NO_MEASURED_IMPROVEMENT')
    reopen_status='NOT_RUN'
    if reopened is not None:
        reopen_status='PASS' if reopened.shape==after.shape and np.array_equal(reopened,after) else 'FAIL'
        if reopen_status=='FAIL':reasons.append('REOPEN_RENDER_CHANGED')
    return dict(schema_version='material-candidate-1.0',decision='REJECT' if reasons else ('ELIGIBLE_FOR_REVIEW' if reopened is not None else 'REVIEW_PENDING_REOPEN'),reasons=reasons,before=bm,after=am,changed_pixels=int(changed.sum()),outside_changed_pixels=outside,reopen_status=reopen_status,reference_fidelity_status='NOT_ACCEPTED_1_TO_1',automatic_promotion=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('reference','before','after','mask','report'):p.add_argument('--'+name,required=True,type=Path)
    p.add_argument('--reopened',type=Path);args=p.parse_args()
    arrays=[load_rgba(getattr(args,n)) for n in ('reference','before','after')]
    from PIL import Image
    with Image.open(args.mask) as im:
        raw=np.asarray(im.convert('L'))
    if not np.isin(raw,[0,255]).all():raise ValueError('Mask must be binary 0/255')
    report=assess(*arrays,raw>0,load_rgba(args.reopened) if args.reopened else None)
    report['inputs']={n:dict(path=str(getattr(args,n).resolve()),sha256=hashlib.sha256(getattr(args,n).read_bytes()).hexdigest()) for n in ('reference','before','after','mask')}
    if args.reopened:report['inputs']['reopened']=dict(path=str(args.reopened.resolve()),sha256=hashlib.sha256(args.reopened.read_bytes()).hexdigest())
    report['canonical_rgba_hashes']=dict(zip(('reference','before','after'),map(rgba_hash,arrays)))
    args.report.parent.mkdir(parents=True,exist_ok=True)
    tmp=args.report.with_suffix(args.report.suffix+'.tmp');tmp.write_text(json.dumps(report,indent=2),encoding='utf-8');tmp.replace(args.report)
    print(json.dumps(report))
    return 2 if report['decision']=='REJECT' else 0
if __name__=='__main__':raise SystemExit(main())
