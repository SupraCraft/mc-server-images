"""H108 new Redroof v2 plan constraints, not authoritative gameplay."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

SRC=Path(__file__).resolve().parents[1]/"tools/h108_redroof_v2_candidate.py"
sys.path.insert(0,str(SRC.parent))
spec=importlib.util.spec_from_file_location("h108v2",SRC)
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class H108NewGeometryTests(unittest.TestCase):
    def setUp(self):
        self.plan=m.plan()

    def test_exact_five_source_review_actions(self):
        self.assertEqual(len(m.INTERVENTIONS),5)
        self.assertEqual(set(m.INTERVENTIONS),{
            "V01-silhouette-architecture","V02-pens-usable-geometry",
            "V03-interior-functional-cues","V04-terrain-context-continuity",
            "V05-threshold-physical-readability"})
        self.assertFalse(self.plan["gameplay_admission"])
        self.assertFalse(self.plan["human_visual_acceptance"])

    def test_full_plan_is_deterministic(self):
        self.assertEqual(m.plan(),m.plan())
        self.assertEqual(len(m.commands()),len(set(m.commands())))

    def test_commands_in_disposable_world_only_and_no_privileges(self):
        commands=m.commands()
        self.assertTrue(all(c.startswith(("fill ","setblock ")) for c in commands))
        for c in commands:
            self.assertNotIn("op ",c)
            self.assertNotIn("kill ",c)
            self.assertNotIn("gamemode ",c)
            self.assertNotIn("minecraft:command_block",c)
            self.assertNotIn(" 69 -69 ",c)

    def test_overlay_does_not_change_base_generator(self):
        text=SRC.read_text()
        self.assertIn("from probe_named_place_visual_26_3 import",text)
        self.assertIn("build_barn_fixture(proc)",text)
        self.assertFalse(any(c in text for c in ["shutil.rmtree(","os.remove("]))

    def test_new_pens_larger_than_original_and_trough(self):
        c=m.INTERVENTIONS["V02-pens-usable-geometry"]
        self.assertIn("fill -18 70 -7 -11 70 -7 minecraft:oak_fence",c)
        self.assertIn("setblock -14 70 6 minecraft:oak_fence_gate[facing=south]",c)
        self.assertIn("setblock 16 70 -4 minecraft:water_cauldron[level=3]",c)
        self.assertIn("fill 9 70 -8 18 72 8 minecraft:air",c)

    def test_functional_interior_does_not_fill_central_aisle(self):
        c=m.INTERVENTIONS["V03-interior-functional-cues"]
        self.assertTrue(any("barrel" in x for x in c))
        self.assertTrue(any("composter" in x for x in c))
        for cmd in c:
            self.assertNotIn("setblock 0 70 ",cmd)

    def test_cupola_not_original_filled_box(self):
        c=m.INTERVENTIONS["V01-silhouette-architecture"]
        self.assertIn("fill -2 84 -2 2 88 2 minecraft:air",c)
        self.assertTrue(any("glass_pane" in x for x in c))
        self.assertTrue(any("spruce_log" in x for x in c))

    def test_diagnostic_swatches_are_removed_in_new_product(self):
        c=m.INTERVENTIONS["V04-terrain-context-continuity"]
        self.assertIn("fill 20 69 8 27 69 24 minecraft:grass_block",c)
        self.assertIn("fill -27 69 8 -20 69 24 minecraft:grass_block",c)
        self.assertTrue(any(" 42 minecraft:dirt_path" in x for x in c))

    def test_contiguous_threshold_floor_is_explicit(self):
        c=m.INTERVENTIONS["V05-threshold-physical-readability"]
        self.assertIn("fill -2 69 5 2 69 8 minecraft:dark_oak_planks",c)
        self.assertIn("fill -2 70 5 2 72 8 minecraft:air",c)

    def test_official_source_version_is_pinned(self):
        self.assertEqual(m.VERSION,"26.3")
        self.assertEqual(m.PROTOCOL,777)
        self.assertEqual(m.SERVER_SHA256,"d052f14d7a173734fba553711e5b570162e2f2a313267ee31a21b975a679be64")

    def test_plan_never_promotes_human_story(self):
        self.assertEqual(self.plan["type"],"new_redroof_v2_candidate_over_historical_v1_generator")
        self.assertTrue(self.plan["source_fixture_preserved"])
        self.assertNotIn("human_accepted",self.plan)


class FrozenFirstRealOfficialWorldTests(unittest.TestCase):
    def test_exact_native_first_pass_receipt_source_and_limits(self):
        raw=(Path(__file__).resolve().parents[1]/"evidence/h108/redroof-v2-first-native-world.json").read_bytes()
        blob=b"blob "+str(len(raw)).encode()+b"\x00"+raw
        self.assertEqual(hashlib.sha1(blob).hexdigest(),"b1c6f41311e41b38474597e7a2a118418b857c62")
        j=json.loads(raw)
        self.assertEqual(j["status"],"NEW_REDROOF_V2_OFFICIAL_BLOCK_STATE_ORACLES_ACCEPTED_BOUNDED")
        self.assertEqual(j["source_jar_sha256"],m.SERVER_SHA256)
        self.assertEqual(set(j["new_variant_correction_latencies"]),
                         {"pens","interior","roof","landscape","threshold"})
        self.assertTrue(j["source_historical_fixture_executed"])
        self.assertFalse(j["renderer_pixels_reviewed"])
        self.assertFalse(j["real_client_passage_test"])
        self.assertFalse(j["human_visual_accepted"])
        self.assertFalse(j["private_lantern_accepted"])


if __name__=="__main__":
    unittest.main()
