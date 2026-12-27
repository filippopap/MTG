import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from core.catalog import DB
from tests.test_studio import card
from core.collection_data import (CollectionStore,parse_manabox,printing_metadata,resolve_import,
    candidate_error,context_for,compatible_pair,copy_limit,eligible_commander,needs_commander_choice)
from services.commander_data import EDHREC,rank_page,rankings_sort,tag_extract

def legal(i,name,kind="Artifact",colors="",oracle="",**kw):
    c=card(i,name,kind,1,colors,oracle)
    c.update(legalities={"commander":"legal","modern":"legal"},**kw)
    return c

class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=DB(Path(self.temp.name)/"test.db");self.store=CollectionStore(self.db)
        self.cmd=legal("cmd","Leader","Legendary Creature — Elf","G")
        self.green=legal("green","Green","Creature — Elf","G")
        self.blue=legal("blue","Blue","Instant","U")
        self.land=legal("land","Snow-Covered Forest","Basic Snow Land — Forest","G")
        self.ban=legal("ban","Banned");self.ban["legalities"]["commander"]="banned"
        self.db.upsert([self.cmd,self.green,self.blue,self.land,self.ban])
    def tearDown(self):self.temp.cleanup()
    def test_inventory(self):
        a=printing_metadata(self.green,2);b=dict(a,foil="foil",quantity=3)
        self.store.add([(self.green,a),(self.green,b)])
        self.assertEqual(self.store.stats(),(1,5,2))
        self.assertEqual(self.db.offline("",collection_only=True)[0],[self.green])
        self.store.add([(self.green,a)]);self.assertEqual(self.store.counts(),{"green":7})
        self.store.change_lot(self.store.lots("green")[0][0],0)
        self.assertEqual(len(self.store.lots("green")),1)
        self.store.add([(self.land,printing_metadata(self.land,10))],True)
        self.assertEqual(self.store.counts(),{"land":10})
    def test_csv(self):
        rows,bad=parse_manabox("\ufeffName;Set code;Collector number;Foil;Quantity;Language;Scryfall ID;Binder Name\nGreen;ABC;24;foil;3;it;green;Deck\nMissing;;;normal;banana;;;\n")
        self.assertEqual(len(rows),1);self.assertEqual(len(bad),1)
        self.assertEqual((rows[0]["quantity"],rows[0]["set"],rows[0]["foil"],rows[0]["binder"]),(3,"ABC","foil","Deck"))
        class API:
            def resolve_identifiers(_,ids):return [dict(self.green,printing_id="green",set="ABC",collector="24")]
        found,missing,unverified,errors=resolve_import(self.db,API(),(rows,bad))
        self.assertEqual((len(found),len(missing),unverified,errors),(1,1,0,[]))
        self.store.add(found);self.assertEqual(self.store.counts(),{"green":3})
    def test_legal_search(self):
        for c in (self.green,self.blue,self.land,self.ban):
            self.store.add([(c,printing_metadata(c,2))])
        ctx=context_for([(self.cmd,"Comandante",1)],"Commander","Mazzo",self.store.counts())
        self.assertFalse(candidate_error(self.green,ctx))
        self.assertTrue(candidate_error(self.blue,ctx))
        self.assertTrue(candidate_error(self.ban,ctx))
        self.assertTrue(candidate_error(self.green,ctx,2))
        self.assertFalse(candidate_error(self.land,ctx,2))
        self.assertTrue(candidate_error(self.land,ctx,3))
        results,_=self.db.offline("",collection_only=True,legal_format="commander",color_identity="G",predicate=lambda c:not candidate_error(c,ctx))
        self.assertEqual({c["id"] for c in results},{"green","land"})
        self.assertEqual(copy_limit(self.land,"Commander"),999999)
        ctx=context_for([(self.cmd,"Comandante",1),(self.green,"Mazzo",1)],"Commander","Mazzo")
        self.assertTrue(candidate_error(self.green,ctx))
    def test_partner(self):
        a=legal("a","A","Legendary Creature — Human","U","Partner")
        b=legal("b","B","Legendary Creature — Human","B","Partner")
        c=legal("c","C","Legendary Creature — Human","G","Partner with D",keywords=["Partner"])
        self.assertTrue(compatible_pair(a,b));self.assertFalse(compatible_pair(a,c))
        ctx=context_for([(a,"Comandante",1),(b,"Comandante",1)],"Commander","Mazzo")
        self.assertFalse(candidate_error(self.blue,ctx))
        self.assertTrue(candidate_error(self.green,ctx))
        self.assertFalse(eligible_commander(self.ban))
    def test_typical_autoload_commander_choice(self):
        self.assertFalse(needs_commander_choice(self.cmd))
        for keyword in ("Partner","Partner with Other","Friends forever","Choose a Background","Doctor's companion"):
            self.assertTrue(needs_commander_choice(legal("p","P","Legendary Creature — Human","G",keyword)),keyword)
        self.assertTrue(needs_commander_choice(legal("d","D","Legendary Creature — Time Lord Doctor","G")))
        self.assertTrue(needs_commander_choice(legal("b","B","Legendary Enchantment — Background","G")))
        self.assertFalse(needs_commander_choice(legal("x","X","Legendary Creature — Human","G","Create a token with partner.")))
    def test_rank_and_tags(self):
        with tempfile.TemporaryDirectory() as d:
            ed=EDHREC(d)
            first={"container":{"json_dict":{"cardlists":[{"tag":"past2years","cardviews":[{"name":"Green","num_decks":321,"rank":1}],"more":"commanders/year-1.json"}]}}}
            second={"cardviews":[{"name":"Leader","num_decks":20,"rank":2}]}
            tags={"panels":{"taglinks":[{"value":"Landfall","count":10},{"value":"Counters","count":23}]}}
            with patch.object(ed,"get",side_effect=[first,second,tags]):
                ranks,source=ed.ranking()
                self.assertEqual([x["name"] for x in rankings_sort([self.cmd,self.green],ranks)],["Green","Leader"])
                self.assertEqual(ed.tags(self.cmd,ranks)[0],[("Counters",23),("Landfall",10)])
            self.assertIn("cache",ed.ranking()[1])
            self.assertEqual(rank_page(second)[0],second["cardviews"])
            self.assertEqual(tag_extract(tags)[0],("Counters",23))
            with patch.object(ed,"get",side_effect=RuntimeError):
                self.assertEqual(ed.tags(self.green,ranks)[1],"Stimati dal testo")
