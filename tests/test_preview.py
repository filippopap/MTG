import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from shared.card_preview import split_symbols, symbol_colors, symbol_label, preview_metadata, PreviewService
from core.catalog import compact

class FakeAPI:
    def __init__(self):self.calls=[];self.fail=False
    def request(self,url):
        self.calls.append(url)
        if self.fail:raise OSError("offline")
        if "named?" in url:
            return {"id":"print","name":"Demo","rulings_uri":"https://api.scryfall.com/cards/print/rulings",
                    "image_uris":{"png":"https://cards.scryfall.io/png/demo.png"}}
        return {"data":[{"published_at":"2020-01-01","comment":"Test {T} and {R}.","source":"wotc"}]}

class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.api=FakeAPI();self.service=PreviewService(Path(self.tmp.name),self.api)
    def tearDown(self):
        self.service.shutdown();self.tmp.cleanup()
    def test_tokens(self):
        self.assertEqual(list(split_symbols("Pay {2}{W/U}: {T}.")),[(False,"Pay "),(True,"2"),(True,"W/U"),(False,": "),(True,"T"),(False,".")])
        self.assertNotEqual(symbol_colors("W")[0],symbol_colors("R")[0])
        self.assertNotEqual(*symbol_colors("U/B"))
        self.assertEqual(symbol_label("W/U/P"),"WUP")
    def test_faces(self):
        raw={"id":"p","oracle_id":"o","name":"A // B","card_faces":[{"name":"A","image_uris":{"png":"a"}},{"name":"B","image_uris":{"png":"b"}}],"rulings_uri":"r"}
        meta=preview_metadata(raw);self.assertEqual(meta["images"],["a","b"]);self.assertEqual(meta["face_names"],["A","B"])
        self.assertEqual(compact(raw)["rulings_uri"],"r")
        raw["image_uris"]={"png":"complete"};self.assertEqual(preview_metadata(raw)["images"],["complete"])
    def test_old_card_metadata_and_cache(self):
        c={"id":"oracle","name":"Demo"}
        with patch.object(self.service,"image",return_value="/fake.png") as img:
            result=self.service.load(c)
            self.assertEqual(result["paths"],["/fake.png"]);self.assertEqual(len(result["rules"]),1)
            self.assertEqual(len(self.api.calls),2)
            self.api.fail=True
            result=self.service.load(c)
            self.assertEqual(len(result["rules"]),1)
            self.assertEqual(len(self.api.calls),2)
            self.assertEqual(img.call_count,2)
    def test_no_connection(self):
        self.api.fail=True
        r=self.service.load({"id":"oracle","name":"Demo"})
        self.assertIsNone(r["rules"]);self.assertTrue(r["warnings"])
        token=self.service.load({"name":"Pedina","is_token":True})
        self.assertEqual(token["rules"],[])
    def test_bad_image_host(self):
        with self.assertRaises(ValueError):self.service.image("https://example.com/image.png")
    def test_art_only_no_ruling_request(self):
        c={"id":"oracle","name":"Demo"}
        with patch.object(self.service,"image",return_value="/fake.png"):
            a=self.service.request_art(c);b=self.service.request_art(c)
            self.assertIs(a,b);self.assertEqual(a.result(timeout=3),["/fake.png"])
            self.assertEqual(len(self.api.calls),1)
            self.assertIn("named?",self.api.calls[0])
    def test_future_coalescing(self):
        c={"id":"oracle","name":"Demo"}
        with patch.object(self.service,"image",return_value="/fake.png"):
            a=self.service.request(c);b=self.service.request(c)
            self.assertIs(a,b);self.assertEqual(len(a.result(timeout=3)["rules"]),1)
if __name__=="__main__":unittest.main()
