from pathlib import Path
import math
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import h116_animal_clearance as m

class TestClearance(unittest.TestCase):
    def test_cells(self):
        self.assertEqual(set(m.CELLS),{"closed-near","closed-far","open_gate-near","open_gate-far"})
        for d in m.DISTANCES:
            self.assertEqual(m.config("closed-"+d)["lure_z"],m.config("open_gate-"+d)["lure_z"])
        self.assertEqual(m.treatment("open_gate-near"),m.treatment("open_gate-far"))
        self.assertEqual(m.treatment("closed-near"),[])
    def test_measured_prior_center_is_not_clearance(self):
        self.assertFalse(m.clearance([-13.5,70,7.4431995077501085],.9))
        self.assertFalse(m.clearance([-13.5,70,7.49],.9))
        self.assertTrue(m.clearance([-13.5,70,7.51],.9))
        self.assertFalse(m.clearance([-12.5,70,9.5],.9))
        self.assertFalse(m.clearance([-13.5,71,9.5],.9))
    def test_width_dependency(self):
        self.assertTrue(m.clearance([-13.5,70,7.4],.5))
        self.assertFalse(m.clearance([-13.5,70,7.4],.9))
