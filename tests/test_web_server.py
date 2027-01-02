import tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from flask.testing import FlaskClient
from core.catalog import DB
from core.version import VERSION
from tests.test_collection import legal
from webapp.server import create_app,credential

class TestClient(FlaskClient):
    def request(self,method,path,**kwargs):return self.open(path,method=method,**kwargs)
    def get(self,path,params=None,**kwargs):return self.open(path,method="GET",query_string=params,**kwargs)

class WebTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.db=DB(Path(self.temp.name)/"studio.sqlite3")
        self.cmd=legal("cmd","Leader","Legendary Creature — Elf","G")
        self.green=legal("g","Green","Creature — Elf","G")
        self.red=legal("r","Red","Creature","R")
        self.db.upsert([self.cmd,self.green,self.red])
        self.api=Mock();self.app=create_app(self.db,credential("correct horse battery"),auto_bracket=False,api=self.api)
        self.app.test_client_class=TestClient;self.ctx=self.app.test_client();self.client=self.ctx.__enter__()
    def tearDown(self):
        self.ctx.__exit__(None,None,None);self.app.extensions["studio_preview"].shutdown();batch=self.app.extensions["studio_batch_spellbook"];batch.shutdown();batch.thread.join(2) if batch.thread else None;self.temp.cleanup()
    def req(self,method,path,data=None):
        return self.client.request(method,path,headers={"X-MTG-Request":"1"},json=data) if method!="GET" else self.client.get(path)
    def login(self):
        self.assertEqual(self.req("POST","/api/login",{"password":"correct horse battery"}).status_code,200)
    def test_advanced_deck_filters_and_preferences(self):
        self.assertEqual(self.req("GET","/api/preferences/my-decks").status_code,403)
        self.login()
        a=self.req("POST","/api/decks",{"name":"Alpha","format":"Commander"}).get_json()["id"]
        b=self.req("POST","/api/decks",{"name":"Beta","format":"Commander"}).get_json()["id"]
        self.db.add_many(a,[("cmd","Comandante",1),("g","Sideboard",1)])
        self.db.add_many(b,[("r","Mazzo",1)])
        result=self.req("POST","/api/decks/filter",{"commander":"Leader","card":"Green","zone":"Sideboard"}).get_json()
        self.assertEqual(result["ids"],[a])
        self.assertEqual(self.req("POST","/api/decks/filter",{"commander":"Leader","partner":"Leader"}).get_json()["ids"],[])
        payload={"q":"Alpha","format":"Commander","sortBy":"cards","direction":"desc","excluded":[a],"advanced":{"commander":"Leader"}}
        saved=self.req("PUT","/api/preferences/my-decks",payload)
        self.assertEqual(saved.status_code,200,saved.get_data(as_text=True))
        self.assertEqual(self.req("GET","/api/preferences/my-decks").get_json(),saved.get_json())
        full=self.client.get("/api/decks",params={"personal_stats":True}).get_json()["statistics"]
        filtered=self.client.get("/api/decks",params={"personal_stats":True,"stats_excluded":str(a)}).get_json()
        self.assertEqual(full["unique"],2)
        self.assertEqual(filtered["statistics"]["unique"],1)
        self.assertEqual(full["math"]["decks"],2)
        self.assertEqual(filtered["statistics"]["math"]["decks"],1)
        self.assertIn(a,[d["id"] for d in filtered["decks"]])
        other=self.app.test_client();headers={"X-MTG-Request":"1"}
        self.assertEqual(other.post("/api/register",headers=headers,json={"username":"other-filters","password":"long password 123"}).status_code,201)
        self.assertEqual(other.get("/api/preferences/my-decks").get_json()["q"],"")
        self.assertEqual(other.post("/api/decks/filter",headers=headers,json={"commander":"Leader"}).get_json()["ids"],[])

    def test_advanced_card_search_local_and_sorting(self):
        self.login()
        self.db.upsert([legal("fly","Flying Test","Creature — Bird","G","Flying",set="abc",set_name="Test Set")])
        r=self.client.get("/api/search",params={"q":'(t:creature o:"flying") s:"abc"',"advanced":True,"online":False,"order":"name","direction":"desc"})
        self.assertEqual(r.status_code,200,r.get_data(as_text=True))
        self.assertEqual([x["card"]["id"] for x in r.get_json()["cards"]],["fly"])
        self.assertIn({"code":"abc","name":"Test Set"},self.client.get("/api/search/sets").get_json()["sets"])
        r=self.client.get("/api/search",params={"q":"t:creature","advanced":True,"online":False,"direction":"desc"})
        names=[x["card"]["name"] for x in r.get_json()["cards"]]
        self.assertEqual(names,sorted(names,reverse=True))

    def test_collection_advanced_search_is_personal_and_sorted(self):
        self.login()
        self.req("POST","/api/collection",{"card_id":"g","quantity":2})
        self.req("POST","/api/collection",{"card_id":"cmd","quantity":1})
        r=self.client.get("/api/collection",params={"q":"t:creature (name:Green OR name:Leader)","advanced":True,"order":"name","direction":"desc"})
        self.assertEqual(r.status_code,200)
        self.assertEqual([(x["card"]["id"],x["owned"]) for x in r.get_json()["cards"]],[("cmd",1),("g",2)])
        self.assertEqual(self.client.get("/api/collection",params={"q":"name:Red","advanced":True}).get_json()["cards"],[])
        self.assertEqual(self.client.get("/api/collection",params={"order":"bad"}).status_code,400)
        guest=self.app.test_client();self.api.search.return_value=([self.red],None)
        r=guest.get("/api/collection",params={"q":"c:r","direction":"desc","order":"cmc"})
        self.assertEqual(r.get_json()["cards"][0]["owned"],None)
        self.assertIn("dir=desc",self.api.search.call_args.args[1])
        self.assertIn("order=cmc",self.api.search.call_args.args[1])

    def test_bug_report_private_configuration_and_validation(self):
        import json
        from services import bug_reports
        self.assertEqual(self.client.get("/api/bug-report").get_json(),{"available":False})
        payload={"title":"Test","description":"Unexpected behaviour"}
        self.assertEqual(self.req("POST","/api/bug-report",payload).status_code,503)
        self.assertEqual(self.client.post("/api/bug-report",json=payload).status_code,403)
        (Path(self.temp.name)/bug_reports.CONFIG).write_text(json.dumps({"email":"owner@example.test","password":"x"*16}))
        self.assertEqual(self.client.get("/api/bug-report").get_json(),{"available":True})
        with patch.object(bug_reports,"deliver") as deliver:
            self.assertEqual(self.req("POST","/api/bug-report",{**payload,"image":"invalid"}).status_code,400)
            self.assertEqual(self.req("POST","/api/bug-report",payload).get_json(),{"sent":True})
            deliver.assert_called_once()
            deliver.side_effect=RuntimeError("owner@example.test private secret")
            response=self.req("POST","/api/bug-report",payload)
            self.assertEqual(response.status_code,503)
            self.assertNotIn("owner@example.test",response.get_data(as_text=True))
            self.assertEqual(self.req("POST","/api/bug-report",payload).status_code,429)
    def test_android_distribution_public_metadata_and_download(self):
        from gestione.android_release import publish, atomic_json, MARKER
        from core.android_distribution import latest
        data=Path(self.temp.name);state=data/"active.json";sha="a"*40;source=data/"fixture.apk"
        source.write_bytes(b"synthetic APK test")
        atomic_json(state,{"commit":sha});(data/MARKER).touch()
        self.assertEqual(self.client.get("/api/android/latest").get_json(),{"available":False})
        self.assertEqual(self.client.get("/api/android/install").status_code,404)
        self.assertEqual(self.client.get("/api/android/qr").status_code,404)
        self.assertTrue(publish(data,source,sha,"4.58.0",state,"c"*64))
        meta=self.client.get("/api/android/latest")
        self.assertEqual(meta.headers["Cache-Control"],"no-store")
        self.assertTrue(meta.get_json()["available"])
        digest=latest(data)["sha256"]
        result=self.client.get("/api/android/download/"+digest)
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.mimetype,"application/vnd.android.package-archive")
        self.assertEqual(result.data,source.read_bytes());result.close()
        self.assertEqual(self.client.get("/api/android/download/"+"a"*64).status_code,404)
        install=self.client.get("/api/android/install")
        self.assertEqual(install.data,source.read_bytes());install.close()
        self.assertEqual(self.client.get("/api/android/qr").status_code,404) # localhost
        from io import BytesIO
        from PIL import Image
        from core.android_distribution import qr_png
        with patch("webapp.server.qr_png",wraps=qr_png) as qr:
            response=self.client.get("/api/android/qr",base_url="http://192.168.1.25:8000")
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.mimetype,"image/png")
            self.assertEqual(response.headers["Cache-Control"],"no-store")
            qr.assert_called_once_with("http://192.168.1.25:8000")
            with Image.open(BytesIO(response.data)) as image:self.assertEqual(image.format,"PNG")
        import json
        (data/"server-config.json").write_text(json.dumps({"remote_host":"studio.example.ts.net"}))
        with patch("webapp.server.qr_png",wraps=qr_png) as qr:
            self.assertEqual(self.client.get("/api/android/qr").status_code,200)
            qr.assert_called_once_with("https://studio.example.ts.net")
    def test_spellbook_batch_background_and_account_isolation(self):
        import time,threading
        from services.deck_power import Spellbook
        self.assertEqual(self.req("POST","/api/spellbook/batch",{}).status_code,403)
        self.login()
        land=legal("land","Forest","Basic Land — Forest","G");self.db.upsert([land])
        def make(name,qty=99):
            did=self.req("POST","/api/decks",{"name":name,"format":"Commander","public":True}).get_json()["id"]
            self.db.add_many(did,[("cmd","Comandante",1),("land","Mazzo",qty)])
            return did
        did=make("First");second=make("Second");bad=make("Incomplete",3)
        other=self.app.test_client();headers={"X-MTG-Request":"1"}
        self.assertEqual(other.post("/api/register",headers=headers,json={"username":"other-batch","password":"long password 123"}).status_code,201)
        other_did=other.post("/api/decks",headers=headers,json={"name":"Foreign","format":"Commander","public":True}).get_json()["id"]
        self.db.add_many(other_did,[("cmd","Comandante",1),("land","Mazzo",99)])
        entered=threading.Event();release=threading.Event()
        def post(self,endpoint,payload):
            if endpoint=="find-my-combos":
                entered.set();release.wait(3)
                return {"results":{"included":[]}}
            return {}
        batch=self.app.extensions["studio_batch_spellbook"];batch.delay=.01
        with patch.object(Spellbook,"post",post):
            try:
                response=self.req("POST","/api/spellbook/batch",{})
                self.assertEqual(response.status_code,200);self.assertTrue(entered.wait(2))
                status=self.client.get("/api/spellbook/batch").get_json()
                self.assertEqual(status["state"],"running");self.assertEqual(status["total"],2)
                self.assertEqual(other.get("/api/spellbook/batch").get_json()["state"],"idle")
                self.assertEqual(self.req("POST","/api/spellbook/batch",{}).get_json()["started_at"],status["started_at"])
            finally:release.set()
            for _ in range(100):
                r=self.client.get("/api/spellbook/batch").get_json()
                if r["state"]=="done":break
                time.sleep(.025)
            self.assertEqual((r["total"],r["processed"],r["success"],r["failed"]), (2,2,2,0))
            # Both identical lists share one cached analysis; after completion no eligible decks remain.
            self.assertFalse(self.client.get(f"/api/decks/{did}").get_json()["analysis"]["power_provisional"])
            self.assertFalse(self.client.get(f"/api/decks/{second}").get_json()["analysis"]["power_provisional"])
            self.assertIsNone(self.client.get(f"/api/decks/{bad}").get_json()["analysis"]["power"])
    def test_printing_choice_and_bulk_admin_permissions(self):
        import json,time
        cid="00000000-0000-0000-0000-000000000057"
        c=legal(cid,"Art Card","Creature","G");c.update(printing_id="base",images=["base"],price_eur=3)
        self.db.upsert([c])
        self.assertEqual(self.req("POST","/api/spellbook/catalog",{}).status_code,403)
        self.login()
        did=self.req("POST","/api/decks",{"name":"Art deck","format":"Commander","public":True}).get_json()["id"]
        self.db.add_many(did,[(cid,"Mazzo",1)])
        raw={"id":"art1","oracle_id":cid,"illustration_id":"same-art","set":"abc","collector_number":"1","name":"Art Card","lang":"en","image_uris":{"png":"https://cards.scryfall.io/png/art.png"}}
        self.api.request.return_value={"data":[raw,{**raw,"id":"art2","set":"def","collector_number":"2","lang":"it"}]}
        gallery=self.client.get(f"/api/cards/{cid}/printings").get_json()
        self.assertEqual(len(gallery["printings"]),2);self.assertEqual(len(gallery["groups"]),1);self.assertEqual(gallery["groups"][0]["count"],2)
        self.assertEqual(gallery["groups"][0]["representative"]["printing_id"],"art1")
        self.assertEqual(self.req("PUT",f"/api/decks/{did}/art/{cid}",{"printing_id":"unrelated"}).status_code,400)
        r=self.req("PUT",f"/api/decks/{did}/art/{cid}",{"printing_id":"art2"})
        self.assertEqual(r.status_code,200,r.get_json())
        entry=r.get_json()["entries"][0]
        self.assertEqual(entry["card"]["printing_id"],"art2");self.assertEqual(entry["card"]["price_eur"],3);self.assertEqual(entry["card"]["id"],cid)
        self.assertTrue(entry["art_editable"]);self.assertEqual(entry["deck_id"],did)
        self.assertEqual(self.db.find("Art Card")["printing_id"],"base")
        other=self.app.test_client();headers={"X-MTG-Request":"1"}
        other.post("/api/register",headers=headers,json={"username":"other-art","password":"long password 123"})
        self.assertEqual(other.put(f"/api/decks/{did}/art/{cid}",headers=headers,json={"printing_id":None}).status_code,403)
        self.assertEqual(other.post("/api/spellbook/catalog",headers=headers,json={}).status_code,403)
        self.assertEqual(other.get("/api/spellbook/catalog").status_code,200)
        with patch("services.spellbook_bulk.BulkCatalog.start",return_value={"running":True}):
            self.assertEqual(self.req("POST","/api/spellbook/catalog",{}).status_code,200)
        self.assertEqual(self.req("PUT",f"/api/decks/{did}/art/{cid}",{"printing_id":None}).get_json()["entries"][0]["card"]["printing_id"],"base")
    def test_editor_ownership_opt_in(self):
        self.login()
        did=self.req("POST","/api/decks",{"name":"Ownership","format":"Commander"}).get_json()["id"]
        for cid,z in (("cmd","Comandante"),("g","Mazzo")):
            self.req("PUT",f"/api/decks/{did}/entries",{"card_id":cid,"zone":z,"quantity":1})
        self.req("POST","/api/collection",{"card_id":"g","quantity":20})
        def get():return self.client.get(f"/api/decks/{did}").get_json()
        d=get()
        self.assertNotIn("In collezione",d["columns"])
        self.assertNotIn("Possedute",d["columns"])
        self.assertTrue(all(not e["show_collection"] for e in d["entries"]))
        settings={**d["layout"],"columns":["Nome","In collezione"]}
        self.assertEqual(self.req("PUT","/api/layout",settings).status_code,200)
        d=get()
        self.assertIn("In collezione",d["columns"])
        amounts={e["card"]["id"]:e["owned"] for e in d["entries"]}
        self.assertIs(amounts["g"],True);self.assertIs(amounts["cmd"],False)
        self.assertTrue(all(e["show_collection"] for e in d["entries"]))
        self.assertEqual(self.req("PUT","/api/layout",{**settings,"columns":["Nome"]}).status_code,200)
        self.assertNotIn("In collezione",get()["columns"])
    def test_random_commander_exact_colors(self):
        self.api.request.return_value={"id":"p","oracle_id":"rand","name":"Random Leader","type_line":"Legendary Creature — Elf","color_identity":["G"],"legalities":{"commander":"legal"},"cmc":2,"oracle_text":""}
        r=self.client.get("/api/typical/random",params={"colors":"G"})
        self.assertEqual(r.status_code,200,r.get_json())
        self.assertEqual(r.get_json()["card"]["id"],"rand")
        self.assertIn("id%3Dg",self.api.request.call_args.args[0])
        self.assertNotEqual(self.client.get("/api/typical/random",params={"colors":"R"}).status_code,200)
    def test_add_combo_from_sideboard(self):
        import json,time
        from services.deck_power import Spellbook
        self.login()
        did=self.req("POST","/api/decks",{"name":"combo","format":"Commander"}).get_json()["id"]
        for cid,z in (("cmd","Comandante"),("g","Sideboard")):
            self.assertEqual(self.req("PUT",f"/api/decks/{did}/entries",{"card_id":cid,"zone":z,"quantity":1}).status_code,200)
        sb=Spellbook(self.db.path.parent/"spellbook_cache");sb.path.mkdir()
        remote={"status":"ok","combos":[],"near_combos":[{"id":"test","uses":[{"name":"Leader"},{"name":"Green"}],"results":["Win the game"]}],"signals":{}}
        (sb.path/(sb.key(self.db.deck_entries(did))+".json")).write_text(json.dumps({"at":time.time(),"data":remote}))
        r=self.req("POST",f"/api/decks/{did}/combo-add",{"combo_id":"test","zone":"Mazzo"})
        self.assertEqual(r.status_code,200,r.get_json())
        self.assertTrue(any(e["card"]["id"]=="g" and e["zone"]=="Mazzo" for e in r.get_json()["entries"]))
        self.assertFalse(any(e["card"]["id"]=="g" and e["zone"]=="Sideboard" for e in r.get_json()["entries"]))
        self.assertEqual(len(r.get_json()["analysis"]["combo_evaluation"]["complete"]),1)
        self.assertTrue(r.get_json()["undo_state"]["undo"])
    def test_combo_cards_resolve_only_suggested_and_cache(self):
        import json,time
        from services.deck_power import Spellbook
        self.login()
        did=self.req("POST","/api/decks",{"name":"combo art","format":"Commander","public":True}).get_json()["id"]
        self.assertEqual(self.req("PUT",f"/api/decks/{did}/entries",{"card_id":"cmd","zone":"Comandante","quantity":1}).status_code,200)
        sb=Spellbook(self.db.path.parent/"spellbook_cache");sb.path.mkdir()
        remote={"legality_version":2,"status":"ok","combos":[],"near_combos":[{"id":"test","uses":[{"name":"Leader"},{"name":"Image card"}],"results":["Win the game"],"description":"First step.\nRepeat.","prerequisites":"Test condition."}],"signals":{}}
        (sb.path/(sb.key(self.db.deck_entries(did))+".json")).write_text(json.dumps({"at":time.time(),"data":remote}))
        # No local legality yet: the suggestion is suppressed, even with cached Spellbook data.
        self.assertEqual(self.client.get(f"/api/decks/{did}").get_json()["analysis"]["combo_evaluation"]["near"],[])
        from services.combo_cards import resolve_combo_cards
        self.api.request.return_value={"data":[{"id":"print","oracle_id":"new","name":"Image card","type_line":"Artifact","color_identity":[],"legalities":{"commander":"legal"},"image_uris":{"png":"https://cards.scryfall.io/test.png"},"prices":{"eur":"2.00"}}]}
        resolve_combo_cards(self.db,self.api,["Image card"])
        a=self.client.get(f"/api/decks/{did}").get_json()["analysis"]
        near=a["combo_evaluation"]["near"][0]
        self.assertEqual(near["uses"][0]["card_id"],"cmd")
        self.assertEqual(near["steps"],["First step.","Repeat."])
        self.assertEqual(near["prerequisite_lines"],["Test condition."])
        self.assertNotIn("CommanderSalt",a["method"])
        self.api.request.return_value={"data":[{"id":"print","oracle_id":"new","name":"Image card","type_line":"Artifact","color_identity":[],"legalities":{"commander":"legal"},"image_uris":{"png":"https://cards.scryfall.io/test.png"},"prices":{"eur":"2.00"}}]}
        result=self.req("POST",f"/api/decks/{did}/combo-cards",{"names":["Leader","Image card"]})
        self.assertEqual(result.status_code,200,result.get_json())
        data=result.get_json()["cards"]
        self.assertEqual(data["Image card"]["images"],["https://cards.scryfall.io/test.png"])
        self.assertIsNone(data["Image card"]["price_eur"])
        self.assertEqual(data["Leader"]["id"],"cmd")
        self.assertEqual(result.get_json()["ownership"],{"Image card":False,"Leader":False})
        self.assertEqual(near["missing_percent"],50)
        self.assertEqual(near["missing_count"],1)
        self.assertFalse(near["collection_completable"])
        self.assertFalse(a["power_provisional"])
        self.assertEqual(self.req("POST","/api/collection",{"card_id":"new","quantity":3}).status_code,200)
        self.assertEqual(self.req("POST",f"/api/decks/{did}/combo-cards",{"names":["Image card"]}).get_json()["ownership"],{"Image card":True})
        completion=f"/api/decks/{did}/combo-collection"
        self.assertEqual(self.client.get(completion).get_json()["completable"],{"test":True})
        self.assertTrue(self.client.get(f"/api/decks/{did}").get_json()["analysis"]["combo_evaluation"]["near"][0]["collection_completable"])
        # The result is based on the signed-in viewer, never the public deck owner.
        guest=self.app.test_client();headers={"X-MTG-Request":"1"}
        endpoint=f"/api/decks/{did}/combo-cards"
        self.assertEqual(guest.post(endpoint,headers=headers,json={"names":["Image card"]}).get_json()["ownership"],{"Image card":None})
        self.assertEqual(guest.get(completion).get_json()["completable"],{"test":None})
        self.assertEqual(guest.post("/api/register",headers=headers,json={"username":"combo-viewer","password":"long password 123"}).status_code,201)
        self.assertEqual(guest.post(endpoint,headers=headers,json={"names":["Image card"]}).get_json()["ownership"],{"Image card":False})
        self.assertEqual(guest.get(completion).get_json()["completable"],{"test":False})
        self.assertEqual(self.api.request.call_count,1)
        self.assertEqual(self.req("POST",f"/api/decks/{did}/combo-cards",{"names":["Image card"]}).status_code,200)
        self.assertEqual(self.api.request.call_count,1)
        self.assertNotEqual(self.req("POST",f"/api/decks/{did}/combo-cards",{"names":["Red"]}).status_code,200)
    def test_banned_combo_not_visible_or_applicable(self):
        import json,time
        from services.deck_power import Spellbook
        self.login()
        did=self.req("POST","/api/decks",{"name":"Banned combos","format":"Commander"}).get_json()["id"]
        self.db.add_many(did,[("cmd","Comandante",1)])
        c=legal("crypt","Mana Crypt");c["legalities"]["commander"]="banned";self.db.upsert([c])
        self.assertEqual(self.req("POST","/api/collection",{"card_id":"crypt","quantity":1}).status_code,200)
        sb=Spellbook(self.db.path.parent/"spellbook_cache");sb.path.mkdir()
        remote={"status":"ok","combos":[],"near_combos":[{"id":"illegal","uses":[{"name":"Leader"},{"name":"Mana Crypt"}],"results":["Win the game"]}]}
        (sb.path/(sb.key(self.db.deck_entries(did))+".json")).write_text(json.dumps({"at":time.time(),"data":remote}))
        self.assertEqual(self.client.get(f"/api/decks/{did}").get_json()["analysis"]["combo_evaluation"]["near"],[])
        self.assertEqual(self.client.get(f"/api/decks/{did}/combo-collection").get_json()["completable"],{})
        for zone in ("Mazzo","Maybeboard"):
            self.assertNotEqual(self.req("POST",f"/api/decks/{did}/combo-add",{"combo_id":"illegal","zone":zone}).status_code,200)
        self.assertNotEqual(self.req("POST",f"/api/decks/{did}/combo-cards",{"names":["Mana Crypt"]}).status_code,200)
    def test_card_labels_api_history_and_grouping(self):
        self.assertEqual(self.req("PUT","/api/cards/g/tags",{"tags":["Custom"]}).status_code,403)
        self.login()
        self.db.upsert([legal("g","Green","Creature — Elf","G","Draw a card. Untap target creature.")])
        r=self.req("PUT","/api/cards/g/tags",{"tags":["STAP","Custom"]})
        self.assertEqual(r.status_code,200)
        result=r.get_json();self.assertEqual(set(result["card"]["role_tags"]),{"STAP","Custom"})
        self.assertEqual(len(result["history"]),1)
        self.assertEqual(self.req("PUT","/api/cards/g/tags",{"tags":["STAP","Custom"]}).get_json()["history"],result["history"])
        self.assertEqual(set(self.client.get("/api/cards/g/tags").get_json()["card"]["auto_tags"]),{"Pescata","STAP"})
        d=self.req("POST","/api/decks",{"name":"Labels","format":"Modern"}).get_json()["id"]
        self.req("PUT",f"/api/decks/{d}/entries",{"card_id":"g","zone":"Mazzo","quantity":1})
        self.req("PUT","/api/layout",{"group":"Etichetta","view":"Elenco compatto","sort":"Nome","direction":"Crescente"})
        p=self.client.get(f"/api/decks/{d}").get_json()
        self.assertEqual({g["label"] for g in p["groups"]["Mazzo"]},{"STAP","Custom"})
        self.assertEqual(len(p["entries"]),1)
    def test_deck_search_metadata_and_moxfield_import(self):
        headers={"X-MTG-Request":"1"}
        self.assertEqual(self.req("POST","/api/register",{"username":"alice","password":"long password 123"}).status_code,201)
        with patch("webapp.server.fetch_deck",return_value={"name":"Imported","format":"Commander","text":"Commander\n1 Leader\nMain\n3 Green","cards":4}):
            r=self.req("POST","/api/moxfield/preview",{"url":"https://moxfield.com/decks/abc_DEF123456"})
            self.assertEqual(r.status_code,200);self.assertEqual(r.get_json()["cards"],4)
        new=self.req("POST","/api/decks/import-list",{"name":"Imported","format":"Commander","text":"Commander\n1 Leader\nMain\n3 Green","public":True})
        self.assertEqual(new.status_code,201,new.get_json());did=new.get_json()["id"]
        guest=self.app.test_client();row=guest.get("/api/decks").get_json()["decks"][0]
        self.assertEqual(row["owner"],"alice");self.assertTrue(row["updated_at"].endswith("Z"));self.assertEqual(row["cards"],4)
        self.assertEqual(guest.get(f"/api/decks/{did}").get_json()["entries"][0]["card"]["id"] in {"cmd","g"},True)
        self.db.write("UPDATE decks SET updated='2000-01-01 00:00:00' WHERE id=?",(did,))
        self.assertNotIn("2000",guest.get("/api/decks").get_json()["decks"][0]["updated_at"])
        n=len(self.db.rows("SELECT id FROM decks"))
        self.api.resolve.return_value=[]
        bad=self.req("POST","/api/decks/import-list",{"name":"Invalid","format":"Commander","text":"1 Not a card"})
        self.assertEqual(bad.status_code,400);self.assertEqual(len(self.db.rows("SELECT id FROM decks")),n)
        self.api.resolve.return_value=[self.green]
        cm=guest.post("/api/decks/import-list",headers=headers,json={"name":"Guest import","format":"Modern","text":"2 Green","public":True})
        self.assertEqual(cm.status_code,201);c=guest.get(f"/api/decks/{cm.get_json()['id']}").get_json()
        self.assertTrue(c["community"]);self.assertEqual(c["owner"],"Community");self.assertFalse(c["public"])
        self.assertNotIn("editor_key",c)
    def test_personal_statistics_and_collection_add(self):
        headers={"X-MTG-Request":"1"}
        self.assertEqual(self.req("POST","/api/register",{"username":"alice","password":"long password 123"}).status_code,201)
        land=legal("forest","Forest","Basic Land — Forest","G");self.db.upsert([land])
        a=self.req("POST","/api/decks",{"name":"Green Deck","format":"Commander","public":True}).get_json()["id"]
        b=self.req("POST","/api/decks",{"name":"Incomplete","format":"Commander"}).get_json()["id"]
        self.db.add_many(a,[("cmd","Comandante",1),("forest","Mazzo",99)])
        self.db.add_many(b,[("cmd","Comandante",1),("g","Mazzo",1)])
        result=self.client.get("/api/decks",params={"personal_stats":True}).get_json()
        stats=result["statistics"]
        self.assertEqual((stats["public"],stats["private"],stats["unique"],stats["illegal"]),(1,1,3,1))
        self.assertEqual(stats["colors"]["G"],2);self.assertEqual(stats["power_count"],1)
        self.assertEqual(stats["power_provisional_count"],1);self.assertEqual(stats["power_analyzed_count"],0)
        self.assertEqual(sum(stats["power_provisional_distribution"].values()),1)
        folder=self.req("POST","/api/folders",{"name":"Selected"}).get_json()["id"]
        self.assertEqual(self.req("PUT",f"/api/decks/{a}/folder",{"folder_id":folder}).status_code,200)
        scoped=self.client.get("/api/decks",params={"personal_stats":True,"stats_format":"Commander","stats_folder":str(folder)}).get_json()["statistics"]
        self.assertEqual((scoped["public"],scoped["private"],scoped["unique"]),(1,0,2))
        self.assertEqual(sum(scoped["power_distribution"].values()),1)
        self.assertEqual(scoped["identities"],{"G":1})
        rows={r["id"]:r for r in result["decks"]}
        self.assertEqual(rows[a]["legality"]["status"],"legal")
        self.assertIsNotNone(rows[a]["assessment"]["power"])
        self.assertEqual(rows[b]["legality"]["status"],"illegal")
        self.assertEqual(self.req("PUT","/api/preferences",{"section":"my-decks","view":"Elenco compatto"}).status_code,200)
        guest=self.app.test_client();shared=guest.get("/api/decks?personal_stats=true").get_json()
        self.assertIsNone(shared["statistics"]);self.assertNotIn("assessment",shared["decks"][0])
        added=self.req("POST","/api/collection",{"card_id":"g","quantity":2})
        self.assertEqual(added.get_json()["owned"],2)
        self.assertEqual(self.req("POST","/api/collection",{"card_id":"g","quantity":1}).get_json()["owned"],3)
        self.assertEqual(guest.post("/api/collection",headers=headers,json={"card_id":"g","quantity":1}).status_code,403)
    def test_three_brackets_owner_stats_and_reconfirmation(self):
        self.login()
        self.db.upsert([legal("forest","Forest","Basic Land — Forest","G")])
        did=self.req("POST","/api/decks",{"name":"Three brackets","format":"Commander","public":True}).get_json()["id"]
        url=f"/api/decks/{did}"
        self.db.add_many(did,[("cmd","Comandante",1),("forest","Mazzo",99)])
        b=self.req("GET",url).get_json()["analysis"]["brackets"]
        self.assertEqual((b["estimated"],b["suggested"],b["declared"]),(2,None,None))
        for bad in (0,6,True,"4"):
            self.assertEqual(self.req("PUT",url+"/bracket",{"value":bad}).status_code,422)
        response=self.req("PUT",url+"/bracket",{"value":1})
        self.assertEqual(response.status_code,200,response.get_json())
        b=response.get_json()["analysis"]["brackets"]
        self.assertEqual(b["declared"],1);self.assertFalse(b["declared_stale"])
        self.assertEqual(DB(self.db.path).rows("SELECT value FROM deck_bracket_declarations WHERE deck_id=?",(did,))[0]["value"],1)
        remote={"status":"ok","combos":[],"signals":{"twoCardCombos":True}}
        with patch("services.deck_power.Spellbook.cached",return_value=remote):
            b=self.req("GET",url).get_json()["analysis"]["brackets"]
            self.assertEqual((b["estimated"],b["suggested"],b["declared"]),(2,4,1))
            stats=self.client.get("/api/decks",params={"personal_stats":True}).get_json()["statistics"]
            self.assertEqual(stats["bracket_distributions"],{"estimated":{"2":1},"suggested":{"4":1},"declared":{"1":1}})
        guest=self.app.test_client();headers={"X-MTG-Request":"1"}
        self.assertEqual(guest.get(url).get_json()["analysis"]["brackets"]["declared"],1)
        self.assertEqual(guest.put(url+"/bracket",headers=headers,json={"value":5}).status_code,403)
        self.assertEqual(guest.post("/api/register",headers=headers,json={"username":"other","password":"long password 123"}).status_code,201)
        self.assertEqual(guest.put(url+"/bracket",headers=headers,json={"value":5}).status_code,403)
        b=self.req("PUT",url+"/entries",{"card_id":"forest","zone":"Mazzo","quantity":98}).get_json()["analysis"]["brackets"]
        self.assertTrue(b["declared_stale"]);self.assertEqual(b["declared"],1)
        self.assertFalse(self.req("PUT",url+"/bracket",{"value":1}).get_json()["analysis"]["brackets"]["declared_stale"])
        self.assertIsNone(self.req("PUT",url+"/bracket",{"value":None}).get_json()["analysis"]["brackets"]["declared"])

    def test_auto_bracket_after_edit_and_status(self):
        import time,threading
        release=threading.Event()
        auto=self.app.extensions["studio_auto_bracket"];auto.enabled=True;auto.delay=.03
        self.login()
        self.db.upsert([legal("forest","Forest","Basic Land — Forest","G")])
        did=self.req("POST","/api/decks",{"name":"Auto","format":"Commander","public":True}).get_json()["id"]
        url=f"/api/decks/{did}"
        self.db.add_many(did,[("cmd","Comandante",1),("forest","Mazzo",99)])
        def post_mock(endpoint,payload):
            if endpoint=="find-my-combos":
                if not release.wait(10):
                    raise RuntimeError("Il test non ha sbloccato l'analisi.")
                return {"results":{"included":[]}}
            return {"twoCardCombos":True}
        try:
            with patch.object(auto.spellbook,"post",side_effect=post_mock) as post:
                reply=self.req("PUT",url+"/entries",{"card_id":"forest","zone":"Mazzo","quantity":98}).get_json()
                self.assertEqual(reply["analysis"]["bracket_auto"]["state"],"pending")
                release.set()
                until=time.monotonic()+5
                while time.monotonic()<until:
                    status=self.req("GET",url+"/analysis/status").get_json()
                    if status["state"]!="pending":break
                    time.sleep(.03)
                self.assertEqual(status["state"],"ready",status)
                self.assertEqual(status["analysis"]["brackets"]["suggested"],4)
                self.assertEqual(status["analysis"]["brackets"]["estimated"],2)
                self.assertEqual(post.call_count,2)
                self.assertEqual(self.req("GET",url).get_json()["analysis"]["brackets"]["suggested"],4)
        finally:
            release.set()
            auto.shutdown()
            if auto.thread:auto.thread.join(2)

    def test_undo_redo_and_changes(self):
        self.login()
        d=self.req("POST","/api/decks",{"name":"History","format":"Modern"}).get_json()["id"]
        url=f"/api/decks/{d}"
        def setqty(n):
            return self.req("PUT",url+"/entries",{"card_id":"g","zone":"Mazzo","quantity":n})
        self.assertTrue(setqty(1).get_json()["undo_state"]["undo"])
        self.assertEqual(setqty(2).status_code,200)
        undone=self.req("POST",url+"/undo",{}).get_json()
        self.assertEqual(undone["entries"][0]["quantity"],1)
        self.assertTrue(undone["undo_state"]["redo"])
        self.assertEqual(undone["revision_changes"][0]["new_qty"],1)
        self.assertEqual(undone["revision_changes"][0]["card_name"],"Green")
        redone=self.req("POST",url+"/redo",{}).get_json()
        self.assertEqual(redone["entries"][0]["quantity"],2)
        self.assertEqual(redone["revision_changes"][0]["old_qty"],1)
        self.assertTrue(all(c["new_qty"]>c["old_qty"] for c in self.client.get(url+"/changes",params={"kind":"add"}).get_json()["changes"]))
        self.assertTrue(all(c["new_qty"]<c["old_qty"] for c in self.client.get(url+"/changes",params={"kind":"remove"}).get_json()["changes"]))
        self.assertEqual(self.req("POST",url+"/undo",{}).status_code,200)
        setqty(3)
        self.assertEqual(self.req("POST",url+"/redo",{}).status_code,400)
        journal=self.client.get(url+"/changes",params={"zone":"Mazzo"}).get_json()["changes"]
        self.assertEqual(journal[0]["new_qty"],3)
        self.assertIn("Undo",{r["action"] for r in journal})
        self.assertIn("Redo",{r["action"] for r in journal})
        self.assertEqual(self.client.get(url+"/changes",params={"zone":"Sideboard"}).get_json()["changes"],[])
        self.db.write("UPDATE entries SET qty=4 WHERE deck_id=?",(d,))
        self.assertEqual(self.req("POST",url+"/undo",{}).status_code,400)
        self.assertEqual(self.client.get(url).get_json()["entries"][0]["quantity"],4)
    def test_community_revision_actor_and_improve(self):
        self.login()
        d=self.req("POST","/api/decks",{"name":"Improve","format":"Commander"}).get_json()["id"]
        land=legal("land","Forest","Basic Land — Forest","G")
        cut=legal("cut","Cut","Creature","G")
        add=legal("add","Draw","Instant","G","Draw two cards.")
        self.db.upsert([land,cut,add]);self.db.add_many(d,[("cmd","Comandante",1),("land","Mazzo",98),("cut","Mazzo",1),("add","Maybeboard",1)])
        url=f"/api/decks/{d}"
        result=self.req("POST",url+"/improve",{"source":"Maybeboard"})
        self.assertEqual(result.status_code,200,result.get_json())
        data=result.get_json();r=data["suggestions"][0]
        preview=data["preview"];marks={e["card"]["id"]:e for e in preview["rows"]}
        self.assertEqual(marks["cut"]["swap_kind"],"cut")
        self.assertTrue(marks["cut"]["swap_reason"])
        self.assertEqual(marks["add"]["swap_kind"],"add")
        self.assertEqual(marks["add"]["quantity"],0)
        self.assertEqual(marks["land"]["quantity"],98)
        self.assertNotIn("swap_kind",marks["land"])
        ids=[i for g in preview["groups"] for i in g["ids"]]
        self.assertEqual(len(ids),len(set(ids)))
        apply={"source":"Maybeboard","add_id":r["add"]["id"],"cut_id":r["cut"]["id"],"revision":data["revision"]}
        applied=self.req("POST",url+"/improve/apply",apply)
        self.assertEqual(applied.status_code,200,applied.get_json())
        self.assertEqual(self.req("POST",url+"/improve/apply",apply).status_code,400)
        self.assertTrue(applied.get_json()["undo_state"]["undo"])
        self.assertEqual(self.req("POST",url+"/undo",{}).status_code,200)
        # Another guest cannot undo a collaborator's edit.
        a=self.app.test_client();b=self.app.test_client();headers={"X-MTG-Request":"1"}
        c=a.post("/api/decks",json={"name":"Community","format":"Modern"},headers=headers).get_json()["id"]
        self.assertEqual(a.put(f"/api/decks/{c}/entries",json={"card_id":"g","zone":"Mazzo","quantity":1},headers=headers).status_code,200)
        self.assertEqual(b.post(f"/api/decks/{c}/undo",json={},headers=headers).status_code,400)
        self.assertEqual(a.post(f"/api/decks/{c}/undo",json={},headers=headers).status_code,200)
    def test_apply_multiple_swaps_atomic_preview_and_undo(self):
        self.login()
        did=self.req("POST","/api/decks",{"name":"Batch","format":"Commander"}).get_json()["id"]
        land=legal("forest","Forest","Basic Land — Forest","G")
        a=legal("a","Weak A","Creature","G");b=legal("b","Weak B","Creature","G")
        x=legal("x","Draw A","Sorcery","G","Draw two cards.");y=legal("y","Draw B","Sorcery","G","Draw two cards.")
        self.db.upsert([land,a,b,x,y]);self.db.add_many(did,[("cmd","Comandante",1),("forest","Mazzo",97),("a","Mazzo",1),("b","Mazzo",1),("x","Maybeboard",1),("y","Maybeboard",1)])
        url=f"/api/decks/{did}"
        result=self.req("POST",url+"/improve",{"source":"Maybeboard"}).get_json()
        self.assertEqual(len(result["suggestions"]),2)
        swaps=[{"add_id":r["add"]["id"],"cut_id":r["cut"]["id"]} for r in result["suggestions"]]
        body={"source":"Maybeboard","revision":result["revision"],"swaps":swaps}
        initial=self.req("GET",url).get_json()
        preview=self.req("POST",url+"/improve/preview",body)
        self.assertEqual(preview.status_code,200,preview.get_json())
        p=preview.get_json();self.assertTrue(p["improves"]);self.assertEqual(p["count"],2)
        self.assertEqual(p["before"]["value"],initial["analysis"]["power"])
        self.assertEqual(self.req("GET",url).get_json()["entries"],initial["entries"])
        bad={**body,"swaps":[swaps[0],swaps[0]]}
        self.assertEqual(self.req("POST",url+"/improve/preview",bad).status_code,400)
        self.assertEqual(self.req("POST",url+"/improve/apply-batch",{**body,"preview_token":"0"*64}).status_code,400)
        self.assertEqual(self.req("GET",url).get_json()["entries"],initial["entries"])
        valid={**body,"preview_token":p["preview_token"]}
        applied=self.req("POST",url+"/improve/apply-batch",valid)
        self.assertEqual(applied.status_code,200,applied.get_json())
        d=applied.get_json()
        self.assertEqual(d["analysis"]["power"],p["after"]["value"])
        self.assertEqual(d["analysis"]["synergy"],p["after"]["synergy"])
        self.assertEqual(d["analysis"]["saltness"],p["after"]["saltness"])
        self.assertEqual(self.req("POST",url+"/improve/apply-batch",valid).status_code,400)
        personal=self.client.get("/api/decks",params={"personal_stats":True}).get_json()["statistics"]
        self.assertEqual(personal["average_synergy"],p["after"]["synergy"])
        self.assertEqual(personal["average_saltness"],p["after"]["saltness"])
        undo=self.req("POST",url+"/undo",{}).get_json()
        self.assertEqual(undo["entries"],initial["entries"])
        self.assertEqual(undo["analysis"]["power"],p["before"]["value"])

    def test_folders_and_collection_export(self):
        self.assertNotEqual(self.client.get("/api/collection/export").status_code,200)
        common=self.req("POST","/api/folders",{"name":"Community"}).get_json()["id"]
        did=self.req("POST","/api/decks",{"name":"Guest deck","format":"Commander"}).get_json()["id"]
        self.assertEqual(self.req("PUT",f"/api/decks/{did}/folder",{"folder_id":common}).status_code,200)
        self.login()
        self.assertNotEqual(self.req("DELETE",f"/api/folders/{common}",{}).status_code,200)
        fid=self.req("POST","/api/folders",{"name":"Personal"}).get_json()["id"]
        own=self.req("POST","/api/decks",{"name":"Personal deck","format":"Commander"}).get_json()["id"]
        self.assertNotEqual(self.req("PUT",f"/api/decks/{own}/folder",{"folder_id":common}).status_code,200)
        self.assertEqual(self.req("PUT",f"/api/decks/{own}/folder",{"folder_id":fid}).status_code,200)
        self.assertEqual(next(d for d in self.client.get("/api/decks").get_json()["decks"] if d["id"]==own)["folder_id"],fid)
        self.assertEqual(self.req("DELETE",f"/api/folders/{fid}",{}).status_code,200)
        self.assertEqual(self.client.get(f"/api/decks/{own}").status_code,200)
        from core.collection_data import CollectionStore,printing_metadata,parse_manabox
        CollectionStore(self.db).add([(self.green,dict(printing_metadata(self.green,3),binder="My Binder",foil="foil",set="ABC",collector="1"))])
        res=self.client.get("/api/collection/export")
        self.assertEqual(res.status_code,200);self.assertIn("attachment",res.headers["Content-Disposition"])
        rows,bad=parse_manabox(res.data.decode("utf-8-sig"))
        self.assertFalse(bad);self.assertEqual((rows[0]["name"],rows[0]["quantity"],rows[0]["binder"],rows[0]["foil"]),("Green",3,"My Binder","foil"))
        self.assertEqual(self.req("PUT","/api/preferences",{"section":"dashboard","view":"Elenco"}).status_code,200)
        self.assertEqual(self.client.get("/api/preferences",params={"section":"dashboard"}).get_json()["view"],"Elenco")
        self.assertEqual(self.req("PUT","/api/preferences",{"section":"deck-search","view":"Elenco"}).status_code,200)
        self.assertEqual(self.req("PUT","/api/preferences",{"section":"my-decks","view":"Griglia"}).status_code,200)
        self.assertEqual(self.client.get("/api/preferences",params={"section":"deck-search"}).get_json()["view"],"Elenco")
        self.assertEqual(self.client.get("/api/preferences",params={"section":"my-decks"}).get_json()["view"],"Griglia")
    def test_visible_price_refresh_is_targeted_and_persisted(self):
        import time
        from shared.card_display import PRICE_SCOPE
        now=int(time.time())
        g={**self.green,"price_scope":PRICE_SCOPE,"market_checked_at":now-8*86400,"price_eur":"5.00","printing_id":"g-print","images":["original.png"]}
        r={**self.red,"price_scope":PRICE_SCOPE,"market_checked_at":now,"price_eur":"2.00"}
        self.db.upsert([g,r])
        self.api.fetch_minimum_prices.return_value=({"g":(now,{"price_eur":"0.30"})},set())
        res=self.req("POST","/api/cards/prices/visible",{"ids":["g","r"]})
        self.assertEqual(res.status_code,200,res.text)
        self.assertEqual(res.get_json()["requested"],1)
        self.api.fetch_minimum_prices.assert_called_once_with(["g"],refresh=True)
        self.assertEqual(self.db.find("Green")["price_eur"],"0.30")
        self.assertEqual(self.db.find("Green")["images"],["original.png"])
        self.assertEqual(self.req("POST","/api/cards/prices/visible",{"ids":["g","r"]}).get_json()["requested"],0)
        self.api.fetch_minimum_prices.assert_called_once()
    def test_refresh_catalog(self):
        self.api.resolve_identifiers.return_value=[dict(self.green,price_eur="12.34",printing_id="g",images=["https://cards.scryfall.io/png/test.png"])]
        r=self.req("POST","/api/cards/refresh",{"ids":["g"]})
        self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.get_json()["cards"][0]["price_eur"],"12.34")
        self.assertEqual(self.db.find("Green")["price_eur"],"12.34")
    def test_research_and_market_links_guest(self):
        self.api.search.return_value=([self.green],None)
        r=self.client.get("/api/research/search",params={"q":"Green","order":"edhrec"})
        self.assertEqual(r.status_code,200);self.assertEqual(r.get_json()["cards"][0]["card"]["id"],"g")
        self.assertIn("order=edhrec",self.api.search.call_args.args[1])
        self.api.search.return_value=([self.green],"https://api.scryfall.com/cards/search?page=2")
        r=self.client.get("/api/research/search",params={"q":"","page":0})
        self.assertEqual(r.status_code,200);self.assertEqual(r.get_json()["next"],1)
        self.assertEqual(self.api.search.call_args.args[0],"game:paper")
        with patch("webapp.server.research",return_value={"commanders":[],"similar":[],"languages":[],"stats":{}}):
            self.assertEqual(self.client.get("/api/cards/g/research").status_code,200)
        with patch("webapp.server.cardtrader_link",return_value="https://www.cardtrader.com/en/cards/123"):
            self.assertEqual(self.client.get("/api/cards/g/cardtrader").get_json()["url"],"https://www.cardtrader.com/en/cards/123")
        self.assertEqual(self.client.get("/api/session").get_json()["version"],VERSION)
        self.assertEqual(self.req("PUT","/api/preferences",{"section":"card_research","view":"Griglia dettagliata"}).status_code,200)
        self.assertEqual(self.client.get("/api/preferences",params={"section":"card_research"}).get_json()["view"],"Griglia dettagliata")
    def test_deck_analysis_access_and_payload(self):
        did=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Analysis","Commander"))
        self.db.add_many(did,[("cmd","Comandante",1),("g","Mazzo",1)])
        self.assertEqual(self.req("POST",f"/api/decks/{did}/analysis",{}).status_code,404)
        self.login()
        p=self.client.get(f"/api/decks/{did}").get_json()
        self.assertEqual(p["analysis"]["combo_status"],"pending")
        self.assertEqual(p["metrics"]["mdfc_lands"],0)
        with patch("services.deck_power.Spellbook.analyze",return_value={"status":"ok","combos":[],"signals":{}}):
            r=self.req("POST",f"/api/decks/{did}/analysis",{})
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.get_json()["combo_status"],"ok")
        renamed=self.req("PUT",f"/api/decks/{did}",{"name":"Renamed","format":"Commander"})
        self.assertEqual(renamed.get_json()["name"],"Renamed")
    def test_flat_layout_global_direction_all_views(self):
        did=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Flat","Casual"))
        self.db.add_many(did,[("g","Mazzo",1),("r","Mazzo",1)])
        self.login()
        for view in ("Elenco dettagliato","Elenco compatto","Griglia","Griglia dettagliata"):
            for direction,ids in (("Crescente",["g","r"]),("Decrescente",["r","g"])):
                r=self.req("PUT","/api/layout",{"view":view,"group":"Nessuno","sort":"Nome","direction":direction})
                self.assertEqual(r.status_code,200,r.text)
                d=self.client.get(f"/api/decks/{did}").get_json()
                self.assertEqual(d["layout"]["direction"],direction)
                self.assertEqual(d["groups"]["Mazzo"],[{"label":"","ids":ids,"quantity":2}])
    def test_external_power_permissions_and_fingerprint(self):
        did=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Power","Commander"))
        self.db.add_many(did,[("cmd","Comandante",1),("g","Mazzo",99)])
        self.login()
        a=self.client.get(f"/api/decks/{did}").get_json()["analysis"]
        data={"provider":"edhpower","action":"analyze","fingerprint":a["scores"]["fingerprint"],"consent":True}
        with patch("services.power_scores.calculate_edhpower",return_value={"value":7.2}):
            self.assertNotEqual(self.req("POST",f"/api/decks/{did}/power",{**data,"action":"manual"}).status_code,200)
            self.assertNotEqual(self.req("POST",f"/api/decks/{did}/power",{**data,"consent":False}).status_code,200)
            r=self.req("POST",f"/api/decks/{did}/power",data);self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.get_json()["scores"]["external"]["edhpower"]["value"],7.2)
        r=self.client.get(f"/api/decks/{did}/rule0",params={"download":True,"revision":data["fingerprint"]})
        self.assertEqual(r.status_code,200);self.assertEqual(r.mimetype,"image/png");self.assertTrue(r.data.startswith(b"\x89PNG"));self.assertIn("attachment",r.headers["Content-Disposition"])
        self.db.add_many(did,[("g","Mazzo",1)])
        self.assertNotEqual(self.req("POST",f"/api/decks/{did}/power",data).status_code,200)
        self.assertEqual(self.client.get(f"/api/decks/{did}").get_json()["analysis"]["scores"]["external"],{})
        self.assertNotEqual(self.client.get(f"/api/decks/{did}/rule0",params={"revision":data["fingerprint"]}).status_code,200)
        self.req("POST","/api/logout",{})
        self.assertEqual(self.req("POST",f"/api/decks/{did}/power",data).status_code,404)
        self.assertEqual(self.client.get(f"/api/decks/{did}/rule0").status_code,404)
    def test_auth_csrf_logout(self):
        self.assertEqual(self.client.get("/api/decks").status_code,200)
        self.assertEqual(self.client.post("/api/login",json={"password":"correct horse battery"}).status_code,403)
        self.assertEqual(self.req("POST","/api/login",{"password":"wrong"}).status_code,401)
        self.login()
        self.assertEqual(self.client.get("/api/decks").status_code,200)
        self.assertEqual(self.client.post("/api/decks",json={"name":"X"}).status_code,403)
        self.assertEqual(self.req("POST","/api/logout",{}).status_code,200)
        self.assertFalse(self.client.get("/api/session").get_json()["authenticated"])
        self.assertEqual(self.client.get("/api/decks").status_code,200)
    def test_public_visibility_history_and_admin_moderation(self):
        self.assertEqual(self.req("GET","/api/admin/decks").status_code,403)
        self.assertEqual(self.req("POST","/api/register",{"username":"alice","password":"long password 123"}).status_code,201)
        private=self.req("POST","/api/decks",{"name":"Private","format":"Modern"}).get_json()["id"]
        public=self.req("POST","/api/decks",{"name":"Public","format":"Modern","public":True}).get_json()["id"]
        own={d["id"]:d for d in self.req("GET","/api/decks").get_json()["decks"]}
        self.assertTrue(own[public]["personal"]);self.assertTrue(own[public]["public"]);self.assertFalse(own[private]["public"])
        other=self.app.test_client();headers={"X-MTG-Request":"1"}
        self.assertEqual(other.get(f"/api/decks/{private}").status_code,404)
        self.assertEqual(other.get(f"/api/decks/{private}/history").status_code,404)
        self.assertFalse(other.get(f"/api/decks/{public}").get_json()["editable"])
        self.assertEqual(other.post(f"/api/decks/{public}/duplicate",json={},headers=headers).status_code,403)
        self.assertEqual(other.put(f"/api/decks/{public}/visibility",json={"public":False},headers=headers).status_code,403)
        self.assertEqual(other.delete(f"/api/decks/{public}",json={},headers=headers).status_code,403)
        for i in range(24):
            self.assertEqual(self.req("PUT",f"/api/decks/{public}",{"name":f"Public {i}","format":"Modern"}).status_code,200)
        hist=other.get(f"/api/decks/{public}/history").get_json()["history"]
        self.assertEqual(len(hist),20);self.assertEqual(hist[0]["actor"],"alice");self.assertIn("Public 23",hist[0]["description"])
        self.assertEqual(other.post("/api/register",json={"username":"bob","password":"long bob password"},headers=headers).status_code,201)
        shared=other.get(f"/api/decks/{public}").get_json()
        self.assertFalse(shared["editable"]);self.assertFalse(shared["can_delete"]);self.assertFalse(shared["can_publish"]);self.assertFalse(shared["can_manage_folder"])
        self.assertEqual(other.put(f"/api/decks/{public}",json={"name":"Bob edit","format":"Modern"},headers=headers).status_code,403)
        self.assertEqual(other.put(f"/api/decks/{public}/entries",json={"card_id":"g","zone":"Mazzo","quantity":2},headers=headers).status_code,403)
        self.assertEqual(other.put(f"/api/decks/{public}/visibility",json={"public":False},headers=headers).status_code,403)
        self.assertEqual(other.put(f"/api/decks/{public}/folder",json={"folder_id":None},headers=headers).status_code,403)
        self.assertEqual(other.delete(f"/api/decks/{public}",json={},headers=headers).status_code,403)
        self.assertEqual(other.put(f"/api/decks/{private}",json={"name":"Forbidden","format":"Modern"},headers=headers).status_code,404)
        copy=other.post(f"/api/decks/{public}/duplicate",json={},headers=headers).get_json()["id"]
        copied=other.get(f"/api/decks/{copy}").get_json()
        self.assertTrue(copied["personal"]);self.assertTrue(copied["editable"]);self.assertFalse(copied["public"]);self.assertFalse(copied["community"])
        self.assertTrue(self.req("GET",f"/api/decks/{public}").get_json()["can_publish"])
        changed=self.req("PUT",f"/api/decks/{public}/visibility",{"public":False})
        self.assertEqual(changed.status_code,200);self.assertFalse(changed.get_json()["public"])
        self.assertEqual(other.get(f"/api/decks/{public}").status_code,404)
        self.assertEqual(other.get(f"/api/decks/{public}/history").status_code,404)
        self.assertNotIn(public,{d["id"] for d in other.get("/api/decks").get_json()["decks"]})
        self.assertIn(public,{d["id"] for d in self.req("GET","/api/decks").get_json()["decks"]})
        self.assertEqual(self.req("GET",f"/api/decks/{public}/history").get_json()["history"][0]["description"],"Reso privato")
        self.assertEqual(self.req("PUT",f"/api/decks/{public}/visibility",{"public":True}).status_code,200)
        self.assertEqual(self.req("PUT",f"/api/decks/{public}",{"name":"Private again","format":"Modern","public":False}).status_code,200)
        self.assertEqual(other.get(f"/api/decks/{public}").status_code,404)
        self.assertEqual(self.req("PUT",f"/api/decks/{public}",{"name":"Public again","format":"Modern","public":True}).status_code,200)
        self.assertFalse(other.get(f"/api/decks/{public}").get_json()["editable"])
        self.assertEqual(self.req("PUT",f"/api/decks/{public}/entries",{"card_id":"g","zone":"Mazzo","quantity":2}).status_code,200)
        self.assertEqual(other.get(f"/api/decks/{public}").get_json()["entries"][0]["quantity"],2)
        self.assertEqual(self.req("PUT",f"/api/decks/{private}/visibility",{"public":True}).status_code,200)
        self.assertFalse(other.get(f"/api/decks/{private}").get_json()["editable"])
        self.assertEqual(self.req("GET","/api/admin/decks").status_code,403)
        self.req("POST","/api/logout",{});self.login()
        self.assertTrue(self.req("GET","/api/session").get_json()["administrator"])
        moderation=self.req("GET","/api/admin/decks").get_json()["decks"]
        self.assertEqual({d["id"] for d in moderation},{private,public,copy})
        self.assertEqual(self.req("GET",f"/api/decks/{copy}").status_code,404)
        self.assertEqual(self.req("DELETE",f"/api/decks/{private}",{}).status_code,200)
        self.assertEqual(self.req("DELETE",f"/api/decks/{public}",{}).status_code,200)
        self.assertEqual(self.req("DELETE",f"/api/decks/{copy}",{}).status_code,200)
        self.assertEqual(self.req("GET","/api/admin/decks").get_json()["decks"],[])
        self.assertEqual(self.db.rows("SELECT * FROM web_deck_history"),[])
    def test_community_full_history_and_protection(self):
        headers={"X-MTG-Request":"1"}
        did=self.req("POST","/api/decks",{"name":"Guest deck","format":"Modern","public":True}).get_json()["id"]
        initial=self.req("GET",f"/api/decks/{did}").get_json()
        self.assertTrue(initial["community"]);self.assertFalse(initial["public"]);self.assertFalse(initial["personal"])
        self.assertFalse(initial["can_delete"]);self.assertTrue(initial["editable"])
        self.assertEqual(self.req("DELETE",f"/api/decks/{did}",{}).status_code,403)
        other=self.app.test_client()
        self.assertTrue(other.get(f"/api/decks/{did}").get_json()["editable"])
        for i in range(55):
            self.assertEqual(other.put(f"/api/decks/{did}",json={"name":f"Community {i}","format":"Modern"},headers=headers).status_code,200)
        first=other.get(f"/api/decks/{did}/history").get_json()
        self.assertEqual(len(first["history"]),50);self.assertIsNotNone(first["next_before"])
        second=other.get(f"/api/decks/{did}/history",params={"before":first["next_before"]}).get_json()
        self.assertEqual(len(second["history"]),6);self.assertIsNone(second["next_before"])
        self.assertTrue(first["history"][0]["actor"].startswith("Ospite "))
        self.assertEqual(len(self.db.rows("SELECT id FROM web_deck_history WHERE deck_id=?",(did,))),56)
        self.assertEqual(other.post("/api/register",json={"username":"bob","password":"long bob password"},headers=headers).status_code,201)
        self.assertEqual(other.put(f"/api/decks/{did}/entries",json={"card_id":"g","zone":"Mazzo","quantity":2,"actor":"alice"},headers=headers).status_code,200)
        self.assertEqual(other.get(f"/api/decks/{did}/history").get_json()["history"][0]["actor"],"bob")
        self.assertEqual(other.put(f"/api/decks/{did}/visibility",json={"public":True},headers=headers).status_code,403)
        self.assertEqual(other.delete(f"/api/decks/{did}",json={},headers=headers).status_code,403)
        shared=other.post("/api/decks",json={"name":"Shared","format":"Modern","public":True},headers=headers).get_json()["id"]
        own_private=other.post("/api/decks",json={"name":"Hidden","format":"Modern"},headers=headers).get_json()["id"]
        visitor=self.app.test_client()
        visible={d["id"]:d for d in visitor.get("/api/decks").get_json()["decks"]}
        self.assertEqual(set(visible),{did,shared})
        self.assertTrue(visible[did]["community"]);self.assertTrue(visible[shared]["public"])
        mine={d["id"] for d in other.get("/api/decks").get_json()["decks"] if d["personal"]}
        self.assertEqual(mine,{shared,own_private})
        self.login()
        moderation=self.req("GET","/api/admin/decks").get_json()["decks"]
        community=next(d for d in moderation if d["id"]==did)
        self.assertTrue(community["can_delete"]);self.assertTrue(community["community"])
        self.assertTrue(self.req("GET",f"/api/decks/{did}").get_json()["can_delete"])
        # Reopening an existing DB must preserve the complete history.
        reopened=DB(self.db.path)
        self.assertEqual(len(reopened.rows("SELECT id FROM web_deck_history WHERE deck_id=?",(did,))),57)
        self.assertEqual(self.req("DELETE",f"/api/decks/{did}",{}).status_code,200)
        self.assertEqual(other.get(f"/api/decks/{did}").status_code,404)
        self.assertEqual(reopened.rows("SELECT id FROM web_deck_history WHERE deck_id=?",(did,)),[])
    def test_mana_probability_endpoint_and_scope(self):
        self.login()
        did=self.req("POST","/api/decks",{"name":"Mana test","format":"Casual"}).get_json()["id"]
        self.db.upsert([legal("dual","Test dual","Land","WU",produced_mana=["W","U"]),legal("wu","WU spell","Instant","WU",mana="{W}{U}",cmc=2)])
        self.db.add_many(did,[("dual","Mazzo",2),("wu","Mazzo",1)])
        r=self.client.get(f"/api/decks/{did}/mana-probabilities",params={"turn":2})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.get_json()["score"],100)
        self.assertEqual(self.client.get(f"/api/decks/{did}/mana-probabilities",params={"turn":1}).get_json()["score"],0)
        self.assertEqual(self.client.get(f"/api/decks/{did}/mana-probabilities",params={"turn":13}).status_code,422)
        self.assertEqual(self.app.test_client().get(f"/api/decks/{did}/mana-probabilities").status_code,404)

    def test_mana_simulation_endpoint_cache_and_scope(self):
        self.login()
        did=self.req("POST","/api/decks",{"name":"Simulated mana","format":"Casual"}).get_json()["id"]
        self.assertEqual(self.client.get(f"/api/decks/{did}/mana-simulation").status_code,400)
        self.db.upsert([legal("forest","Test Forest","Basic Land — Forest","G"),
                        legal("ring","Test Ring","Artifact","","{T}: Add {C}{C}.",mana="{1}",cmc=1),
                        legal("cost","Test Cost","Sorcery","",mana="{3}",cmc=3)])
        self.db.add_many(did,[("forest","Mazzo",1),("ring","Mazzo",1),("cost","Mazzo",1)])
        url=f"/api/decks/{did}/mana-simulation"
        r=self.client.get(url)
        self.assertEqual(r.status_code,200)
        result=r.get_json()
        self.assertFalse(result["cached"])
        self.assertEqual(result["trials"],1000)
        self.assertEqual(next(c for c in result["cards"] if c["name"]=="Test Cost")["turns"][:2],[0,100])
        self.assertTrue(self.client.get(url).get_json()["cached"])
        self.assertFalse(self.client.get(url,params={"first_draw":False}).get_json()["cached"])
        self.assertEqual(self.app.test_client().get(url).status_code,404)
        self.db.add_many(did,[("forest","Mazzo",1)])
        self.assertFalse(self.client.get(url).get_json()["cached"])

    def test_persistent_session_restart_logout_and_private_profile(self):
        from webapp.server import COOKIE, REMEMBER_TTL
        from hashlib import sha256
        headers={"X-MTG-Request":"1"}
        response=self.req("POST","/api/register",{"username":"device-user","password":"long password 123","remember":True})
        self.assertEqual(response.status_code,201)
        self.assertIn("HttpOnly",response.headers["Set-Cookie"])
        self.assertIn("Max-Age="+str(REMEMBER_TTL),response.headers["Set-Cookie"])
        token=self.client.get_cookie(COOKIE).value
        row=self.db.rows("SELECT token_hash FROM web_device_sessions WHERE username='device-user'")[0]
        self.assertEqual(row["token_hash"],sha256(token.encode()).hexdigest())
        self.req("POST","/api/decks",{"name":"Private deck","format":"Commander"})
        update=self.req("PUT","/api/account/profile",{"first_name":"Ada","last_name":"Example","email":"private@example.test"})
        self.assertEqual(update.status_code,200)
        self.assertEqual(update.get_json()["decks"],1)
        self.assertEqual(update.get_json()["email"],"private@example.test")
        app=create_app(self.db,credential("correct horse battery"),auto_bracket=False,api=self.api)
        app.test_client_class=TestClient
        try:
            client=app.test_client()
            client.set_cookie(COOKIE,token)
            self.assertTrue(client.get("/api/session").get_json()["authenticated"])
            self.assertEqual(client.get("/api/account/profile").get_json()["first_name"],"Ada")
            other=app.test_client()
            self.assertEqual(other.get("/api/account/profile").status_code,403)
            client.post("/api/logout",json={},headers=headers)
            self.assertFalse(client.get("/api/session").get_json()["authenticated"])
            self.assertFalse(self.db.rows("SELECT token_hash FROM web_device_sessions WHERE username='device-user'"))
            self.assertFalse(self.client.get("/api/session").get_json()["authenticated"])
            # A replay after logout cannot restore the stored session.
            other.set_cookie(COOKIE,token)
            self.assertFalse(other.get("/api/session").get_json()["authenticated"])
        finally:
            for k in ("studio_preview","studio_auto_bracket","studio_batch_spellbook"):app.extensions[k].shutdown()

    def test_remembered_password_change_revokes_other_devices(self):
        from webapp.server import COOKIE
        headers={"X-MTG-Request":"1"}
        old="long password 123"
        self.req("POST","/api/register",{"username":"remember-user","password":old,"remember":True})
        other=self.app.test_client()
        self.assertEqual(other.post("/api/login",json={"username":"remember-user","password":old,"remember":True},headers=headers).status_code,200)
        token=other.get_cookie(COOKIE).value
        self.assertEqual(self.req("PUT","/api/account/password",{"current_password":old,"new_password":"long password 456"}).status_code,200)
        self.assertTrue(self.client.get("/api/session").get_json()["remembered"])
        self.assertFalse(other.get("/api/session").get_json()["authenticated"])
        self.assertEqual(len(self.db.rows("SELECT token_hash FROM web_device_sessions WHERE username='remember-user'")),1)
        other.set_cookie(COOKIE,token)
        self.assertFalse(other.get("/api/session").get_json()["authenticated"])

    def test_account_password_change_and_session_revocation(self):
        headers={"X-MTG-Request":"1"}
        old="long password 123";new="replacement password 456"
        data={"current_password":old,"new_password":new}
        self.assertEqual(self.req("PUT","/api/account/password",data).status_code,403)
        self.assertEqual(self.req("POST","/api/register",{"username":"alice","password":old}).status_code,201)
        other=self.app.test_client()
        self.assertEqual(other.post("/api/login",json={"username":"alice","password":old},headers=headers).status_code,200)
        self.assertEqual(self.req("PUT","/api/account/password",{"current_password":"wrong","new_password":new}).status_code,403)
        self.assertEqual(self.req("PUT","/api/account/password",{"current_password":old,"new_password":"short"}).status_code,422)
        self.assertEqual(self.req("PUT","/api/account/password",data).status_code,200)
        self.assertEqual(self.req("GET","/api/session").get_json()["username"],"alice")
        self.assertFalse(other.get("/api/session").get_json()["authenticated"])
        self.assertEqual(other.post("/api/login",json={"username":"alice","password":old},headers=headers).status_code,401)
        self.assertEqual(other.post("/api/login",json={"username":"alice","password":new},headers=headers).status_code,200)
    def test_admin_password_persists(self):
        import json
        self.login()
        old="correct horse battery";new="new administrator password"
        other=self.app.test_client();headers={"X-MTG-Request":"1"}
        self.assertEqual(other.post("/api/login",json={"username":"admin","password":old},headers=headers).status_code,200)
        self.assertEqual(self.req("PUT","/api/account/password",{"current_password":old,"new_password":new}).status_code,200)
        self.assertTrue(self.req("GET","/api/session").get_json()["administrator"])
        self.assertFalse(other.get("/api/session").get_json()["authenticated"])
        auth=self.db.path.parent/"web_auth.json"
        config=json.loads(auth.read_text());self.assertNotIn(new,auth.read_text())
        app=create_app(self.db,config,auto_bracket=False,api=Mock())
        try:
            client=app.test_client()
            self.assertEqual(client.post("/api/login",json={"username":"admin","password":old},headers=headers).status_code,401)
            self.assertEqual(client.post("/api/login",json={"username":"admin","password":new},headers=headers).status_code,200)
            self.assertTrue(client.get("/api/session").get_json()["administrator"])
        finally:app.extensions["studio_preview"].shutdown()
    def test_public_desktop_audit(self):
        self.login()
        did=self.req("POST","/api/decks",{"name":"Desktop","public":True}).get_json()["id"]
        desktop=DB(self.db.path,audit_desktop=True)
        desktop.write("UPDATE decks SET name=? WHERE id=?",("Desktop renamed",did))
        desktop.add_many(did,[("g","Mazzo",1)])
        desktop.write("UPDATE entries SET qty=2 WHERE deck_id=?",(did,))
        desktop.write("DELETE FROM entries WHERE deck_id=?",(did,))
        history=self.req("GET",f"/api/decks/{did}/history").get_json()["history"]
        self.assertEqual(len(history),5)
        self.assertEqual(history[0]["actor"],"Desktop (proprietario)")
        self.assertIn("2 → 0",history[0]["description"])
        desktop.add_many(did,[("g","Mazzo",1)])
        desktop.write("DELETE FROM decks WHERE id=?",(did,))
        self.assertEqual(self.db.rows("SELECT * FROM web_deck_history"),[])
    def test_guest_accounts_and_preferences(self):
        private=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Private","Commander"))
        self.assertEqual(self.client.get("/api/decks").get_json()["decks"],[])
        self.assertEqual(self.client.get(f"/api/decks/{private}").status_code,404)
        online_card=legal("online","Online Card","Creature","G")
        self.api.search.return_value=([online_card],"https://api.scryfall.com/cards/search?page=2")
        catalog=self.client.get("/api/collection").get_json()
        self.assertTrue(catalog["guest"]);self.assertEqual([x["card"]["id"] for x in catalog["cards"]],["online"])
        self.assertEqual(catalog["source"],"Scryfall online");self.assertEqual(catalog["next"],1)
        self.assertEqual(catalog["stats"],[None,None,0])
        self.assertIsNone(self.client.get("/api/decks").get_json()["catalog"])
        self.assertTrue(all(c["owned"] is None for c in catalog["cards"]))
        self.assertEqual(self.req("POST","/api/collection",{"card_id":"g","quantity":1}).status_code,403)
        common=self.req("POST","/api/decks",{"name":"Guest"}).get_json()["id"]
        self.assertTrue(self.client.get(f"/api/decks/{common}").get_json()["editable"])
        other=self.app.test_client()
        self.assertEqual(other.get(f"/api/decks/{common}").status_code,200)
        self.assertTrue(other.get(f"/api/decks/{common}").get_json()["editable"])
        self.assertEqual(other.delete(f"/api/decks/{common}",headers={"X-MTG-Request":"1"},json={}).status_code,403)
        self.assertEqual(self.req("POST","/api/register",{"username":"alice","password":"long password 123"}).status_code,201)
        self.assertEqual(self.client.get(f"/api/decks/{private}").status_code,404)
        own=self.req("POST","/api/decks",{"name":"Alice"}).get_json()["id"]
        self.assertEqual(self.req("POST","/api/collection",{"card_id":"g","quantity":3}).status_code,200)
        self.assertEqual(self.req("PUT","/api/preferences",{"section":"collection","view":"Griglia"}).status_code,200)
        self.req("POST","/api/logout",{});self.login()
        self.assertEqual(self.client.get(f"/api/decks/{own}").status_code,404)
        self.assertFalse(self.client.get("/api/collection").get_json()["cards"])
        self.assertIsNone(self.client.get("/api/preferences",params={"section":"collection"}).get_json()["view"])
        self.assertEqual(self.client.get(f"/api/decks/{private}").status_code,200)
        self.req("POST","/api/logout",{})
        self.assertEqual(self.req("POST","/api/login",{"username":"Alice","password":"long password 123"}).status_code,200)
        self.assertEqual(self.client.get("/api/preferences",params={"section":"collection"}).get_json()["view"],"Griglia")
        self.assertEqual(self.client.get("/api/collection").get_json()["cards"][0]["owned"],3)
    def test_compact_preferences_and_legacy_alias(self):
        self.login()
        for view,expected in (("Elenco","Elenco dettagliato"),("Elenco compatto","Elenco compatto")):
            result=self.req("PUT","/api/preferences",{"section":"collection","view":view})
            self.assertEqual(result.status_code,200)
            self.assertEqual(self.client.get("/api/preferences",params={"section":"collection"}).get_json()["view"],expected)
            result=self.req("PUT","/api/layout",dict(view=view,group="Tipo",sort="Nome",direction="Crescente"))
            self.assertEqual(result.status_code,200)
            self.assertEqual(self.client.get("/api/layout").get_json()["view"],expected)
    def test_guest_catalog_online_only(self):
        c=legal("remote","Remote Creature","Creature","R")
        self.api.search.return_value=([c],None)
        r=self.client.get("/api/search",params={"q":"t:creature","online":False,"owned":True})
        self.assertEqual(r.status_code,200,r.text);self.assertEqual([x["card"]["id"] for x in r.get_json()["cards"]],["remote"])
        self.assertIn("game:paper",self.api.search.call_args.args[0])
        self.api.search.side_effect=RuntimeError("Scryfall indisponibile")
        self.assertEqual(self.client.get("/api/collection").status_code,502)
        self.api.search.side_effect=None
        d=self.req("POST","/api/decks",{"name":"Guest import","format":"Casual"}).get_json()["id"]
        self.api.resolve.return_value=[c]
        r=self.req("POST",f"/api/decks/{d}/import",{"text":"1 Green\n1 Remote Creature","online":False,"commit":True})
        self.assertEqual(r.status_code,200,r.text);self.assertEqual([x["name"] for x in r.get_json()["recognized"]],["Remote Creature"])
        self.assertEqual(self.api.resolve.call_args.args[0],["Green","Remote Creature"])
    def test_desktop_account_link_documented_sql(self):
        from core.collection_data import CollectionStore,printing_metadata
        owned=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Legacy","Commander"))
        CollectionStore(self.db).add([(self.green,printing_metadata(self.green,2))])
        self.assertEqual(self.req("POST","/api/register",{"username":"filippo","password":"long password 123"}).status_code,201)
        added=self.req("POST","/api/decks",{"name":"Account deck"}).get_json()["id"]
        self.assertEqual(self.req("POST","/api/collection",{"card_id":"g","quantity":3}).status_code,200)
        # Execute the SQL exactly as documented, including the guard and merge.
        doc=(Path(__file__).resolve().parents[1]/"docs"/"DATABASE.txt").read_text()
        block=doc.split("4. COLLEGARE",1)[1].split("5. ALTERNATIVA",1)[0].split("PRAGMA foreign_keys = ON;",1)[1].split("COMMIT;",1)[0]
        with self.db.connect() as con:con.executescript("PRAGMA foreign_keys = ON;"+block+"COMMIT;")
        self.assertEqual(CollectionStore(self.db).counts()["g"],5)
        self.assertFalse(self.db.rows("SELECT * FROM web_deck_owner WHERE deck_id=?",(added,)))
        app=create_app(self.db,credential("correct horse battery"),auto_bracket=False,api=self.api)
        try:
            client=app.test_client()
            r=client.post("/api/login",headers={"X-MTG-Request":"1"},json={"username":"filippo","password":"long password 123"})
            self.assertTrue(r.get_json()["owner"])
            self.assertEqual({x["id"] for x in client.get("/api/decks").get_json()["decks"]},{owned,added})
            self.assertEqual(client.get("/api/collection").get_json()["cards"][0]["owned"],5)
        finally:app.extensions["studio_preview"].shutdown()
    def test_editor_filter_local(self):
        self.login()
        c=legal("monk","Red Monk","Creature — Monk","R",oracle="Flying",cmc=5)
        self.db.upsert([c]);did=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Local","Casual"))
        self.db.add_many(did,[("monk","Mazzo",1),("g","Mazzo",1)])
        r=self.client.get(f"/api/decks/{did}/filter",params={"q":"t:creature t:monk o:flying mv:5 c:R"})
        self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.get_json()["ids"],["monk"])
        self.assertFalse(self.api.called)
        self.assertEqual(self.client.get(f"/api/decks/{did}/filter",params={"q":"is:commander"}).status_code,400)
    def test_shared_db_search_and_legality(self):
        self.login();did=self.req("POST","/api/decks",{"name":"From web","format":"Commander"}).get_json()["id"]
        self.assertEqual(self.db.rows("SELECT name FROM decks WHERE id=?",(did,))[0]["name"],"From web")
        base="/api/decks/"+str(did)
        self.assertEqual(self.req("PUT",base+"/entries",{"card_id":"cmd","zone":"Comandante","quantity":1}).status_code,200)
        self.assertEqual(self.req("PUT",base+"/entries",{"card_id":"r","quantity":1}).status_code,400)
        self.assertEqual(self.req("PUT",base+"/entries",{"card_id":"g","quantity":1}).status_code,200)
        self.assertEqual(len(self.db.deck_entries(did)),2)
        self.assertEqual(self.client.get(base).get_json()["groups"]["Mazzo"][0]["label"],"Creature")
        self.assertEqual(self.req("PUT",base+"/entries",{"card_id":"g","quantity":0}).status_code,200)
        res=self.client.get("/api/search",params={"deck_id":did,"online":False,"q":"t:creature"}).get_json()
        self.assertEqual([x["card"]["id"] for x in res["cards"]],["g"])
    def test_search_existing_and_suggestions_preserve_copy_limits(self):
        self.login()
        did=self.req("POST","/api/decks",{"name":"Search existing","format":"Commander"}).get_json()["id"]
        self.db.add_many(did,[("cmd","Comandante",1),("g","Mazzo",1)])
        query={"deck_id":did,"q":"Green","online":False}
        self.assertEqual(self.client.get("/api/search",params=query).get_json()["cards"],[])
        result=self.client.get("/api/search",params={**query,"include_existing":True}).get_json()
        self.assertEqual([x["card"]["id"] for x in result["cards"]],["g"])
        suggest=self.client.get("/api/search",params={**query,"include_existing":True,"suggest":True}).get_json()
        self.assertEqual([x["card"]["id"] for x in suggest["cards"]],["g"])
        self.assertIsNone(suggest["next"])
        self.assertEqual(self.req("PUT",f"/api/decks/{did}/entries",{"card_id":"g","zone":"Mazzo","quantity":2}).status_code,400)
        self.api.search.return_value=([self.green],None)
        self.assertEqual([x["card"]["id"] for x in self.client.get("/api/search",params={**query,"online":True,"include_existing":True}).get_json()["cards"]],["g"])

    def test_collection_and_import(self):
        self.login()
        self.assertEqual(self.req("POST","/api/collection",{"card_id":"g","quantity":2}).status_code,200)
        self.assertEqual(self.client.get("/api/collection").get_json()["cards"][0]["owned"],2)
        d=self.req("POST","/api/decks",{"name":"Import","format":"Commander"}).get_json()["id"]
        path=f"/api/decks/{d}/import";data={"text":"Commander\n1 Leader\nMain\n1 Green","online":False}
        self.assertEqual(len(self.req("POST",path,data).get_json()["recognized"]),2)
        self.assertEqual(self.db.deck_entries(d),[])
        self.assertEqual(self.req("POST",path,{**data,"commit":True}).status_code,200)
        self.assertEqual(len(self.db.deck_entries(d)),2)
    def test_practice_turn(self):
        self.login();d=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Test","Commander"))
        self.db.add_many(d,[("cmd","Comandante",1),("g","Mazzo",15)])
        game=self.req("POST",f"/api/decks/{d}/practice",{}).get_json()
        self.assertEqual(game["turn"],0);self.assertEqual(len(game["zones"]["Mano"]),7)
        game=self.req("POST","/api/practice/action",{"action":"keep"}).get_json()
        self.assertEqual(game["turn"],1);self.assertEqual(len(game["zones"]["Mano"]),8)
        uid=game["zones"]["Mano"][0]["uid"]
        self.req("POST","/api/practice/action",{"action":"play","uid":uid})
        self.req("POST","/api/practice/action",{"action":"tap","uid":uid})
        game=self.req("POST","/api/practice/action",{"action":"turn"}).get_json()
        self.assertEqual(game["turn"],2);self.assertFalse(game["zones"]["Campo"][0]["tapped"])
    def test_practice_visibility_settings_shared(self):
        from practice.options import load_display
        self.login();d=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Test","Commander"))
        self.db.add_many(d,[("cmd","Comandante",1),("g","Mazzo",20)])
        game=self.req("POST",f"/api/decks/{d}/practice",{}).get_json()
        self.assertFalse(game["options"]["show_mana"]);self.assertFalse(game["options"]["show_actions"])
        def opt(prefs):
            response=self.req("POST","/api/practice/action",{"action":"options","options":prefs})
            self.assertEqual(response.status_code,200,response.get_data(as_text=True));return response.get_json()["options"]
        self.assertTrue(opt({"show_mana":True})["show_mana"])
        self.assertEqual(load_display(self.db),{"show_mana":True,"show_actions":False,"show_card_names":True,"ctrl_persistent":False})
        options=opt({"show_actions":True,"auto_draw":False})
        self.assertTrue(options["show_mana"]);self.assertTrue(options["show_actions"])
        self.assertFalse(options["auto_draw"])
        reopened=self.req("POST",f"/api/decks/{d}/practice",{}).get_json()["options"]
        self.assertEqual(reopened,options)
        opt({"show_mana":False,"show_actions":False})
        self.assertFalse(load_display(self.db)["show_mana"]);self.assertFalse(load_display(self.db)["show_actions"])
    def test_practice_new_actions(self):
        self.login();d=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Test","Commander"))
        self.db.add_many(d,[("cmd","Comandante",1),("g","Mazzo",20)])
        self.req("POST",f"/api/decks/{d}/practice",{})
        def act(action,**extra):
            r=self.req("POST","/api/practice/action",{"action":action,**extra})
            self.assertEqual(r.status_code,200,r.get_data(as_text=True));return r.get_json()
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
        game=self.req("POST",f"/api/decks/{d}/practice",{}).get_json()
        uid=game["zones"]["Comando"][0]["uid"]
        def act(action,**extra):
            r=self.req("POST","/api/practice/action",{"action":action,**extra})
            self.assertEqual(r.status_code,200,r.get_data(as_text=True));return r.get_json()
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
        self.assertEqual(r.status_code,200,r.get_data(as_text=True));self.assertEqual(r.get_json()["common"],3)
        response=self.client.get("/api/typical/commanders",params={"q":"Leader","online":False})
        self.assertEqual(response.status_code,200,response.get_data(as_text=True))
        self.assertEqual(response.get_json()["cards"][0]["id"],"cmd")
        with patch("services.commander_data.EDHREC.get",return_value={"deck":{"commander":["Leader"],"commander_v2":[["Leader",1]],"cards":{"Creature":[["Green",99]]}}}):
            game=self.req("POST","/api/practice/typical",{"commanders":["cmd"]})
            self.assertEqual(game.status_code,200,game.text);self.assertEqual(game.get_json()["library"],92)
            r=self.client.get("/api/typical",params={"commanders":"cmd"})
            self.assertEqual(r.status_code,200,r.get_data(as_text=True));self.assertEqual(sum(x["quantity"] for x in r.get_json()["entries"]),100)
            view={"view":"Griglia dettagliata","group":"Tipo","sort":"Prezzo","direction":"Decrescente"}
            self.assertEqual(self.req("PUT","/api/typical/layout",view).status_code,200)
            self.assertEqual(self.req("PUT","/api/typical/layout",{**view,"columns":["Nome","Cardmarket €"]}).status_code,200)
            result=self.client.get("/api/typical",params={"commanders":"cmd"}).get_json()
            self.assertEqual(result["columns"],["Nome","Cardmarket €"]);self.assertEqual(self.client.get("/api/layout").get_json()["view"],"Elenco dettagliato")
            self.assertEqual(result["layout"],view);self.assertEqual(sum(g["quantity"] for g in result["groups"]),100)
            saved=self.req("POST","/api/typical/save",{"name":"Average copy","entries":[{"card_id":e["card"]["id"],"zone":e["zone"],"quantity":e["quantity"]} for e in result["entries"]]})
            self.assertEqual(saved.status_code,200,saved.text)
            self.assertEqual(sum(q for c,z,q in self.db.deck_entries(saved.get_json()["id"])),100)
            r=self.req("POST","/api/compare",{"source_deck":a,"target_commanders":["cmd"]})
            self.assertEqual(r.status_code,200,r.get_data(as_text=True));self.assertEqual(r.get_json()["total_b"],100);self.assertEqual(r.get_json()["common"],3)
            r=self.req("POST","/api/compare",{"source_commanders":["cmd"],"target_deck":a})
            self.assertEqual(r.status_code,200,r.get_data(as_text=True));self.assertEqual(r.get_json()["total_a"],100)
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
        self.assertEqual(r.status_code,200,r.get_data(as_text=True));data=r.get_json()
        self.assertEqual(data["stats_a"]["lands"],35);self.assertEqual(data["stats_b"]["lands"],39)
        self.assertAlmostEqual(data["stats_a"]["avg"],2.5)
        self.assertTrue(any(g["label"]=="Curva di mana (non terre)" for g in data["statistics"]))
        r=self.client.get("/api/typical/similar",params={"commanders":"land-leader","online":False})
        self.assertEqual(r.status_code,200,r.get_data(as_text=True))
        self.assertEqual(r.get_json()["rows"][0]["card"]["id"],"similar-leader")
        self.assertEqual(r.get_json()["rows"][0]["score"],100)
    def test_pwa_source_headers_and_rollback(self):
        # A source-only fixture: no Angular build needed for HTTP contracts.
        with tempfile.TemporaryDirectory() as td:
            assets=Path(td)
            (assets/"index.html").write_text("<app-root></app-root>",encoding="utf-8")
            (assets/"manifest.webmanifest").write_text("{}",encoding="utf-8")
            (assets/"studio-worker.js").write_text("// worker",encoding="utf-8")
            (assets/"main-ABCD1234.js").write_text("// immutable",encoding="utf-8")
            with patch("webapp.server.ASSETS",assets):
                for route in ("/","/dashboard","/decks/mine","/decks/123/editor","/life-counter","/offline-life","/login"):
                    with self.client.get(route) as r:
                        self.assertEqual(r.status_code,200)
                        self.assertEqual(r.headers["Cache-Control"],"no-store")
                for route,mime in (("/manifest.webmanifest","application/manifest+json"),("/studio-worker.js","application/javascript")):
                    with self.client.get(route) as r:
                        self.assertEqual(r.status_code,200)
                        self.assertEqual(r.mimetype,mime)
                        self.assertEqual(r.headers["Cache-Control"],"no-store")
                with self.client.get("/main-ABCD1234.js") as r:
                    self.assertIn("immutable",r.headers["Cache-Control"])
                (assets/"private.sqlite").write_text("private",encoding="utf-8")
                with self.client.get("/life-offline-assets.json") as r:
                    self.assertEqual(r.status_code,200)
                    self.assertEqual(r.headers["Cache-Control"],"no-store")
                    manifest=r.get_json()
                    self.assertEqual(manifest["assets"],["/main-ABCD1234.js"])
                with self.client.get("/offline-life") as r:
                    self.assertEqual(r.headers["X-MTG-Offline-Shell"],manifest["shell"])
                (assets/"studio-worker.js").unlink()
                with self.client.get("/studio-worker.js") as r:
                    self.assertEqual(r.status_code,404)
                    self.assertEqual(r.headers["Cache-Control"],"no-store")
                with self.client.get("/decks/mine") as r:
                    self.assertEqual(r.status_code,200)
                    self.assertEqual(r.headers["Cache-Control"],"no-store")

    def test_static_and_security_headers(self):
        r=self.client.get("/")
        self.assertEqual(r.status_code,200);self.assertIn("Content-Security-Policy",r.headers)
        self.assertIn("app-root",r.get_data(as_text=True));r.close()
        self.assertEqual(self.client.get("/../web_auth.json").status_code,404)
        self.assertEqual(self.client.get("/api/no-such-route").status_code,404)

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
            self.assertEqual(result.status_code,200,result.get_data(as_text=True))
            payload=result.get_json();self.assertEqual(payload["views"],expected)
            self.assertEqual([x["name"] for x in payload["suggestions"]],["Extra"])
            self.assertEqual([(x["name"],x["in_deck"]) for x in payload["comparison"]],[("Extra",0),("Green",1)])

    def test_flask_practice_zone_and_scope(self):
        from flask import Flask
        self.assertIsInstance(self.app,Flask)
        self.login();d=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Test","Commander"))
        self.db.add_many(d,[("cmd","Comandante",1),("g","Mazzo",20)])
        scoped=self.client.get(f"/api/decks/{d}/statistics",params={"scope":"Comandante"}).get_json()
        self.assertEqual(scoped["metrics"]["total"],1)
        self.req("POST",f"/api/decks/{d}/practice",{})
        self.assertEqual(self.client.get("/api/practice/zone",params={"zone":"Biblioteca"}).status_code,400)
        self.req("POST","/api/practice/action",{"action":"keep"})
        zone=self.client.get("/api/practice/zone",params={"zone":"Biblioteca"}).get_json()
        self.assertEqual(len(zone),12)
        hand=self.req("POST","/api/practice/action",{"action":"draw"}).get_json()["zones"]["Mano"]
        uid=hand[0]["uid"]
        self.assertEqual(self.req("POST","/api/practice/action",{"action":"move","uid":uid,"target":"Biblioteca","bottom":True}).status_code,200)
        self.assertEqual(self.client.get("/api/practice/zone",params={"zone":"Biblioteca"}).get_json()[-1]["uid"],uid)
        self.assertEqual(self.req("PUT","/api/edhrec/columns",{"mode":"suggestions","columns":["Nome","Cardmarket €"]}).get_json(),["Nome","Cardmarket €"])
        self.assertEqual(self.req("PUT","/api/edhrec/columns",{"mode":"suggestions","columns":["Invalid"]}).status_code,400)
