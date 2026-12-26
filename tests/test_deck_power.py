import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from services.deck_power import land_back,evaluate,Spellbook,parse_combos,game_changer
from shared.deck_stats import deck_metrics
from tests.test_collection import legal

class DeckPowerTest(unittest.TestCase):
    def setUp(self):
        self.commander=legal("cmd","Leader","Legendary Creature — Elf","G")
        self.forest=legal("f","Forest","Basic Land — Forest","G")
        self.base=[(self.commander,"Comandante",1),(self.forest,"Mazzo",99)]
    def test_mdfc_land(self):
        c=legal("m","Spell // Land","Sorcery // Land","G");c.update(layout="modal_dfc")
        t={**c,"id":"t","layout":"transform"}
        old={**c,"id":"old","layout":"","oracle":"When this enters, draw a card.\n\nThen transform this permanent."}
        self.assertTrue(land_back(c));self.assertFalse(land_back(t));self.assertFalse(land_back(old))
        m=deck_metrics([(self.forest,"Mazzo",34),(c,"Mazzo",2),(t,"Mazzo",1),(c,"Sideboard",4)],{})
        self.assertEqual((m["lands"],m["mdfc_lands"]),(34,2))
    def test_brackets(self):
        self.assertEqual(evaluate(self.base,"Commander")["bracket"],2)
        gc=legal("gc","The One Ring","Artifact","");fast=legal("fast","Mana Vault","Artifact","")
        self.assertTrue(game_changer(gc));self.assertFalse(game_changer({"name":"Sol Ring"}))
        self.assertEqual(evaluate(self.base+[(gc,"Mazzo",1)],"Commander")["bracket"],3)
        self.assertEqual(evaluate(self.base+[(fast,"Mazzo",1)],"Commander")["bracket"],4)
        self.assertEqual(evaluate(self.base+[(fast,"Mazzo",4)],"Commander")["bracket"],5)
        self.assertIsNotNone(evaluate(self.base,"Commander")["power"])
        self.assertIsNone(evaluate(self.base[:1],"Commander")["power"])
        self.assertIsNone(evaluate(self.base,"Modern"))
    def test_combo_cache(self):
        variant={"id":"123","uses":[{"card":{"name":"A"},"quantity":1},{"card":{"name":"B"},"quantity":1}],"produces":[{"feature":{"name":"Infinite mana"}}]}
        with tempfile.TemporaryDirectory() as d:
            spellbook=Spellbook(Path(d))
            with patch.object(spellbook,"post",side_effect=[{"results":{"included":[variant]}},{"twoCardCombos":[1]}]) as post:
                result=spellbook.analyze(self.base)
                self.assertEqual(result["status"],"ok")
                self.assertEqual(result["combos"][0]["results"],["Infinite mana"])
                self.assertEqual(spellbook.analyze(self.base),result)
                self.assertEqual(post.call_count,2)
                self.assertEqual(evaluate(self.base,"Commander",result)["bracket"],4)
            self.assertIsNone(spellbook.cached(self.base[:1]))
    def test_failure_not_zero(self):
        with tempfile.TemporaryDirectory() as d:
            spellbook=Spellbook(Path(d))
            with patch.object(spellbook,"post",side_effect=OSError("offline")):
                result=spellbook.analyze(self.base)
                self.assertEqual(evaluate(self.base,"Commander",result)["combo_status"],"unavailable")
                self.assertIsNone(spellbook.cached(self.base))
        with self.assertRaises(ValueError):parse_combos({"error":"bad"})
