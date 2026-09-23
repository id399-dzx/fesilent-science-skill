"""Regression checks for candidate retention, approvals and the optional tracer."""
import copy,json,tempfile,unittest
from pathlib import Path
from PIL import Image,ImageDraw
from prepare_ocr_manifest import build
from text_manifest_contract import normalize_text_manifest,review_signature
from prepare_reference import expand_scientific_runs
from vectorize_vtracer import trace
from prepare_geometry_cache import prepare
from compare_trace_candidates import compare

class SourceTracingTests(unittest.TestCase):
    def draft(self):
        return build([[[[5,5],[95,5],[95,25],[5,25]], 'β π Eu³⁺ H₂O 费思量',.21]],120,80)
    def approve(self,m):
        for c in m['ocr_candidates']:
            c['reviewed']=True;c['review_signature']=review_signature(next(e for e in m['text_elements'] if e['id']==c['id']))
        return m
    def test_lossless_low_confidence_unicode(self):
        m=self.draft();self.assertEqual(m['text_elements'][0]['content'],'β π Eu³⁺ H₂O 费思量')
        self.assertEqual(m['ocr_candidates'][0]['confidence'],.21)
    def test_unreviewed_fails(self):
        with self.assertRaisesRegex(ValueError,'Unreviewed'):normalize_text_manifest(self.draft())
    def test_review_and_stale_style(self):
        m=self.approve(self.draft());normalize_text_manifest(m)
        m['text_elements'][0]['rotation']=31
        with self.assertRaisesRegex(ValueError,'stale'):normalize_text_manifest(m)
    def test_missing_candidate_text_fails(self):
        m=self.approve(self.draft());m['text_elements']=[]
        with self.assertRaisesRegex(ValueError,'omitted'):normalize_text_manifest(m)
    def test_explicit_non_text_exclusion(self):
        m=self.draft();m['text_elements']=[];c=m['ocr_candidates'][0]
        c.update(reviewed=True,disposition='non_text')
        with self.assertRaises(ValueError):normalize_text_manifest(m)
        c['reason']='Reviewed source: detector selected a hatch pattern'
        normalize_text_manifest(m)
    def test_scientific_expansion_requires_bound_signature(self):
        m=self.approve(self.draft());expanded=expand_scientific_runs(m)
        with self.assertRaisesRegex(ValueError,'stale'):normalize_text_manifest(expanded)
        self.approve(expanded);normalize_text_manifest(expanded)
        self.assertTrue(expanded['text_elements'][0]['runs'])
    def test_legacy_unchanged(self):
        self.assertEqual(normalize_text_manifest({'schema_version':'1.0','text_elements':[]})['text_elements'],[])
    def test_tracer_cache_and_source_safety(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);src=r/'细线.png';out=r/'candidate.svg'
            im=Image.new('RGB',(160,100),'white');draw=ImageDraw.Draw(im)
            draw.ellipse((15,15,90,85),fill='#DA819F');draw.line((85,18,140,72),fill='black',width=2)
            draw.line((89,16,144,70),fill='black',width=2);draw.ellipse((120,20,123,23),fill='black');im.save(src)
            original=src.read_bytes();report=trace(src,out,r/'input.png',r/'report.json','line-art')
            self.assertEqual((report['width'],report['height']),(160,100))
            cache,state=prepare(out,r/'cache','regression',20,50,320,2200)
            self.assertGreater(cache['total_atoms'],0);self.assertEqual(src.read_bytes(),original)
            with self.assertRaisesRegex(ValueError,'distinct'):trace(src,src,r/'input.png',r/'report.json','detail')
            self.assertEqual(src.read_bytes(),original)
    def test_transparency_not_silently_flattened(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);Image.new('RGBA',(20,20),(0,0,0,0)).save(r/'a.png')
            with self.assertRaisesRegex(ValueError,'Transparent'):trace(r/'a.png',r/'x.svg',r/'p.png',r/'r.json','detail')
    def test_compare_real_difference_and_dimension_guard(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);im=Image.new('RGB',(40,40),'white');ImageDraw.Draw(im).line((5,5,30,30),fill='black',width=2);im.save(r/'a.png')
            Image.new('RGB',(40,40),'white').save(r/'b.png')
            result=compare(r/'a.png',[('same',r/'a.png'),('lost-line',r/'b.png')],{'bond':[0,0,35,35]})
            self.assertAlmostEqual(result['candidates'][0]['whole']['ssim'],1)
            self.assertLess(result['candidates'][1]['regions']['bond']['edge_f1'],.1)
            im.resize((20,20)).save(r/'small.png')
            with self.assertRaisesRegex(ValueError,'canvas mismatch'):compare(r/'a.png',[('wrong',r/'small.png')],{})
    def test_edge_guardrail_rejects_local_regression(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d);im=Image.new('RGB',(80,80),'white');draw=ImageDraw.Draw(im)
            draw.line((5,5,35,35),fill='black',width=2);draw.ellipse((45,45,75,75),outline='red',width=2)
            im.save(r/'source.png');im.save(r/'baseline.png')
            bad=im.copy();ImageDraw.Draw(bad).rectangle((40,40,79,79),fill='white');bad.save(r/'blurred.png')
            result=compare(r/'source.png',[('current',r/'baseline.png'),('blurred',r/'blurred.png')],
                           {'detail':[40,40,40,40]},baseline='current',gate_regions=['detail'])
            self.assertEqual(result['edge_guardrail']['blurred']['status'],'reject')
            self.assertEqual(result['edge_guardrail']['current']['status'],'baseline')
            self.assertIn('edge_f1',result['edge_guardrail']['blurred']['regions']['detail']['failures'])
if __name__=='__main__':unittest.main(verbosity=2)
