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
    def test_near_order_by_missing_percentage_and_count_copies(self):
        def combo(ident,uses):
            return {"id":ident,"uses":[{"name":n,"quantity":q} for n,q in uses],"results":["Win the game"]}
        entries=[*self.entries,(legal("extra","Extra","Artifact","G"),"Mazzo",1)]
        rows=[
            combo("two",[("Leader",1),("Piece B",1)]),
            combo("three",[("Leader",1),("Piece A",1),("Piece B",1)]),
            combo("four",[("Leader",1),("Piece A",1),("Vanilla",1),("Piece B",1)]),
            combo("six",[("Leader",1),("Piece A",1),("Vanilla",1),("Extra",1),("Piece B",2)]),
            combo("three_copies",[("Leader",1),("Forest",1),("Piece B",2)]),
        ]
        _,near,_=assess_combos(entries,{"near_combos":rows})
        self.assertEqual([c["id"] for c in near],["four","three","six","two","three_copies"])
        self.assertEqual([(c["missing_count"],c["pieces"],c["missing_percent"]) for c in near],
                         [(1,4,25.),(1,3,33.33),(2,6,33.33),(1,2,50.),(2,4,50.)])
        self.assertEqual(near[2]["missing"],[{"name":"Piece B","quantity":2}])
        # Moving a missing card into the main deck immediately changes proximity.
        _,near,_=assess_combos(entries+[(self.b,"Mazzo",1)],{"near_combos":rows})
        self.assertEqual([c["id"] for c in near],["six","three_copies"])
        self.assertEqual(near[0]["missing_percent"],16.67)
    def test_collection_completion_all_missing_copies_and_aliases(self):
        from core.catalog import DB
        from services.combo_model import collection_completion
        with tempfile.TemporaryDirectory() as tmp:
            db=DB(Path(tmp)/"test.sqlite")
            self.a["aliases"]=["Alternate A"]
            db.upsert([self.a,self.b])
            rows=[{"id":"a","missing":[{"name":"Alternate A","quantity":1},{"name":"Piece A","quantity":1}]},
                  {"id":"b","missing":[{"name":"Piece B","quantity":1}]},
                  {"id":"both","missing":[{"name":"Piece A","quantity":1},{"name":"Piece B","quantity":1}]},
                  {"id":"unknown","missing":[{"name":"Not in catalogue","quantity":1}]}]
            for counts,expected in [(None,[None]*4),({"a":1},[False,False,False,False]),({"a":2,"b":1},[True,True,True,False])]:
                self.assertEqual([c["collection_completable"] for c in collection_completion(db,rows,counts)],expected)
    def test_power_provisional_status(self):
        from services.deck_power import evaluate
        entries=[(self.cmd,"Comandante",1),(self.land,"Mazzo",99)]
        for remote,expected in [(None,True),({"status":"pending","near_combos":[self.combo]},True),
            ({"status":"unavailable"},True),({"status":"ok","combos":[],"cache_stale":True},True),({"status":"ok","combos":[]},False)]:
            with self.subTest(remote=remote):
                a=evaluate(entries,"Commander",remote)
                self.assertIsNotNone(a["power"]);self.assertEqual(a["power_provisional"],expected)
                self.assertTrue(a["power_status"])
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

        # Isolate the recognizer from actual deck contents: every other feature is unchanged.
        from services.power_model import card_signals
        results=[]
        for recognized in range(7):
            def signals(name,*args):
                v=card_signals(name,*args)
                return (*v[:3],int(name in fast[:recognized]),*v[4:])
            with patch("services.power_model.card_signals",side_effect=signals):
                result=measure(turbo,evidence)
            self.assertEqual(result["score_factors"]["fast_mana"],recognized)
            results.append(result["value"])
        self.assertGreater(results[0],6.4)
        self.assertEqual(results,sorted(results))
        self.assertLessEqual(max(b-a for a,b in zip(results,results[1:])),.4)
        print("Fast mana recognition 0–6:",results)

    def test_strategy_speed_without_fast_mana(self):
        def card(i,name,kind,oracle,mv=2):
            c=legal(i,name,kind,"G",oracle,cmc=mv);c["mana"]="{G}" if mv==1 else "{"+str(mv-1)+"}{G}";return c
        land=legal("land","Forest","Basic Land — Forest","G",cmc=0);land["produced_mana"]=["G"]
        def deck(strategy,slow=False):
            leaders={"landfall":"Whenever a land enters the battlefield under your control, draw a card.",
                     "tokens":"Whenever you create a token, draw a card.",
                     "combo":"Whenever you cast a spell, draw a card."}
            base=[(card("cmd",strategy,"Legendary Creature",leaders[strategy],3),"Comandante",1),(land,"Mazzo",36)]
            slots=[("Creature","{T}: Add {G}.",1)]*10
            slots += [("Instant","Destroy target artifact or enchantment.",2)]*10
            slots += [("Sorcery","Search your library for a card, put it into your hand, then shuffle.",2)]*6
            roles={"landfall":[("Sorcery","Search your library for a basic land card, put it onto the battlefield, then shuffle.",2),("Creature","Whenever a land enters the battlefield under your control, draw a card.",2)],
                   "tokens":[("Creature","Create a creature token.",2),("Creature","Whenever you create a token, draw a card.",2)],
                   "combo":[("Creature","Draw two cards.",2),("Creature","Whenever you draw a card, create a token.",2)]}
            slots += [roles[strategy][i%2] for i in range(35)]
            base += [(card(str(i),strategy+str(i),kind,oracle,6 if slow else mv),"Mazzo",1) for i,(kind,oracle,mv) in enumerate(slots)]
            base += [(self.a,"Mazzo",1),(self.b,"Mazzo",1)]
            return base
        for strategy in ("landfall","tokens","combo"):
            with self.subTest(strategy=strategy):
                remote={"combos":[self.combo]} if strategy=="combo" else None
                quick=measure(deck(strategy),remote);slow=measure(deck(strategy,True),remote)
                self.assertEqual(quick["score_factors"]["fast_mana"],0)
                self.assertGreater(quick["score_factors"]["effective_speed"],slow["score_factors"]["effective_speed"])
                self.assertGreater(quick["value"],slow["value"])
                if strategy=="combo":self.assertGreater(quick["value"],6.4)
                print(strategy,quick["value"],slow["value"])
