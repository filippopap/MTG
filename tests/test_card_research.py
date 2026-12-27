import tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from core.catalog import DB
from tests.test_collection import legal
from services.card_research import parse_card_page,localized_names,research,cardtrader_link,search_cards
from services.commander_data import EDHREC
from shared.card_display import marketplace_links

OID="53236dd7-845a-444c-96d5-f41ed7325d8f"
def page():
    return {"similar":["Other"],"container":{"json_dict":{"card":{"name":"Study","num_decks":50,"potential_decks":100,"salt":2,"prices":{"cardtrader":{"slug":"1234"}}},"cardlists":[{"tag":"newcommanders","cardviews":[{"name":"Leader","num_decks":1,"potential_decks":4}]},{"tag":"topcommanders","cardviews":[{"name":"Leader","num_decks":10,"potential_decks":20}]}]}}}

class ResearchTests(unittest.TestCase):
    def test_recommendations_and_actual_inclusion(self):
        r=parse_card_page(page())
        self.assertEqual(len(r["commanders"]),1);self.assertEqual(r["commanders"][0]["pct"],50);self.assertEqual(r["similar"],[{"name":"Other"}]);self.assertEqual(r["cardtrader_id"],"1234")
    def test_languages_paginated_dedup(self):
        api=Mock();api.request.side_effect=[{"data":[{"oracle_id":OID,"lang":"en","name":"Study"},{"oracle_id":OID,"lang":"it","printed_name":"Studio"}],"has_more":True,"next_page":"https://api.scryfall.com/cards/search?page=2"},{"data":[{"oracle_id":OID,"lang":"it","printed_name":"Studio"},{"oracle_id":OID,"lang":"ja","printed_name":"研究"},{"oracle_id":OID,"lang":"fr","name":"Study"}]}]
        r=localized_names(api,{"id":OID,"name":"Study"});self.assertEqual([x["code"] for x in r],["en","it","ja"]);self.assertEqual(r[1]["names"],["Studio"]);self.assertIn("include_multilingual=true",api.request.call_args_list[0].args[0])
    def test_lookup_and_cache(self):
        with tempfile.TemporaryDirectory() as td:
            db=DB(Path(td)/"test.db");card=legal(OID,"Study","Enchantment","U");leader=legal("leader","Leader","Legendary Creature","U");db.upsert([card,leader])
            service=EDHREC(Path(td)/"cache");service.get=Mock(return_value=page());api=Mock();api.resolve.return_value=[];api.request.return_value={"data":[{"oracle_id":OID,"lang":"en","name":"Study"}]}
            r=research(db,api,service,card);self.assertEqual(r["commanders"][0]["card"]["id"],"leader");self.assertTrue(r["similar"][0]["card"]["unresolved"]);self.assertEqual(r["languages"][0]["names"],["Study"])
            service.get.side_effect=RuntimeError("Offline");r=research(db,api,service,card);self.assertIn("cache",r["source"]);self.assertEqual(cardtrader_link(service,card),"https://www.cardtrader.com/en/cards/1234")
    def test_search_does_not_replace_existing_printing(self):
        with tempfile.TemporaryDirectory() as td:
            db=DB(Path(td)/"test.db");old=legal(OID,"Study","Enchantment","U");old["printing_id"]="old";db.upsert([old]);api=Mock();api.search.return_value=([{**old,"printing_id":"new"}],"next")
            r,nxt=search_cards(db,api,"Study",2);self.assertEqual(nxt,3);self.assertEqual(r[0]["printing_id"],"old");self.assertIn("order=edhrec",api.search.call_args.args[1])
    def test_safe_market_link(self):
        self.assertIn("searchString=Study",marketplace_links({"name":"Study","cardmarket_url":"https://evil.test/"})["cardmarket"])
        self.assertEqual(marketplace_links({"name":"Study","cardmarket_url":"https://www.cardmarket.com/en/Magic/Products/Singles/X"})["cardmarket"],"https://www.cardmarket.com/en/Magic/Products/Singles/X")
