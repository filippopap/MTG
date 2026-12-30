import unittest
from services.deck_improve import suggest,swap,score
from tests.test_collection import legal

class ImproveTests(unittest.TestCase):
    def setUp(self):
        self.cmd=legal("cmd","Leader","Legendary Creature — Elf","G")
        self.land=legal("forest","Forest","Basic Land — Forest","G")
        self.cut=legal("cut","Cut","Creature","G")
        self.add=legal("add","New","Instant","G","Draw two cards.")
        self.entries=[(self.cmd,"Comandante",1),(self.land,"Mazzo",98),(self.cut,"Mazzo",1),(self.add,"Maybeboard",1)]
    def test_strict_gain_and_zone_swap(self):
        r=suggest(self.entries,[self.add],"Maybeboard")
        self.assertEqual(len(r["suggestions"]),1)
        s=r["suggestions"][0];self.assertGreater(s["after"],s["before"]);self.assertEqual(s["cut"]["id"],"cut")
        swapped=swap(self.entries,self.add,self.cut,"Maybeboard")
        self.assertGreater(score(swapped),score(self.entries))
        self.assertIn(("cut","Maybeboard",1),[(c["id"],z,q) for c,z,q in swapped])
    def test_inventory_and_no_gain(self):
        with self.assertRaises(ValueError):swap(self.entries,self.add,self.cut,"Collezione",{})
        self.assertEqual(suggest(self.entries,[self.cut],"Maybeboard")["suggestions"],[])
    def test_distinct_cuts_and_explanations(self):
        second=legal("add2","Other draw","Instant","G","Draw two cards.")
        result=suggest(self.entries+[(second,"Maybeboard",1)],[self.add,second],"Maybeboard")
        self.assertEqual(len(result["suggestions"]),1)
        self.assertTrue(result["suggestions"][0]["cut_reason"])
        cut2=legal("cut2","Other weak card","Creature","G")
        entries=[(self.cmd,"Comandante",1),(self.land,"Mazzo",97),(self.cut,"Mazzo",1),(cut2,"Mazzo",1),(self.add,"Maybeboard",1),(second,"Maybeboard",1)]
        rows=suggest(entries,[self.add,second],"Maybeboard")["suggestions"]
        self.assertEqual(len(rows),2)
        self.assertEqual(len({r["cut"]["id"] for r in rows}),2)
        self.assertEqual(len({r["add"]["id"] for r in rows}),2)
    def test_known_combo_is_protected(self):
        remote={"status":"ok","combos":[{"uses":[{"name":"Cut"},{"name":"Leader"}],"templates":[]}]}
        r=suggest(self.entries,[self.add],"Maybeboard",remote=remote)
        self.assertEqual(r["suggestions"],[])
        self.assertEqual(r["protected_combo_cards"],1)
