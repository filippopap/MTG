import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from services.combo_model import assess_combos,wincons
from services.deck_power import Spellbook
from services.power_model import measure
from services.deck_improve import simulate
from tests.test_collection import legal

class ComboModelTest(unittest.TestCase):
    def setUp(self):
        self.cmd=legal("cmd","Leader","Legendary Creature","G")
        self.a=legal("a","Piece A","Artifact","G",cmc=1)
        self.b=legal("b","Piece B","Artifact","G",cmc=1)
        self.cut=legal("cut","Vanilla","Creature","G",cmc=3)
        self.land=legal("forest","Forest","Basic Land — Forest","G")
        self.entries=[(self.cmd,"Comandante",1),(self.land,"Mazzo",97),(self.a,"Mazzo",1),(self.cut,"Mazzo",1),(self.b,"Maybeboard",1)]
        self.combo={"id":"ab","uses":[{"name":"Piece A","quantity":1},{"name":"Piece B","quantity":1}],"results":["Win the game"]}
        self.remote={"status":"ok","combos":[],"near_combos":[self.combo]}
    def test_completion_and_preview(self):
        complete,near,quality=assess_combos(self.entries,self.remote)
        self.assertEqual((len(complete),len(near),quality),(0,1,0))
        self.assertEqual(near[0]["missing"],[{"name":"Piece B","quantity":1}])
        new,summary=simulate(self.entries,[(self.b,self.cut)],"Maybeboard",remote=self.remote)
        self.assertTrue(summary["improves"])
        self.assertEqual(summary["after"]["value"],measure(new,self.remote)["value"])
        complete,near,quality=assess_combos(new,self.remote)
        self.assertEqual(len(complete),1);self.assertGreater(quality,0)
        self.assertEqual(wincons(new,complete)[0]["certainty"],"Combo decisiva")
    def test_quality_and_templates(self):
        new=[*self.entries,(self.b,"Mazzo",1)]
        cheap=assess_combos(new,self.remote)[2]
        expensive={"near_combos":[{**self.combo,"mana":"{10}","notable_prerequisites":"condition"}]}
        self.assertLess(assess_combos(new,expensive)[2],cheap)
        self.assertEqual(assess_combos(new,{"combos":[{**self.combo,"templates":["any card"]}]})[2],0)
        invalid={**self.combo,"uses":[{"name":"Piece A","must_be_commander":True},{"name":"Piece B"}]}
        self.assertEqual(assess_combos(new,{"combos":[invalid]})[2],0)
    def test_spellbook_near_cache(self):
        variant={"id":"ab","uses":[{"card":{"name":"Piece A"}},{"card":{"name":"Piece B"}}],"produces":[{"feature":{"name":"Win the game"}}]}
        with tempfile.TemporaryDirectory() as tmp:
            sb=Spellbook(Path(tmp))
            with patch.object(sb,"post",side_effect=[{"results":{"included":[],"almostIncluded":[variant]}},{}]):
                data=sb.analyze(self.entries)
            self.assertEqual(data["near_combos"][0]["id"],"ab")
            self.assertEqual(len(assess_combos(self.entries,data)[1]),1)
            new=[*self.entries,(self.b,"Mazzo",1)]
            sb.seed(new,data);self.assertIsNone(sb.cached(new))
            self.assertEqual(len(assess_combos(new,sb.cached(new,allow_stale=True))[0]),1)
    def test_competitive_scale(self):
        def card(i,name,kind,oracle,mv=2):return legal(i,name,kind,"G",oracle,cmc=mv)
        cmd=card("cmd","Leader","Legendary Creature","Whenever you cast a spell, draw a card.")
        lands=card("forest","Forest","Basic Land — Forest","",0);lands["produced_mana"]=["G"]
        entries=[(cmd,"Comandante",1),(lands,"Mazzo",36)]
        casual=entries+[(card(str(i),"Casual "+str(i),"Creature","Flying." if i%2 else "When this enters, draw a card.",4),"Mazzo",1) for i in range(63)]
        fast=["Sol Ring","Mana Vault","Chrome Mox","Mox Diamond","Mox Amber","Mox Opal"]
        turbo=entries+[(card("fast"+str(i),n,"Artifact","{T}: Add {G}{G}.",1),"Mazzo",1) for i,n in enumerate(fast)]
        turbo += [(card("t"+str(i),"Tutor "+str(i),"Sorcery","Search your library for a card, put it into your hand, then shuffle.",1),"Mazzo",1) for i in range(6)]
        turbo += [(card("i"+str(i),"Interaction "+str(i),"Instant","Counter target spell.",1),"Mazzo",1) for i in range(12)]
        turbo += [(card("o"+str(i),"Other "+str(i),"Creature","Draw two cards." if i%3==0 else "Whenever you draw a card, create a token."),"Mazzo",1) for i in range(37)]
        turbo += [(self.a,"Mazzo",1),(self.b,"Mazzo",1)]
        evidence={"combos":[self.combo]}
        self.assertLess(measure(casual)["value"],6)
        self.assertGreater(measure(turbo,evidence)["value"],9)
        self.assertGreater(measure(turbo,evidence)["value"],measure(turbo)["value"])
