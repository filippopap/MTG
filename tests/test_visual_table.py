import unittest
from unittest.mock import patch
from desktop.visual_table import lane_layout, card_bounds, rotate_clockwise, is_land
from practice.rehearsal import Piece, Rehearsal, FIELD, HAND, COMMAND
from tests.test_studio import SOL,KOZ
from tests.test_rehearsal import FOREST

class VisualLayoutTests(unittest.TestCase):
    def test_card_rotation_geometry(self):
        normal=card_bounds(150);rotated=card_bounds(150,True)
        self.assertEqual(normal,rotated[::-1])
        self.assertEqual(rotate_clockwise([[1,2,3],[4,5,6]]),[[4,1],[5,2],[6,3]])
    def test_lane_no_overlap(self):
        cards=[Piece(1,SOL),Piece(2,FOREST,tapped=True),Piece(3,KOZ)]
        positions,width=lane_layout(cards,150)
        for current,nxt in zip(positions,positions[1:]):
            self.assertLess(current[1]+current[2],nxt[1])
        self.assertGreater(width,positions[-1][1]+positions[-1][2])
        self.assertFalse(is_land(cards[0]));self.assertTrue(is_land(cards[1]))
    def test_tap_then_untap_layout(self):
        g=Rehearsal([(FOREST,"Mazzo",30),(KOZ,"Comandante",1)])
        g.keep();p=g.zones[COMMAND][0];g.play(p.uid);g.toggle_tap(p.uid)
        self.assertEqual(lane_layout(g.zones[FIELD],150)[0][0][2],150)
        g.next_turn()
        self.assertEqual(lane_layout(g.zones[FIELD],150)[0][0][3],150)

if __name__=="__main__":unittest.main()
