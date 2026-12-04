"""Deterministic factorial plan and scope checks."""
import itertools
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import h114_redroof_workbay_doe as m


class WorkbayDOE(unittest.TestCase):
    def test_complete_factorial(self):
        self.assertEqual(len(m.CELLS),8)
        self.assertEqual(set(m.CELLS),{"".join(map(str,x)) for x in itertools.product((0,1),repeat=3)})
        self.assertEqual(m.treatment("000"),[])
        self.assertEqual(len({tuple(m.treatment(c)) for c in m.CELLS}),8)

    def test_factor_commands_disjoint(self):
        single=[set(m.treatment(c)) for c in ("100","010","001")]
        for a,b in itertools.combinations(single,2):
            self.assertFalse(a & b)
        self.assertEqual(set(m.treatment("111")),set.union(*single))

    def test_deterministic_and_no_player_privileges(self):
        for cell in m.CELLS:
            p=m.treatment(cell)
            self.assertEqual(p,m.treatment(cell))
            self.assertEqual(len(p),len(set(p)))
            self.assertTrue(all(c.startswith(("setblock ","fill ")) for c in p))

    def test_control_and_treatment_floor_levels(self):
        self.assertIn("setblock -6 70 -1 minecraft:dark_oak_planks",m.treatment("100"))
        self.assertIn("setblock -6 71 -1 minecraft:barrel",m.treatment("100"))
        self.assertIn("if block -6 70 -1 minecraft:barrel",m.checks("000")["workstations"])
        self.assertIn("if block -6 71 -1 minecraft:barrel",m.checks("100")["workstations"])

    def test_common_clearance_and_gate_controls(self):
        ref=m.checks("000")
        for cell in m.CELLS:
            q=m.checks(cell)
            self.assertEqual(set(q),set(ref))
            for k in ("aisle_y70","aisle_y71","aisle_y72","preserved_gates"):
                self.assertEqual(q[k],ref[k])
            self.assertEqual(len(q["aisle_y71"]),45)
        for group in ref.values():
            self.assertLess(len(" ".join(group)),3000)

    def test_bad_cell(self):
        for cell in ("","0011","20a",None):
            with self.assertRaises(ValueError):
                m.treatment(cell)


if __name__=="__main__":
    unittest.main()
