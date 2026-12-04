import ast
import itertools
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
import h115_redroof_flush_workbay as m

class FlushWorkbay(unittest.TestCase):
    def test_exact_generator_floor(self):
        tree=ast.parse((ROOT/"tools/probe_named_place_visual_26_3.py").read_text())
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="build_barn_fixture")
        values={n.value for n in ast.walk(fn) if isinstance(n,ast.Constant) and isinstance(n.value,str)}
        self.assertIn("fill -7 69 -5 7 69 5 minecraft:dark_oak_planks",values)
        self.assertIn("fill -7 70 -5 7 70 5 minecraft:air",values)
        self.assertNotIn("fill -7 70 -5 7 70 5 minecraft:dark_oak_planks",values)
    def test_factorial(self):
        self.assertEqual(len(m.CELLS),8)
        self.assertEqual(m.treatment("000"),[])
        self.assertEqual(len({tuple(m.treatment(c)) for c in m.CELLS}),8)
    def test_spatial_separation(self):
        for cell in m.CELLS:
            for cmd in m.treatment(cell):
                self.assertTrue(cmd.startswith(("setblock ","fill ")))
                self.assertNotIn(" 70 -1 minecraft:dark_oak_planks",cmd)
            checks=m.checks(cell)
            self.assertEqual(len(checks["aisle_y69"]),45)
            self.assertIn("if block 0 69 0 minecraft:dark_oak_planks",checks["aisle_y69"])
            self.assertIn("if block 0 70 0 minecraft:air",checks["aisle_y70"])
            self.assertIn("if block 0 71 0 minecraft:air",checks["aisle_y71"])
    def test_actual_workstation_and_path_heights(self):
        self.assertIn("setblock -6 70 -5 minecraft:crafting_table",m.treatment("100"))
        self.assertIn("fill 3 69 -4 3 69 4 minecraft:spruce_planks",m.treatment("010"))
        self.assertIn("if block -6 70 -1 minecraft:barrel",m.checks("000")["workstations"])
        self.assertIn("if block -6 70 -1 minecraft:barrel",m.checks("111")["workstations"])
    def test_no_semantic_promotion(self):
        self.assertEqual(set(m.CELLS),{"".join(map(str,c)) for c in itertools.product((0,1),repeat=3)})
        with self.assertRaises(ValueError): m.treatment("bad")
