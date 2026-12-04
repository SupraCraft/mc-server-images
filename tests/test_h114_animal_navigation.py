import itertools
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import h114_animal_navigation as m

class TestPilot(unittest.TestCase):
    def test_cells(self):
        self.assertEqual(set(m.CELLS),{"".join(map(str,p)) for p in itertools.product((0,1),repeat=2)})
        self.assertEqual(m.config("11"),{"gate_open":True,"bait":True})
        self.assertEqual(m.config("00"),{"gate_open":False,"bait":False})
    def test_observation(self):
        marker="M"
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"log"
            for rows,want in [(("M_HEALTH","M_YES","M_END"),True),(("M_HEALTH","M_NO","M_END"),False)]:
                p.write_text("\n".join("[12:00:00] [Server thread/INFO]: [Not Secure] [Server] "+r for r in rows))
                self.assertIs(m.snapshot(p,marker),want)
            for rows in [("M_HEALTH","M_YES","M_NO","M_END"),("M_YES","M_HEALTH","M_END"),("M_HEALTH","M_END"),("M_YES","M_END")]:
                p.write_text("\n".join("[12:00:00] [Server thread/INFO]: [Not Secure] [Server] "+r for r in rows))
                with self.assertRaises(ValueError):m.snapshot(p,marker)
    def test_gate_and_bait_independent(self):
        self.assertEqual(m.gate_condition("00"),m.gate_condition("01"))
        self.assertEqual(m.lure_condition("00"),m.lure_condition("10"))
        self.assertNotEqual(m.gate_condition("00"),m.gate_condition("10"))
        self.assertNotEqual(m.lure_condition("00"),m.lure_condition("01"))
