"""Producer regression tests; Illustrator playback tests are separate live canaries."""
import copy
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from produce_semantic_landmarks import fit, produce
from compile_native_illustrator_scene import compile_document
from assert_render_equal import compare


def fixture():
    return dict(schema_version='semantic-landmarks-1.0',scene_id='test',intent='refined-redraw',review_status='reviewed',
                source={'kind':'authored-test','identity':'fixture'},
                coordinate_system=dict(unit='pixel',width=100,height=100,origin='top-left'),
                parts=[dict(id='cell.body',semantic_id='cell',role='base_fill',paint_order=0,closed=True,
                            landmarks=[[10,10],[90,10],[90,90],[10,90]],corners=[0,1,2,3],
                            fill='#FFFFFF',provenance={'method':'test'}),
                       dict(id='cell.line',semantic_id='cell.line',role='structural_line',paint_order=1,closed=False,
                            landmarks=[[30,30],[40,50],[65,35]],fill='none',stroke={'color':'#000000','width':2},
                            inside='cell.body',provenance={'method':'test'})])


class LandmarksTest(unittest.TestCase):
    def test_open_interpolation_and_handles(self):
        points=[[10,10],[25,40],[50,20]]; p=fit(points,False)
        self.assertEqual([(c['x'],c['y']) for c in p], [tuple(v) for v in points])
        self.assertNotEqual(p[1]['c1x'],p[0]['x'])
        self.assertEqual(len(p),3)

    def test_closed_tangent_and_duplicate_endpoint(self):
        points=[[10,10],[40,10],[40,40],[10,40]]
        p=fit(points,True)
        self.assertEqual(p,fit(points+[points[0]],True))
        self.assertEqual(p[-1],{'cmd':'Z'})
        self.assertAlmostEqual(p[1]['c1x']-p[0]['x'],p[0]['x']-p[-2]['c2x'])
        self.assertAlmostEqual(p[1]['c1y']-p[0]['y'],p[0]['y']-p[-2]['c2y'])

    def test_no_area_filter_small_feature(self):
        p=fit([[10,10],[10.05,10],[10.05,10.05]],True)
        self.assertEqual(len(p),5)

    def test_bad_coordinates_and_tension(self):
        for points in ([[0,0],[float('nan'),2]],[[1,1],[1,1]]):
            with self.assertRaises(ValueError):fit(points,False)
        with self.assertRaises(ValueError):fit([[1,1],[3,3]],False,1.2)

    def test_requires_review_and_intent(self):
        for field,value in [('review_status','unreviewed'),('intent','1:1 guaranteed')]:
            f=fixture();f[field]=value
            with self.assertRaises(ValueError):produce(f)

    def test_containment_includes_stroke(self):
        f=fixture();f['parts'][1]['landmarks']=[[11,11],[12,12]]
        with self.assertRaisesRegex(ValueError,'spills'):produce(f)

    def test_budget_and_duplicate_order(self):
        f=fixture();f['budget']={'max_paths':1}
        with self.assertRaises(ValueError):produce(f)
        f=fixture();f['parts'][1]['paint_order']=0
        with self.assertRaises(ValueError):produce(f)

    def test_deterministic_compile_without_mutating_landmarks(self):
        f=fixture(); original=copy.deepcopy(f)
        s,r=produce(f); self.assertEqual(f,original)
        self.assertEqual(s,produce(f)[0]);self.assertFalse(r['reference_similarity_pass'])
        with tempfile.TemporaryDirectory() as d:
            result=compile_document(s,Path(d)/'p.json',{'text_elements':[]},Path(d))
            self.assertTrue(Path(result['scene']).is_file())
        self.assertEqual(r['object_count'],2)
        self.assertEqual(r['anchor_count'],7)

    def test_gate_sees_alpha_and_dimensions(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'a.png',Path(d)/'b.png'
            Image.new('RGBA',(3,3),(255,255,255,0)).save(a)
            Image.new('RGBA',(3,3),(255,255,255,1)).save(b)
            self.assertEqual(compare(a,b)['status'],'FAIL')
            self.assertEqual(compare(a,a)['status'],'PASS')
            Image.new('RGBA',(4,3)).save(b)
            self.assertFalse(compare(a,b)['dimensions_equal'])

    def test_edit_probe_rejects_no_effect_and_collateral(self):
        from validate_native_edit_cases import validate
        from PIL import ImageDraw
        scene={'objects':[{'id':'dot','bbox':[8,8,5,5],'style':{'stroke':{'type':'none'}}}]}
        cases={'cases':[{'id':'hide','kind':'hide','object_id':'dot'}]}
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); base=Image.new('RGBA',(30,30),'white')
            ImageDraw.Draw(base).rectangle((8,8,12,12),fill='black')
            base.save(root/'baseline.png');base.save(root/'restored.png');base.save(root/'hide.png')
            self.assertEqual(validate(scene,cases,root)['status'],'FAIL')
            edited=Image.new('RGBA',(30,30),'white');edited.save(root/'hide.png')
            self.assertEqual(validate(scene,cases,root)['status'],'PASS')
            ImageDraw.Draw(edited).point((25,25),fill='black');edited.save(root/'hide.png')
            self.assertEqual(validate(scene,cases,root)['status'],'FAIL')


if __name__=='__main__':unittest.main()
