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
        self.assertEqual(a.grid_stack,b.grid_stack)
        g.play(c.uid,grid=position(a),auto_stack=False)
        self.assertNotEqual(position(a),position(c))
        self.assertIsNone(c.grid_stack)
        g.place_grid(c.uid,137,284);self.assertEqual(position(c),(135,285))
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
        self.assertEqual(position(a),(5,5))
        self.assertEqual(position(b),(5,5))
        self.assertNotEqual(position(c),(5,5))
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

    def test_cross_player_attachment_projection_and_detach(self):
        g=self.game(True)
        # One permanent for each player, plus a manual Aura and Equipment.
        g.next_turn(False);target=g.zones[HAND][0];g.play(target.uid,grid=(225,115))
        g.next_turn(False)
        own=g.zones[HAND][0];g.play(own.uid)
        aura=g.zones[HAND][0];aura.card={**aura.card,"name":"Test Aura","type":"Enchantment — Aura"};g.play(aura.uid)
        equipment=g.zones[HAND][0];equipment.card={**equipment.card,"name":"Test Equipment","type":"Artifact — Equipment"};g.play(equipment.uid)
        g.attach_public(aura.uid,target.uid);g.attach_public(equipment.uid,target.uid)
        self.assertIn(aura,g.players[0].zones[FIELD]);self.assertNotIn(aura,g.players[1].zones[FIELD])
        self.assertEqual(aura.attached_to,target.uid)
        self.assertNotIn(aura,[p for _,p,*_ in g.battlefield_view(0)])
        self.assertEqual([(i,x,y,n) for i,p,x,y,n in g.battlefield_view(1) if p is aura],[(0,225,115,1)])
        self.assertEqual([(i,x,y,n) for i,p,x,y,n in g.battlefield_view(1) if p is equipment],[(0,225,115,2)])
        g.next_turn(False);g.place_grid(target.uid,312,418)
        self.assertEqual([(x,y) for _,p,x,y,_ in g.battlefield_view(1) if p is aura],[(310,420)])
        g.public_effect(aura.uid,"tap");self.assertTrue(aura.tapped)
        g.detach_public(equipment.uid)
        self.assertTrue(any(p is equipment for _,p,*_ in g.battlefield_view(0)))
        g.move(target.uid,GRAVE)
        self.assertIsNone(aura.attached_to)
        self.assertTrue(any(p is aura for _,p,*_ in g.battlefield_view(0)))
        self.assertEqual(g.active_index,1)
    def test_attachment_validation_and_cycles(self):
        g=self.game(True)
        own,a,b=g.zones[HAND][:3]
        a.card={**a.card,"type":"Enchantment — Aura"};b.card={**b.card,"type":"Artifact — Equipment"}
        for p in (own,a,b):g.play(p.uid)
        with self.assertRaises(ValueError):g.attach_public(own.uid,a.uid)
        with self.assertRaises(ValueError):g.attach_public(a.uid,g.players[1].zones[HAND][0].uid)
        g.attach_public(a.uid,b.uid)
        with self.assertRaises(ValueError):g.attach_public(b.uid,a.uid)
        with self.assertRaises(ValueError):g.place_grid(a.uid,35,45)
        g.detach_public(a.uid);self.assertIsNone(a.attached_to)

    def test_separate_selected_card_leaves_others_grouped(self):
        g=self.game();a,b,c=g.zones[HAND][:3]
        for p in (a,b,c):g.play(p.uid)
        g.group_public(b.uid,a.uid);g.group_public(c.uid,a.uid)
        original=position(a)
        g.ungroup_public(a.uid)
        self.assertIsNone(a.grid_group)
        self.assertNotEqual(position(a),original)
        self.assertEqual(position(b),original)
        self.assertEqual(position(c),original)
        self.assertIsNotNone(b.grid_group);self.assertEqual(b.grid_group,c.grid_group)
        self.assertGreaterEqual(abs(position(a)[0]-original[0])+abs(position(a)[1]-original[1]),100)

    def test_control_transfer_preserves_state_and_owner_zones(self):
        from practice.rehearsal import LIBRARY,COMMAND
        for target,bottom in ((GRAVE,False),(EXILE,False),(HAND,False),(LIBRARY,False),(LIBRARY,True),(COMMAND,False)):
            with self.subTest(target=target,bottom=bottom):
                g=self.game(True);g.next_turn(False)
                p=g.zones[COMMAND][0] if target==COMMAND else g.zones[HAND][0]
                g.play(p.uid);g.counter(p.uid,"Test",2);g.toggle_tap(p.uid)
                g.next_turn(False)
                g.take_control(p.uid,(345,180))
                self.assertEqual(p.owner_index,1);self.assertEqual(position(p),(345,180))
                self.assertTrue(p.tapped);self.assertEqual(p.counters["Test"],2)
                self.assertIn(p,g.players[0].zones[FIELD]);self.assertNotIn(p,g.players[1].zones[FIELD])
                self.assertEqual(g.public_location(p.uid)[0],0)
                g.move(p.uid,target,bottom=bottom)
                self.assertIn(p,g.players[1].zones[target]);self.assertNotIn(p,g.players[0].zones[target])
                self.assertIsNone(p.grid_x);self.assertFalse(p.tapped);self.assertEqual(p.counters,{})
                if target==LIBRARY:self.assertIs(g.players[1].zones[target][-1 if bottom else 0],p)
                if target in (HAND,LIBRARY):
                    with self.assertRaises(ValueError):g.public_piece(p.uid)
    def test_control_transfer_group_attachment_and_token(self):
        g=self.game(True);g.next_turn(False)
        a,b=g.zones[HAND][:2];g.play(a.uid);g.play(b.uid);g.group_public(b.uid,a.uid)
        aura=g.zones[HAND][0];aura.card={**aura.card,"type":"Enchantment — Aura"};g.play(aura.uid);g.attach_public(aura.uid,a.uid)
        token=g.token("Test","Token Creature","1/1",1)[0]
        g.next_turn(False);g.take_control(a.uid)
        self.assertIsNone(a.grid_group);self.assertIsNone(b.grid_group)
        self.assertEqual(aura.attached_to,a.uid)
        self.assertTrue(any(p is aura for _,p,*_ in g.battlefield_view(0)))
        self.assertEqual(g.public_location(aura.uid)[0],1)
        g.return_control(a.uid);self.assertIn(a,g.players[1].zones[FIELD]);self.assertTrue(any(p is aura for _,p,*_ in g.battlefield_view(1)))
        g.take_control(token.uid);g.move(token.uid,EXILE)
        self.assertFalse(any(token in zone for seat in g.players for zone in seat.zones.values()))
        with self.assertRaises(ValueError):g.take_control(g.players[1].zones[HAND][0].uid)
        with self.assertRaises(ValueError):g.take_control(g.zones[HAND][0].uid)
    def test_opponent_removes_stolen_card_and_commander_damage_persists(self):
        from practice.rehearsal import COMMAND
        g=self.game(True);g.next_turn(False);p=g.zones[COMMAND][0];g.play(p.uid)
        g.next_turn(False);g.take_control(p.uid);g.attack(p.uid,5,target="p1")
        self.assertEqual(g.received_commander_damage(1)[0]["damage"],5)
        g.next_turn(False)
        # Now the current player owns this card but the opponent controls it.
        g.public_effect(p.uid,"move",COMMAND)
        self.assertIn(p,g.zones[COMMAND]);self.assertEqual(g.received_commander_damage(1)[0]["commander"],p.name)
