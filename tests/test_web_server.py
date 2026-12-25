import tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from fastapi.testclient import TestClient
from core.catalog import DB
from tests.test_collection import legal
from webapp.server import create_app,credential

class WebTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.db=DB(Path(self.temp.name)/"studio.sqlite3")
        self.cmd=legal("cmd","Leader","Legendary Creature — Elf","G")
        self.green=legal("g","Green","Creature — Elf","G")
        self.red=legal("r","Red","Creature","R")
        self.db.upsert([self.cmd,self.green,self.red])
        self.api=Mock();self.app=create_app(self.db,credential("correct horse battery"),api=self.api)
        self.ctx=TestClient(self.app);self.client=self.ctx.__enter__()
    def tearDown(self):
        self.ctx.__exit__(None,None,None);self.temp.cleanup()
    def req(self,method,path,data=None):
        return self.client.request(method,path,headers={"X-MTG-Request":"1"},json=data) if method!="GET" else self.client.get(path)
    def login(self):
        self.assertEqual(self.req("POST","/api/login",{"password":"correct horse battery"}).status_code,200)
    def test_auth_csrf_logout(self):
        self.assertEqual(self.client.get("/api/decks").status_code,401)
        self.assertEqual(self.client.post("/api/login",json={"password":"correct horse battery"}).status_code,403)
        self.assertEqual(self.req("POST","/api/login",{"password":"wrong"}).status_code,401)
        self.login()
        self.assertEqual(self.client.get("/api/decks").status_code,200)
        self.assertEqual(self.client.post("/api/decks",json={"name":"X"}).status_code,403)
        self.assertEqual(self.req("POST","/api/logout",{}).status_code,200)
        self.assertFalse(self.client.get("/api/session").json()["authenticated"])
        self.assertEqual(self.client.get("/api/decks").status_code,401)
    def test_shared_db_search_and_legality(self):
        self.login();did=self.req("POST","/api/decks",{"name":"From web","format":"Commander"}).json()["id"]
        self.assertEqual(self.db.rows("SELECT name FROM decks WHERE id=?",(did,))[0]["name"],"From web")
        base="/api/decks/"+str(did)
        self.assertEqual(self.req("PUT",base+"/entries",{"card_id":"cmd","zone":"Comandante","quantity":1}).status_code,200)
        self.assertEqual(self.req("PUT",base+"/entries",{"card_id":"r","quantity":1}).status_code,400)
        self.assertEqual(self.req("PUT",base+"/entries",{"card_id":"g","quantity":1}).status_code,200)
        self.assertEqual(len(self.db.deck_entries(did)),2)
        self.assertEqual(self.client.get(base).json()["groups"]["Mazzo"][0]["label"],"Creature")
        self.assertEqual(self.req("PUT",base+"/entries",{"card_id":"g","quantity":0}).status_code,200)
        res=self.client.get("/api/search",params={"deck_id":did,"online":False,"q":"t:creature"}).json()
        self.assertEqual([x["card"]["id"] for x in res["cards"]],["g"])
    def test_collection_and_import(self):
        self.login()
        self.assertEqual(self.req("POST","/api/collection",{"card_id":"g","quantity":2}).status_code,200)
        self.assertEqual(self.client.get("/api/collection").json()["cards"][0]["owned"],2)
        d=self.req("POST","/api/decks",{"name":"Import","format":"Commander"}).json()["id"]
        path=f"/api/decks/{d}/import";data={"text":"Commander\n1 Leader\nMain\n1 Green","online":False}
        self.assertEqual(len(self.req("POST",path,data).json()["recognized"]),2)
        self.assertEqual(self.db.deck_entries(d),[])
        self.assertEqual(self.req("POST",path,{**data,"commit":True}).status_code,200)
        self.assertEqual(len(self.db.deck_entries(d)),2)
    def test_practice_turn(self):
        self.login();d=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Test","Commander"))
        self.db.add_many(d,[("cmd","Comandante",1),("g","Mazzo",15)])
        game=self.req("POST",f"/api/decks/{d}/practice",{}).json()
        self.assertEqual(game["turn"],0);self.assertEqual(len(game["zones"]["Mano"]),7)
        game=self.req("POST","/api/practice/action",{"action":"keep"}).json()
        self.assertEqual(game["turn"],1);self.assertEqual(len(game["zones"]["Mano"]),8)
        uid=game["zones"]["Mano"][0]["uid"]
        self.req("POST","/api/practice/action",{"action":"play","uid":uid})
        self.req("POST","/api/practice/action",{"action":"tap","uid":uid})
        game=self.req("POST","/api/practice/action",{"action":"turn"}).json()
        self.assertEqual(game["turn"],2);self.assertFalse(game["zones"]["Campo"][0]["tapped"])
    def test_practice_visibility_settings_shared(self):
        from practice.options import load_display
        self.login();d=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Test","Commander"))
        self.db.add_many(d,[("cmd","Comandante",1),("g","Mazzo",20)])
        game=self.req("POST",f"/api/decks/{d}/practice",{}).json()
        self.assertFalse(game["options"]["show_mana"]);self.assertFalse(game["options"]["show_actions"])
        def opt(prefs):
            response=self.req("POST","/api/practice/action",{"action":"options","options":prefs})
            self.assertEqual(response.status_code,200,response.text);return response.json()["options"]
        self.assertTrue(opt({"show_mana":True})["show_mana"])
        self.assertEqual(load_display(self.db),{"show_mana":True,"show_actions":False})
        options=opt({"show_actions":True,"auto_draw":False})
        self.assertTrue(options["show_mana"]);self.assertTrue(options["show_actions"])
        self.assertFalse(options["auto_draw"])
        reopened=self.req("POST",f"/api/decks/{d}/practice",{}).json()["options"]
        self.assertEqual(reopened,options)
        opt({"show_mana":False,"show_actions":False})
        self.assertFalse(load_display(self.db)["show_mana"]);self.assertFalse(load_display(self.db)["show_actions"])
    def test_practice_new_actions(self):
        self.login();d=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Test","Commander"))
        self.db.add_many(d,[("cmd","Comandante",1),("g","Mazzo",20)])
        self.req("POST",f"/api/decks/{d}/practice",{})
        def act(action,**extra):
            r=self.req("POST","/api/practice/action",{"action":action,**extra})
            self.assertEqual(r.status_code,200,r.text);return r.json()
        game=act("keep");n=game["library"]
        game=act("mill",number=3);self.assertEqual(game["library"],n-3);self.assertEqual(len(game["zones"]["Cimitero"]),3)
        game=act("discard_random");self.assertEqual(len(game["zones"]["Mano"]),7);self.assertEqual(len(game["zones"]["Cimitero"]),4)
        game=act("life",target="Ghost",number=-1);self.assertEqual(game["ghost_life"],39)
        self.assertIn(act("roll",sides=2)["last_roll"],["Moneta: Testa","Moneta: Croce"])
        self.assertTrue(act("roll",sides=100)["last_roll"].startswith("D100:"))
    def test_practice_counters_and_token_art(self):
        from tests.test_practice_upgrade import PW,SOLDIER
        self.login();self.db.upsert([PW])
        d=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Test","Commander"))
        self.db.add_many(d,[("pw","Comandante",1),("g","Mazzo",15)])
        game=self.req("POST",f"/api/decks/{d}/practice",{}).json()
        uid=game["zones"]["Comando"][0]["uid"]
        def act(action,**extra):
            r=self.req("POST","/api/practice/action",{"action":action,**extra})
            self.assertEqual(r.status_code,200,r.text);return r.json()
        act("keep");game=act("play",uid=uid)
        self.assertEqual(game["zones"]["Campo"][0]["counters"],{"Loyalty":4})
        act("counter",uid=uid,name="Loyalty",number=-1)
        game=act("counter",uid=uid,name="+1/+1",number=2)
        self.assertEqual(game["zones"]["Campo"][0]["counters"],{"Loyalty":3,"+1/+1":2})
        self.api.search.return_value=([SOLDIER],None)
        game=act("token",name="Soldato",kind="Token Creature",pt="1/1",number=2)
        tokens=[x for x in game["zones"]["Campo"] if x["token"]]
        self.assertEqual(len(tokens),2)
        self.assertTrue(all(x["card"]["images"]==SOLDIER["images"] for x in tokens))
        self.assertTrue(all(x["card"]["art_status"]=="ready" for x in tokens))
        self.api.search.return_value=([],None)
        game=act("token",name="Unknown",kind="Token Creature",pt="1/1")
        self.assertEqual(game["zones"]["Campo"][-1]["card"]["art_status"],"unavailable")
    def test_typical_and_compare_routes(self):
        from unittest.mock import patch
        self.login()
        a=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("A","Commander"))
        b=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("B","Commander"))
        self.db.add_many(a,[("cmd","Comandante",1),("g","Mazzo",2)])
        self.db.add_many(b,[("cmd","Comandante",1),("g","Mazzo",3)])
        r=self.req("POST","/api/compare",{"source_deck":a,"target_deck":b})
        self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()["common"],3)
        response=self.client.get("/api/typical/commanders",params={"q":"Leader","online":False})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.json()["cards"][0]["id"],"cmd")
        with patch("services.commander_data.EDHREC.get",return_value={"deck":{"commander":["Leader"],"commander_v2":[["Leader",1]],"cards":{"Creature":[["Green",99]]}}}):
            r=self.client.get("/api/typical",params={"commanders":"cmd"})
            self.assertEqual(r.status_code,200,r.text);self.assertEqual(sum(x["quantity"] for x in r.json()["entries"]),100)
            view={"view":"Griglia dettagliata","group":"Tipo","sort":"Prezzo","direction":"Decrescente"}
            self.assertEqual(self.req("PUT","/api/typical/layout",view).status_code,200)
            self.assertEqual(self.req("PUT","/api/typical/layout",{**view,"columns":["Nome","Cardmarket €"]}).status_code,200)
            result=self.client.get("/api/typical",params={"commanders":"cmd"}).json()
            self.assertEqual(result["columns"],["Nome","Cardmarket €"]);self.assertEqual(self.client.get("/api/layout").json()["view"],"Elenco")
            self.assertEqual(result["layout"],view);self.assertEqual(sum(g["quantity"] for g in result["groups"]),100)
            saved=self.req("POST","/api/typical/save",{"name":"Average copy","entries":[{"card_id":e["card"]["id"],"zone":e["zone"],"quantity":e["quantity"]} for e in result["entries"]]})
            self.assertEqual(saved.status_code,200,saved.text)
            self.assertEqual(sum(q for c,z,q in self.db.deck_entries(saved.json()["id"])),100)
            r=self.req("POST","/api/compare",{"source_deck":a,"target_commanders":["cmd"]})
            self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()["total_b"],100);self.assertEqual(r.json()["common"],3)
            r=self.req("POST","/api/compare",{"source_commanders":["cmd"],"target_deck":a})
            self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()["total_a"],100)
        self.assertEqual(len(self.db.deck_entries(a)),2)
        self.assertEqual(self.req("POST","/api/compare",{"source_deck":a,"scope":"invalid","target_deck":b}).status_code,400)
    def test_compare_analytics_and_similar_api(self):
        from tests.test_compare_analytics import CMD,LAND,SPELL
        self.login()
        # Separate IDs avoid relying on the fixture commander.
        leader={**CMD,"id":"land-leader","name":"Land Leader"}
        second={**leader,"id":"similar-leader","name":"Land Ally"}
        self.db.upsert([leader,second,LAND,SPELL])
        a=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("A","Commander"))
        b=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("B","Commander"))
        self.db.add_many(a,[("land-leader","Comandante",1),("f","Mazzo",35),("a","Mazzo",3)])
        self.db.add_many(b,[("similar-leader","Comandante",1),("f","Mazzo",39),("a","Mazzo",1)])
        r=self.req("POST","/api/compare",{"source_deck":a,"target_deck":b})
        self.assertEqual(r.status_code,200,r.text);data=r.json()
        self.assertEqual(data["stats_a"]["lands"],35);self.assertEqual(data["stats_b"]["lands"],39)
        self.assertAlmostEqual(data["stats_a"]["avg"],2.5)
        self.assertTrue(any(g["label"]=="Curva di mana (non terre)" for g in data["statistics"]))
        r=self.client.get("/api/typical/similar",params={"commanders":"land-leader","online":False})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["rows"][0]["card"]["id"],"similar-leader")
        self.assertEqual(r.json()["rows"][0]["score"],100)
    def test_static_and_security_headers(self):
        r=self.client.get("/")
        self.assertEqual(r.status_code,200);self.assertIn("Content-Security-Policy",r.headers)
        self.assertEqual(self.client.get("/static/app.js").status_code,200)
        for name in ("common","decks","collection","statistics","typical","compare","practice"):
            self.assertEqual(self.client.get(f"/static/js/{name}.js").status_code,200)
        self.assertEqual(self.client.get("/static/../web_auth.json").status_code,404)

    def test_edhrec_view_api_and_shared_prefs(self):
        from unittest.mock import patch
        from shared.deck_stats import edhrec_views
        self.login()
        self.assertEqual(self.req("PUT","/api/edhrec/view",{"mode":"comparison","view":"Griglia"}).status_code,200)
        self.assertEqual(self.req("PUT","/api/edhrec/view",{"mode":"suggestions","view":"Griglia dettagliata"}).status_code,200)
        self.assertEqual(self.req("PUT","/api/edhrec/view",{"mode":"comparison","view":"Non valida"}).status_code,400)
        expected={"comparison":"Griglia","suggestions":"Griglia dettagliata"}
        self.assertEqual(edhrec_views(self.db),expected)
        d=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Test","Commander"))
        self.db.add_many(d,[("cmd","Comandante",1),("g","Mazzo",1)])
        extra=legal("extra","Extra","Creature","G");self.db.upsert([extra])
        fixture={"container":{"json_dict":{"cardlists":[{"header":"Creatures","cardviews":[{"name":"Extra","label":"75%"}]}]}}}
        with patch("webapp.server.load_comparison",return_value=(fixture,"leader","cache")),patch("webapp.server.resolve_cards",return_value=({"green":self.green,"extra":extra},None)):
            result=self.client.get(f"/api/decks/{d}/edhrec")
            self.assertEqual(result.status_code,200,result.text)
            payload=result.json();self.assertEqual(payload["views"],expected)
            self.assertEqual([x["name"] for x in payload["suggestions"]],["Extra"])
            self.assertEqual([(x["name"],x["in_deck"]) for x in payload["comparison"]],[("Extra",0),("Green",1)])
