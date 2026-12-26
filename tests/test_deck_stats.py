import unittest,tempfile
from unittest.mock import patch
from collections import Counter
from shared.deck_stats import deck_metrics,parse_edhrec,load_comparison
from services.commander_data import EDHREC
from core.collection_data import candidate_error,context_for
from core.catalog import parse_list
from tests.test_collection import legal

class StatsTests(unittest.TestCase):
    def test_stats_scope(self):
        cmd=legal("cmd","A","Legendary Creature","W")
        land=legal("l","L","Basic Land","W")
        creature=legal("c","C","Creature","W")
        creature.update(mana="{2}{W}{W/U}",cmc=4)
        cmd.update(cmc=3,mana="{W}")
        entries=[(cmd,"Comandante",1),(land,"Mazzo",3),(creature,"Mazzo",2),(creature,"Sideboard",1)]
        m=deck_metrics(entries,{"cmd":1,"l":2,"c":1})
        self.assertEqual((m["total"],m["lands"],m["covered"]),(6,3,4))
        self.assertEqual(m["curve"],Counter({3:1,4:2}))
        self.assertAlmostEqual(m["avg"],11/3)
        self.assertEqual(m["pips"]["W"],5)
        self.assertEqual(deck_metrics(entries,{},"Sideboard")["total"],1)
        self.assertEqual(deck_metrics([], {})["avg"],0)
    def test_edhrec_counts_and_lift(self):
        data={"container":{"json_dict":{"card":{"num_decks":200},"cardlists":[{"header":"Creatures","cardviews":[
            {"name":"A","num_decks":20,"potential_decks":100,"lift":2.4},
            {"name":"B","inclusion":12,"potential_decks":40,"synergy":0.15},
            {"name":"C","inclusion":10},
            {"name":"D","label":"15% of 20 decks"}]}]}}}
        rows,_,n=parse_edhrec(data)
        self.assertEqual(n,200)
        self.assertEqual(rows["a"]["pct"],20)
        self.assertEqual(rows["a"]["lift"],2.4)
        self.assertEqual(rows["b"]["pct"],30)
        self.assertEqual(rows["b"]["synergy"],15)
        self.assertIsNone(rows["c"]["pct"])
        self.assertEqual(rows["d"]["pct"],15)
        with tempfile.TemporaryDirectory() as d:
            ed=EDHREC(d)
            with patch.object(ed,"get",return_value=data):
                self.assertEqual(load_comparison(ed,[{"name":"A"}])[0],data)
            self.assertIn("cache",load_comparison(ed,[{"name":"A"}])[2])
    def test_companion(self):
        self.assertEqual(parse_list("Main\n1 A\nCompanion\n1 B\nSideboard\n1 C")[0],[(1,"A","Mazzo"),(1,"B","Companion"),(1,"C","Sideboard")])
        commander=legal("cmd","A","Legendary Creature","W")
        companion=legal("comp","B","Legendary Creature","W","Companion — Only even mana.")
        regular=legal("reg","C","Creature","W")
        ctx=context_for([(commander,"Comandante",1)],"Commander","Companion")
        self.assertFalse(candidate_error(companion,ctx))
        self.assertTrue(candidate_error(regular,ctx))
        self.assertTrue(candidate_error(companion,ctx,2))
        ctx=context_for([(commander,"Comandante",1),(companion,"Companion",1)],"Commander","Companion")
        self.assertTrue(candidate_error(companion,ctx))

    def test_edhrec_views_are_independent(self):
        from pathlib import Path
        from core.catalog import DB
        from shared.deck_stats import edhrec_views,save_edhrec_view
        with tempfile.TemporaryDirectory() as d:
            db=DB(Path(d)/"test.sqlite3")
            self.assertEqual(edhrec_views(db),{"comparison":"Elenco dettagliato","suggestions":"Elenco dettagliato"})
            save_edhrec_view(db,"comparison","Griglia")
            save_edhrec_view(db,"suggestions","Griglia dettagliata")
            self.assertEqual(edhrec_views(db),{"comparison":"Griglia","suggestions":"Griglia dettagliata"})
            with self.assertRaises(ValueError):save_edhrec_view(db,"comparison","Sconosciuta")
            with self.assertRaises(ValueError):save_edhrec_view(db,"wrong","Griglia")

    def test_edhrec_grid_metrics_and_comparison(self):
        from shared.deck_stats import comparison_rows,edhrec_caption
        c=legal("a","A","Creature","G")
        b=legal("b","B","Creature","G")
        rows,_,_=parse_edhrec({"container":{"json_dict":{"cardlists":[{"header":"Creatures","cardviews":[{"name":"A","label":"90%","lift":1.2}]}]}}})
        res=comparison_rows(rows,{"a":c},[(b,"Mazzo",1)])
        self.assertEqual([(k,r["pct"],q) for k,r,_,q in res],[("a",90,0),("b",None,1)])
        lines=edhrec_caption({**c,"_edhrec":{**rows["a"],"in_deck":0}},1,2,{"Inclusione %","Lift ×","Possedute"})
        self.assertEqual(lines,["Inclusione: 90.0%","Lift: 1.20×","Possedute: 2"])
