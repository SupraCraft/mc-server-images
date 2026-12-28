import json
import unittest
from validate_redroof_response import POSES, validate


class Response(unittest.TestCase):
    def test_receipt(self):
        obj = dict(study="Redroof-F-01", units="640x360 original image pixels, origin top left",
                   records=[dict(order=i, sha256=h, selection=[639,359], unsure=False,
                                 elapsed_ms=0, display_width=320.5) for i,h in enumerate(POSES,1)])
        rows = obj["records"]
        rows[-1].update(selection=None, unsure=True)
        raw = json.dumps(obj)
        self.assertEqual(validate(raw)["first_exposure"]["order"], 1)
        self.assertTrue(validate(raw)["later_exposures"][-1]["unsure"])
        for patch in [dict(order=True),dict(order=2),dict(sha256="unknown"),dict(sha256=rows[1]["sha256"]),
                      dict(elapsed_ms=-1),dict(elapsed_ms=True),dict(elapsed_ms=1.5),dict(display_width=0),
                      dict(display_width=float("nan")),dict(display_width=float("inf")),dict(extra=1),
                      dict(unsure=0),dict(unsure=True),dict(selection=None),dict(selection=[False,1]),
                      dict(selection=[640,0]),dict(selection=[0,360]),dict(selection=[0,-1]),dict(selection=[])]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                validate(json.dumps(dict(obj, records=[dict(rows[0],**patch)]+rows[1:])))
        for bad in [raw.replace('"order": 1','"order": 1, "order": 1'), raw.replace('F-01','F-02'),
                    raw.replace('640','641'),json.dumps(dict(obj,records=rows[:3]))]:
            with self.assertRaises(ValueError):
                validate(bad)


if __name__ == "__main__":
    unittest.main()
