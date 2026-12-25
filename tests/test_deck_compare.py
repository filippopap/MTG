import tempfile,time,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from services.deck_compare import *
from core.catalog import DB
from services.commander_data import EDHREC
from tests.test_collection import legal

CMD=legal("cmd","Leader","Legendary Creature — Elf","G")
LAND=legal("land","Forest","Basic Land — Forest","G")
SPELL=legal("a","Alpha","Creature","G")
OTHER=legal("b","Beta","Instant","G")
LIST={"deck":["1 Leader","39 Forest","60 Alpha"]}
class CompareTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.db=DB(Path(self.temp.name)/"db.sqlite");self.db.upsert([CMD,LAND,SPELL,OTHER])
        self.ed=EDHREC(Path(self.temp.name)/"edhrec");self.ed.get=Mock(return_value=LIST);self.api=Mock()
    def tearDown(self):self.temp.cleanup()
    def test_explicit_deck_parse_and_cache(self):
        d=load_typical(self.ed,self.db,self.api,[CMD])
        self.assertEqual(sum(q for c,z,q in d["entries"]),100)
        self.assertEqual([(c["name"],z,q) for c,z,q in d["entries"]],[("Leader","Comandante",1),("Forest","Mazzo",39),("Alpha","Mazzo",60)])
        self.assertEqual(load_typical(self.ed,self.db,self.api,[CMD])["source"],"EDHREC · cache locale")
        self.ed.get.assert_called_once_with(BASE+"/pages/average-decks/leader.json")
        self.api.resolve_identifiers.assert_not_called()
    def test_grouped_and_main_only(self):
        self.assertEqual(parse_average({"decklist":{"commander":["1 Leader"],"lands":[{"name":"Forest","count":99}]}},[CMD]),[("Forest",99)])
        self.assertEqual(parse_average({"deck":["99 Forest"]},[CMD]),[("Forest",99)])
        with self.assertRaises(ValueError):parse_average({"container":{"json_dict":{"cardlists":[{"cardviews":[{"name":"Forest","num_decks":99}]}]}}},[CMD])
        with self.assertRaises(ValueError):parse_average({"deck":["1 Leader","98 Forest"]},[CMD])
    def test_current_edhrec_schema(self):
        raw={"deck":{"commander":["Leader"],"commander_v2":[["Leader",1]],"cards":{"Land":[["Forest",39]],"Creature":[["Alpha",59]],"Instant":[["Beta",1]]}}}
        self.ed.get.return_value=raw
        d=load_typical(self.ed,self.db,self.api,[CMD])
        self.assertEqual(d["total"],100)
        self.assertEqual(d["warning"],"")
        self.assertEqual(d["url"],"https://edhrec.com/commanders/leader/average-deck")
        self.assertEqual(parse_average(raw,[CMD]),[("Forest",39),("Alpha",59),("Beta",1)])
        self.assertEqual(compare_decks(d["entries"],d["entries"])["total_b"],100)
    def test_current_schema_two_commanders(self):
        second={**CMD,"id":"partner","name":"Partner"}
        raw={"deck":{"commander":["Leader","Partner"],"commander_v2":[["Leader",1],["Partner",1]],"cards":{"Land":[["Forest",38]],"Artifact":[["Alpha",60]]}}}
        self.assertEqual(parse_average(raw,[CMD,second]),[("Forest",38),("Alpha",60)])
        with self.assertRaises(ValueError):parse_average(raw,[CMD])
    def test_explicit_partial_current_schema(self):
        self.ed.get.return_value={"deck":{"commander":["Leader"],"cards":{"Land":[["Forest",39]],"Artifact":[["Alpha",59]]}}}
        d=load_typical(self.ed,self.db,self.api,[CMD])
        self.assertEqual(d["total"],99)
        self.assertIn("99",d["warning"])
        self.assertEqual(sum(q for c,z,q in d["entries"]),99)
    def test_commander_identity_icons(self):
        from desktop.compare_ui import identity_cost
        self.assertEqual(identity_cost({"colors":"GRW"}),"{W}{R}{G}")
        self.assertEqual(identity_cost({"colors":""}),"{C}")
    def test_unresolved_kept_and_stale(self):
        self.ed.get.return_value={"deck":["1 Leader","99 Unknown"]}
        self.api.resolve_identifiers.return_value=[]
        result=load_typical(self.ed,self.db,self.api,[CMD])
        self.assertEqual(result["unresolved"],["Unknown"]);self.assertEqual(result["entries"][1][2],99)
        self.ed.get.side_effect=RuntimeError("offline")
        self.assertEqual(load_typical(self.ed,self.db,self.api,[CMD],force=True)["source"],"EDHREC · cache precedente")
    def test_compare_quantities_scope_and_oracle(self):
        a=[(CMD,"Comandante",1),(LAND,"Mazzo",35),(SPELL,"Mazzo",1),(OTHER,"Sideboard",2)]
        b=[(CMD,"Comandante",1),({**LAND,"printing_id":"variant"},"Mazzo",39),(OTHER,"Mazzo",1)]
        r=compare_decks(a,b);self.assertEqual((r["total_a"],r["total_b"],r["common"],r["only_a"],r["only_b"]),(37,41,36,1,5))
        self.assertEqual([x for x in r["rows"] if x["card"]["id"]=="land"][0]["delta"],4)
        self.assertEqual(compare_decks(a,b,"Tutte le zone")["common"],37)
        self.assertEqual(compare_decks(a,b,"Sideboard")["total_a"],2)
        self.assertIsNone(compare_decks([],[])["similarity"])
        placeholder={"name":"Forest","id":"unresolved:forest","unresolved":True}
        self.assertEqual(compare_decks([(LAND,"Mazzo",5)],[(placeholder,"Mazzo",4)])["common"],4)
    def test_save_typical_snapshot(self):
        d=load_typical(self.ed,self.db,self.api,[CMD])
        did=save_typical(self.db,"Saved average",d["entries"])
        self.assertEqual(sum(q for c,z,q in self.db.deck_entries(did)),100)
        self.assertEqual(self.db.rows("SELECT format FROM decks WHERE id=?",(did,))[0]["format"],"Commander")
        with self.assertRaises(ValueError):save_typical(self.db,"Bad",[(dict(name="Missing",id="missing",unresolved=True),"Mazzo",1)])
        self.assertEqual(len(self.db.rows("SELECT * FROM decks")),1)
    def test_local_commander_search(self):
        self.assertEqual(commander_search(self.db,self.api,"lead",False),[CMD])
        self.api.search.assert_not_called()
