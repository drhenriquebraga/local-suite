"""A 4D editor opens the visible phase, never the separate export target."""
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
SUITE=ROOT.parent/'radai-suite-release-v816'
sys.path[:0]=[str(ROOT/'app'),str(SUITE/'app')]
import radai_lung_screen as screen
import radai_thumbnail


class PhaseBridge(unittest.TestCase):
    def test_phase_order_and_identity_preserved(self):
        series=[{'pasta':'synthetic-first','uid':'1.2.3'},
                {'pasta':'synthetic-second','uid':'1.2.4'}]
        frames=[{'mpr':{'axial':'synthetic-frame-0'}},
                {'mpr':{'axial':'synthetic-frame-1'}}]
        result=screen._cine_com_referencias(frames,series)
        self.assertNotIn('contour_reference',frames[0])
        for frame,source in zip(result,series):
            self.assertEqual(radai_thumbnail.resolver(frame['contour_reference']),
                             (source['pasta'],source['uid']))
        self.assertEqual(result[1]['mpr'],frames[1]['mpr'])

    def test_mismatched_inventory_cannot_guess_phase(self):
        with self.assertRaises(ValueError):
            screen._cine_com_referencias([{}],[])


if __name__=='__main__':unittest.main()
