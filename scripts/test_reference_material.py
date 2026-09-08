"""Numerical and source/geometry contract tests; Illustrator canary is separate."""
import copy
import hashlib
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from compile_native_illustrator_scene import atomic_write, normalize_fill
from sample_reference_material import apply_plan, fit_gradient, region_mask


class MaterialTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        yy,xx=np.indices((80,120))
        t=xx/119
        self.rgba=np.dstack([20+100*t,40+150*t,180-50*t,255+0*t]).astype(np.uint8)
        Image.fromarray(self.rgba).save(self.root/'canonical.png')
        Image.new('L',(120,80)).save(self.root/'mask.png')
        self.canvas={"width":120,"height":80,"source_sha256":"source", "canonical_pixel_sha256":hashlib.sha256(self.rgba.tobytes()).hexdigest(),
                     "text_mask_sha256":hashlib.sha256((self.root/'mask.png').read_bytes()).hexdigest()}
        atomic_write(self.root/'canvas.json',self.canvas)
        self.producer={"coordinate_system":{"width":120,"height":80},"source":{"sha256":"source"},"objects":[
            {"id":"membrane", "closed":True,"paint_order":3,"path":[{"cmd":"M","x":0,"y":0},{"cmd":"L","x":120,"y":80},{"cmd":"Z"}],"fill":"#AAAAAA"}]}
        self.plan={"schema_version":"reference-material-plan-1.0","review_status":"reviewed","canonical_pixel_sha256":self.canvas["canonical_pixel_sha256"],
                   "color_interpretation":"canonical-rgb-as-srgb","bindings":[{"object_id":"membrane","axis":[[0,40],[120,40]],"region_polygon":[[0,0],[120,0],[120,80],[0,80]]}]}

    def apply(self,plan=None,producer=None):
        return apply_plan(self.root/'canonical.png',self.root/'canvas.json',self.root/'mask.png',producer or self.producer,plan or self.plan)

    def test_preserves_geometry_and_fits_region(self):
        before=copy.deepcopy(self.producer)
        result,report=self.apply()
        self.assertEqual(before,self.producer)
        self.assertEqual(result['objects'][0]['path'],before['objects'][0]['path'])
        self.assertEqual(result['objects'][0]['paint_order'],3)
        self.assertLess(report['regions'][0]['region_rgb_rmse'],1.5)
        self.assertEqual(result['objects'][0]['fill']['start'],[0,40])
        self.assertEqual(report['reference_fidelity_status'],'NOT_CALIBRATED')

    def test_wrong_source_rejected(self):
        self.plan['canonical_pixel_sha256']='wrong'
        with self.assertRaisesRegex(ValueError,'different source'): self.apply()

    def test_mask_hash_rejected(self):
        Image.new('L',(120,80),255).save(self.root/'mask.png')
        with self.assertRaisesRegex(ValueError,'mask identity'): self.apply()

    def test_nonopaque_not_inferred(self):
        self.producer['objects'][0]['opacity']=.5
        with self.assertRaisesRegex(ValueError,'opaque normal'): self.apply()

    def test_duplicate_binding_rejected(self):
        self.plan['bindings']*=2
        with self.assertRaisesRegex(ValueError,'duplicate'): self.apply()

    def test_bad_axis_rejected(self):
        self.plan['bindings'][0]['axis']=[[0,0],[0,0]]
        with self.assertRaisesRegex(ValueError,'degenerate'): self.apply()

    def test_self_crossing_mask_rejected(self):
        with self.assertRaisesRegex(ValueError,'self-intersects'): region_mask([[0,0],[90,70],[90,0],[0,70]],120,80)

    def test_alpha_rejected(self):
        self.rgba[40,40,3]=128
        with self.assertRaisesRegex(ValueError,'alpha recovery'): fit_gradient(self.rgba,np.ones((80,120),bool),[[0,40],[120,40]])

    def test_axis_sign_and_finite(self):
        fill=normalize_fill({'type':'linear-gradient','start':[3,4],'end':[3,40],'stops':[{'offset':0,'color':'#FFFFFF'},{'offset':1,'color':'#000000'}]},'test')
        self.assertEqual(fill['angle'],-90)
        fill['end']=[float('nan'),1]
        with self.assertRaises(ValueError): normalize_fill(fill,'test')

    def test_texture_residual_is_not_a_pass(self):
        img=self.rgba.copy()
        img[::2,:,:3]=255-img[::2,:,:3]
        _,report=fit_gradient(img,np.ones((80,120),bool),[[0,40],[120,40]])
        self.assertGreater(report['region_rgb_rmse'],40)
        self.assertEqual(report['reference_fidelity_status'],'NOT_CALIBRATED')


if __name__=='__main__': unittest.main()
