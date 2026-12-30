import json
import unittest
from unittest.mock import patch,MagicMock
from services.moxfield import deck_id,parse_deck,fetch_deck

def fixture():
    def card(name,qty=1):return {"quantity":qty,"card":{"name":name}}
    return {"name":"Moxfield Deck","format":"commander","boards":{
        "commanders":{"cards":{"a":card("Leader")}},
        "mainboard":{"cards":{"b":card("Green",3)}},
        "sideboard":{"cards":{"c":card("Red")}},
        "companions":{"cards":{"d":card("Green")}},
        "maybeboard":{"cards":{"e":card("Red",2)}}}}

class MoxfieldTests(unittest.TestCase):
    def test_strict_url(self):
        self.assertEqual(deck_id("https://www.moxfield.com/decks/abc_DEF123456?foo=bar"),"abc_DEF123456")
        for url in ["https://moxfield.com.evil.test/decks/abc_DEF123456","https://moxfield.com@127.0.0.1/decks/abc_DEF123456","https://www.moxfield.com:444/decks/abc_DEF123456","https://moxfield.com/decks/../../abc_DEF123456","http://moxfield.com/decks/abc_DEF123456","https://moxfield.com/decks/abc%2FDEF123456"]:
            with self.assertRaises(ValueError):deck_id(url)
    def test_all_supported_boards(self):
        from core.catalog import parse_list
        r=parse_deck(fixture());self.assertEqual(r["format"],"Commander");self.assertEqual(r["cards"],8)
        rows,invalid=parse_list(r["text"]);self.assertFalse(invalid)
        self.assertEqual({(name,zone):qty for qty,name,zone in rows},{("Leader","Comandante"):1,("Green","Mazzo"):3,("Red","Sideboard"):1,("Green","Companion"):1,("Red","Maybeboard"):2})
    def test_authorized_fetch_only(self):
        with patch("services.moxfield.urllib.request.build_opener") as opener:
            with self.assertRaises(ValueError):fetch_deck("https://moxfield.com/decks/abc_DEF123456","")
            opener.assert_not_called()
            response=MagicMock()
            response.__enter__.return_value.read.return_value=json.dumps(fixture()).encode()
            opener.return_value.open.return_value=response
            self.assertEqual(fetch_deck("https://moxfield.com/decks/abc_DEF123456","Authorized Test")["name"],"Moxfield Deck")
            req=opener.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url,"https://api2.moxfield.com/v3/decks/all/abc_DEF123456")
            self.assertEqual(req.get_header("User-agent"),"Authorized Test")
    def test_invalid_payload(self):
        data=fixture();data["boards"]["mainboard"]["cards"]["b"]["quantity"]=0
        with self.assertRaises(ValueError):parse_deck(data)
