import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import h115_workbay_use as m

class TestReceipt(unittest.TestCase):
    def setUp(self):
        self.r={"schema":"h115-workbay-client/v1","protocol":777,"version":"26.3","player":m.BOT,
        "stock_client":False,"official_witness_seen":True,"inventory_before":0,"container_before":1,
        "inventory_after":1,"container_after":0,"window_closed":True,"window_player_before":0,
        "window_player_after":1,"inventory_while_window_open":0,
        "start":[.5,70,9.5],"aisle":[.5,70,-1],"station":[-3.8,70,-1]}
        self.p=[{"direction":"client_send","name":"block_place","at":1,"data":{"location":{"x":-6,"y":70,"z":-1}}},
                {"direction":"client_send","name":"window_click","at":2,"data":{}},
                {"direction":"client_send","name":"close_window","at":3,"data":{}},
                {"direction":"server_to_client","name":"sound_effect","at":4,"data":{}}]
    def test_minecraft_name_contract(self):
        self.assertRegex(m.BOT,r"^[A-Za-z0-9_]{3,16}$")
        js=(Path(__file__).resolve().parents[1]/"tools/h115_workbay_client.js").read_text()
        self.assertIn("username:'"+m.BOT+"'",js)
        self.assertIn("player:'"+m.BOT+"'",js)
    def test_control(self):
        v=m.verify(self.r,self.p,True)
        self.assertEqual(v["sound_packet_count"],1)
        self.assertFalse(v["audio_waveform_captured"])
        self.assertEqual(v["inventory_while_window_open"],0)
        self.assertEqual(v["inventory_after_close"],1)
        self.assertEqual(v["actual_close_packets"],1)
    def test_authority(self):
        with self.assertRaises(ValueError):m.verify(self.r,self.p,False)
        self.r["stock_client"]=True
        with self.assertRaises(ValueError):m.verify(self.r,self.p,True)
    def test_wrong_transfer_and_position(self):
        for key,value in (("inventory_after",2),("container_after",1),("window_player_after",0),("window_closed",False),("station",[0,70,-1])):
            r=copy.deepcopy(self.r);r[key]=value
            with self.assertRaises(ValueError):m.verify(r,self.p,True)
    def test_no_wire_evidence(self):
        for p in (self.p[1:],self.p[:1],self.p+[{"direction":"client_send","name":"chat_command","at":5}]):
            with self.assertRaises(ValueError):m.verify(self.r,p,True)

    def test_wire_order_and_close(self):
        for trace in (self.p[:2]+self.p[3:], [self.p[1],self.p[0],*self.p[2:]],
                      [self.p[0],self.p[2],self.p[1],self.p[3]]):
            with self.assertRaises(ValueError):m.verify(self.r,trace,True)
