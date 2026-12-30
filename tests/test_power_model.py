import unittest
from services.power_model import measure
from services.deck_power import evaluate
from services.deck_improve import suggest,simulate
from tests.test_collection import legal

class PowerModelTest(unittest.TestCase):
    def setUp(self):
        self.cmd=legal("cmd","Token Leader","Legendary Creature — Elf","G","Whenever a token enters under your control, draw a card.")
        self.land=legal("forest","Forest","Basic Land — Forest","G")
        self.vanilla=legal("v","Vanilla","Creature — Elf","G")
        self.token=legal("tok","Token Maker","Sorcery","G","Create two 1/1 green Saproling creature tokens.")
        self.payoff=legal("pay","Token Payoff","Enchantment","G","Whenever a token enters under your control, gain 1 life.")
        self.draw=legal("draw","Draw","Sorcery","G","Draw two cards.")
    def test_complementary_theme_and_commander(self):
        base=[(self.cmd,"Comandante",1),(self.land,"Mazzo",97),(self.vanilla,"Mazzo",1),(self.payoff,"Mazzo",1)]
        with_token=[e for e in base if e[0]["id"]!="v"]+[(self.token,"Mazzo",1)]
        a,b=measure(base),measure(with_token)
        self.assertGreater(b["synergy"],a["synergy"])
        self.assertGreater(b["value"],a["value"])
        self.assertTrue(any(t["name"]=="Pedine" for t in b["themes"]))
        proposed=suggest(base+[(self.token,"Maybeboard",1)],[self.token],"Maybeboard")
        self.assertTrue(proposed["suggestions"])
        self.assertGreater(proposed["suggestions"][0]["synergy_after"],proposed["suggestions"][0]["synergy_before"])
    def test_no_self_link_and_salt_separate(self):
        generic=legal("c","Generic","Legendary Creature — Elf","G")
        alone=[(generic,"Comandante",1),(self.land,"Mazzo",98),(self.payoff,"Mazzo",1)]
        self.assertEqual(measure(alone)["synergy"],0)
        salt=legal("salt","Stax","Enchantment","G","Players can't cast more than one spell each turn.")
        neutral=legal("neutral","Neutral","Enchantment","G")
        a=measure(alone[:-1]+[(neutral,"Mazzo",1)])
        b=measure(alone[:-1]+[(salt,"Mazzo",1)])
        self.assertGreater(b["saltness"],a["saltness"])
        self.assertEqual(b["value"],a["value"])
    def test_actual_combined_preview_and_remote_independence(self):
        generic=legal("c","Generic","Legendary Creature — Elf","G")
        v2=legal("v2","Vanilla II","Creature","G")
        draw2=legal("draw2","More draw","Sorcery","G","Draw two cards.")
        base=[(generic,"Comandante",1),(self.land,"Mazzo",97),(self.vanilla,"Mazzo",1),(v2,"Mazzo",1),(self.draw,"Maybeboard",1),(draw2,"Maybeboard",1)]
        new,summary=simulate(base,[(self.draw,self.vanilla),(draw2,v2)],"Maybeboard")
        self.assertEqual(summary["after"]["value"],evaluate(new,"Commander")["power"])
        self.assertEqual(summary["after"]["value"],evaluate(new,"Commander",{"status":"ok","combos":[],"signals":{"twoCardCombos":True}})["power"])
        self.assertTrue(summary["improves"])
        with self.assertRaises(ValueError):simulate(base,[(self.draw,self.vanilla),(draw2,self.vanilla)],"Maybeboard")
