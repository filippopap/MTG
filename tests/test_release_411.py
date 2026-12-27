"""Regression coverage for flat layouts, mana faces and Oracle-wide valuations."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from core.catalog import DB, Scryfall, compact, iter_json_rows
from core.layout import group_entries, grouped_payload, compact_columns, save_layout, load_layout
from shared.card_display import minimum_print_prices, market_total, needs_refresh, PRICE_SCOPE, printing_market
from shared.card_preview import split_symbols
from tests.test_collection import legal


def printing(oid, pid, euro, foil=None, games=None):
    return {"id":pid,"oracle_id":oid,"name":oid,"prices":{"eur":euro,"eur_foil":foil},
            "games":games or ["paper"],"type_line":"Creature","mana_cost":"{1}"}


class MinimumPriceTests(unittest.TestCase):
    def test_nonzero_minimum_per_finish_and_oracle(self):
        rows=[printing("A","1","0","0"),printing("A","2","3.49","2.20"),
              printing("A","3","0.12","5.00"),printing("A","4","0.01",games=["arena"]),
              printing("A","5",None,"0.00"),printing("B","6","0.00"),
              printing("B","7","NaN"),printing("B","8","-1")]
        minima=minimum_print_prices(rows)
        self.assertEqual(minima["A"],{"price_eur":"0.12","price_foil_eur":"2.20","price_etched_eur":None})
        self.assertIsNone(minima["B"]["price_eur"])

    def test_search_prices_all_pages_preserve_print_and_hybrid(self):
        original=printing("A","selected","9.60")
        original.update(layout="modal_dfc",name="A // Back",mana_cost="{2}{G}",card_faces=[
            {"name":"A","mana_cost":"{2}{G/U}"},{"name":"Back","mana_cost":"{3}{R}"}])
        api=Scryfall()
        with patch.object(api,"request",side_effect=[
            {"data":[original]},
            {"data":[printing("A","zero","0"),printing("A","other","2.00")],"has_more":True,"next_page":"next"},
            {"data":[printing("A","cheapest","0.21"),printing("A","zero2","0")]}]) as req:
            cards,_=api.search("A")
            self.assertIn("unique=prints",req.call_args_list[1].args[0])
            self.assertEqual(req.call_args_list[2].args[0],"next")
        c=cards[0]
        self.assertEqual(c["printing_id"],"selected")
        self.assertEqual(c["price_eur"],"0.21")
        self.assertEqual(c["price_scope"],PRICE_SCOPE)
        self.assertEqual(printing_market(c)["price_eur"],"9.60")
        self.assertEqual(c["mana"],"{2}{G/U} // {3}{R}")
        self.assertEqual([x for sym,x in split_symbols(c["mana"]) if sym],["2","G/U","3","R"])
        self.assertAlmostEqual(float(market_total([(c,"Mazzo",3)])[0]),0.63)
        self.assertFalse(needs_refresh(c))

    def test_incomplete_pagination_not_used_as_minimum(self):
        api=Scryfall();raw=printing("A","selected","9.60")
        with patch.object(api,"request",side_effect=[{"data":[raw]},
            {"data":[printing("A","other","2.00")],"has_more":True,"next_page":"next"},
            RuntimeError("offline")]):
            cards,_=api.search("A")
        self.assertIsNone(cards[0]["price_eur"])
        self.assertTrue(cards[0]["price_refresh_failed"])
        self.assertTrue(needs_refresh(cards[0]))

    def test_streamed_json_and_invalid_tail(self):
        rows=[printing("A","1","5"),printing("A","2","0.12")]
        self.assertEqual(list(iter_json_rows(io.StringIO(json.dumps(rows,ensure_ascii=False)),chunk_size=11)),rows)
        with self.assertRaises(ValueError):
            list(iter_json_rows(io.StringIO('[{"id":1},'),chunk_size=3))

    def test_old_database_migration_does_not_change_selected_print(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"studio.sqlite";db=DB(path)
            old=compact(printing("A","selected","9.60"))
            db.upsert([old])
            db.write("DELETE FROM meta WHERE key='price_minimum_migration'")
            db=DB(path);c=db.find("A")
            self.assertEqual(c["printing_id"],"selected")
            self.assertEqual(c["printing_price_eur"],"9.60")
            self.assertEqual(c["price_scope"],"legacy_print")
            self.assertIsNone(c["price_eur"])
            self.assertTrue(needs_refresh(c))

    def test_land_back_retains_separator(self):
        c=compact({"id":"dfc","name":"Front // Land","layout":"modal_dfc",
                   "card_faces":[{"name":"Front","mana_cost":"{1}{G}"},{"name":"Land","mana_cost":""}]})
        self.assertEqual(c["mana"],"{1}{G} // ")


class FlatLayoutTests(unittest.TestCase):
    def test_global_sort_and_persistence(self):
        a=legal("a","Alpha","Creature");b=legal("b","Beta","Land");c=legal("c","Charlie","Instant")
        a.update(price_eur="1.25");b.update(price_eur="4.25");c.update(price_eur=None)
        entries={x["id"]:(x,"Mazzo",1) for x in (a,b,c)}
        for direction,expected in (("Crescente",["a","b","c"]),("Decrescente",["b","a","c"])):
            prefs={"view":"Elenco compatto","group":"Nessuno","sort":"Prezzo","direction":direction}
            group=group_entries(entries,"Nessuno","Prezzo",direction)
            self.assertEqual([(label,[k for k,_,_ in rows]) for label,rows in group],[("",expected)])
            self.assertEqual(grouped_payload(entries,prefs)[0]["ids"],expected)
            self.assertTrue(all(not label for col in compact_columns(group,2) for label,_ in col))
            with tempfile.TemporaryDirectory() as tmp:
                db=DB(Path(tmp)/"studio.sqlite")
                save_layout(db,prefs);self.assertEqual(load_layout(db),prefs)

if __name__=="__main__":unittest.main()
