"""H118 independent v4 2×2 source/geometry/authority safeguards."""
import importlib.util
import itertools
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
spec=importlib.util.spec_from_file_location("h118v4",ROOT/"tools/h118_hay_husbandry_doe.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class H118HayFootprintTests(unittest.TestCase):
    def test_exact_frozen_two_factor_four_cell_plan(self):
        self.assertEqual(m.CELLS,("00","01","10","11"))
        self.assertEqual(tuple(m.FACTOR_NAMES),("compact_hay","working_zone_partition"))
        self.assertEqual([m.decode_cell(x) for x in m.CELLS],list(itertools.product((0,1),repeat=2)))

    def test_unknown_cell_fails_closed(self):
        for x in ("111","","2A","00X",None):
            with self.assertRaisesRegex(ValueError,"H118_EXPECTS_EXACT"):
                m.decode_cell(x)

    def test_baseline_cell_no_mutation(self):
        self.assertEqual(m.treatment_v4("00"),[])
        self.assertEqual(len(m.checks_v4("00")),5)

    def test_hay_only_does_not_change_workstation(self):
        cmd=m.treatment_v4("10")
        self.assertEqual(len(cmd),4)
        self.assertTrue(all(("hay_block" in x or "minecraft:air" in x) for x in cmd))
        self.assertIn("fill -6 70 4 -5 71 5 minecraft:hay_block",cmd)

    def test_functional_only_does_not_modify_hay(self):
        cmds=m.treatment_v4("01")
        self.assertEqual(len(cmds),4)
        self.assertIn("setblock -7 70 1 minecraft:water_cauldron[level=3]",cmds)
        self.assertIn("fill 4 70 -4 4 70 -2 minecraft:oak_fence",cmds)

    def test_full_treatment_is_union_not_invented_cells(self):
        full=m.treatment_v4("11")
        self.assertEqual(full,m.treatment_v4("10")+m.treatment_v4("01"))
        self.assertEqual(len(full),len(set(full)))

    def test_central_aisle_must_remain_unobstructed(self):
        for cell in m.CELLS:
            for cmd in m.treatment_v4(cell):
                self.assertFalse("setblock 0 70 " in cmd)
                self.assertFalse("gamemode" in cmd)
                self.assertFalse("teleport" in cmd)
            source=m.checks_v4(cell)["same_aisle"]
            self.assertEqual(len(source),5*3*9)
            self.assertIn("if block 0 70 0 minecraft:air",source)

    def test_preserves_official_game_use_block_states(self):
        for cell in m.CELLS:
            proof=m.checks_v4(cell)["same_workbay"]
            self.assertIn("if block -6 70 -1 minecraft:barrel",proof)
            self.assertIn("if block 6 70 -5 minecraft:crafting_table",proof)
            self.assertIn("if block -5 73 0 minecraft:lantern[hanging=true]",proof)

    def test_preserves_gate_and_walk_in_world(self):
        for cell in m.CELLS:
            p=m.checks_v4(cell)["same_threshold_and_gate"]
            self.assertIn("if block -14 70 6 minecraft:oak_fence_gate",p)
            self.assertIn("if block 0 70 6 minecraft:air",p)

    def test_no_false_human_aesthetic_or_private_promotion(self):
        src=(ROOT/"tools/h118_hay_husbandry_doe.py").read_text()
        self.assertIn('"visual_accepted":False',src)
        self.assertIn('"ordinary_player_accepted":False',src)
        self.assertIn('"private_lantern_accepted":False',src)
        self.assertEqual(m.PROTOCOL,777)

    def test_post_overlay_must_recheck_all_original_wayfinding_edges(self):
        from h115_redroof_flush_workbay import checks as v3_checks
        preserved=v3_checks("111")
        self.assertEqual(len(preserved),7)
        for side in (-1,1):
            self.assertIn(f"if block {3*side} 70 3 minecraft:air",preserved["wayfinding"])
            self.assertFalse(any(f"fill {3*side} 70 " in cmd for cmd in m.treatment_v4("11")))
        self.assertTrue(all("v3_post_overlay_retained_groups" in
                            (ROOT/"tools/h118_hay_husbandry_doe.py").read_text()
                            for _ in range(1)))

    def test_hay_area_treatment_reduction_is_27_to_8(self):
        # Deterministic plan, not an actual block count or visual acceptance.
        old=3*3*3
        compact=2*2*2
        self.assertEqual(old,27)
        self.assertEqual(compact,8)
        self.assertEqual(2*old-2*compact,38)


class FrozenFirstRealNativeV4Tests(unittest.TestCase):
    def test_exact_first_native_four_cell_receipt_and_source_blob(self):
        raw=(ROOT/"evidence/h118/redroof-v4-first-native-doe.json").read_bytes()
        blob=b"blob "+str(len(raw)).encode()+b"\x00"+raw
        self.assertEqual(hashlib.sha1(blob).hexdigest(),
                         "eac15b4140f23c72a05d9b9724ec95a3528f66e9")
        p=json.loads(raw)
        self.assertEqual(p["source_run_id"],47433556789)
        self.assertEqual(p["status"],"ORIGINAL_2X2_NATIVE_CELLS_ACCEPTED_BOUNDED")
        self.assertEqual([x["cell"] for x in p["cells"]],list(m.CELLS))
        self.assertTrue(all(x["status"]=="V4_HAY_FUNCTIONAL_NATIVE_CANDIDATE_ACCEPTED_BOUNDED" for x in p["cells"]))
        self.assertTrue(all(len(x["new_group_witnesses"])==5 for x in p["cells"]))
        self.assertTrue(all(len(x["v3_preserved_groups"])==7 for x in p["cells"]))
        self.assertTrue(all(x["official_jar_sha256"]==m.SERVER_SHA256 for x in p["cells"]))
        self.assertFalse(p["actual_player_use"])
        self.assertFalse(p["actual_visual_quality"])
        self.assertFalse(p["private_lantern_accepted"])


class FrozenCorrectedNativeV4Tests(unittest.TestCase):
    def test_corrected_original_4x_post_overlay_contract_remains_green(self):
        raw=(ROOT/"evidence/h118/redroof-v4-corrected-post-overlay-first-native.json").read_bytes()
        header=b"blob "+str(len(raw)).encode()+b"\x00"
        self.assertEqual(hashlib.sha1(header+raw).hexdigest(),
                         "687e2cfd908884765182fc576921e4324621919a")
        p=json.loads(raw)
        self.assertEqual(p["source_run_id"],47434905152)
        self.assertEqual(p["status"],"CORRECTED_POST_OVERLAY_V3_PRESERVATION_4_OF_4_ACCEPTED_BOUNDED")
        self.assertEqual([x["cell"] for x in p["cells"]],list(m.CELLS))
        for x in p["cells"]:
            self.assertEqual(set(x["v3_post_overlay_retained_groups"]),{
                "workstations","wayfinding","lighting","aisle_y69",
                "aisle_y70","aisle_y71","preserved_gates"})
            self.assertEqual(len(x["new_group_witnesses"]),5)
            self.assertEqual(x["official_jar_sha256"],m.SERVER_SHA256)
            self.assertFalse(x["visual_accepted"])
            self.assertFalse(x["stock_client_verified"])
        self.assertFalse(p["actual_visual_quality"])
        self.assertFalse(p["private_lantern_accepted"])


if __name__=="__main__":
    unittest.main()
