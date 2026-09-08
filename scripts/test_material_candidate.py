import unittest
import numpy as np
from evaluate_material_candidate import assess

class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.ref=np.full((32,32,4),255,dtype=np.uint8)
        self.mask=np.zeros((32,32),bool);self.mask[8:24,8:24]=True
        self.ref[self.mask,:3]=80
        self.before=self.ref.copy();self.before[self.mask,:3]=150
    def test_better_requires_reopen(self):
        self.assertEqual(assess(self.ref,self.before,self.ref,self.mask)['decision'],'REVIEW_PENDING_REOPEN')
    def test_reopen_is_not_one_to_one_acceptance(self):
        r=assess(self.ref,self.before,self.ref,self.mask,self.ref)
        self.assertEqual(r['decision'],'ELIGIBLE_FOR_REVIEW');self.assertFalse(r['automatic_promotion'])
        self.assertEqual(r['reference_fidelity_status'],'NOT_ACCEPTED_1_TO_1')
    def test_noop_rejected(self):
        self.assertEqual(assess(self.ref,self.before,self.before,self.mask)['decision'],'REJECT')
    def test_worse_rejected(self):
        after=self.before.copy();after[self.mask,:3]=240
        self.assertEqual(assess(self.ref,self.before,after,self.mask)['decision'],'REJECT')
    def test_collateral_rejected(self):
        after=self.ref.copy();after[0,0,0]=0
        self.assertIn('OUTSIDE_REGION_CHANGED',assess(self.ref,self.before,after,self.mask)['reasons'])
    def test_bad_reopen(self):
        self.assertIn('REOPEN_RENDER_CHANGED',assess(self.ref,self.before,self.ref,self.mask,self.before)['reasons'])
    def test_bad_size(self):
        with self.assertRaises(ValueError):assess(self.ref,self.before,self.ref[:20],self.mask)
    def test_empty_mask(self):
        with self.assertRaises(ValueError):assess(self.ref,self.before,self.ref,self.mask & False)
if __name__=='__main__':unittest.main()
