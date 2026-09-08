"""Hard canonical RGBA equality gate for grouping and restoration (no metric loophole)."""
import argparse
import numpy as np
from PIL import Image
from compile_native_illustrator_scene import atomic_write

def compare(before, after):
    with Image.open(before) as im: a=np.asarray(im.convert('RGBA'))
    with Image.open(after) as im: b=np.asarray(im.convert('RGBA'))
    equal_shape=a.shape==b.shape
    changed=int(np.count_nonzero(np.any(a!=b,axis=2))) if equal_shape else None
    return dict(status='PASS' if equal_shape and changed==0 else 'FAIL',
                dimensions_equal=equal_shape,changed_pixels=changed,comparison='decoded-canonical-RGBA')

if __name__=='__main__':
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--before',required=True);p.add_argument('--after',required=True)
    p.add_argument('--report',type=Path,required=True);a=p.parse_args()
    r=compare(a.before,a.after);atomic_write(a.report,r);print(r)
    raise SystemExit(0 if r['status']=='PASS' else 2)
