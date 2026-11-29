import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import engine
import radai_modes


class MRLazyMasks(unittest.TestCase):
    def test_brain_mri_does_not_request_liver_tasks(self):
        labels = np.zeros((4, 5, 6), dtype=np.uint8)
        labels[1:3, 1:4, 1:5] = 1
        raw = engine.MasksCruas(labels, {1: 'brain'})
        self.assertEqual(radai_modes.complementos_hepaticos_mr({'total_mr': raw}, 'MR', 'perso'), ())
        sentinel = object()
        self.assertIs(raw.get('liver', sentinel), sentinel)
        np.testing.assert_array_equal(raw.get('brain'), labels == 1)

    def test_liver_mri_still_requests_both_required_tasks(self):
        labels = np.ones((4, 5, 6), dtype=np.uint8)
        raw = engine.MasksCruas(labels, {1: 'liver'})
        tasks = radai_modes.complementos_hepaticos_mr({'total_mr': raw}, 'MR', 'auto')
        self.assertEqual(set(tasks), {'liver_segments_mr', 'liver_lesions_mr'})
        self.assertEqual(radai_modes.complementos_hepaticos_mr({'total_mr': raw}, 'MR', 'fast'), tasks)


if __name__ == '__main__': unittest.main()
