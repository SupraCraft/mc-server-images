"""Public source-only falsifiers for the bounded pen gate proof."""
import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from h108_pen_accessibility import verify_result,exact_marker

class PenTests(unittest.TestCase):
    def setUp(self):
        self.result={"schema":"supracraft-h108-pen-player/v1","player":"SupraCraftPen",
            "requested_version":"26.3","negotiated_version":"26.3","protocol":777,
            "mode":"unprivileged_real_client_gate_activation","connected":True,
            "placed_or_teleported_by_bot":False,"gate_before":False,"gate_after":True,
            "inside":True,"server_position_witness":True,"stock_client":False,
            "private_lantern":False,"start":[-13.5,70,9.5],"end":[-13.5,70,3.8]}
        self.packets=[{"name":"block_place","data":{"location":{"x":-14,"y":70,"z":6}}}]
    def test_positive_transition_derived(self):
        self.assertTrue(verify_result(self.result,0,self.packets,True,True)["gate_transition"])
    def test_closed_open_and_actual_authority(self):
        for key,value in (("gate_before",True),("gate_after",False),("protocol",766),
                          ("inside",False),("connected",False),("player","Other"),
                          ("server_position_witness",False),("stock_client",True)):
            with self.subTest(key=key):
                r=copy.deepcopy(self.result);r[key]=value
                with self.assertRaises(ValueError): verify_result(r,0,self.packets,True,True)
    def test_bad_positions(self):
        for key,v in (("start",[-14.5,70,9.5]),("end",[-13.5,70,9.5]),
                      ("end",[-13.5,70,float("nan")]),("end",[-13.5,71,3.8])):
            r=copy.deepcopy(self.result);r[key]=v
            with self.assertRaises(ValueError): verify_result(r,0,self.packets,True,True)
    def test_missing_official_witness(self):
        for closed,inside in ((False,True),(True,False)):
            with self.assertRaises(ValueError): verify_result(self.result,0,self.packets,closed,inside)
    def test_packet_negatives(self):
        for packets in ([], self.packets*2, self.packets+[{"name":"chat_command"}],
                        [{"name":"block_place","data":{"location":{"x":-15,"y":70,"z":6}}}]):
            with self.assertRaises(ValueError): verify_result(self.result,0,packets,True,True)
    def test_nonzero_exit(self):
        with self.assertRaises(ValueError): verify_result(self.result,1,self.packets,True,True)
    def test_exact_marker(self):
        marker="H110_PLAYER_OUTSIDE_CLOSED"
        line="[12:34:56] [Server thread/INFO]: [Not Secure] [Server] "+marker
        self.assertTrue(exact_marker(line,marker))
        for bad in ("chat "+line,line+" extra","[12:34:56] [Server thread/INFO]: <player> "+marker):
            self.assertFalse(exact_marker(bad,marker))
