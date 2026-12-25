import unittest
from practice.tokens import token_specs,token_label,related_token_parts,fetch_related,may_have_related
from practice.rehearsal import Rehearsal,FIELD,GRAVE,CREATURE_LANE,SUPPORT_LANE
from tests.test_rehearsal import FOREST
from core.catalog import compact

class TokenTests(unittest.TestCase):
    def test_soldier_and_qty(self):
        spec=token_specs({"oracle":"When Test enters, create two 1/1 white Soldier creature tokens with vigilance."})[0]
        self.assertEqual((spec["name"],spec["pt"],spec["colors"],spec["qty"]),("Soldier","1/1","W",2))
        self.assertEqual(spec["oracle"],"vigilance")
        self.assertIn("Soldato",token_label(spec))
    def test_multiple_and_artifact(self):
        specs=token_specs({"oracle":"Create a 1/1 red Goblin creature token and a 2/2 blue and black Zombie creature token. Create three Treasure tokens."})
        self.assertEqual([(s["name"],s["pt"],s["qty"]) for s in specs],[("Goblin","1/1",1),("Zombie","2/2",1),("Treasure","",3)])
        self.assertEqual(specs[1]["colors"],"UB")
        self.assertEqual(specs[2]["type"],"Token Artifact — Treasure")
    def test_tapped_artifact_creature(self):
        s=token_specs({"oracle":"Create a tapped 1/1 colorless Servo artifact creature token."})[0]
        self.assertTrue(s["tapped"]);self.assertIn("Artifact Creature",s["type"])
        g=Rehearsal([(FOREST,"Mazzo",30)]);g.keep()
        g.token(s["name"],s["type"],s["pt"],2,{"colors":s["colors"],"oracle":s["oracle"],"token_tapped":True})
        self.assertEqual(len(g.field_cards(CREATURE_LANE)),2)
        p=g.field_cards(CREATURE_LANE)[0];self.assertTrue(p.tapped)
        g.next_turn(False);self.assertFalse(p.tapped)
        g.move(p.uid,GRAVE);self.assertEqual(len(g.field_cards(CREATURE_LANE)),1)
        g.token("Treasure","Token Artifact — Treasure","",1)
        self.assertEqual(len(g.field_cards(SUPPORT_LANE)),1)
    def test_reference_not_creation(self):
        self.assertEqual(token_specs({"oracle":"Whenever you create a 1/1 white Soldier creature token, draw a card."}),[])
        self.assertEqual(token_specs({"oracle":"Soldier tokens you control get +1/+1."}),[])
        self.assertTrue(may_have_related({"oracle":"Investigate."}))
    def test_related_scryfall(self):
        raw={"id":"a","name":"Example","all_parts":[{"component":"token","id":"t","name":"Soldier","type_line":"Token Creature — Soldier"},{"component":"combo_piece","id":"x","type_line":"Creature"}]}
        parts=related_token_parts(raw);self.assertEqual(len(parts),1)
        c=compact({"id":"t","name":"Soldier","type_line":"Token Creature — Soldier","power":"1","toughness":"1","colors":["W"],"image_uris":{"png":"https://cards.scryfall.io/png/test.png"}})
        class API:
            def resolve_identifiers(self,ids):
                self.ids=ids;return [c,c]
        api=API();specs=fetch_related({"name":"Example","oracle":"Create two 1/1 white Soldier creature tokens.","token_parts":parts},api)
        self.assertEqual(api.ids,[{"id":"t"}]);self.assertEqual(len(specs),1)
        self.assertEqual(specs[0]["qty"],2);self.assertEqual(specs[0]["metadata"]["images"],c["images"])
        self.assertEqual(compact(raw)["token_parts"],parts)
