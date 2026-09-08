"""Experimental source-bound 2D RGB mesh fitter for Illustrator's native AI8 reader.

Uses a locally exported Illustrator 8 EPS mesh as a compatibility scaffold. It
does not embed pixels, trace solid-color regions, or recover physical materials.
The scaffold is not shipped; validate the imported MeshItems on each runtime.
"""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path
import cv2
import numpy as np
from PIL import Image


def atomic(path, data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp');temp.write_bytes(data);temp.replace(path)


def flatten_path(commands, curve_steps=16):
    """Flatten reviewed absolute M/L/C/Z geometry for masks and QA only."""
    points=[];current=None;start=None
    for index,command in enumerate(commands):
        cmd=command.get('cmd')
        if cmd=='M':
            if index or current is not None:raise ValueError('Path must contain exactly one leading M')
            current=np.array([float(command['x']),float(command['y'])]);start=current.copy();points.append(current.copy())
        elif cmd=='L':
            if current is None:raise ValueError('L cannot begin a path')
            current=np.array([float(command['x']),float(command['y'])]);points.append(current.copy())
        elif cmd=='C':
            if current is None:raise ValueError('C cannot begin a path')
            p0=current.copy();p1=np.array([float(command['c1x']),float(command['c1y'])]);p2=np.array([float(command['c2x']),float(command['c2y'])]);p3=np.array([float(command['x']),float(command['y'])])
            for t in np.linspace(0,1,curve_steps+1)[1:]:points.append((1-t)**3*p0+3*(1-t)**2*t*p1+3*(1-t)*t*t*p2+t**3*p3)
            current=p3
        elif cmd=='Z':
            if index!=len(commands)-1 or start is None:raise ValueError('Z must close the path')
            if not np.allclose(points[-1],start):points.append(start.copy())
        else:raise ValueError('Unsupported path command')
    result=np.asarray(points,float)
    if len(result)<4 or not np.isfinite(result).all():raise ValueError('Invalid closed path')
    return result


def geometry_mask(shape, geometry):
    mask=np.zeros(shape,np.uint8)
    if 'path' in geometry:
        poly=np.rint(flatten_path(geometry['path'])).astype(np.int32)
    elif 'polygon' in geometry:
        poly=np.rint(np.asarray(geometry['polygon'],float)).astype(np.int32)
    else:raise ValueError('Geometry requires path or polygon')
    if geometry.get('stroke_width') is not None:
        width=float(geometry['stroke_width'])
        if not math.isfinite(width) or width<=0 or width>256:raise ValueError('Invalid geometry stroke width')
        cv2.polylines(mask,[poly],False,255,max(1,int(math.ceil(width))))
    else:cv2.fillPoly(mask,[poly],255)
    return mask


def mesh_block(rgb, bbox, spacing, max_patches=4096):
    x,y,w,h=map(float,bbox)
    if not all(math.isfinite(v) for v in (x,y,w,h,spacing)) or spacing<2 or w<=0 or h<=0:
        raise ValueError('Invalid mesh domain or spacing (minimum 2 canonical pixels)')
    ih,iw=rgb.shape[:2]
    if min(x,y)<0 or x+w>iw or y+h>ih:raise ValueError('Mesh outside canonical canvas')
    nx,ny=math.ceil(w/spacing),math.ceil(h/spacing)
    if nx*ny>max_patches:raise ValueError('Mesh patch budget exceeded')
    xs=np.linspace(x,x+w,nx+1);ys=np.linspace(y,y+h,ny+1)
    xx,yy=np.meshgrid(xs,ys)
    # Image samples denote pixel centers. Clamp only at the canonical edge.
    colors=cv2.remap(rgb.astype(np.float32),np.clip(xx-.5,0,iw-1).astype(np.float32),np.clip(yy-.5,0,ih-1).astype(np.float32),cv2.INTER_LINEAR)/255
    lines=['/Mesh X!','%_1 /Version X#','%_/Cartesian /Type X#',f'%_[{nx} {ny}] /Size X#','%_/Data X#']
    for i in range(nx):
        for j in reversed(range(ny)):
            # Cartesian patch order: lower-left, lower-right, upper-right, upper-left.
            x0,x1=xs[i:i+2];yt,yb=ys[j:j+2];y0,y1=ih-yb,ih-yt
            dx=(x1-x0)/3;dy=(y1-y0)/3
            nodes=[(colors[j+1,i],x0,y0,x0+dx,y0,x0,y0+dy),
                   (colors[j+1,i+1],x1,y0,x1,y0+dy,x1-dx,y0),
                   (colors[j,i+1],x1,y1,x1-dx,y1,x1,y1-dy),
                   (colors[j,i],x0,y1,x0,y1-dy,x0+dx,y1)]
            lines.append(f'%_[{i} {ny-1-j}] /P X#')
            if i==0 and j==ny-1:lines.append('%_/DeviceRGB /CS X#')
            for c,px,py,h1x,h1y,h2x,h2y in nodes:
                nums=[*c,px,py,h1x,h1y,1,h2x,h2y,1]
                lines.append('%_['+' '.join(f'{v:.6f}' for v in nums)+'] /N X#')
            lines.append('%_/E X#')
    lines.append('/End X!')
    return '\n'.join(lines),dict(columns=nx,rows=ny,patches=nx*ny,shared_nodes=(nx+1)*(ny+1))


def scaffold(template, blocks, width, height):
    start=template.find('/Mesh X!');end=template.find('/End X!',start)
    if start<0 or end<0 or 'Adobe Illustrator(R) 8.0' not in template:
        raise ValueError('Expected locally exported Illustrator 8 EPS containing a native mesh')
    # Drop old fallback bitmap/proxy together with the old mesh. Retain only
    # Illustrator's own prolog/trailer, never its original illustration.
    out=template[:start]+'\n'.join(blocks)+template[end+len('/End X!'):]
    for key,val in [('BoundingBox',f'0 0 {width} {height}'),('HiResBoundingBox',f'0 0 {width} {height}')]:
        out=re.sub(r'^%%'+key+r':.*$',f'%%{key}: {val}',out,flags=re.M)
    out=re.sub(r'^%AI5_ArtSize:.*$',f'%AI5_ArtSize: {width} {height}',out,flags=re.M)
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('canonical','text_mask','plan','template','output_dir'):
        p.add_argument('--'+arg.replace('_','-'),required=True,type=Path)
    a=p.parse_args();plan=json.loads(a.plan.read_text(encoding='utf-8-sig'))
    version=plan.get('schema_version')
    if version not in ('native-mesh-plan-1.0','native-mesh-plan-2.0') or plan.get('review_status')!='reviewed':raise ValueError('Reviewed mesh plan required')
    if version=='native-mesh-plan-2.0':
        if len(plan.get('objects',[]))!=1:raise ValueError('Transactional mesh v2 initially supports exactly one replacement object')
        if not re.fullmatch(r'[0-9a-f]{64}',str(plan.get('baseline_sha256',''))):raise ValueError('v2 requires lowercase baseline SHA-256')
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,99}',str(plan.get('baseline_job_id',''))):raise ValueError('v2 requires baseline job ID')
        consumer_ids={item['id'] for item in plan['objects']}|{item.get('object_id') for item in plan.get('preserve_targets',[])}
        boundary_ids=set()
        for boundary in plan.get('shared_boundaries',[]):
            boundary_id=boundary.get('id')
            if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,99}',str(boundary_id)) or boundary_id in boundary_ids:raise ValueError('Invalid or duplicate shared boundary ID')
            boundary_ids.add(boundary_id);flatten_path(boundary.get('path',[]))
            consumers=boundary.get('consumers',[])
            if len(consumers)<2 or any(item.get('object_id') not in consumer_ids or item.get('direction') not in ('forward','reverse') for item in consumers):raise ValueError('Shared boundary requires two valid directed consumers')
        for keep in plan.get('preserve_targets',[]):
            if keep.get('action')!='preserve':raise ValueError('Preserve target action must be preserve')
            note=str(keep.get('expected_note',''))
            if hashlib.sha256(note.encode()).hexdigest()!=keep.get('expected_note_sha256'):raise ValueError('Preserve target note checksum mismatch')
    with Image.open(a.canonical) as im:
        if im.info.get('icc_profile'):raise ValueError('Convert/verify ICC before mesh fitting')
        rgba=np.asarray(im.convert('RGBA'))
    if hashlib.sha256(rgba.tobytes()).hexdigest()!=plan['canonical_pixel_sha256']:raise ValueError('Canonical hash mismatch')
    with Image.open(a.text_mask) as im:mask=np.asarray(im.convert('L'))
    if mask.shape!=rgba.shape[:2] or not np.isin(mask,[0,255]).all():raise ValueError('Invalid canonical binary text mask')
    blocks=[];index=[];ids=set();total=0;fitting_rgb=rgba[:,:,:3].copy();all_exclusions=np.zeros(mask.shape,np.uint8)
    for o in plan['objects']:
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,99}',o['id']):raise ValueError('Unsafe object ID')
        if o['id'] in ids:raise ValueError('Duplicate object ID')
        ids.add(o['id'])
        x,y,w,h=o['bbox']
        # Reject any text/alpha in the entire fitting domain, including samples
        # beyond the semantic clip. Otherwise source glyphs could become mesh art.
        domain=np.s_[max(0,int(y)-1):min(rgba.shape[0],math.ceil(y+h)+1),max(0,int(x)-1):min(rgba.shape[1],math.ceil(x+w)+1)]
        if mask[domain].any():raise ValueError('Text intersects mesh sampling domain')
        if (rgba[domain][:,:,3]!=255).any():raise ValueError('Physical alpha is unsupported; only opaque composited appearance is fitted')
        if version=='native-mesh-plan-2.0':
            clip_mask=geometry_mask(mask.shape,{'path':o.get('clip_path')})
            poly=flatten_path(o['clip_path'])
            replacement=o.get('replacement',{})
            if replacement.get('action')!='replace':raise ValueError('v2 requires explicit replace action')
            if replacement.get('object_id')!=o['id']:raise ValueError('Replacement object ID must equal mesh object ID')
            expected_name='FESILENT_NATIVE__'+re.sub(r'[^A-Za-z0-9_.-]+','_',o['id'])
            if replacement.get('expected_name')!=expected_name:raise ValueError('Replacement name is not the stable Illustrator object name')
            expected_note=str(replacement.get('expected_note',''))
            if hashlib.sha256(expected_note.encode()).hexdigest()!=replacement.get('expected_note_sha256'):raise ValueError('Replacement note checksum mismatch')
            if any(ref not in boundary_ids for ref in o.get('boundary_refs',[])):raise ValueError('Object references an unknown shared boundary')
            exclusions=np.zeros(mask.shape,np.uint8)
            for exclusion in o.get('sample_exclusions',[]):
                if exclusion.get('provenance')!='inferred-occluded-underlay':raise ValueError('Every sample exclusion must disclose inferred underlay')
                exclusions|=geometry_mask(mask.shape,exclusion)
            exclusions=cv2.dilate(exclusions,np.ones((5,5),np.uint8))&clip_mask
            if exclusions.any():
                radius=float(o.get('inpaint_radius',7))
                if not math.isfinite(radius) or radius<=0 or radius>64:raise ValueError('Invalid inpaint radius')
                fitting_rgb=cv2.inpaint(fitting_rgb,exclusions,radius,cv2.INPAINT_TELEA)
                all_exclusions|=exclusions
        else:
            poly=np.asarray(o['clip_polygon'],float);clip_mask=geometry_mask(mask.shape,{'polygon':poly})
        if poly.ndim!=2 or poly.shape[1]!=2 or len(poly)<3 or not np.isfinite(poly).all():raise ValueError('Invalid reviewed clip geometry')
        if np.any(poly[:,0]<x) or np.any(poly[:,0]>x+w) or np.any(poly[:,1]<y) or np.any(poly[:,1]>y+h):raise ValueError('Clip outside mesh domain')
        block,stats=mesh_block(fitting_rgb,o['bbox'],plan['spacing'],plan.get('max_patches_per_object',4096))
        total+=stats['patches']
        if total>plan.get('max_total_patches',8192):raise ValueError('Total patch budget exceeded')
        blocks.append(block);index.append(dict(o,**stats))
    if not blocks:raise ValueError('Empty mesh plan')
    width,height=rgba.shape[1],rgba.shape[0]
    result=scaffold(a.template.read_text(encoding='latin1'),blocks,width,height)
    atomic(a.output_dir/'mesh-source.eps',result.encode('latin1'))
    Image.fromarray(np.dstack([fitting_rgb,rgba[:,:,3]])).save(a.output_dir/'fitting-source.png')
    Image.fromarray(all_exclusions).save(a.output_dir/'sample-exclusion-mask.png')
    report=dict(schema_version='native-mesh-index-1.0',plan_schema_version=version,canvas=[width,height],objects=index,total_patches=total,source_hash=plan['canonical_pixel_sha256'],plan_sha256=hashlib.sha256(a.plan.read_bytes()).hexdigest(),text_mask_sha256=hashlib.sha256(a.text_mask.read_bytes()).hexdigest(),mesh_sha256=hashlib.sha256(result.encode('latin1')).hexdigest(),template_sha256=hashlib.sha256(a.template.read_bytes()).hexdigest(),representation='source-sampled-2D-composited-RGB-mesh',physical_material_recovery=False,reference_fidelity_status='NOT_EVALUATED')
    if version=='native-mesh-plan-2.0':report.update(baseline_sha256=plan['baseline_sha256'],baseline_job_id=plan['baseline_job_id'],preserve_targets=plan.get('preserve_targets',[]),shared_boundaries=plan.get('shared_boundaries',[]),transactional_replacement=True,underlay_inference=bool(all_exclusions.any()))
    atomic(a.output_dir/'mesh-index.json',(json.dumps(report,indent=2)+'\n').encode())
    print(json.dumps(report))
if __name__=='__main__':main()
