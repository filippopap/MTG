import unittest,tempfile
from pathlib import Path
from unittest.mock import Mock
from services.compare_analytics import statistics,statistic_groups,opening_land_probs,mana_sources
from services.deck_compare import compare_decks,SCOPES
from services.commander_similarity import mechanics,discover_similar,similar_names
from services.commander_data import EDHREC
from core.catalog import DB,compact
from tests.test_collection import legal

def c(i,name,kind,mv,colors="",oracle="",**extra):
    return {**legal(i,name,kind,colors,oracle),"cmc":mv,"card_colors":colors,**extra}

LAND={**c("f","Forest","Basic Land — Forest",0,"",mana="",price_eur="0.10",game_changer=False),"colors":"G"}
SPELL=c("a","Alpha","Artifact Creature — Elf",2,"GU","Draw a card. Create a token.",mana="{G/U}{U}",price_eur="2.00",game_changer=True)
BIG=c("b","Beta","Sorcery",8,"G","Destroy all creatures.",mana="{7}{G}",price_eur=None)
CMD=c("cmd","Leader","Legendary Creature — Elf",4,"G","Landfall — Whenever a land enters under your control, draw a card.",mana="{3}{G}")
UNKNOWN={"id":"unknown","name":"Unknown","unresolved":True}
class AnalyticsTests(unittest.TestCase):
    def test_quantity_weighted_mv_color_and_types(self):
        rows=[(LAND,"Mazzo",35),(SPELL,"Mazzo",3),(BIG,"Mazzo",1),(CMD,"Comandante",1)]
        x=statistics(rows,SCOPES["Main + Commander"],{"f":30,"a":2})
        self.assertEqual((x["total"],x["lands"],x["nonland"],x["distinct"],x["covered"]),(40,35,5,4,32))
        self.assertAlmostEqual(x["avg"],18/5);self.assertEqual(x["median"],2)
        self.assertEqual(x["curve"],{"2":3,"7+":1,"4":1})
        self.assertEqual(x["colors"],{"C":35,"G":5,"U":3})
        self.assertEqual(x["identity"]["G"],40)
        self.assertEqual(x["pips"],{"G":5,"U":6})
        self.assertEqual(x["types"]["Creature"],4);self.assertEqual(x["all_types"]["Artefatti"],3)
        self.assertEqual(x["game_changers"],3);self.assertEqual(x["priced"],38);self.assertEqual(x["price"],9.5)
        self.assertEqual(x["source_mana"],{"G":35})
        self.assertAlmostEqual(sum(x["opening"][k] for k in ("0","1","2","3","4+")),100)
        self.assertEqual(x["roles"]["Pescata"],4)
    def test_unknown_not_zero_and_scope(self):
        a=[(UNKNOWN,"Mazzo",1),(LAND,"Mazzo",2),(BIG,"Sideboard",1)]
        x=statistics(a,SCOPES["Main + Commander"],{})
        self.assertIsNone(x["avg"]);self.assertEqual(x["unresolved"],1);self.assertIsNone(x["opening"])
        r=compare_decks(a,[(BIG,"Mazzo",2)],owned={"f":1})
        self.assertEqual(r["stats_a"]["covered"],1)
        self.assertEqual(r["stats_b"]["avg"],8)
        row=next(row for g in r["statistics"] if g["label"]=="Mana value" for row in g["rows"] if row["label"]=="MVM (non terre)")
        self.assertIsNone(row["delta"])
        self.assertEqual(statistics(a,SCOPES["Sideboard"],{})["avg"],8)
    def test_source_data_and_inference(self):
        self.assertEqual(mana_sources({"type":"Artifact","oracle":"{T}: Add {G} or {U}."})[0],{"G","U"})
        self.assertEqual(mana_sources({"type":"Land","oracle":"{T}: Add one mana of any color."})[0],set("WUBRG"))
        self.assertEqual(mana_sources({"type":"Artifact","produced_mana":["C"]})[0],{"C"})
        self.assertEqual(compact({"id":"x","name":"X","produced_mana":["G"]})["produced_mana"],["G"])
    def test_opening_known(self):
        self.assertEqual(opening_land_probs([(LAND,"Mazzo",7)])["4+"],100)
        self.assertIsNone(opening_land_probs([(LAND,"Mazzo",6)]))
class SimilarTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.db=DB(Path(self.temp.name)/"db.sqlite")
        self.ed=EDHREC(Path(self.temp.name)/"edhrec");self.api=Mock()
        self.same=c("same","Other Land","Legendary Creature","3","G","Landfall — Whenever a land enters under your control, draw a card.")
        self.other=c("other","Spell","Legendary Creature","4","UR","Whenever you cast an instant or sorcery spell, copy that spell.")
        self.generic=c("generic","Generic","Legendary Creature",2,"G","When Generic enters, draw a card.")
        self.db.upsert([CMD,self.same,self.other,self.generic])
    def tearDown(self):self.temp.cleanup()
    def test_local_mechanics(self):
        r=discover_similar(self.db,self.api,self.ed,[CMD],False)
        self.assertEqual(r["rows"][0]["card"]["id"],"same");self.assertEqual(r["rows"][0]["score"],100)
        self.assertIn("Landfall / terre",r["rows"][0]["shared"])
        self.assertTrue(r["rows"][0]["same_identity"])
        self.assertNotIn("other",[x["card"]["id"] for x in r["rows"]])
        self.assertNotIn("ETB",mechanics(self.generic))
        self.api.search.assert_not_called()
    def test_explicit_top_level_similar(self):
        self.assertEqual(similar_names({"similar":["Leader",{"name":"Other"},"Leader"]}),["Leader","Other"])
    def test_edhrec_explicit_not_fake_score(self):
        self.ed.write("similar_leader.json",{"at":0,"names":["Spell"]})
        r=discover_similar(self.db,self.api,self.ed,[CMD],False)
        row=next(x for x in r["rows"] if x["card"]["id"]=="other")
        self.assertTrue(row["edhrec"]);self.assertIsNone(row["score"])
        self.assertEqual(similar_names({"container":{"json_dict":{"cardlists":[{"header":"Similar Commanders","cardviews":[{"name":"Spell"}]},{"header":"Top Cards","cardviews":[{"name":"Generic"}]}]}}}),["Spell"])
