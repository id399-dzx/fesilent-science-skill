"""Combine actual pilot evidence without turning structural success into fidelity acceptance."""
import argparse
import hashlib
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageOps
from compile_native_illustrator_scene import read_json, atomic_write
from qa_compare import measure, load_rgba


def assess(source, plan_path, job):
    plan=read_json(plan_path); name=job.name
    if hashlib.sha256(source.read_bytes()).hexdigest()!=plan['source_sha256']:
        raise ValueError('assessment source differs from plan')
    reference=load_rgba(source);render=load_rgba(job/(name+'.png'))
    if reference.shape != render.shape: raise ValueError('canonical dimensions differ')
    production=read_json(job/'compiled/production-report.json')
    audit=read_json(job/'runtime/native-illustrator-audit.json')
    edits=read_json(job/'runtime/edit-qa/native-edit-qa.json')
    reopen=read_json(job/'reopen-qa.json')
    import cv2
    mask=np.asarray(Image.open(job/'compiled'/f"{plan['parts'][0]['id']}.mask.png"))>0
    interior=cv2.erode(mask.astype(np.uint8),np.ones((5,5),np.uint8))>0
    metrics=measure(reference,render,interior)
    report=dict(status='NOT_ACCEPTED_AS_REFERENCE_FIDELITY',scope='single-reviewed-red-cell',
                source_sha256=plan['source_sha256'],producer_counts=production['renderer_counts'],
                native_structure=audit,edit_qa=edits,save_reopen=reopen,
                appearance_region='reviewed-body-mask-eroded-2px',appearance_metrics=metrics,
                anatomy_review='three-reviewed-2D-regions; thickness and microtexture unresolved',
                source_underlay='NOT_RECONSTRUCTED; this is an isolated object on transparent canvas',
                automatic_anatomy_inference=False)
    # Diagnostic contact sheet only; full-size canonical export remains untouched.
    x,y,w,h=plan['evaluation_bbox'];bounds=(x,y,x+w,y+h)
    ref=ImageOps.exif_transpose(Image.open(source)).convert('RGBA').crop(bounds)
    obj=Image.open(job/(name+'.png')).convert('RGBA').crop(bounds)
    white=Image.new('RGBA',obj.size,'white');white.alpha_composite(obj)
    scale=3;pad=18;header=34
    sheet=Image.new('RGB',(w*scale*2+pad*3,h*scale+header+pad),'white')
    sheet.paste(ref.resize((w*scale,h*scale)),(pad,header))
    sheet.paste(white.resize((w*scale,h*scale)),(w*scale+pad*2,header))
    draw=ImageDraw.Draw(sheet);draw.text((pad,10),'Source reference (same scale)',fill='black')
    draw.text((w*scale+pad*2,10),'Native pilot: 3 editable gradient paths',fill='black')
    sheet.save(job/'comparison.png')
    atomic_write(job/'assessment.json',report)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('source','plan','job-dir'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();r=assess(a.source,a.plan,a.job_dir);print(r['status']);print(r['appearance_metrics'])
