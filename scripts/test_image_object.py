import copy
import hashlib
import tempfile
import unittest
from pathlib import Path
import numpy as np
from PIL import Image
from produce_image_object import produce, gradient


class ImageObjectTests(unittest.TestCase):
    def test_locality_cannot_bless_move_ghost(self):
        from validate_native_edit_cases import validate
        from PIL import ImageDraw
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);base=Image.new('RGBA',(80,40),'white')
            ImageDraw.Draw(base).rectangle((10,10,19,19),fill='black')
            base.save(root/'baseline.png');base.save(root/'restored.png')
            Image.new('RGBA',(80,40),'white').save(root/'hide.png')
            moved=base.copy();ImageDraw.Draw(moved).rectangle((50,10,59,19),fill='black');moved.save(root/'move.png')
            scene={'objects':[{'id':'part','bbox':[10,10,10,10],'style':{'stroke':{'width':0}}}]}
            cases={'cases':[{'id':'hide','kind':'hide','object_id':'part'},
                            {'id':'move','kind':'move','object_id':'part','dx':40,'dy':0}]}
            report=validate(scene,cases,root)
            self.assertTrue(all(c['status']=='PASS' for c in report['cases']))
            self.assertEqual(report['no_ghost_status'],'FAIL')
            self.assertEqual(report['status'],'FAIL')

    def test_full_canvas_mask_rejected(self):
        from validate_native_edit_cases import validate
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name in ('baseline','restored','hide'):Image.new('RGBA',(20,20),'white').save(root/(name+'.png'))
            Image.new('L',(20,20),255).save(root/'mask.png')
            scene={'objects':[{'id':'part','bbox':[1,1,5,5],'style':{'stroke':{}}}]}
            cases={'cases':[{'id':'hide','kind':'hide','object_id':'part','mask_ref':str(root/'mask.png')}]}
            with self.assertRaisesRegex(ValueError,'local canonical mask'):validate(scene,cases,root)

    def test_foreground_is_excluded_from_gradient(self):
        rgb=np.full((40,40,3),[180,30,40],dtype=np.uint8)
        rgb[10:30,10:30]=[255,255,255]
        mask=np.ones((40,40),bool);mask[10:30,10:30]=False
        fill, error=gradient(rgb,mask,[[0,0],[39,0]])
        self.assertLess(error,1e-6)
        self.assertEqual({s['color'] for s in fill['stops']},{'#B41E28'})

    def test_source_binding_route_and_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source.png'
            Image.new('RGB',(50,50),(180,30,40)).save(source)
            plan=dict(schema_version='image-object-plan-1.0', review_status='reviewed',
                source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),canvas=[50,50],
                object_id='cell',evaluation_bbox=[5,5,40,40],
                delivery={'target':'native-vector','whole_image_trace_allowed':False,'raster_texture_allowed':False},
                parts=[dict(id='body',role='base_fill',polygon=[[10,10],[40,10],[40,40],[10,40]],
                            gradient_axis=[[10,10],[40,40]],observed_structure='boundary',inferred_structure='smooth curvature')])
            r=produce(source,plan,root/'out')
            self.assertEqual(r['renderer_counts']['image-trace'],0)
            self.assertEqual(r['status'],'PRODUCED_NOT_ACCEPTED')
            self.assertEqual(r['no_ghost_status'],'NOT_VERIFIED')
            self.assertTrue((root/'out'/'illustrator-scene.json').exists())
            for key,value in [('source_sha256','wrong'),('review_status','unreviewed'),('canvas',[51,50])]:
                p=copy.deepcopy(plan);p[key]=value
                with self.assertRaises(ValueError):produce(source,p,root/'bad')
            p=copy.deepcopy(plan);p['delivery']['raster_texture_allowed']=True
            with self.assertRaises(ValueError):produce(source,p,root/'bad')

if __name__=='__main__': unittest.main()
