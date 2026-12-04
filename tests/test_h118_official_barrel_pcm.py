"""H118 official sound-byte admissibility, event mapping and packet provenance falsifiers."""
from array import array
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import h118_official_barrel_pcm as m

ROOT=Path(__file__).resolve().parents[1]
H116=ROOT/"evidence/h116/workbay-window-observation-first-native-pass.json"


class MojangAssetsSourceContract(unittest.TestCase):
    def setUp(self):
        self.mapping={
            "minecraft/sounds.json":{"hash":"a"*40,"size":150},
            "minecraft/sounds/block/barrel/close.ogg":{"hash":"b"*40,"size":132},
            "minecraft/sounds/block/barrel/open1.ogg":{"hash":"c"*40,"size":130},
            "minecraft/sounds/block/barrel/open2.ogg":{"hash":"d"*40,"size":132},
        }

    def test_exact_official_release_pin(self):
        self.assertEqual(m.EXPECTED_VERSION,"26.3")
        self.assertEqual(m.EXPECTED_METADATA_SHA256,"061edddc346be236acf38f51b63c2361b084ae7b0d7ca15367242f99b1596839")

    def test_only_three_exact_barrel_assets(self):
        self.assertEqual(sum(map(len,m.EVENTS.values())),3)
        self.assertEqual(set(m.WIRE_HOLDER_EXPECTED),set(m.EVENTS))

    def test_asset_index_is_strict(self):
        got=m.check_index({"objects":self.mapping})
        self.assertEqual(len(got),4)
        self.assertEqual(got["minecraft/sounds/block/barrel/open1.ogg"]["sha1"],"c"*40)

    def test_missing_indexed_barrel_asset_refused(self):
        self.mapping.pop("minecraft/sounds/block/barrel/open2.ogg")
        with self.assertRaisesRegex(ValueError,"EXPECTED_SOUND_ASSET_NOT_INDEXED"):
            m.check_index({"objects":self.mapping})

    def test_index_hash_not_a_real_sha1_refused(self):
        self.mapping["minecraft/sounds.json"]["hash"]="x"*40
        with self.assertRaisesRegex(ValueError,"SOUND_ASSET_HASH_OR_SIZE_INVALID"):
            m.check_index({"objects":self.mapping})

    def test_sound_event_mapping_exact_variant_set(self):
        s={
            "block.barrel.open":{"sounds":["block/barrel/open1",{"name":"block/barrel/open2","volume":1.0}]},
            "block.barrel.close":{"sounds":["block/barrel/close"]},
        }
        got=m.check_sound_definitions(s)
        self.assertEqual(len(got["block.barrel.open"]),2)
        s["block.barrel.close"]["sounds"]=["block/barrel/open1"]
        with self.assertRaisesRegex(ValueError,"EVENT_TO_ASSET_MAPPING_MISMATCH"):
            m.check_sound_definitions(s)

    def test_historical_native_packets_not_claimed_as_pcm(self):
        data=json.loads(H116.read_text())
        got=m.validate_h116_original(data)
        self.assertEqual(set(got),{"000","111"})
        self.assertTrue(all(x["sound_packets"]==2 for x in got.values()))
        fake=json.loads(H116.read_text())
        item=json.loads(fake["stdout"][0])
        item["observed"]["audio_waveform_captured"]=True
        fake["stdout"][0]=json.dumps(item)
        with self.assertRaisesRegex(ValueError,"H116_RAW_PACKET_OR_WAVEFORM_CLAIM_INCORRECT"):
            m.validate_h116_original(fake)

    def test_scheme_and_mirror_origin_are_fail_closed(self):
        for url in ("http://resources.download.minecraft.net/aa/"+"a"*40,
                    "https://evil.example/aa/"+"a"*40,
                    "https://user@resources.download.minecraft.net/aa/"+"a"*40):
            with self.assertRaisesRegex(ValueError,"UNAUTHORIZED_URL_ORIGIN"):
                m.get_url(url,m.ALLOWED_ASSET_HOSTS,100)

    def test_zero_and_unbounded_pcm_refused(self):
        with self.assertRaisesRegex(ValueError,"DECODED_PCM_SIZE_INVALID"):
            m.pcm_metrics(b"")
        with self.assertRaisesRegex(ValueError,"SILENT_OR_UNDECODED"):
            m.pcm_metrics(b"\0"*800)

    def test_pcm_signal_metrics_are_real_samples_not_asset_claim(self):
        samples=array("h",[0,2000,-2000]*160)
        raw=samples.tobytes()
        got=m.pcm_metrics(raw)
        self.assertEqual(got["pcm16_samples"],480)
        self.assertGreater(got["rms_fraction"],0)
        self.assertEqual(got["pcm16_sha256"],m.digest(raw))
        self.assertFalse(got["original_audio_embedded"])

    def test_licensed_audio_source_is_not_copied_to_git(self):
        script=(ROOT/".github/workflows/h118-barrel-audio-assets.yml")
        if script.is_file():
            s=script.read_text()
            self.assertNotIn("*.ogg",s)
            self.assertNotIn("*.wav",s)
            self.assertIn("retention-days: 2",s)

    def test_no_spatial_hil_audio_claim_is_permitted_in_source(self):
        txt=(ROOT/"tools/h118_official_barrel_pcm.py").read_text()
        self.assertIn('"real_stock_client_audio_capture":False',txt)
        self.assertIn('"matched_exact_played_variant_to_packet":False',txt)
        self.assertIn('"licensed_audio_bytes_published":False',txt)


class FrozenRealMojangAudioSourceTests(unittest.TestCase):
    def test_exact_first_official_ogg_pcm_metrics_byte_locked(self):
        raw=(ROOT/"evidence/h118/barrel-official-source-audio.json").read_bytes()
        blob=b"blob "+str(len(raw)).encode()+b"\x00"+raw
        self.assertEqual(hashlib.sha1(blob).hexdigest(),
                         "bc73d20a028358264ffd2cb85520eb8da72ba416")
        r=json.loads(raw)
        self.assertEqual(r["status"],"ACTUAL_OFFICIAL_AUDIO_ASSETS_DECODED_BOUNDED")
        self.assertEqual(r["official_version_metadata_sha256"],m.EXPECTED_METADATA_SHA256)
        self.assertEqual(r["actual_asset_count"],3)
        self.assertEqual({x["path"] for x in r["clips"]},
                         {v for group in m.EVENTS.values() for v in group})
        self.assertEqual({x["event"] for x in r["clips"]},set(m.EVENTS))
        self.assertTrue(all(x["waveform"]["pcm16_samples"]>100 for x in r["clips"]))
        self.assertTrue(all(x["waveform"]["rms_fraction"]>0 for x in r["clips"]))
        self.assertTrue(all(x["waveform"]["original_audio_embedded"] is False for x in r["clips"]))
        self.assertFalse(r["matched_exact_played_variant_to_packet"])
        self.assertFalse(r["real_stock_client_audio_capture"])
        self.assertFalse(r["licensed_audio_bytes_published"])
        self.assertFalse(r["private_lantern_accepted"])


if __name__=="__main__":
    unittest.main()
