import tempfile
import unittest
from pathlib import Path
from core.catalog import DB, compact, parse_list, make_import, Scryfall
from unittest.mock import patch

def card(id,name,kind,cmc,colors="",oracle="",faces=None):
    return compact({"id":id,"oracle_id":id,"name":name,"type_line":kind,"cmc":cmc,
                    "color_identity":list(colors),"mana_cost":"{1}","oracle_text":oracle,
                    "rarity":"rare","card_faces":faces or []})

SOL=card("sol","Sol Ring","Artifact",1,oracle="Add {C}{C}.")
KOZ=card("koz","Kozilek, the Great Distortion","Legendary Creature — Eldrazi",10)
RAMP=card("ramp","Rampant Growth","Sorcery",2,"G",oracle="Search your library for a basic land card.")
SPLIT=card("split","Fire // Ice","Instant // Instant",4,"UR",faces=[{"name":"Fire","mana_cost":"{1}{R}"},{"name":"Ice","mana_cost":"{1}{U}"}])

class TestStudio(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=DB(Path(self.temp.name)/"test.sqlite")
        self.db.upsert([SOL,KOZ,RAMP,SPLIT])
        self.deck=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("AGG","Commander"))
    def tearDown(self):self.temp.cleanup()
    def test_parse(self):
        rows,bad=parse_list("Commander\n1 Kozilek, the Great Distortion\nDeck\n1x Sol Ring (CMM) 396\n3 Wastes|OGW|1\nSideboard\n1 Rampant Growth\nSB: 2 Forest\n0 Island")
        self.assertEqual(rows,[(1,KOZ["name"],"Comandante"),(1,"Sol Ring","Mazzo"),(3,"Wastes","Mazzo"),(1,"Rampant Growth","Sideboard"),(2,"Forest","Sideboard")])
        self.assertEqual(bad,["0 Island"])
    def test_offline(self):
        self.assertEqual(self.db.offline("t:artifact id:c mv<=1")[0],[SOL])
        self.assertEqual(self.db.offline('t:sorcery id:g o:"basic land"')[0],[RAMP])
        self.assertEqual(self.db.offline("-t:artifact id:c")[0],[KOZ])
        self.assertEqual(self.db.find("ice"),SPLIT)
        self.assertEqual(self.db.find("SOL RING"),SOL)
        with self.assertRaises(ValueError):self.db.offline("f:unknown")
    def test_import(self):
        class Fake:
            def resolve(self,names):
                self.names=names
                return [card("w","Wastes","Basic Land",0)]
        api=Fake()
        found,missing,error=make_import(self.db,api,"Commander\n1 Kozilek, the Great Distortion\nDeck\n1 Sol Ring\n2 Wastes\n1 Carta sconosciuta",True)
        self.assertEqual(api.names,["Wastes","Carta sconosciuta"])
        self.assertEqual(len(found),3);self.assertEqual(len(missing),1);self.assertIsNone(error)
        self.db.add_many(self.deck,[(i,z,q) for i,z,q,_ in found])
        self.db.add_many(self.deck,[("sol","Mazzo",1)])
        self.assertEqual(sum(q for c,z,q in self.db.deck_entries(self.deck)),5)
        self.db.move(self.deck,"sol","Mazzo","Sideboard",2)
        self.assertIn((SOL,"Sideboard",2),self.db.deck_entries(self.deck))
    def test_shared_and_delete(self):
        second=self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Altro","Modern"))
        self.db.add_many(self.deck,[("sol","Mazzo",1)]);self.db.add_many(second,[("sol","Mazzo",4)])
        self.db.write("DELETE FROM decks WHERE id=?",(self.deck,))
        self.assertEqual(self.db.deck_entries(second),[(SOL,"Mazzo",4)])
        self.assertEqual(self.db.catalog_count(),4)
    def test_collection_batch(self):
        api=Scryfall()
        with patch.object(api,"request",return_value={"data":[]}) as req:
            api.resolve(["name "+str(i) for i in range(151)])
            self.assertEqual([len(c.args[1]["identifiers"]) for c in req.call_args_list],[75,75,1])
    def test_persistence(self):
        self.db.add_many(self.deck,[("koz","Comandante",1)])
        reopened=DB(self.db.path)
        self.assertEqual(reopened.deck_entries(self.deck),[(KOZ,"Comandante",1)])
if __name__=="__main__":unittest.main()
