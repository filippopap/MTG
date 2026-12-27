import unittest,tempfile
from pathlib import Path
from unittest.mock import Mock,patch
from practice.match import PracticeMatch
from practice.rehearsal import HAND,LIBRARY,FIELD,COMMAND,GRAVE
from core.catalog import DB
from tests.test_collection import legal
from webapp.server import create_app,credential

A=legal("a","Alpha","Creature — Elf","G")
B=legal("b","Beta","Creature — Elf","R")
C=legal("c","Commander","Legendary Creature — Elf","G")
def spec(n,card):return n,"Commander",[(card,"Mazzo",30),(C,"Comandante",1)]

class MatchTests(unittest.TestCase):
    def game(self):return PracticeMatch(*spec("A",A))
    def test_round_robin_and_openings(self):
        g=self.game();g.configure([spec("B",B),spec("C",A)])
        self.assertEqual(len(g.players),3)
        g.keep();self.assertEqual(g.active_index,1);self.assertEqual(g.turn,0)
        g.mulligan(True);g.keep();self.assertEqual(g.active_index,2)
        g.keep();self.assertEqual(g.active_index,0);self.assertEqual(len(g.zones[HAND]),8)
        self.assertEqual(len(g.players[1].zones[HAND]),7)
        uid=g.zones[HAND][0].uid;g.play(uid);g.toggle_tap(uid)
        g.next_turn();self.assertEqual(g.active_index,1);self.assertEqual(len(g.zones[HAND]),8)
        self.assertTrue(g.players[0].zones[FIELD][0].tapped)
        g.next_turn();self.assertEqual(g.active_index,2)
        g.next_turn();self.assertEqual(g.active_index,0);self.assertEqual(g.turn,2);self.assertFalse(g.zones[FIELD][0].tapped)
    def test_private_zones_and_unique_ids(self):
        g=self.game();g.configure([spec("B",B)])
        hidden=g.players[1].zones[HAND][0].uid;public=g.players[1].zones[COMMAND][0].uid
        self.assertNotEqual(hidden,g.players[0].zones[HAND][0].uid)
        with self.assertRaises(ValueError):g.public_piece(hidden)
        self.assertEqual(g.public_piece(public).name,"Commander")
        with self.assertRaises(ValueError):g.locate(public)
        g.keep();self.assertEqual(g.locate(hidden)[0],HAND)
    def test_targeted_attack_and_life(self):
        g=self.game();g.configure([spec("B",B),spec("C",A)])
        for _ in range(3):g.keep(draw_first=False)
        uid=g.zones[COMMAND][0].uid;g.play(uid);g.attack(uid,5,target="p2")
        self.assertEqual([p.player_life for p in g.players],[40,40,35])
        self.assertEqual(g.received_commander_damage(2)[0]["damage"],5)
        g.life("p1",-2);self.assertEqual(g.players[1].player_life,38)
        with self.assertRaises(ValueError):g.life("p9",1)
        g.next_turn();g.life("Tu",1);self.assertEqual(g.players[1].player_life,39)
    def test_zero_ghost_and_reset(self):
        g=self.game();g.configure([]);g.keep((),False);g.next_turn(False)
        self.assertEqual(g.turn,2);self.assertEqual(g.active_index,0)
        uid=g.zones[HAND][0].uid;g.reset()
        self.assertFalse(g.configured);self.assertEqual(len(g.players),1)
        self.assertNotEqual(g.zones[HAND][0].uid,uid)
    def test_invalid_configuration_atomic(self):
        g=self.game()
        with self.assertRaises(ValueError):g.configure([("empty","Commander",[])])
        self.assertFalse(g.configured);self.assertEqual(len(g.players),1)
        with self.assertRaises(ValueError):g.configure([spec("B",B)]*4)
        g.configure([spec("B",B)])
        with self.assertRaises(ValueError):g.configure([])
    def test_web_round_robin_private_payload_and_access(self):
        with tempfile.TemporaryDirectory() as t:
            db=DB(Path(t)/"test.sqlite3");db.upsert([A,B,C])
            a=db.write("INSERT INTO decks(name,format) VALUES(?,?)",("A","Commander"))
            b=db.write("INSERT INTO decks(name,format) VALUES(?,?)",("B","Commander"))
            db.add_many(a,[("a","Mazzo",30),("c","Comandante",1)])
            db.add_many(b,[("b","Mazzo",30),("c","Comandante",1)])
            app=create_app(db,credential("correct horse battery"),api=Mock())
            try:
                with app.test_client() as c:
                    def post(path,data,code=200):
                        r=c.post(path,json=data,headers={"X-MTG-Request":"1"});self.assertEqual(r.status_code,code,r.get_data(as_text=True));return r.json
                    post("/api/login",{"password":"correct horse battery"})
                    initial=post(f"/api/decks/{a}/practice",{})
                    self.assertFalse(initial["configured"])
                    data=post("/api/practice/ghosts",{"decks":[b]})
                    self.assertNotIn("Mano",data["opponents"][0]["zones"])
                    self.assertNotIn("Biblioteca",data["opponents"][0]["zones"])
                    self.assertEqual(data["opponents"][0]["hand"],7)
                    d=post("/api/practice/action",{"action":"keep"})
                    self.assertEqual(d["active_label"],"Ghost 1");self.assertEqual(d["zones"]["Mano"][0]["card"]["name"],"Beta")
                    hidden_uid=d["zones"]["Mano"][0]["uid"]
                    d=post("/api/practice/action",{"action":"keep"})
                    self.assertEqual(d["active_label"],"Tu")
                    post("/api/practice/action",{"action":"play","uid":hidden_uid},400)
                    r=c.get(f"/api/practice/piece/{hidden_uid}/image");self.assertEqual(r.status_code,400)
                    uid=d["zones"]["Mano"][0]["uid"];d=post("/api/practice/action",{"action":"play","uid":uid})
                    d=post("/api/practice/action",{"action":"turn"})
                    self.assertEqual(d["opponents"][0]["zones"]["Campo"][0]["uid"],uid)
                    self.assertEqual(d["opponents"][0]["hand"],7)
                    self.assertEqual(d["opponents"][0]["zones"]["Campo"][0]["grid_x"],10)
                    d=post("/api/practice/action",{"action":"opponent_tap","uid":uid})
                    self.assertTrue(d["opponents"][0]["zones"]["Campo"][0]["tapped"])
                    d=post("/api/practice/action",{"action":"opponent_counter","uid":uid,"name":"+1/+1","number":2})
                    self.assertEqual(d["opponents"][0]["zones"]["Campo"][0]["counters"]["+1/+1"],2)
                    d=post("/api/practice/action",{"action":"opponent_move","uid":uid,"target":"Esilio"})
                    self.assertEqual(d["opponents"][0]["zones"]["Esilio"][0]["uid"],uid)
                    self.assertEqual(d["active_label"],"Ghost 1")
                    d=post("/api/practice/action",{"action":"opponent_move","uid":uid,"target":"Mano"})
                    post("/api/practice/action",{"action":"opponent_tap","uid":uid},400)
            finally:app.extensions["studio_preview"].shutdown()

    def test_web_cross_player_attachment_and_pixel_positions(self):
        aura=legal("aura","Test Aura","Enchantment — Aura","G")
        with tempfile.TemporaryDirectory() as t:
            db=DB(Path(t)/"test.sqlite3");db.upsert([aura,B,C])
            a=db.write("INSERT INTO decks(name,format) VALUES(?,?)",("A","Commander"))
            b=db.write("INSERT INTO decks(name,format) VALUES(?,?)",("B","Commander"))
            db.add_many(a,[("aura","Mazzo",30),("c","Comandante",1)])
            db.add_many(b,[("b","Mazzo",30),("c","Comandante",1)])
            app=create_app(db,credential("correct horse battery"),api=Mock())
            try:
                with app.test_client() as c:
                    def post(path,data,code=200):
                        r=c.post(path,json=data,headers={"X-MTG-Request":"1"});self.assertEqual(r.status_code,code,r.get_data(as_text=True));return r.json
                    post("/api/login",{"password":"correct horse battery"})
                    post(f"/api/decks/{a}/practice",{})
                    post("/api/practice/ghosts",{"decks":[b]})
                    def act(action,**extra):return post("/api/practice/action",{"action":action,**extra})
                    act("keep");d=act("keep")
                    uid=d["zones"]["Mano"][0]["uid"]
                    d=act("play",uid=uid,grid_x=137,grid_y=284)
                    self.assertEqual((d["battlefields"]["0"][0]["x"],d["battlefields"]["0"][0]["y"]),(135,285))
                    d=act("turn");target=d["zones"]["Mano"][0]["uid"]
                    d=act("play",uid=target,grid_x=405,grid_y=205)
                    d=act("turn");d=act("attach",uid=uid,target_uid=target)
                    self.assertEqual(d["active_index"],0)
                    self.assertEqual(d["zones"]["Campo"][0]["attached_to"],target)
                    self.assertEqual(d["battlefields"]["0"],[])
                    self.assertEqual(d["battlefields"]["1"][1],{"uid":uid,"owner":0,"x":405,"y":205,"offset":1})
                    d=act("opponent_move",uid=target,target="Cimitero")
                    self.assertIsNone(d["zones"]["Campo"][0]["attached_to"])
                    self.assertEqual(d["battlefields"]["0"][0]["uid"],uid)
            finally:app.extensions["studio_preview"].shutdown()
