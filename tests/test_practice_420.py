import unittest,tempfile
from pathlib import Path
from unittest.mock import Mock
from practice.match import PracticeMatch
from practice.rehearsal import HAND,LIBRARY,FIELD,GRAVE
from tests.test_practice_match import spec,A,B,C
from core.catalog import DB
from webapp.server import create_app,credential

class Practice420(unittest.TestCase):
    def game(self,ghost=False):
        g=PracticeMatch(*spec("A",A));g.configure([spec("B",B)] if ghost else [])
        for _ in g.players:g.keep(draw_first=False)
        return g
    def test_positions_from_each_end_and_invalid_atomic(self):
        g=self.game(); p=g.zones[HAND][0]
        before=list(g.zones[LIBRARY])
        with self.assertRaises(ValueError):g.library_position(p.uid,999)
        self.assertIn(p,g.zones[HAND]);self.assertEqual(before,g.zones[LIBRARY])
        g.library_position(p.uid,3);self.assertIs(g.zones[LIBRARY][2],p)
        g.library_position(p.uid,2,True);self.assertIs(g.zones[LIBRARY][-2],p)
        g.library_position(p.uid,1,True);self.assertIs(g.zones[LIBRARY][-1],p)
        g.library_position(p.uid,1);self.assertIs(g.zones[LIBRARY][0],p)
    def test_stolen_owner_position_and_hidden_denial(self):
        g=self.game(True);g.next_turn(False);p=g.zones[HAND][0];g.play(p.uid);g.next_turn(False)
        hidden=g.players[1].zones[HAND][0]
        with self.assertRaises(ValueError):g.library_position(hidden.uid,1)
        g.take_control(p.uid);g.library_position(p.uid,2,True)
        self.assertIs(g.players[1].zones[LIBRARY][-2],p)
        self.assertNotIn(p,g.zones[LIBRARY])
    def test_random_block_only_atomic_validation(self):
        for bottom in (False,True):
            g=self.game();before=list(g.zones[LIBRARY]);cards=g.zones[HAND][:3];ids=[p.uid for p in cards];g.active.rng.seed(9)
            with self.assertRaises(ValueError):g.random_hand_to_library(ids+[before[0].uid],bottom)
            self.assertEqual(before,g.zones[LIBRARY])
            with self.assertRaises(ValueError):g.random_hand_to_library(ids+[ids[0]],bottom)
            g.random_hand_to_library(ids,bottom)
            library=g.zones[LIBRARY];block=library[-3:] if bottom else library[:3]
            self.assertCountEqual([p.uid for p in block],ids)
            self.assertEqual(library[:-3] if bottom else library[3:],before)
            self.assertTrue(all(p not in g.zones[HAND] for p in cards))
    def test_copy_printed_characteristics_only(self):
        g=self.game(True);g.next_turn(False);p=g.zones["Comando"][0];g.play(p.uid);g.counter(p.uid,"+1/+1",3);g.toggle_tap(p.uid);g.next_turn(False)
        p.card["images"]=["test-image"];q,r=g.copy_token(p.uid,2)
        self.assertEqual(q.card["images"],p.card["images"]);self.assertEqual(q.card["copy_of"],p.card["id"])
        self.assertTrue(q.token);self.assertFalse(q.commander);self.assertFalse(q.tapped);self.assertFalse(q.counters)
        self.assertEqual(q.owner_index,0);self.assertNotEqual(q.uid,r.uid)
        self.assertTrue(p.tapped);self.assertEqual(p.counters["+1/+1"],3)
        g.move(q.uid,GRAVE);self.assertNotIn(q,g.zones[GRAVE])
        with self.assertRaises(ValueError):g.copy_token(g.players[1].zones[HAND][0].uid)
    def test_web_actions(self):
        with tempfile.TemporaryDirectory() as t:
            db=DB(Path(t)/"test.sqlite3");db.upsert([A,B,C])
            a=db.write("INSERT INTO decks(name,format) VALUES(?,?)",("A","Commander"));db.add_many(a,[("a","Mazzo",30),("c","Comandante",1)])
            app=create_app(db,credential("correct horse battery"),auto_bracket=False,api=Mock())
            try:
                with app.test_client() as c:
                    def post(path,data,code=200):
                        r=c.post(path,json=data,headers={"X-MTG-Request":"1"});self.assertEqual(r.status_code,code,r.get_data(as_text=True));return r.json
                    post("/api/login",{"password":"correct horse battery"});post(f"/api/decks/{a}/practice",{})
                    def act(action,**extra):return post("/api/practice/action",{"action":action,**extra})
                    g=act("keep");ids=[p["uid"] for p in g["zones"][HAND][:2]]
                    g=act("random_hand_library",selected=ids,bottom=True)
                    lib=c.get("/api/practice/zone?zone=Biblioteca").json;self.assertCountEqual([p["uid"] for p in lib[-2:]],ids)
                    uid=g["zones"][HAND][0]["uid"];g=act("play",uid=uid);g=act("copy_token",uid=uid,number=2)
                    self.assertEqual(sum(p["token"] for p in g["zones"][FIELD]),2)
                    g=act("library_position",uid=uid,position=3,bottom=False)
                    self.assertEqual(c.get("/api/practice/zone?zone=Biblioteca").json[2]["uid"],uid)
            finally: app.extensions["studio_preview"].shutdown()
