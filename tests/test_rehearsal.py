import random
import unittest
from practice.rehearsal import Rehearsal, LIBRARY, HAND, FIELD, GRAVE, COMMAND, EXILE
from tests.test_studio import SOL, KOZ, RAMP, card

FOREST=card("forest","Forest","Basic Land — Forest",0,"G")
CREATURE=card("creature","Prova Creatura","Creature",2,"G")

class TestRehearsal(unittest.TestCase):
    def setUp(self):
        self.entries=[(SOL,"Mazzo",8),(RAMP,"Mazzo",8),(FOREST,"Mazzo",20),(CREATURE,"Mazzo",4),(KOZ,"Comandante",1),(SOL,"Sideboard",1)]
        self.g=Rehearsal(self.entries,"Commander",random.Random(42))
    def total(self):return sum(len(v) for v in self.g.zones.values())
    def start(self):self.g.keep()
    def test_setup(self):
        self.assertEqual(len(self.g.zones[HAND]),7)
        self.assertEqual(len(self.g.zones[LIBRARY]),33)
        self.assertEqual(len(self.g.zones[COMMAND]),1)
        self.assertEqual(self.g.player_life,40)
        self.assertEqual(self.g.ghost_life,40)
        self.assertEqual(self.total(),41)
        self.assertEqual(len({p.uid for v in self.g.zones.values() for p in v}),41)
    def test_london_mulligan(self):
        self.g.mulligan(False);self.assertEqual(self.g.bottom_due,1)
        self.g.mulligan(False);self.assertEqual(self.g.bottom_due,2)
        self.assertEqual(len(self.g.zones[HAND]),7)
        with self.assertRaises(ValueError):self.g.keep()
        selected=[p.uid for p in self.g.zones[HAND][:2]]
        self.g.keep(selected,draw_first=False)
        self.assertEqual(len(self.g.zones[HAND]),5)
        self.assertEqual([p.uid for p in self.g.zones[LIBRARY][-2:]],selected)
        self.assertEqual(self.g.turn,1);self.assertEqual(self.total(),41)
        with self.assertRaises(ValueError):self.g.mulligan()
    def test_free_mulligan(self):
        self.g.mulligan(True);self.assertEqual(self.g.bottom_due,0)
        self.g.keep(draw_first=True);self.assertEqual(len(self.g.zones[HAND]),8)
    def test_next_turn(self):
        self.start();p=self.g.zones[COMMAND][0];self.g.play(p.uid);self.g.toggle_tap(p.uid);p.damage=3
        self.g.counter(p.uid,"+1/+1",2);self.g.mana["C"]=4
        before=len(self.g.zones[HAND]);self.g.next_turn()
        self.assertFalse(p.tapped);self.assertEqual(p.damage,0);self.assertEqual(p.counters["+1/+1"],2)
        self.assertEqual(self.g.turn,2);self.assertEqual(self.g.mana["C"],0)
        self.assertEqual(len(self.g.zones[HAND]),before+1)
        self.g.next_turn(False);self.assertEqual(len(self.g.zones[HAND]),before+1)
    def test_token_and_zone(self):
        self.start();self.g.token("Tesoro","Token Artifact","",3)
        self.assertEqual(len(self.g.zones[FIELD]),3)
        p=self.g.zones[FIELD][0];self.g.move(p.uid,GRAVE)
        self.assertEqual(len(self.g.zones[GRAVE]),0);self.assertEqual(len(self.g.zones[FIELD]),2)
    def test_command_tax_and_damage(self):
        self.start();p=self.g.zones[COMMAND][0];self.g.play(p.uid)
        self.assertEqual(p.casts,1)
        self.g.attack(p.uid,12);self.assertEqual(self.g.ghost_life,28)
        self.assertEqual(self.g.commander_damage[p.uid],12);self.assertTrue(p.tapped)
        self.g.move(p.uid,EXILE);self.g.move(p.uid,COMMAND);self.g.play(p.uid)
        self.assertEqual(p.casts,2);self.assertFalse(p.tapped)
    def test_draw_mill_reset(self):
        self.start();before=len(self.g.zones[LIBRARY]);self.g.draw(3);self.g.mill(2)
        self.assertEqual(len(self.g.zones[LIBRARY]),before-5)
        self.assertEqual(len(self.g.zones[GRAVE]),2)
        self.g.life("Tu",-5);self.assertEqual(self.g.player_life,35)
        self.g.reset();self.assertEqual(self.g.turn,0);self.assertEqual(self.total(),41);self.assertEqual(self.g.player_life,40)
    def test_before_keep_and_modern(self):
        with self.assertRaises(ValueError):self.g.draw()
        g=Rehearsal(self.entries,"Modern");self.assertEqual(g.player_life,20)
if __name__=="__main__":unittest.main()
