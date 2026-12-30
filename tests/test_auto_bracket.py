import tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from services.auto_bracket import AutoBracket
from services.deck_power import Spellbook
from tests.test_collection import legal

class AutoBracketTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.spellbook=Spellbook(Path(self.temp.name))
        self.auto=AutoBracket(self.spellbook,delay=.04,retry=1)
        self.cmd=legal("cmd","Leader","Legendary Creature — Elf","G")
        self.land=legal("land","Forest","Basic Land — Forest","G")
        self.base=[(self.cmd,"Comandante",1),(self.land,"Mazzo",99)]
    def tearDown(self):
        self.auto.shutdown()
        if self.auto.thread:self.auto.thread.join(2)
        self.temp.cleanup()
    def wait(self,entries,status):
        until=time.monotonic()+2
        while time.monotonic()<until:
            if self.auto.status(1,entries)["state"]==status:return
            time.sleep(.02)
        self.fail(str(self.auto.status(1,entries)))
    def test_debounce_latest_list_and_reuse(self):
        changed=[(self.cmd,"Comandante",1),(self.land,"Mazzo",98)]
        with patch.object(self.spellbook,"post",side_effect=[{"results":{"included":[]}},{"twoCardCombos":True}]) as post:
            self.assertEqual(self.auto.request(1,self.base)["state"],"pending")
            self.assertEqual(self.auto.request(1,changed)["state"],"pending")
            self.wait(changed,"ready")
            self.assertEqual(post.call_count,2)
            self.assertEqual(post.call_args_list[0].args[1]["main"][0]["quantity"],98)
            self.assertIsNone(self.spellbook.cached(self.base))
            side=changed+[(self.land,"Maybeboard",1)]
            self.assertEqual(self.auto.request(1,side)["state"],"ready")
            self.assertEqual(post.call_count,2)
    def test_failed_analysis_cooldown(self):
        with patch.object(self.spellbook,"post",side_effect=OSError("offline")) as post:
            self.auto.request(1,self.base)
            self.wait(self.base,"failed")
            self.assertEqual(self.auto.request(1,self.base)["state"],"failed")
            self.assertEqual(post.call_count,1)
    def test_remove_all_main_cancels_pending(self):
        with patch.object(self.spellbook,"post") as post:
            self.auto.request(1,self.base)
            self.assertEqual(self.auto.request(1,self.base[:1])["state"],"incomplete")
            time.sleep(.1)
            post.assert_not_called()
