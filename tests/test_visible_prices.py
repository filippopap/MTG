"""Price-only viewport updater regression tests."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from core.catalog import DB,Scryfall
from desktop.studio import Studio
from shared.card_display import PRICE_SCOPE,PRICE_MAX_AGE,PRICE_RETRY,needs_price_refresh,VisiblePriceUpdater
from tests.test_collection import legal

class VisiblePricesTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=DB(Path(self.temp.name)/"test.sqlite")
        self.now=int(time.time())
    def tearDown(self):self.temp.cleanup()
    def card(self,id,price="1.00",age=0,**data):
        c=legal(id,id);c.update(price_eur=price,price_scope=PRICE_SCOPE,market_checked_at=self.now-age,printing_id=id+"-original",images=["original.png"],printing_price_eur="9.00",**data)
        return c
    def test_age_missing_and_retry(self):
        self.assertFalse(needs_price_refresh(self.card("fresh",age=PRICE_MAX_AGE-1),self.now))
        self.assertTrue(needs_price_refresh(self.card("stale",age=PRICE_MAX_AGE),self.now))
        self.assertTrue(needs_price_refresh(self.card("missing",None,age=PRICE_RETRY),self.now))
        self.assertFalse(needs_price_refresh(self.card("just_checked",None,age=1),self.now))
        self.assertFalse(needs_price_refresh(self.card("cooldown",None,age=PRICE_RETRY+1,price_attempted_at=self.now-1),self.now))
        self.assertFalse(needs_price_refresh(self.card("token",is_token=True,age=PRICE_MAX_AGE+1),self.now))
        self.assertTrue(needs_price_refresh({**self.card("legacy"),"price_scope":"legacy_print"},self.now))
    def test_only_visible_stale_or_missing_and_preserve_metadata(self):
        stale=self.card("stale",age=PRICE_MAX_AGE+5)
        fresh=self.card("fresh",age=5)
        missing=self.card("missing",None,age=PRICE_RETRY+5)
        hidden=self.card("hidden",age=PRICE_MAX_AGE+5)
        self.db.upsert([stale,fresh,missing,hidden])
        api=Mock();api.fetch_minimum_prices.return_value=({"stale":(self.now,{"price_eur":"0.13"}),"missing":(self.now,{"price_eur":"0.21"})},set())
        updater=VisiblePriceUpdater(self.db,api)
        result=updater.refresh(["stale","fresh","missing","stale"])
        api.fetch_minimum_prices.assert_called_once()
        self.assertCountEqual(api.fetch_minimum_prices.call_args.args[0],["stale","missing"])
        before={**stale};after=self.db.find("stale")
        self.assertEqual(after["price_eur"],"0.13")
        for field in ("printing_id","printing_price_eur","images","rarity","name","oracle"):self.assertEqual(after[field],before[field])
        self.assertEqual(self.db.find("hidden")["price_eur"],"1.00")
        self.assertEqual(result["requested"],2)
        self.assertEqual(updater.refresh(["stale","fresh","missing"])["requested"],0)
        api.fetch_minimum_prices.assert_called_once()
        api.resolve_identifiers.assert_not_called();api.bulk.assert_not_called()
    def test_failure_retains_price_and_retries_only_after_cooldown(self):
        old=self.card("stale",age=PRICE_MAX_AGE+5);self.db.upsert([old])
        api=Mock();api.fetch_minimum_prices.return_value=({"stale":(self.now,{"price_eur":"0.11"})},{"stale"})
        updater=VisiblePriceUpdater(self.db,api);updater.refresh(["stale"])
        c=self.db.find("stale")
        self.assertEqual(c["price_eur"],old["price_eur"])
        self.assertEqual(c["market_checked_at"],old["market_checked_at"])
        self.assertFalse(needs_price_refresh(c,self.now+1))
        self.assertTrue(needs_price_refresh(c,c["price_attempted_at"]+PRICE_RETRY))
        updater.refresh(["stale"]);api.fetch_minimum_prices.assert_called_once()
    def test_price_query_reuses_verified_db_price(self):
        self.db.upsert([self.card("fresh",age=2)])
        api=Scryfall();api.price_db=self.db
        with patch.object(api,"request") as req:
            prices,failed=api.fetch_minimum_prices(["fresh"])
            req.assert_not_called()
        self.assertFalse(failed);self.assertEqual(prices["fresh"][1]["price_eur"],"1.00")
    def test_desktop_viewport_not_loaded_offscreen_rows(self):
        tree=Mock();tree.winfo_viewable.return_value=True;tree.winfo_height.return_value=64
        tree._market_auto=lambda:True;tree._price_rows=lambda:{"1":{"id":"a"},"2":{"id":"b"},"3":{"id":"hidden"}}
        tree.identify_row.side_effect=lambda y:"1" if y<32 else "2";tree.bbox.return_value=(1,1,1,1)
        cards=Studio.visible_tree_cards(None,tree)
        self.assertCountEqual([c["id"] for c in cards],["a","b"])
        tree.winfo_viewable.return_value=False
        self.assertEqual(Studio.visible_tree_cards(None,tree),[])
if __name__=="__main__":unittest.main()
