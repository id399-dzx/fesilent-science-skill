import copy
import hashlib
import tempfile
import unittest
from pathlib import Path
from semantic_playback import visible_actions
from compile_native_illustrator_scene import normalize_object, validate_dependencies, compile_document, read_json
from validate_native_playback import validate
from prepare_vector_cache import prepare, validate_svg, playback_actions, contour_candidates
from test_native_illustrator_compiler import producer


class SemanticPlaybackTests(unittest.TestCase):
    def test_cache_stages_text_last_and_order_immutable(self):
        units = [dict(id='label',semantic_id='cell',role='text',paint_order=0),
                 dict(id='body',semantic_id='cell',role='body',paint_order=1),
                 dict(id='line',semantic_id='cell',role='structure',paint_order=2),
                 dict(id='shade',semantic_id='cell',role='material',paint_order=3)]
        original=copy.deepcopy(units)
        actions=playback_actions(units,['body'])
        self.assertEqual(actions,[dict(id='body',stage='contour'),dict(id='line',stage='final'),
                                  dict(id='body',stage='final'),dict(id='shade',stage='final'),
                                  dict(id='label',stage='final')])
        self.assertEqual(units,original)
        self.assertEqual(len([a for a in actions if a['stage']=='final']),len(units))

    def test_cache_contour_excludes_atomic_appearances(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'a.svg'
            p.write_text('<svg><path id="a"/><g id="b"><path/></g>'
                         '<path id="c" clip-path="url(#x)"/><text id="t">Hi</text></svg>')
            units=[dict(id=i,role='body') for i in 'abc']+[dict(id='t',role='text')]
            self.assertEqual(contour_candidates(p,units),['a'])
            self.assertEqual(contour_candidates(Path(td)/'a.ai',units),[])
            units[-1]['role']='body'
            with self.assertRaisesRegex(ValueError,'role text'):contour_candidates(p,units)

    def test_compiled_plan_guard(self):
        with tempfile.TemporaryDirectory() as td:
            paths=compile_document(producer(),Path(td)/'producer.json',{'text_elements':[]},Path(td))
            scene,plan=read_json(Path(paths['scene'])),read_json(Path(paths['plan']))
            self.assertEqual(validate(scene,plan)['status'],'PASS')
            broken=copy.deepcopy(plan)
            next(a for a in broken['actions'] if a['action']=='apply-final-style')['object_ids']=['wrong']
            with self.assertRaises(ValueError):validate(scene,broken)
            scene['objects'][0]['paths'][0][0]['x']+=1
            with self.assertRaisesRegex(ValueError,'hash'):validate(scene,plan)

    def test_cache_manifest_is_strict(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'a.ai';p.write_bytes(b'fixture-not-opened-in-offline-test')
            m=dict(schema_version='vector-cache-playback-1.0',source_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),canvas=dict(width=100,height=100),units=[dict(id='body',semantic_id='cell',paint_order=1,role='body')])
            bad=copy.deepcopy(m);bad['units'].append(copy.deepcopy(bad['units'][0]))
            with self.assertRaises(ValueError):prepare(p,bad,Path(td)/'bad1')
            bad=copy.deepcopy(m);bad['units'][0]['opactiy']=1
            with self.assertRaisesRegex(ValueError,'unknown'):prepare(p,bad,Path(td)/'bad2')
            bad=copy.deepcopy(m);bad['canvas']['width']=float('nan')
            with self.assertRaises(ValueError):prepare(p,bad,Path(td)/'bad3')

    def test_dependency_before_style_preserves_paint_order(self):
        objects = [normalize_object(o, i) for i, o in enumerate(producer()['objects'])]
        original = copy.deepcopy(objects)
        validate_dependencies(objects)
        actions = visible_actions(objects)
        styles = [a['object_ids'][0] for a in actions if a['action']=='apply-final-style']
        self.assertLess(styles.index('mouse.body'), styles.index('mouse.shadow'))
        self.assertEqual(len(styles), len(set(styles)))
        self.assertEqual(set(styles), {o['id'] for o in objects})
        self.assertEqual(objects, original)
        self.assertTrue(all(len(a['object_ids'])==1 for a in actions))

    def test_dependency_overrides_role_order(self):
        objects = [normalize_object(o, i) for i, o in enumerate(producer()['objects'])]
        objects[0]['dependencies']=['mouse.eye']
        validate_dependencies(objects)
        styles=[a['object_ids'][0] for a in visible_actions(objects) if a['action']=='apply-final-style']
        self.assertLess(styles.index('mouse.eye'),styles.index('mouse.body'))

    def test_all_structure_is_visible_before_filling(self):
        objects = [normalize_object(o, i) for i, o in enumerate(producer()['objects'])]
        actions = visible_actions(objects)
        first_fill = next(i for i, a in enumerate(actions) if a['action']=='apply-final-style')
        self.assertEqual({a['object_ids'][0] for a in actions[:first_fill]},
                         {'mouse.body', 'mouse.tail', 'mouse.eye', 'mouse.shadow'})
        self.assertTrue(all(a['action']=='apply-final-style' for a in actions[first_fill:]))

    def test_existing_plan_keeps_its_original_schedule(self):
        with tempfile.TemporaryDirectory() as td:
            files = compile_document(producer(), Path(td)/'producer.json', {'text_elements':[]}, Path(td))
            scene, plan = read_json(Path(files['scene'])), read_json(Path(files['plan']))
        start = next(i for i, a in enumerate(plan['actions']) if a['action']=='reveal-contours')
        stop = next(i for i, a in enumerate(plan['actions']) if a['action']=='remove-transient')
        plan['presentation'] = 'semantic-object-stages'
        plan['actions'][start:stop] = visible_actions(scene['objects'], legacy=True)
        self.assertEqual(validate(scene, plan)['status'], 'PASS')

    def test_contract_rejects_typos_and_coercion(self):
        for key,value in [('opactiy',.5),('closed','false'),('paint_order',1.5),('blend_mode','typo')]:
            o=copy.deepcopy(producer()['objects'][0]);o[key]=value
            with self.assertRaises(ValueError):normalize_object(o,0)
        o=copy.deepcopy(producer()['objects'][0]);o['path'][1]['c1xx']=20
        with self.assertRaises(ValueError):normalize_object(o,0)

    def test_cache_security_and_canvas(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'a.svg'
            base='<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0 0 100 100">{}</svg>'
            for bad in ['<image href="x"/>','<script/>','<rect style="fill:red"/>','<rect fill="url(https://example.com/x)"/>','<rect fill="URL(https://example.com/x)"/>','<rect fill="url(#missing)"/>']:
                p.write_text(base.format(bad))
                with self.assertRaises(ValueError):validate_svg(p,100,100)
            p.write_text(base.format('<rect id="body" width="10" height="10"/>'))
            validate_svg(p,100,100)
            with self.assertRaises(ValueError):validate_svg(p,200,100)
            m=dict(schema_version='vector-cache-playback-1.0',source_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),canvas=dict(width=100,height=100),units=[dict(id='body',semantic_id='cell',paint_order=1,role='body')])
            config=prepare(p,m,Path(td)/'job')
            self.assertEqual(config['reveal_order'],['body'])
            self.assertEqual(Path(config['source']).read_bytes(),p.read_bytes())
            with self.assertRaises(FileExistsError):prepare(p,m,Path(td)/'job')
            m['source_sha256']='wrong'
            with self.assertRaises(ValueError):prepare(p,m,Path(td)/'other')


if __name__=='__main__':unittest.main()
