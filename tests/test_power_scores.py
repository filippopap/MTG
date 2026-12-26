import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from core.catalog import DB
from tests.test_collection import legal
from services.power_scores import PowerScores,consistency,fingerprint,parse_salt,parse_scrycheck,salt_id,edhpower_url
from services.deck_power import parse_combos,combo_display
class ScoresTest(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.db=DB(Path(self.t.name)/"studio.sqlite3")
        self.cmd=legal("cmd","Leader","Legendary Creature","G");self.land=legal("f","Forest","Basic Land — Forest","G");self.a=legal("a","Rock","Artifact","");self.a["oracle"]="{T}: Add {G}.";self.a["cmc"]=1
        self.db.upsert([self.cmd,self.land,self.a]);self.did=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Test","Commander"));self.db.add_many(self.did,[("cmd","Comandante",1),("f","Mazzo",98),("a","Mazzo",1)]);self.e=self.db.deck_entries(self.did);self.s=PowerScores(self.db)
    def tearDown(self):self.t.cleanup()
    def test_scoped_persistence(self):
        self.s.manual(self.did,self.e,"salt",7.2,"https://www.commandersalt.com/details/deck/"+"a"*32,salt=84.2)
        self.s.manual(self.did,self.e,"edhpower",5.5)
        self.assertEqual(self.s.load(self.did,self.e)["salt"]["value"],7.2)
        self.assertEqual(self.s.load(self.did,self.e)["edhpower"]["value"],5.5)
        self.db.add_many(self.did,[("f","Mazzo",1)])
        self.assertEqual(self.s.load(self.did,self.db.deck_entries(self.did)),{})
        with self.assertRaises(ValueError):self.s.manual(self.did,self.e,"salt",8)
        with self.assertRaises(ValueError):self.s.manual(self.did,self.e,"salt",float("nan"))
    def test_salt_exact_match(self):
        ident="a"*32
        raw={"cards":{"x":{"name":"Leader","isCommander":True,"count":1},"y":{"name":"Forest","count":98},"z":{"name":"Rock","count":1}},"details":{"powerLevel":{"ratings":{"overall":7.3}},"brackets":{"displayBracket":3}}}
        with patch("services.power_scores.request_json",return_value=raw):
            result=self.s.from_salt(self.did,self.e,"https://www.commandersalt.com/details/deck/"+ident)
        self.assertEqual(result["value"],7.3)
        raw["cards"]["y"]["count"]=97
        with self.assertRaises(ValueError):parse_salt(raw,self.e,ident)
        with self.assertRaises(ValueError):salt_id("https://example.com/details/deck/"+ident)
    def test_scrycheck(self):
        raw={"success":True,"data":{"powerLevel":{"level":6.2,"interval":{"low":6,"high":6.5}},"bracket":{"number":3},"winSpeed":{"typical":8},"deckUrl":"https://scrycheck.com/deck/example","scoringVersion":"v1"}}
        with patch.dict(os.environ,{"SCRYCHECK_API_KEY":"test"}),patch("services.power_scores.request_json",return_value=raw) as request:
            self.assertEqual(self.s.from_scrycheck(self.did,self.e)["value"],6.2)
            payload=request.call_args.args[1]
            self.assertEqual(payload["commanders"],["Leader"]);self.assertNotIn("Leader",payload["deckList"])
    def test_probability(self):
        c=consistency(self.e);self.assertEqual(c["opening_lands"],0);self.assertEqual(c["ramp"],1);self.assertIsNotNone(c["value"]);self.assertIn("edhpowerlevel.com/?d=",edhpower_url(self.e))
    def test_combo_display(self):
        raw={"included":[{"id":"abc","uses":[{"card":{"name":"Rock"},"quantity":1,"zoneLocations":["B"],"battlefieldCardState":"Untapped"}],"description":"1. Tap it.\n2. Repeat.","easyPrerequisites":"Rock is untapped.","produces":[{"feature":{"name":"Mana"}}]}]}
        result=combo_display(parse_combos(raw),self.e)[0]
        self.assertEqual(result["uses"][0]["card_id"],"a");self.assertEqual(result["uses"][0]["zone_labels"],["Campo di battaglia"]);self.assertEqual(result["steps"],["Tap it.","Repeat."]);self.assertEqual(result["prerequisite_lines"],["Rock is untapped."])
