import unittest
from practice.grid import position
from practice.rehearsal import FIELD,HAND,GRAVE,EXILE
from practice.match import PracticeMatch
from tests.test_practice_match import spec,A,B

class BattlefieldGridTests(unittest.TestCase):
    def game(self,ghost=False):
        g=PracticeMatch(*spec("A",A))
        g.configure([spec("B",B)] if ghost else [])
        g.keep(draw_first=False)
        if ghost:g.keep(draw_first=False)
        return g
    def test_double_click_only_and_manual_drop(self):
        g=self.game();a,b,c,d=g.zones[HAND][:4]
        g.play(a.uid,auto_stack=True)
        g.play(b.uid,auto_stack=True)
        self.assertEqual(position(a),position(b))
        g.play(c.uid,grid=position(a),auto_stack=False)
        self.assertNotEqual(position(a),position(c))
        g.play(d.uid)
        self.assertNotIn(position(d),[position(a),position(c)])
        g.ungroup_public(b.uid)
        self.assertNotEqual(position(a),position(b))
    def test_manual_group_moves_and_removes(self):
        g=self.game();a,b,c=g.zones[HAND][:3]
        for p in (a,b,c):g.play(p.uid)
        g.group_public(b.uid,a.uid)
        self.assertEqual(a.grid_group,b.grid_group)
        self.assertEqual(position(a),position(b))
        g.place_grid(b.uid,7,3)
        self.assertEqual(position(a),(7,3))
        self.assertEqual(position(b),(7,3))
        self.assertNotEqual(position(c),(7,3))
        g.move(a.uid,GRAVE)
        self.assertIsNone(b.grid_group)
        self.assertEqual(position(a),(None,None))
    def test_opponent_actions_and_privacy(self):
        g=self.game(True);g.next_turn(False)
        a,b=g.zones[HAND][:2];g.play(a.uid);g.play(b.uid)
        hidden=g.zones[HAND][0]
        g.next_turn(False);t=g.turn
        g.public_effect(a.uid,"tap")
        g.public_effect(a.uid,"counter",number=2,name="+1/+1")
        self.assertTrue(a.tapped);self.assertEqual(a.counters["+1/+1"],2)
        g.group_public(a.uid,b.uid);self.assertEqual(a.grid_group,b.grid_group)
        g.ungroup_public(a.uid);self.assertIsNone(a.grid_group)
        g.public_effect(a.uid,"move",EXILE)
        self.assertIn(a,g.players[1].zones[EXILE])
        self.assertNotIn(a,g.zones[EXILE])
        g.public_effect(a.uid,"move",HAND)
        self.assertIn(a,g.players[1].zones[HAND])
        for uid in (a.uid,hidden.uid):
            with self.assertRaises(ValueError):g.public_effect(uid,"move",GRAVE)
        own=g.zones[HAND][0];g.play(own.uid)
        with self.assertRaises(ValueError):g.group_public(own.uid,b.uid)
        self.assertEqual((g.active_index,g.turn),(0,t))
