from pathlib import Path
import tempfile
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import h115_animal_trajectory as m

class Trajectory(unittest.TestCase):
    def test_cells(self):
        self.assertEqual(len(m.CELLS),10)
        for barrier in m.BARRIERS:
            self.assertEqual(m.treatment(barrier+"-0"),m.treatment(barrier+"-1"))
            self.assertNotEqual(m.lure_condition(barrier+"-0"),m.lure_condition(barrier+"-1"))
    def test_treatment_does_not_move_animal(self):
        for cell in m.CELLS:
            for cmd in m.treatment(cell):
                self.assertTrue(cmd.startswith(("fill ","setblock ")))
    def test_pos_envelope(self):
        prefix="[12:00:00] [Server thread/INFO]: "
        say=lambda x:prefix+"[Not Secure] [Server] M_"+x
        pos=prefix+"System chat: Sheep has the following entity data: [-13.5d, 70.0d, 7.25d]"
        good=[say("BEGIN"),say("HEALTH"),pos,say("END")]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"log"
            p.write_text("\n".join(good))
            self.assertEqual(m.snapshot(p,"M"),[-13.5,70.,7.25])
            for bad in ([good[0],good[1],good[3]], [good[0],good[1],pos,pos,good[3]],
                        [good[0],pos,good[1],good[3]], [good[0],good[1],"foreign "+pos,good[3]]):
                p.write_text("\n".join(bad))
                with self.assertRaises(ValueError): m.snapshot(p,"M")
