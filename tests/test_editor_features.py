import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from core.catalog import DB
from tests.test_collection import legal
from webapp.server import create_app, credential
from core.version import VERSION

class EditorFeatures(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=DB(Path(self.temp.name)/"studio.sqlite3")
        cards=[legal("cmd","Leader","Legendary Creature — Elf","G"),
               legal("land","Forest","Basic Land — Forest","G"),
               legal("a","Alpha","Creature — Elf","G"),legal("b","Beta","Creature — Elf","G"),
               legal("red","Red","Creature","R")]
        self.db.upsert(cards)
        self.app=create_app(self.db,credential("correct horse battery"),api=Mock(),auto_bracket=False)
        self.client=self.app.test_client();self.headers={"X-MTG-Request":"1"}
        self.assertEqual(self.req("POST","/api/login",{"password":"correct horse battery"}).status_code,200)
        self.did=self.db.write("INSERT INTO decks(name,format) VALUES('Editor','Commander')")
        self.url=f"/api/decks/{self.did}"
        self.db.add_many(self.did,[("cmd","Comandante",1),("land","Mazzo",99),("a","Sideboard",1),("b","Sideboard",1),("red","Maybeboard",1)])
    def tearDown(self):
        for k in ("studio_preview","studio_auto_bracket","studio_batch_spellbook"):self.app.extensions[k].shutdown()
        self.temp.cleanup()
    def req(self,method,path,data=None):
        return self.client.open(path,method=method,headers=self.headers,json=data)
    def get(self):
        return self.req("GET",self.url).get_json()
    def section(self,name="Prove"):
        r=self.req("POST",self.url+"/sections",{"name":name});self.assertEqual(r.status_code,200,r.get_json())
        return r.get_json()
    def move(self,items,target,revision=None):
        return self.req("POST",self.url+"/move-batch",{"items":[{"card_id":i,"source":z} for i,z in items],"target":target,"revision":revision})
    def test_sections_empty_persist_and_duplicate(self):
        d=self.section();self.assertIn("Prove",d["zones"]);self.assertEqual(d["groups"]["Prove"],[])
        self.assertEqual(self.req("POST",self.url+"/sections",{"name":"prove"}).status_code,400)
        self.assertEqual(self.req("POST",self.url+"/sections",{"name":"Main"}).status_code,400)
        r=self.req("POST",self.url+"/duplicate",{});other=r.get_json()["id"]
        self.assertIn("Prove",self.req("GET",f"/api/decks/{other}").get_json()["zones"])
        self.assertIn("Prove",self.get()["zones"])
    def test_batch_moves_atomic_undo_and_current_revision(self):
        self.section();d=self.get()
        r=self.move([("a","Sideboard"),("missing","Sideboard")],"Prove",d["revision"])
        self.assertEqual(r.status_code,400);self.assertEqual(self.get()["revision"],d["revision"])
        r=self.move([("a","Sideboard"),("b","Sideboard")],"Prove",d["revision"])
        self.assertEqual(r.status_code,200,r.get_json());self.assertEqual(len([e for e in r.get_json()["entries"] if e["zone"]=="Prove"]),2)
        self.assertEqual(self.move([("a","Prove")],"Mazzo",d["revision"]).status_code,400)
        r=self.req("POST",self.url+"/undo",{});self.assertEqual(r.status_code,200);self.assertEqual(self.get()["revision"],d["revision"]);self.assertIn("Prove",self.get()["zones"])
        self.assertEqual(self.move([("a","Sideboard"),("red","Maybeboard")],"Mazzo").status_code,400)
        self.assertEqual(self.get()["revision"],d["revision"])
    def test_bulk_strict_atomic_and_planning_sections(self):
        d=self.section()
        text="[Main]\n97 Forest\n[Commander]\n1 Leader\n[Prove]\n1 Alpha\n1 Beta\n[Maybeboard]\n1 Red"
        invalid=self.req("PUT",self.url+"/bulk",{"text":text+"\n1 Missing","revision":d["revision"],"online":False})
        self.assertEqual(invalid.status_code,400);self.assertEqual(self.get()["revision"],d["revision"])
        r=self.req("PUT",self.url+"/bulk",{"text":text,"revision":d["revision"],"online":False})
        self.assertEqual(r.status_code,200,r.get_json());self.assertEqual(r.get_json()["metrics"]["total"],98);self.assertEqual(len(r.get_json()["groups"]["Prove"]),1)
        self.assertEqual(self.req("PUT",self.url+"/bulk",{"text":text,"revision":d["revision"],"online":False}).status_code,400)
        self.assertEqual(self.req("POST",self.url+"/undo",{}).status_code,200)
        self.assertEqual(self.get()["revision"],d["revision"])
    def test_cuts_and_health(self):
        self.db.add_many(self.did,[("a","Mazzo",1),("b","Mazzo",1)])
        d=self.get();self.assertEqual(d["excess"],2)
        r=self.req("GET",self.url+"/cuts").get_json()
        self.assertEqual(r["excess"],2);self.assertEqual({x["card"]["id"] for x in r["suggestions"]},{"a","b"})
        response=self.req("POST",self.url+"/move-batch",{"items":[{"card_id":x["card"]["id"],"source":"Mazzo","quantity":x["quantity"]} for x in r["suggestions"]],"target":"Maybeboard","revision":r["revision"]})
        self.assertEqual(response.status_code,200,response.get_json());self.assertEqual(response.get_json()["excess"],0)
        health=self.app.test_client().get("/api/health").get_json();self.assertEqual(health,{"status":"ok","version":VERSION,"pid":os.getpid()})
    def test_private_health_and_public_readonly(self):
        self.req("PUT",self.url+"/visibility",{"public":True})
        guest=self.app.test_client()
        self.assertEqual(guest.post(self.url+"/sections",headers=self.headers,json={"name":"Illegal"}).status_code,403)
        self.assertEqual(guest.put(self.url+"/bulk",headers=self.headers,json={"text":"","revision":self.get()["revision"]}).status_code,403)
        private=create_app(self.db,credential("correct horse battery"),allow_guests=False,auto_bracket=False,api=Mock())
        try:
            self.assertEqual(private.test_client().get("/api/health").status_code,200)
            self.assertEqual(private.test_client().get(self.url).status_code,401)
        finally:
            for k in ("studio_preview","studio_auto_bracket","studio_batch_spellbook"):private.extensions[k].shutdown()

    def test_loopback_health_proof(self):
        from core.health_identity import TOKEN_ENV, CHALLENGE_HEADER, PROOF_HEADER, matches
        token="a"*64;challenge="b"*64
        with patch.dict(os.environ,{TOKEN_ENV:token}):
            response=self.client.get("/api/health",headers={CHALLENGE_HEADER:challenge})
            self.assertTrue(matches(token,challenge,response.headers.get(PROOF_HEADER)))
            self.assertFalse(matches("c"*64,challenge,response.headers.get(PROOF_HEADER)))
            self.assertNotIn(token,response.get_data(as_text=True))
            self.assertNotIn(PROOF_HEADER,self.client.get("/api/health").headers)
            self.assertNotIn(PROOF_HEADER,self.client.get("/api/health",headers={CHALLENGE_HEADER:challenge},
                environ_overrides={"REMOTE_ADDR":"192.168.1.20"}).headers)
