import copy
from pathlib import Path
import tempfile
import unittest

import numpy as np
from compile_native_illustrator_scene import canonical_hash, compile_document, read_json
from validate_native_edit_cases import check_probes
from validate_native_playback import validate


class SemanticGeometryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = Path(__file__).resolve().parents[1] / 'examples' / 'projected-occlusion.json'
        self.producer = read_json(self.fixture)

    def compile(self, text_elements=()):
        with tempfile.TemporaryDirectory() as output:
            files = compile_document(self.producer, self.fixture, {'text_elements': list(text_elements)}, Path(output))
            scene, plan = (read_json(Path(files[key])) for key in ('scene', 'plan'))
        self.assertEqual(validate(scene, plan)['status'], 'PASS')
        return scene

    def test_complete_connector_stays_behind_all_visible_faces(self):
        original = copy.deepcopy(self.producer)
        scene = self.compile()
        connector, *faces = scene['objects']
        self.assertEqual(connector['paths'], [original['objects'][0]['path']])
        self.assertEqual(connector['paint_order'], 10)
        self.assertEqual(len(faces), 3)
        self.assertTrue(all(f['closed'] and f['semantic_id'] == 'panel' for f in faces))
        self.assertGreater(len({f['style']['fill']['color'] for f in faces}), 1)
        self.assertEqual(self.producer, original)
        for item in scene['objects']:
            self.assertEqual(item['object_hash'], canonical_hash(
                {key: value for key, value in item.items() if key != 'object_hash'}))

    def test_reject_cycle_and_reordering_across_live_text(self):
        with self.assertRaisesRegex(ValueError, 'live text'):
            self.compile([{'paint_order': 15}])
        self.producer['occlusions'].append({'back': 'panel', 'front': 'connector'})
        with self.assertRaisesRegex(ValueError, 'cycle'):
            self.compile()

    def test_perspective_curved_arrow_and_near_plane(self):
        projection = self.producer['projection']
        self.producer['objects'][0]['paint_order'] = 100
        projection['camera'].update(kind='perspective', scale=245)
        projection['lighting']['ambient'] = 0
        projection['solids'][0].update(kind='arrow', length=6, width=1.2, head_width=2.4,
                                       head_length=1.5, turn_degrees=85, thickness=.8)
        scene = self.compile()
        cap = next(p for p in scene['objects'] if p['id'] == 'panel.top')
        self.assertGreater(len(cap['paths'][0]), 10)
        self.assertEqual(len(scene['occlusions'][0]['front_ids']), len(scene['objects']) - 1)
        projection['camera']['near'] = 100
        with self.assertRaisesRegex(ValueError, 'near plane'):
            self.compile()

    def test_edit_probe_distinguishes_exposed_geometry_from_blank_space(self):
        baseline = np.array([[[134, 194, 185, 255]]], dtype=np.int16)
        edited = np.array([[[50, 82, 122, 255]]], dtype=np.int16)
        probe = {'point': [0, 0], 'baseline': [134, 194, 185], 'edited': [50, 82, 122]}
        self.assertTrue(all(p['passed'] for p in check_probes([probe], baseline, edited)))
        self.assertFalse(check_probes([probe], baseline, np.full_like(edited, 255))[-1]['passed'])


if __name__ == '__main__':
    unittest.main()
