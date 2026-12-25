import random
import tempfile
import unittest
from pathlib import Path
from practice.rehearsal import Rehearsal,HAND,LIBRARY
from core.catalog import DB
from practice.options import DEFAULT_AUTOMATION,load_automation,save_automation,META_KEY
from tests.test_rehearsal import FOREST

class PracticeOptionsTests(unittest.TestCase):
    def game(self):return Rehearsal([(FOREST,"Mazzo",30)],rng=random.Random(3))
    def test_default_draw_once(self):
        g=self.game();top=g.zones[LIBRARY][0]
        self.assertEqual(len(g.zones[HAND]),7)
        g.keep()
        self.assertEqual(len(g.zones[HAND]),8)
        self.assertEqual(g.zones[HAND][-1],top)
        self.assertEqual(g.turn,1)
        with self.assertRaises(ValueError):g.keep()
        self.assertEqual(len(g.zones[HAND]),8)
    def test_mulligan_then_draw(self):
        g=self.game();g.mulligan(False);bottom=g.zones[HAND][0];top=g.zones[LIBRARY][0]
        g.keep([bottom.uid])
        self.assertEqual(g.zones[HAND][-1],top)
        self.assertEqual(g.zones[LIBRARY][-1],bottom)
        self.assertEqual(len(g.zones[HAND]),7)
    def test_independent_draw_switches(self):
        g=self.game();g.keep(draw_first=False)
        self.assertEqual(len(g.zones[HAND]),7)
        g.next_turn(auto_draw=True)
        self.assertEqual(len(g.zones[HAND]),8)
        g.next_turn(auto_draw=False)
        self.assertEqual(len(g.zones[HAND]),8)
        g.reset();g.keep(draw_first=True);g.next_turn(auto_draw=False)
        self.assertEqual(len(g.zones[HAND]),8)
    def test_preferences_persist_and_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"studio.db";db=DB(path)
            self.assertEqual(load_automation(db),DEFAULT_AUTOMATION)
            settings={"draw_first":False,"auto_draw":True,"free_mulligan":True}
            save_automation(db,settings)
            self.assertEqual(load_automation(DB(path)),settings)
            db.write("UPDATE meta SET value=? WHERE key=?",('{"draw_first":"false"}',META_KEY))
            self.assertEqual(load_automation(db),DEFAULT_AUTOMATION)
