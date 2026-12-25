import tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from practice.rehearsal import Rehearsal,COMMAND,FIELD,GRAVE,CREATURE_LANE
from core.catalog import compact, DB
from shared.card_preview import PreviewService
from practice.metadata import hydrate_loyalty,resolve_token_art,apply_token_art,printed_loyalty
from tests.test_rehearsal import FOREST
from desktop.visual_table import counter_overhead,lane_layout

PW=compact({"id":"pw-print","oracle_id":"pw","name":"Walker","type_line":"Legendary Planeswalker — Test","loyalty":"4"})
SOLDIER=compact({"id":"soldier-print","oracle_id":"soldier","name":"Soldier","type_line":"Token Creature — Soldier","power":"1","toughness":"1","colors":["W"],"oracle_text":"Vigilance","image_uris":{"png":"https://cards.scryfall.io/png/test.png"}})
SPEC=dict(name="Soldato",type="Token Creature — Soldier",pt="1/1",colors="W",oracle="Vigilance")

class PracticeUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.api=Mock();self.service=PreviewService(Path(self.temp.name),self.api)
    def tearDown(self):
        self.service.pool.shutdown();self.service.art_pool.shutdown();self.temp.cleanup()
    def test_loyalty_and_counter_rows(self):
        g=Rehearsal([(PW,"Comandante",1),(FOREST,"Mazzo",20)])
        p=g.zones[COMMAND][0];self.assertEqual(p.counters,{})
        g.keep();g.play(p.uid);self.assertEqual(p.counters,{"Loyalty":4})
        g.counter(p.uid,"fedeltà",-1);g.counter(p.uid,"+1/+1",2);g.counter(p.uid,"Stun",1)
        self.assertEqual(p.counters,{"Loyalty":3,"+1/+1":2,"Stun":1})
        self.assertGreater(counter_overhead([p]),60)
        self.assertEqual(lane_layout([p],170,with_counters=True)[0][0][2:],lane_layout([p],170)[0][0][2:])
        g.place_field([p.uid],CREATURE_LANE);self.assertEqual(p.counters["Loyalty"],3)
        g.counter(p.uid,"STUN",-5);self.assertNotIn("Stun",p.counters)
        g.counter(p.uid,"Loyalty",-10);self.assertEqual(p.counters["Loyalty"],0)
        g.move(p.uid,GRAVE);self.assertEqual(p.counters,{})
        g.move(p.uid,FIELD);self.assertEqual(p.counters,{"Loyalty":4})
    def test_front_face_loyalty(self):
        c=compact({"id":"dfc","name":"Walker // Land","type_line":"Planeswalker — A // Land","card_faces":[{"name":"Walker","loyalty":"3"},{"name":"Land"}]})
        self.assertEqual(printed_loyalty(c),3)
        self.assertIsNone(printed_loyalty({**PW,"loyalty":"X"}))
    def test_old_catalog_hydration(self):
        db=DB(Path(self.temp.name)/"test.sqlite");old={k:v for k,v in PW.items() if k!="loyalty"};db.upsert([old])
        self.api.resolve_identifiers.return_value=[PW]
        entries,missing=hydrate_loyalty(db,self.api,[(old,"Mazzo",1)])
        self.assertEqual(printed_loyalty(entries[0][0]),4);self.assertEqual(missing,[])
        self.assertEqual(db.find("Walker")["loyalty"],"4")
        self.api.resolve_identifiers.assert_called_once_with([{"id":"pw-print"}])
    def test_token_fallback_and_cache(self):
        wrong={**SOLDIER,"pt":"2/2"}
        self.api.search.return_value=([wrong,SOLDIER],None)
        art=resolve_token_art(self.service,SPEC)
        self.assertEqual(art,SOLDIER)
        self.assertEqual(resolve_token_art(self.service,SPEC),SOLDIER)
        self.api.search.assert_called_once_with('t:token include:extras !"Soldier"')
        g=Rehearsal([(FOREST,"Mazzo",20)]);g.keep();p=g.token("Soldato","Token Creature","1/1")[0]
        g.counter(p.uid,"+1/+1",1);self.assertTrue(apply_token_art(p,art))
        self.assertEqual(p.card["images"],SOLDIER["images"]);self.assertEqual(p.name,"Soldato");self.assertEqual(p.counters,{"+1/+1":1})
    def test_mite_reminder_and_typographic_apostrophe(self):
        from practice.tokens import token_specs
        from practice.metadata import token_matches
        spec=token_specs({"oracle":"Create a 1/1 colorless Phyrexian Mite artifact creature token with toxic 1 and “This token can’t block.”"})[0]
        mite={**SOLDIER,"name":"Phyrexian Mite","type":"Token Artifact Creature — Phyrexian Mite","colors":"","oracle":"Toxic 1 (Players dealt combat damage by this creature also get a poison counter.)\nThis creature can't block."}
        self.assertTrue(token_matches(spec,mite))
        self.assertFalse(token_matches(spec,{**mite,"colors":"G"}))
        self.api.search.return_value=([mite],None)
        self.assertEqual(resolve_token_art(self.service,spec),mite)
    def test_linked_token_and_unavailable(self):
        source={"name":"Example","token_parts":[{"id":"soldier-print"}]}
        self.api.resolve_identifiers.return_value=[SOLDIER]
        self.assertEqual(resolve_token_art(self.service,SPEC,source),SOLDIER)
        self.api.search.assert_not_called()
        self.api.search.return_value=([SOLDIER],None)
        self.assertIsNone(resolve_token_art(self.service,{**SPEC,"colors":"B"}))
