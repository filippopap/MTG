import io,gzip,json,tempfile,unittest,time
from pathlib import Path
from unittest.mock import Mock,patch
from core.catalog import DB
from services.deck_power import Spellbook,power_is_provisional
from services.spellbook_bulk import variants
from services.card_printings import printings,set_choice
from services.card_research import card_salt
from tests.test_collection import legal

def variant(ident,names,identity="G",**kwargs):
    return {"id":ident,"identity":identity,"uses":[{"card":{"name":n},"quantity":q,"mustBeCommander":cmd} for n,q,cmd in names],"produces":[{"feature":{"name":"Infinite damage"}}],**kwargs}

class LocalSpellbookTests(unittest.TestCase):
    def test_stream_and_local_match_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            sp=Spellbook(Path(tmp)/"cache")
            cmd=legal("cmd","Leader","Legendary Creature","G");green=legal("g","Green","Creature","G")
            entries=[(cmd,"Comandante",1),(green,"Mazzo",1)]
            rows=[variant("full",[("Leader",1,True),("Green",1,False)]),
                  variant("near",[("Leader",1,True),("Green",1,False),("Missing",1,False)]),
                  variant("twocopies",[("Green",2,False)]),
                  variant("illegal",[("Green",1,False),("Red",1,False)],"RG"),
                  variant("wrongcmd",[("Green",1,True)]),
                  variant("template",[("Green",1,False)],requires=[{"template":{"name":"Any creature"}}])]
            stream=json.dumps({"count":len(rows),"results":rows})
            self.assertEqual(list(variants(io.StringIO(stream))),rows)
            self.assertEqual(list(variants(io.StringIO(json.dumps(rows)))),rows)
            status=sp.bulk.import_rows(variants(io.StringIO(stream)))
            self.assertEqual(status["count"],6)
            with patch.object(sp,"post",side_effect=AssertionError("network prohibited")):
                r=sp.analyze(entries)
            self.assertEqual(r["status"],"ok",r)
            self.assertEqual([x["id"] for x in r["combos"]],["full"])
            self.assertEqual({x["id"] for x in r["near_combos"]},{"near","twocopies"})
            self.assertFalse(power_is_provisional(sp.cached(entries)))
            with self.assertRaises((ValueError,json.JSONDecodeError)):sp.bulk.import_rows(variants(io.StringIO('{"results":['+json.dumps(rows[0])+',')))
            self.assertEqual(sp.bulk.snapshot()["revision"],status["revision"])
            self.assertFalse(power_is_provisional(sp.cached(entries)))
            sp.bulk.import_rows([rows[0]])
            self.assertIsNone(sp.cached(entries));self.assertTrue(power_is_provisional(sp.cached(entries,allow_stale=True)))
            with patch.object(sp,"post",side_effect=AssertionError("network prohibited")):self.assertEqual(sp.analyze(entries)["near_combos"],[])
    def test_stream_long_variant(self):
        raw=variant("x",[("Green",1,False)],description="a"*200000)
        self.assertEqual(list(variants(io.StringIO(json.dumps({"results":[raw],"count":1})))),[raw])

class PrintingTests(unittest.TestCase):
    def test_pagination_cache_and_deck_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=DB(Path(tmp)/"studio.sqlite3");oid="00000000-0000-0000-0000-000000000001"
            card=legal(oid,"Green","Creature","G");card.update(printing_id="original",price_eur=3.0,images=["orig"])
            db.upsert([card])
            first=db.write("INSERT INTO decks(name,format) VALUES('first','Commander')");second=db.write("INSERT INTO decks(name,format) VALUES('second','Commander')")
            for d in (first,second):db.add_many(d,[(oid,"Mazzo",1)])
            raw={"id":"alternate","oracle_id":oid,"name":"Green","set":"abc","collector_number":"42","lang":"en","image_uris":{"png":"https://cards.scryfall.io/png/test.png"}}
            api=Mock();api.request.side_effect=[{"data":[raw],"has_more":True,"next_page":"https://api.scryfall.com/cards/search?page=2"},{"data":[{**raw,"id":"second","card_faces":[{"name":"Green"}]},{**raw,"id":"foreign","oracle_id":"foreign"}]}]
            p=printings(db,api,card)
            self.assertEqual(len(p["printings"]),2);self.assertEqual(api.request.call_count,2)
            self.assertTrue(printings(db,api,card)["cached"])
            with db.connect() as con:set_choice(con,first,oid,p["printings"][0])
            c=db.deck_entries(first)[0][0];self.assertEqual(c["printing_id"],"alternate");self.assertEqual(c["id"],oid);self.assertEqual(c["price_eur"],3.0)
            self.assertEqual(db.deck_entries(second)[0][0]["printing_id"],"original")
            self.assertEqual(db.find("Green")["printing_id"],"original")
            with db.connect() as con:set_choice(con,first,oid,None)
            self.assertEqual(db.deck_entries(first)[0][0]["printing_id"],"original")
            api.request.side_effect=OSError("offline")
            self.assertTrue(printings(db,api,card,True)["stale"])
    def test_salt_zero_is_not_missing(self):
        edh=Mock();edh.read.return_value={"at":time.time(),"data":{"stats":{"salt":0}}}
        r=card_salt(edh,legal("g","Green","Creature","G"));self.assertEqual(r["salt"],0);self.assertEqual(r["source"],"EDHREC")
        edh.get.assert_not_called()
if __name__=="__main__":unittest.main()
