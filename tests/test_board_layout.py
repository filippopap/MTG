import unittest
from unittest.mock import Mock
from types import SimpleNamespace
from desktop.visual_table import VisualTestWindow, fit_card_height, DEFAULT_CARD, MIN_ZOOM, card_bounds
from practice.rehearsal import Rehearsal, FIELD_LANES, HAND, COMMAND
from tests.test_rehearsal import FOREST
from tests.test_studio import KOZ

class BoardLayoutTests(unittest.TestCase):
    def test_auto_fit_three_rows(self):
        for width,height in [(1920,720),(1366,560),(1050,510)]:
            h=fit_card_height(width,height)
            self.assertGreaterEqual(h,MIN_ZOOM)
            self.assertLessEqual(h,DEFAULT_CARD)
            self.assertLessEqual(3*(h+58)+12,height)
        self.assertEqual(fit_card_height(1920,1000),DEFAULT_CARD)
        self.assertEqual(fit_card_height(800,200),MIN_ZOOM)
    def test_optional_toolbars_independent(self):
        action=Mock();mana=Mock()
        controls=SimpleNamespace(action_bar=action,mana_bar=mana,show_actions=Mock(),show_mana=Mock())
        for show_actions,show_mana in ((False,False),(True,False),(False,True),(True,True)):
            action.reset_mock();mana.reset_mock()
            controls.show_actions.get.return_value=show_actions
            controls.show_mana.get.return_value=show_mana
            VisualTestWindow.sync_toolbars(controls)
            action.pack_forget.assert_called_once();mana.pack_forget.assert_called_once()
            self.assertEqual(action.pack.call_count,int(show_actions))
            self.assertEqual(mana.pack.call_count,int(show_mana))
    def test_render_uses_shared_height_in_every_zone(self):
        game=Rehearsal([(FOREST,"Mazzo",30),(KOZ,"Comandante",1)])
        field=[Mock(field_lane=name) for name in FIELD_LANES]
        hand=Mock();command=Mock();piles=[Mock(),Mock(),Mock()]
        mock_label=lambda:{}
        board=SimpleNamespace(game=game,selected_ids=[],turn_label=mock_label(),
            life_label=mock_label(),ghost_label=mock_label(),info_label=mock_label(),
            current_size=lambda:190,zoom_label=mock_label(),auto_fit=SimpleNamespace(get=lambda:True),
            field_lanes=field,hand_lane=hand,command_lane=command,piles=piles,
            mana_labels={},mull_btn=Mock(),keep_btn=Mock(),turn_btn=Mock(),
            update_opening=Mock(),browser=None)
        VisualTestWindow.render(board)
        for lane in [*field,hand,command]:
            self.assertEqual(lane.set.call_args.args[1],190)
        for pile in piles:pile.set_height.assert_called_once_with(190)
        self.assertEqual(hand.set.call_args.args[0],game.zones[HAND])
        self.assertEqual(command.set.call_args.args[0],game.zones[COMMAND])
        self.assertEqual(card_bounds(190,True),card_bounds(190)[::-1])
