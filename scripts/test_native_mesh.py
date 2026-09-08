import unittest
import contextlib,hashlib,io,json,tempfile
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from fit_native_mesh import mesh_block, scaffold, main

class NativeMeshTests(unittest.TestCase):
    def setUp(self):
        self.rgb=np.zeros((16,16,3),np.uint8)
        self.rgb[:,:,0]=np.arange(16)[None,:]*16
        self.rgb[:,:,1]=np.arange(16)[:,None]*16
    def test_two_dimensions_survive(self):
        block,stats=mesh_block(self.rgb,[0,0,16,16],8)
        nodes=[line for line in block.splitlines() if '/N X#' in line]
        colors=[tuple(map(float,s[3:s.index(']')].split()[:3])) for s in nodes]
        self.assertGreater(len(set(c[0] for c in colors)),2)
        self.assertGreater(len(set(c[1] for c in colors)),2)
        self.assertEqual(stats['patches'],4)
        self.assertEqual(stats['shared_nodes'],9)
        self.assertEqual(block.count('/P X#'),4)
    def test_no_raster_payload(self):
        block,_=mesh_block(self.rgb,[0,0,16,16],4)
        self.assertNotIn(' XI',block)
        self.assertNotIn('/Image',block)
    def test_budget(self):
        with self.assertRaises(ValueError):mesh_block(self.rgb,[0,0,16,16],2,10)
    def test_canvas_boundary(self):
        with self.assertRaises(ValueError):mesh_block(self.rgb,[12,0,8,8],4)
    def test_nonfinite(self):
        with self.assertRaises(ValueError):mesh_block(self.rgb,[0,0,float('nan'),8],4)
    def test_spacing(self):
        with self.assertRaises(ValueError):mesh_block(self.rgb,[0,0,16,16],1)
    def test_scaffold_drops_old_proxy(self):
        template='Adobe Illustrator(R) 8.0\n%%BoundingBox: 0 0 64 64\n/Mesh X!\nold bitmap XI\n/End X!\ntrailer'
        result=scaffold(template,['NEW MESH'],16,16)
        self.assertNotIn('old bitmap',result)
        self.assertIn('%%BoundingBox: 0 0 16 16',result)
    def test_invalid_scaffold(self):
        with self.assertRaises(ValueError):scaffold('not mesh',[],16,16)

class MeshPlanContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        rgba=np.zeros((16,16,4),np.uint8);rgba[:,:,3]=255
        Image.fromarray(rgba).save(self.root/'canonical.png')
        Image.fromarray(np.zeros((16,16),np.uint8)).save(self.root/'mask.png')
        self.plan=dict(schema_version='native-mesh-plan-1.0',review_status='reviewed',canonical_pixel_sha256=hashlib.sha256(rgba.tobytes()).hexdigest(),spacing=4,objects=[dict(id='part',bbox=[0,0,16,16],clip_polygon=[[0,0],[16,0],[16,16],[0,16]])])
        (self.root/'template.eps').write_text('Adobe Illustrator(R) 8.0\n/Mesh X!\nold\n/End X!\n')
    def run_fit(self):
        (self.root/'plan.json').write_text(json.dumps(self.plan))
        argv=['fit','--canonical',str(self.root/'canonical.png'),'--text-mask',str(self.root/'mask.png'),'--plan',str(self.root/'plan.json'),'--template',str(self.root/'template.eps'),'--output-dir',str(self.root/'fit')]
        with patch('sys.argv',argv),contextlib.redirect_stdout(io.StringIO()):main()
    def test_valid_plan_binds_artifact(self):
        self.run_fit();idx=json.loads((self.root/'fit/mesh-index.json').read_text())
        self.assertEqual(idx['mesh_sha256'],hashlib.sha256((self.root/'fit/mesh-source.eps').read_bytes()).hexdigest())
    def test_wrong_source(self):
        self.plan['canonical_pixel_sha256']='bad'
        with self.assertRaises(ValueError):self.run_fit()
    def test_source_glyphs_rejected(self):
        mask=np.zeros((16,16),np.uint8);mask[8,8]=255;Image.fromarray(mask).save(self.root/'mask.png')
        with self.assertRaises(ValueError):self.run_fit()
    def test_unsafe_id(self):
        self.plan['objects'][0]['id']='../escape'
        with self.assertRaises(ValueError):self.run_fit()
    def test_unreviewed(self):
        self.plan['review_status']='draft'
        with self.assertRaises(ValueError):self.run_fit()
    def test_outside_clip(self):
        self.plan['objects'][0]['clip_polygon'][0]=[-1,0]
        with self.assertRaises(ValueError):self.run_fit()

class TransactionalMeshPlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        rgba=np.zeros((16,16,4),np.uint8);rgba[:,:,3]=255
        Image.fromarray(rgba).save(self.root/'canonical.png');Image.fromarray(np.zeros((16,16),np.uint8)).save(self.root/'mask.png')
        (self.root/'template.eps').write_text('Adobe Illustrator(R) 8.0\n/Mesh X!\nold\n/End X!\n')
        note='{"job_id":"job1","object_id":"part","semantic_id":"unit","role":"base_fill","paint_order":1}'
        path=[{'cmd':'M','x':0,'y':0},{'cmd':'L','x':16,'y':0},{'cmd':'L','x':16,'y':16},{'cmd':'L','x':0,'y':16},{'cmd':'L','x':0,'y':0},{'cmd':'Z'}]
        self.plan=dict(schema_version='native-mesh-plan-2.0',review_status='reviewed',canonical_pixel_sha256=hashlib.sha256(rgba.tobytes()).hexdigest(),baseline_sha256='1'*64,baseline_job_id='job1',spacing=4,max_patches_per_object=32,max_total_patches=32,
            shared_boundaries=[dict(id='edge',path=path,consumers=[dict(object_id='part',direction='forward'),dict(object_id='kept',direction='reverse')])],
            preserve_targets=[dict(action='preserve',object_id='kept',expected_name='FESILENT_NATIVE__kept',expected_note='keep',expected_note_sha256=hashlib.sha256(b'keep').hexdigest(),bbox=[0,0,4,4])],
            objects=[dict(id='part',bbox=[0,0,16,16],clip_path=path,boundary_refs=['edge'],replacement=dict(action='replace',object_id='part',expected_name='FESILENT_NATIVE__part',expected_note=note,expected_note_sha256=hashlib.sha256(note.encode()).hexdigest()),sample_exclusions=[dict(id='particle',polygon=[[6,6],[10,6],[10,10],[6,10]],provenance='inferred-occluded-underlay')])])
    def run_fit(self):
        (self.root/'plan.json').write_text(json.dumps(self.plan))
        argv=['fit','--canonical',str(self.root/'canonical.png'),'--text-mask',str(self.root/'mask.png'),'--plan',str(self.root/'plan.json'),'--template',str(self.root/'template.eps'),'--output-dir',str(self.root/'fit')]
        with patch('sys.argv',argv),contextlib.redirect_stdout(io.StringIO()):main()
    def test_v2_outputs_inferred_underlay_artifacts(self):
        self.run_fit();idx=json.loads((self.root/'fit/mesh-index.json').read_text())
        self.assertTrue(idx['transactional_replacement']);self.assertTrue(idx['underlay_inference'])
        self.assertTrue((self.root/'fit/fitting-source.png').exists());self.assertTrue((self.root/'fit/sample-exclusion-mask.png').exists())
    def test_v2_rejects_note_checksum_mismatch(self):
        self.plan['objects'][0]['replacement']['expected_note_sha256']='0'*64
        with self.assertRaises(ValueError):self.run_fit()
    def test_v2_rejects_multiple_replacements(self):
        self.plan['objects'].append(dict(self.plan['objects'][0],id='part2'))
        with self.assertRaises(ValueError):self.run_fit()
    def test_v2_rejects_unbound_shared_boundary(self):
        self.plan['shared_boundaries'][0]['consumers'][1]['object_id']='missing'
        with self.assertRaises(ValueError):self.run_fit()
if __name__=='__main__':unittest.main()
