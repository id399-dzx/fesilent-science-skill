"""Build/verify a small analytic gradient fixture for the real Illustrator renderer.

This is a renderer contract test, not a natural-image fidelity threshold profile.
"""
import argparse
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image

from compile_native_illustrator_scene import atomic_write, read_json


def build(root):
    root.mkdir(parents=True,exist_ok=True)
    rgba=np.full((300,400,4),255,np.uint8)
    objects=[];bindings=[];regions=[]
    for i,(axis,bbox) in enumerate([
        ([[20,90],[120,90]],[20,20,100,140]),
        ([[200,20],[200,160]],[150,20,100,140]),
        ([[280,20],[380,160]],[280,20,100,140]),
        ([[300,230],[100,230]],[100,190,200,70])]):
        x,y,w,h=bbox; yy,xx=np.indices((h,w));a,b=np.array(axis)
        v=b-a;t=np.clip(((xx+x+.5-a[0])*v[0]+(yy+y+.5-a[1])*v[1])/(v@v),0,1)
        c0=np.array([22,43,150]); c1=np.array([181,218,234])
        rgb=np.rint(c0[None,None,:]*(1-t[:,:,None])+c1[None,None,:]*t[:,:,None]).astype(np.uint8)
        rgba[y:y+h,x:x+w,:3]=rgb
        polygon=[[x,y],[x+w,y],[x+w,y+h],[x,y+h]]
        oid='material_'+str(i)
        objects.append(dict(id=oid,semantic_id=oid,role='base_fill',closed=True,paint_order=i,
            physical_group_safety=True,path=[dict(cmd='M' if j==0 else 'L',x=p[0],y=p[1]) for j,p in enumerate(polygon)]+[dict(cmd='Z')],fill='#8888AA',stroke='none'))
        bindings.append(dict(object_id=oid,axis=axis,region_polygon=[[x+1,y+1],[x+w-1,y+1],[x+w-1,y+h-1],[x+1,y+h-1]],bins=32))
        regions.append(dict(id=oid,bbox=bbox))
    source=root/'source.png';Image.fromarray(rgba).save(source)
    producer=dict(schema_version='illustrator-semantic-paths-1.0',scene_id='material_axis_canary',
        source=dict(sha256=hashlib.sha256(source.read_bytes()).hexdigest(),kind='analytic-test-fixture'),
        coordinate_system=dict(unit='pixel',width=400,height=300,origin='top-left'),objects=objects)
    atomic_write(root/'producer.json',producer)
    atomic_write(root/'plan.json',dict(schema_version='reference-material-plan-1.0',review_status='reviewed',
        canonical_pixel_sha256=hashlib.sha256(rgba.tobytes()).hexdigest(),color_interpretation='canonical-rgb-as-srgb',bindings=bindings))
    atomic_write(root/'text.json',dict(schema_version='2.0',text_elements=[]))
    atomic_write(root/'regions.json',dict(regions=regions))
    atomic_write(root/'edit-cases.json',dict(cases=[dict(id='hide',object_id='material_0',kind='hide'),
        dict(id='move',object_id='material_1',kind='move',dx=8,dy=5),dict(id='recolor',object_id='material_2',kind='recolor',color='#CC5522')]))


def verify(root,render):
    source=np.asarray(Image.open(root/'source.png').convert('RGB'),dtype=float)
    rendered=np.asarray(Image.open(render).convert('RGB'),dtype=float)
    if source.shape!=rendered.shape: raise ValueError('canonical dimensions changed')
    reports=[]
    for r in read_json(root/'regions.json')['regions']:
        x,y,w,h=r['bbox'];sl=np.s_[y+4:y+h-4,x+4:x+w-4]
        delta=abs(source[sl]-rendered[sl])
        reports.append(dict(id=r['id'],rgb_mae=float(delta.mean()),rgb_p95=float(np.percentile(delta,95)),
            status='PASS' if delta.mean()<4 and np.percentile(delta,95)<10 else 'FAIL'))
    report=dict(status='PASS' if all(r['status']=='PASS' for r in reports) else 'FAIL',
        scope='analytic-gradient-axis-renderer-only',regions=reports,reference_fidelity_status='NOT_TESTED')
    atomic_write(root/'canary-report.json',report)
    print(report)
    return 0 if report['status']=='PASS' else 2


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['build','verify']);p.add_argument('--root',type=Path,required=True);p.add_argument('--render',type=Path)
    a=p.parse_args()
    if a.action=='build':build(a.root)
    else:raise SystemExit(verify(a.root,a.render))
