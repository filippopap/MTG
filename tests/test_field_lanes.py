import random
import unittest
from types import SimpleNamespace
from desktop.visual_table import CardLane, lane_layout
from practice.rehearsal import Rehearsal, FIELD, HAND, GRAVE, COMMAND, CREATURE_LANE, SUPPORT_LANE, LAND_LANE, default_field_lane
from tests.test_studio import SOL,KOZ,RAMP,card
from tests.test_rehearsal import FOREST,CREATURE

class FieldLaneTests(unittest.TestCase):
    def setUp(self):
        self.game=Rehearsal([(SOL,"Mazzo",1),(FOREST,"Mazzo",2),(CREATURE,"Mazzo",2),(RAMP,"Mazzo",1),(KOZ,"Comandante",1)],rng=random.Random(3))
        self.game.keep()
    def get_hand(self,card_):
        return next(p for p in self.game.zones[HAND] if p.card["id"]==card_["id"])
    def test_default_lanes(self):
        g=self.game
        artifact_creature=card("ac","Test artifact creature","Artifact Creature — Golem",3)
        self.assertEqual(default_field_lane(artifact_creature),CREATURE_LANE)
        a=self.get_hand(SOL);c=self.get_hand(CREATURE);l=self.get_hand(FOREST)
        for p in (a,c,l):g.play(p.uid)
        self.assertEqual(g.field_cards(CREATURE_LANE),[c])
        self.assertEqual(g.field_cards(SUPPORT_LANE),[a])
        self.assertEqual(g.field_cards(LAND_LANE),[l])
        self.assertEqual(g.land_plays,1)
    def test_manual_choice_and_rearrangement(self):
        g=self.game;a=self.get_hand(SOL)
        g.play(a.uid,CREATURE_LANE);g.toggle_tap(a.uid);g.counter(a.uid,"carica",2)
        g.place_field([a.uid],SUPPORT_LANE)
        self.assertEqual(g.field_cards(SUPPORT_LANE),[a])
        self.assertTrue(a.tapped);self.assertEqual(a.counters["carica"],2)
        g.next_turn(False);self.assertFalse(a.tapped);self.assertEqual(a.field_lane,SUPPORT_LANE)
        g.move(a.uid,GRAVE);self.assertIsNone(a.field_lane);self.assertEqual(a.counters,{})
        g.move(a.uid,FIELD);self.assertEqual(a.field_lane,SUPPORT_LANE)
    def test_multi_and_insert_before(self):
        g=self.game;p=[p for p in g.zones[HAND] if p.card["id"]==CREATURE["id"]];a=self.get_hand(SOL)
        for c in [*p,a]:g.play(c.uid)
        g.place_field([a.uid],CREATURE_LANE,before_uid=p[1].uid)
        self.assertEqual(g.field_cards(CREATURE_LANE),[p[0],a,p[1]])
        g.place_field([a.uid,p[1].uid],SUPPORT_LANE)
        self.assertEqual(g.field_cards(CREATURE_LANE),[p[0]])
        self.assertEqual(g.field_cards(SUPPORT_LANE),[a,p[1]])
        self.assertEqual(len(g.zones[FIELD]),3)
    def test_manual_nonpermanent_and_ordinary_resolution(self):
        g=self.game;p=self.get_hand(RAMP)
        g.play(p.uid,CREATURE_LANE);self.assertIn(p,g.field_cards(CREATURE_LANE))
        g.move(p.uid,HAND);g.play(p.uid);self.assertIn(p,g.zones[GRAVE])
    def test_drop_insertion_point(self):
        g=self.game
        pieces=[p for p in g.zones[HAND] if p.card["id"]==CREATURE["id"]]
        lane=SimpleNamespace(items=pieces,height=200)
        positions,_=lane_layout(pieces,200)
        first,second=positions
        self.assertEqual(CardLane.insertion_before(lane,first[1]),pieces[0].uid)
        self.assertEqual(CardLane.insertion_before(lane,first[1]+first[2]),pieces[1].uid)
        self.assertEqual(CardLane.insertion_before(lane,first[1],(pieces[0].uid,)),pieces[1].uid)
        self.assertIsNone(CardLane.insertion_before(lane,second[1]+second[2]+5))
    def test_tokens_commander_and_invalid(self):
        g=self.game;c=g.zones[COMMAND][0];g.play(c.uid,SUPPORT_LANE)
        g.token("Tesoro","Token Artifact","",2)
        self.assertEqual(len(g.field_cards(SUPPORT_LANE)),3)
        g.place_field([c.uid],LAND_LANE);self.assertEqual(c.casts,1)
        g.next_turn(False);self.assertEqual(c.field_lane,LAND_LANE)
        with self.assertRaises(ValueError):g.place_field([c.uid],"Invalid")
        with self.assertRaises(ValueError):g.place_field([self.get_hand(FOREST).uid],SUPPORT_LANE)
        g.move(c.uid,COMMAND);g.play(c.uid);self.assertEqual(c.casts,2);self.assertEqual(c.field_lane,CREATURE_LANE)
if __name__=="__main__":unittest.main()
