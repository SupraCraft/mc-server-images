import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from test_h118_v4_real_render import source_receipt
import workbay_focus as w


class Focus(unittest.TestCase):
    def test_cells(self):
        a,b,c,d,e,f = [set(w.plan(k)[0]) for k in w.CELLS]
        self.assertEqual(list(map(len,(a,b,c,d))), [0,4,12,16])
        self.assertEqual(b | c, d)
        self.assertEqual(len({tuple(cmd.split()[1:4]) for cmd in d}),16)
        self.assertEqual(e-d, {f"setblock {x} 70 -1 minecraft:crafting_table" for x in (-4,4)})
        self.assertEqual(len(w.plan("E")[1]),30)
        self.assertEqual(d-f, set())
        self.assertEqual(f-d, {f"setblock {x} 70 -4 minecraft:air" for x in (-4,4)})
        self.assertEqual(len(w.plan("F")[1]),24)
        for k in "ABCD":
            self.assertEqual(len(w.plan(k)[1]),16)
        for cmd in d:
            self.assertIn(abs(int(cmd.split()[1])), (5,6))
        with self.assertRaises(ValueError):
            w.plan("AB")

    def test_end_to_end_and_adversarial(self):
        def fake():
            import sys
            dest = Path(sys.argv[-1])
            r = source_receipt("11")
            r["workbay_native_checks"] = list(w.overlay.h115.checks("111"))
            self.assertEqual(len(w.overlay.h115.treatment("111")),
                             len(w.overlay.PRIOR_MAIN("111"))+8+len(w.plan(dest.name)[0]))
            if dest.name=="F":
                ops=w.overlay.h115.treatment("111")
                self.assertGreater(ops.index("setblock 4 70 -4 minecraft:air"),
                                   ops.index("fill 4 70 -4 4 70 -2 minecraft:oak_fence"))
            for name in w.FRAMES:
                Image.effect_noise((640,360),60).save(dest/(name+".jpg"))
            (dest/"visual-receipt.json").write_text(json.dumps(r))
            return 0
        with patch("builtins.print"), tempfile.TemporaryDirectory() as d, patch.object(w.overlay.core,"main",fake):
            root=Path(d)
            for cell in "ADEF":
                w.render(cell,root)
                self.assertIs(w.overlay.h115.checks,w.overlay.PRIOR_CHECKS)
            w.compare(root,"D")
            w.compare(root,"E")
            w.compare(root,"F")
            self.assertEqual(json.loads((root/"D-E.json").read_text())["control"],"D")
            p=root/"D"/"focus.json"
            original=p.read_text()
            for mutate in (lambda r:r.update(renderer={}),
                           lambda r:r["views"].append(r["views"][1]),
                           lambda r:r["threshold"].update(passed=False),
                           lambda r:r["focus"].update(cell="B"),
                           lambda r:r["workbay_native_checks"].remove("focus"),
                           lambda r:r["image_hashes"].clear(),
                           lambda r:r["views"][1].update(camera_position=[0,0,0])):
                r=json.loads(original)
                mutate(r)
                p.write_text(json.dumps(r))
                with self.assertRaises((ValueError, KeyError)):
                    w.compare(root,"D")
