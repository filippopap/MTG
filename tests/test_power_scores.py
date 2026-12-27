import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from core.catalog import DB
from tests.test_collection import legal
from services.power_scores import PowerScores,consistency,fingerprint,parse_scrycheck,parse_otterly,edhpower_url
from services.edhpower_browser import payload_match,validate_response
from services.rule0 import render_rule0
from services.deck_power import evaluate,deck_payload
from services.deck_power import parse_combos,combo_display
class ScoresTest(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.db=DB(Path(self.t.name)/"studio.sqlite3")
        self.cmd=legal("cmd","Leader","Legendary Creature","G");self.land=legal("f","Forest","Basic Land — Forest","G");self.a=legal("a","Rock","Artifact","");self.a["oracle"]="{T}: Add {G}.";self.a["cmc"]=1
        self.db.upsert([self.cmd,self.land,self.a]);self.did=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Test","Commander"));self.db.add_many(self.did,[("cmd","Comandante",1),("f","Mazzo",98),("a","Mazzo",1)]);self.e=self.db.deck_entries(self.did);self.s=PowerScores(self.db)
    def tearDown(self):self.t.cleanup()
    def test_scoped_persistence(self):
        import json
        self.db.write("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",("deck_power:"+str(self.did),json.dumps({"fingerprint":fingerprint(self.e),"results":{"edhpower":{"value":7},"salt":{"value":8}}})))
        self.assertEqual(self.s.load(self.did,self.e),{})
        with patch("services.power_scores.calculate_edhpower",return_value={"value":5.5}):
            self.s.calculate(self.did,self.e,"edhpower")
        self.assertEqual(self.s.load(self.did,self.e)["edhpower"]["value"],5.5)
        self.db.add_many(self.did,[("f","Mazzo",1)])
        self.assertEqual(self.s.load(self.did,self.db.deck_entries(self.did)),{})
        with self.assertRaises(ValueError):self.s.save(self.did,self.e,"edhpower",{"value":7})
        with self.assertRaises(ValueError):self.s.calculate(self.did,self.e,"salt")
    def test_edh_request_matches(self):
        expected=deck_payload(self.e)
        self.assertTrue(payload_match(expected,expected))
        wrong={"main":[],"commanders":expected["commanders"]+expected["main"]}
        self.assertFalse(payload_match(wrong,expected))
        self.assertTrue(validate_response({"data":[{"name":"Leader"},{"name":"Forest"},{"name":"Rock"}]},expected))
        self.assertFalse(validate_response({"data":[{"name":"Leader"},{"name":"Forest"}]},expected))
    def test_scrycheck(self):
        raw={"success":True,"data":{"powerLevel":{"level":6.2,"interval":{"low":6,"high":6.5}},"bracket":{"number":3},"winSpeed":{"typical":8},"deckUrl":"https://scrycheck.com/deck/example","scoringVersion":"v1","totalCardCount":99,"commanders":["Leader"]}}
        with patch.dict(os.environ,{"SCRYCHECK_API_KEY":"test"}),patch("services.power_scores.request_json",return_value=raw) as request:
            self.assertEqual(self.s.calculate(self.did,self.e,"scrycheck")["value"],6.2)
            payload=request.call_args.args[1]
            self.assertEqual(payload["commanders"],["Leader"]);self.assertNotIn("Leader",payload["deckList"]);self.assertNotIn("url",payload)
        raw["data"]["incomplete"]=True
        with self.assertRaises(ValueError):parse_scrycheck(raw)
    def test_otterly(self):
        raw={"success":True,"power_level":{"rating":10.5,"powerBracket":4,"turnClock":"Turn 4-6","categories":{"fastMana":{"pts":12,"max":15}}}}
        with patch.dict(os.environ,{"OTTERLY_API_KEY":"test"}),patch("services.power_scores.request_json",return_value=raw) as request:
            r=self.s.calculate(self.did,self.e,"otterly")
            self.assertEqual((r["value"],r["scale"]),(10.5,10.9))
            self.assertEqual(request.call_args.args[1],{"action":"power_level","main":"98 Forest\n1 Rock","commanders":"Leader"})
            self.assertEqual(request.call_args.args[3],"x-api-key")
        with self.assertRaises(ValueError):parse_otterly({"success":True,"power_level":{"rating":11}})
    def test_rule0_png(self):
        from PIL import Image
        from io import BytesIO
        raw=render_rule0("Test deck",self.e,evaluate(self.e,"Commander"),self.s.output(self.did,self.e))
        img=Image.open(BytesIO(raw));self.assertEqual(img.format,"PNG");self.assertEqual(img.width,1200);self.assertGreater(img.height,900);img.verify()
    def test_probability(self):
        c=consistency(self.e);self.assertEqual(c["opening_lands"],0);self.assertEqual(c["ramp"],1);self.assertIsNotNone(c["value"]);self.assertIn("edhpowerlevel.com/?d=",edhpower_url(self.e))
    def test_combo_display(self):
        raw={"included":[{"id":"abc","uses":[{"card":{"name":"Rock"},"quantity":1,"zoneLocations":["B"],"battlefieldCardState":"Untapped"}],"description":"1. Tap it.\n2. Repeat.","easyPrerequisites":"Rock is untapped.","produces":[{"feature":{"name":"Mana"}}]}]}
        result=combo_display(parse_combos(raw),self.e)[0]
        self.assertEqual(result["uses"][0]["card_id"],"a");self.assertEqual(result["uses"][0]["zone_labels"],["Campo di battaglia"]);self.assertEqual(result["steps"],["Tap it.","Repeat."]);self.assertEqual(result["prerequisite_lines"],["Rock is untapped."])
