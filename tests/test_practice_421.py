"""Persistence tests: restart, independent slots, private projection and ACL."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from core.catalog import DB
from practice.match import PracticeMatch
from practice.persistence import snapshot_match,restore_match,SaveStore
from practice.rehearsal import HAND,FIELD,LIBRARY,COMMAND
from tests.test_practice_match import spec,A,B,C
from webapp.server import create_app,credential,PRACTICE_COOKIE

class SavedMatchTests(unittest.TestCase):
    def game(self,ghost=True):
        g=PracticeMatch(*spec("A",A));g.sources=[{"deck":1}];g.configure([spec("B",B)] if ghost else [])
        if ghost:g.sources.append({"deck":2})
        for _ in g.players:g.keep(draw_first=False)
        return g
    def test_exact_snapshot_roundtrip(self):
        g=self.game();g.next_turn(False);p=g.zones[HAND][0];g.play(p.uid,grid=(125,175));g.counter(p.uid,"Shield",3);g.toggle_tap(p.uid);g.next_turn(False)
        g.take_control(p.uid,(300,225));g.copy_token(p.uid)
        g.active.token_requests[123]=({"name":"Test"},A);g.active.token_choices[p.uid]=[{"name":"Test"}]
        g.life("p1",-8);g.active.mana["G"]=3;g.active.rng.seed(421);g.active.next_phase()
        raw=json.loads(json.dumps(snapshot_match(g)));r=restore_match(raw)
        self.assertEqual(raw,json.loads(json.dumps(snapshot_match(r))))
        self.assertEqual(g.roll(20),r.roll(20))
        self.assertEqual([x.uid for x in g.zones[LIBRARY]],[x.uid for x in r.zones[LIBRARY]])
        q=r.public_piece(p.uid);self.assertEqual((q.owner_index,q.tapped,q.counters,q.grid_x,q.grid_y),(1,True,{"Shield":3},300,225))
        r.move(p.uid,LIBRARY);self.assertEqual(r.players[1].zones[LIBRARY][0].uid,p.uid)
        self.assertTrue(any(x.token for x in r.zones[FIELD]))
    def test_opening_and_mulligan(self):
        g=PracticeMatch(*spec("A",A));g.configure([spec("B",B)]);g.keep(draw_first=False)
        g.mulligan();raw=json.loads(json.dumps(snapshot_match(g)));r=restore_match(raw)
        self.assertTrue(r.opening);self.assertEqual(r.active_index,1);self.assertEqual(r.bottom_due,1)
        self.assertEqual([p.uid for p in r.zones[HAND]],[p.uid for p in g.zones[HAND]])
        r.keep([r.zones[HAND][0].uid],False);self.assertFalse(r.opening);self.assertEqual(r.active_index,0)
    def test_corrupt_schema_and_duplicate_uid(self):
        g=self.game();raw=json.loads(json.dumps(snapshot_match(g)));raw["schema"]=999
        with self.assertRaises(ValueError):restore_match(raw)
        raw=json.loads(json.dumps(snapshot_match(g)));raw["players"][0]["zones"][HAND].append(raw["players"][0]["zones"][HAND][0])
        with self.assertRaises(ValueError):restore_match(raw)
    def test_save_store_limit_overwrite_and_independence(self):
        with tempfile.TemporaryDirectory() as t:
            db=DB(Path(t)/"test.sqlite3");store=SaveStore(db);g=self.game(False)
            first=store.save("account:a","One",g,{},{});g.draw();second=store.save("account:a","Two",g,{},{});g.draw()
            self.assertEqual(len(store.load("account:a",first["id"])[1].zones[HAND]),7)
            self.assertEqual(len(store.load("account:a",second["id"])[1].zones[HAND]),8)
            self.assertIsNone(store.save("account:b","Other",g,{}, {},first["id"]))
            self.assertEqual(store.save("account:a","Updated",g,{}, {},first["id"])["id"],first["id"])
            self.assertEqual(len(store.load("account:a",first["id"])[1].zones[HAND]),9)
            self.assertFalse(store.delete("account:b",first["id"]))
            self.assertTrue(store.delete("account:a",first["id"]))
            self.assertIsNone(store.load("account:a",first["id"]))
    def test_restart_account_and_hidden_cards(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/"studio.sqlite3";db=DB(path);db.upsert([A,B,C])
            a=db.write("INSERT INTO decks(name,format) VALUES(?,?)",("A","Commander"));b=db.write("INSERT INTO decks(name,format) VALUES(?,?)",("B","Commander"))
            db.add_many(a,[("a","Mazzo",30),("c","Comandante",1)]);db.add_many(b,[("b","Mazzo",30),("c","Comandante",1)])
            config=credential("correct horse battery")
            def app():return create_app(DB(path),config,auto_bracket=False,api=Mock())
            def req(client,path,data=None,method="POST",code=200):
                r=client.open(path,method=method,json=data if data is not None else {},headers={"X-MTG-Request":"1"})
                self.assertEqual(r.status_code,code,r.get_data(as_text=True));return r.json
            first=app()
            try:
                c=first.test_client();req(c,"/api/login",{"password":"correct horse battery"})
                req(c,f"/api/decks/{a}/practice");req(c,"/api/practice/ghosts",{"decks":[b]})
                def act(action,**extra):return req(c,"/api/practice/action",{"action":action,**extra})
                act("keep");act("keep");act("turn");active=act("draw")
                p=active["zones"][HAND][0];act("play",uid=p["uid"],grid_x=150,grid_y=175);act("counter",uid=p["uid"],name="Charge",number=2)
                before=act("options",options={"ctrl_persistent":True})
                view_id=before["zones"][HAND][0]["uid"]
                info=req(c,"/api/practice/saves",{"name":"Restart test","selected":[view_id],"faces":{str(view_id):0}},code=201)
                sid=info["id"];self.assertNotIn("snapshot",info)
                oldlib=c.get("/api/practice/zone?zone=Biblioteca").json
            finally:first.extensions["studio_preview"].shutdown()
            # Changing original deck and constructing a fresh server cannot change saved cards.
            db.write("DELETE FROM decks WHERE id=?",(b,))
            second=app()
            try:
                outsider=second.test_client()
                req(outsider,"/api/register",{"username":"other","password":"another password 123"},code=201)
                self.assertEqual(outsider.get("/api/practice/saves").json["saves"],[])
                req(outsider,f"/api/practice/saves/{sid}/resume",code=404)
                req(outsider,f"/api/practice/saves/{sid}",method="DELETE",code=404)
                req(outsider,f"/api/practice/saves/{sid}",{"name":"Wrong"},method="PUT",code=404)
                c=second.test_client();req(c,"/api/login",{"password":"correct horse battery"})
                self.assertEqual(c.get("/api/practice/saves").json["saves"][0]["id"],sid)
                resumed=req(c,f"/api/practice/saves/{sid}/resume")
                self.assertEqual(before,resumed["game"]);self.assertEqual(resumed["sources"][1]["deck"],b)
                self.assertEqual(resumed["view"]["selected"],[view_id]);self.assertEqual(c.get("/api/practice/zone?zone=Biblioteca").json,oldlib)
                self.assertNotIn(HAND,resumed["game"]["opponents"][0]["zones"]);self.assertNotIn(LIBRARY,resumed["game"]["opponents"][0]["zones"])
                self.assertNotIn("rng",resumed);self.assertNotIn("snapshot",resumed)
                act=lambda action,**extra:req(c,"/api/practice/action",{"action":action,**extra})
                act("draw");u=req(c,f"/api/practice/saves/{sid}",{"name":"Updated"},method="PUT")
                self.assertEqual(u["id"],sid);self.assertEqual(u["name"],"Updated")
                req(c,f"/api/practice/saves/{sid}",method="DELETE")
                self.assertEqual(c.get("/api/practice/saves").json["saves"],[])
            finally:second.extensions["studio_preview"].shutdown()
    def test_guest_cookie_restart_and_browser_isolation(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/"studio.sqlite3";db=DB(path);db.upsert([A]);config=credential("correct horse battery")
            def app():return create_app(DB(path),config,auto_bracket=False,api=Mock())
            def post(c,path,data=None):
                r=c.post(path,json=data or {},headers={"X-MTG-Request":"1"});self.assertIn(r.status_code,(200,201),r.text);return r.json
            first=app()
            try:
                c=first.test_client()
                d=post(c,"/api/decks",{"name":"Guest deck","format":"Commander"})["id"]
                db.add_many(d,[("a","Mazzo",30)])
                post(c,f"/api/decks/{d}/practice");before=post(c,"/api/practice/action",{"action":"keep"})
                saved=post(c,"/api/practice/saves",{"name":"Private guest slot"});cookie=c.get_cookie(PRACTICE_COOKIE)
                self.assertTrue(cookie.http_only);self.assertEqual(cookie.same_site,"Strict")
            finally:first.extensions["studio_preview"].shutdown()
            second=app()
            try:
                stranger=second.test_client();self.assertEqual(stranger.get("/api/practice/saves").json["saves"],[])
                self.assertEqual(stranger.post(f"/api/practice/saves/{saved['id']}/resume",json={},headers={"X-MTG-Request":"1"}).status_code,404)
                restored=second.test_client();restored.set_cookie(PRACTICE_COOKIE,cookie.value)
                self.assertEqual(restored.get("/api/practice/saves").json["saves"][0]["id"],saved["id"])
                self.assertEqual(post(restored,f"/api/practice/saves/{saved['id']}/resume")["game"],before)
            finally:second.extensions["studio_preview"].shutdown()
