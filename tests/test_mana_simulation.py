import unittest
from core.mana_probability import mask,parse_cost
from core.mana_simulation import classify,simulate,trial,virtual_key,payment,cache_key,enters_tapped,projected_land_coverage
from tests.test_collection import legal


def make(name,typ,mana="",oracle="",colors="",**kw):
    return legal(name,name,typ,colors,oracle,mana=mana,**kw)

def land(name="Forest",typ="Basic Land — Forest",**kw):
    return make(name,typ,**kw)

def spell(name,cost,typ="Sorcery",oracle="",**kw):
    return make(name,typ,cost,oracle,**kw)

def run(cards,commanders=(),**kwargs):
    entries=[(c,"Mazzo",q) for c,q in cards]+[(c,"Comandante",1) for c in commanders]
    return simulate(entries,trials=20,**kwargs)

def row(r,name):
    return next(c for c in r["cards"] if c["name"]==name)

class OrderedShuffle:
    def shuffle(self,cards):pass


class ManaSimulationTests(unittest.TestCase):
    def test_exact_matching_never_assigns_one_dual_twice(self):
        cost=parse_cost("{W}{U}")
        self.assertIsNone(payment((mask("WU"),),cost))
        self.assertIsNone(payment((mask("WU"),mask("C")),cost))
        self.assertIsNotNone(payment((mask("WU"),mask("W")),cost))
        self.assertIsNone(payment((mask("U"),mask("U")),parse_cost("{U}{U}{G}")))

    def test_sol_ring_and_dork_are_cast_and_dork_cannot_tap_immediately(self):
        ring=spell("Ring","{1}","Artifact","{T}: Add {C}{C}.")
        elf=spell("Elf","{G}","Creature","{T}: Add {G}.")
        target=spell("Target","{3}")
        r=run([(land(),1),(ring,1),(target,1)])
        self.assertEqual(row(r,"Target")["turns"][:2],[0,100])
        self.assertEqual(row(r,"Target")["baseline_turns"][:2],[0,0])
        t=spell("Green target","{G}{G}")
        d=run([(land(),1),(elf,1),(t,1)])
        self.assertEqual(row(d,"Green target")["turns"][:2],[0,100])

    def test_zero_cost_accelerator_and_ritual_expire(self):
        ritual=spell("Ritual","{B}","Instant","Add {B}{B}{B}.")
        t=spell("Triple","{B}{B}{B}")
        r=run([(land("Swamp","Basic Land — Swamp"),1),(ritual,1),(t,1)])
        self.assertEqual(row(r,"Triple")["turns"][0],100)
        one=classify(ritual);k=virtual_key(classify(spell("Two","{B}{B}")))
        self.assertTrue(one.ritual)
        # A ritual cannot generate a second turn's supply after the first pool expires.
        target=virtual_key(classify(spell("Four","{B}{B}{B}{B}")))
        seq,_,_,_=trial([classify(land("Swamp","Basic Land — Swamp")),one],(k,target),{},OrderedShuffle(),False,True)
        self.assertIn(k,seq[0]);self.assertNotIn(target,seq[-1])

    def test_fetch_searches_remaining_library_and_uses_actual_target(self):
        fetch=classify(land("Fetch","Land",oracle="{T}, Pay 1 life, Sacrifice this land: Search your library for a Plains or Island card, put it onto the battlefield, then shuffle."))
        island=classify(land("Island","Basic Land — Island"))
        filler=classify(spell("Filler","{5}"))
        target=virtual_key(classify(spell("Blue","{U}")))
        seq,_,_,activity=trial([fetch]+[filler]*6+[island],(target,),{mask("U"):1},OrderedShuffle(),False,True)
        self.assertIn(target,seq[0]);self.assertEqual(activity["fetch"],1)
        seq,_,_,_=trial([fetch]+[filler]*7,(target,),{mask("U"):1},OrderedShuffle(),False,True)
        self.assertNotIn(target,seq[-1])
        swamp=classify(land("Swamp","Basic Land — Swamp"))
        seq,_,_,_=trial([fetch]+[filler]*6+[swamp],(target,),{},OrderedShuffle(),False,True)
        self.assertNotIn(target,seq[-1])

    def test_fetch_tapped_target_and_fabled_passage(self):
        fetch=classify(land("Wilds","Land",oracle="{T}, Sacrifice this land: Search your library for a basic land card, put it onto the battlefield tapped, then shuffle."))
        filler=classify(spell("Filler","{5}"));island=classify(land("Island","Basic Land — Island"))
        target=virtual_key(classify(spell("Blue","{U}")))
        seq,_,_,_=trial([fetch]+[filler]*6+[island],(target,),{},OrderedShuffle(),False,True)
        self.assertNotIn(target,seq[0]);self.assertIn(target,seq[1])
        passage=classify(land("Passage","Land",oracle="{T}, Sacrifice this land: Search your library for a basic land card, put it onto the battlefield tapped, then shuffle. Then if you control four or more lands, untap that land."))
        self.assertTrue(passage.land.fetch_untap_four)

    def test_mdfc_is_one_card_and_transform_is_not_land(self):
        m=spell("Modal","{2}{G} // ","Sorcery // Land","",layout="modal_dfc",
                face_types=["Sorcery","Land"],face_oracles=["Draw a card.","This land enters tapped.\n{T}: Add {G}."])
        t=spell("Green","{G}")
        r=run([(m,1),(t,1)])
        self.assertEqual(row(r,"Green")["turns"][:2],[0,100])
        self.assertEqual(row(r,"Green")["baseline_turns"][-1],0)
        self.assertEqual(r["recognized"]["mdfc"],1)
        m["layout"]="transform"
        self.assertIsNone(classify(m).land)
        path=make("Path","Land // Land",layout="modal_dfc",face_types=["Land","Land"],
                  face_oracles=["{T}: Add {W}.","{T}: Add {U}."])
        r=run([(path,1),(spell("Blue","{U}"),1),(spell("Both","{W}{U}"),1)])
        self.assertEqual(row(r,"Both")["turns"][-1],0)
        self.assertTrue(classify(path).alt_land)

    def test_land_search_cultivate_splits_hand_and_battlefield(self):
        ramp=spell("Cultivate","{2}{G}","Sorcery","Search your library for up to two basic land cards, reveal those cards, put one onto the battlefield tapped and the other into your hand, then shuffle.")
        c=classify(ramp)
        self.assertEqual((c.search_count,c.search_hand,c.search_tapped),(2,1,True))
        self.assertEqual(c.search,("basic",))
        self.assertEqual(classify(spell("Reach","{1}{G}","Sorcery","Search your library for a basic land card, put it onto the battlefield tapped, then shuffle.")).search_count,1)

    def test_command_identity_signet_treasure_reduction_and_conditions(self):
        signet=spell("Signet","{2}","Artifact","{T}: Add one mana of any color in your commander's color identity.")
        self.assertEqual(classify(signet,mask("WU")).units,(mask("WU"),))
        self.assertFalse(classify(signet).units)
        conditional=spell("Conditional","{0}","Artifact","{T}: Add {C}. Activate only if you control three artifacts.")
        self.assertFalse(classify(conditional).units)
        restricted=spell("Restricted","{0}","Artifact","{T}: Add {C}.\nSpend this mana only to cast artifact spells.")
        self.assertFalse(classify(restricted).units)
        treasure=spell("Treasure","{0}","Sorcery","Create a Treasure token.")
        reducer=spell("Reducer","{0}","Artifact","Creature spells you cast cost {1} less to cast.")
        r=run([(land(),1),(treasure,1),(reducer,1),(spell("Creature","{1}{G}","Creature"),1)])
        self.assertEqual(row(r,"Creature")["turns"][0],100)
        self.assertEqual(r["recognized"]["treasure"],1)
        self.assertEqual(r["recognized"]["reducer"],1)
        shock=classify(land("Shock","Land — Forest Island",oracle="As this land enters, you may pay 2 life. If you don't, it enters tapped."))
        self.assertFalse(enters_tapped(shock.land,[]))

    def test_signet_consumes_activation_mana(self):
        signet=spell("Signet","{2}","Artifact","{1}, {T}: Add {U}{R}.")
        t=spell("Target","{U}{R}")
        x=classify(signet)
        self.assertEqual(x.activation,parse_cost("{1}"))
        r=run([(land(),2),(signet,1),(t,1)])
        self.assertEqual(row(r,"Target")["turns"][:3],[0,0,100])
        self.assertEqual(r["recognized"]["filter"],1)
    def test_ancient_tomb_and_painland_self_damage(self):
        tomb=classify(land("Ancient Tomb","Land",oracle="{T}: Add {C}{C}. Ancient Tomb deals 2 damage to you."))
        self.assertEqual(tomb.land.units,(mask("C"),mask("C")))
        pain=classify(land("Painland","Land",oracle="{T}: Add {C}.\n{T}: Add {W} or {U}. Painland deals 1 damage to you."))
        self.assertEqual(pain.land.units,(mask("CWU"),))
        city=classify(land("City","Land",oracle="When you play another land, sacrifice this land.\n{T}: Add {C}{C}."))
        self.assertFalse(city.land.units)
    def test_projection_caps_fetches_by_real_targets(self):
        fetch=land("Fetch","Land",oracle="{T}, Sacrifice this land: Search your library for a Plains or Island card, put it onto the battlefield, then shuffle.")
        island=land("Island","Basic Land — Island")
        available,known=projected_land_coverage([(fetch,"Mazzo",4),(island,"Mazzo",1)])
        self.assertAlmostEqual(available["U"],.8)
        self.assertAlmostEqual(known,.8)
        self.assertEqual(available["W"],0)
        unavailable,known=projected_land_coverage([(fetch,"Mazzo",4),(island,"Sideboard",1)])
        self.assertEqual(sum(unavailable.values()),0)
        self.assertEqual(known,0)
    def test_simulation_matches_exact_dual_examples_within_sampling_interval(self):
        dual=land("Dual","Land",produced_mana=["W","U"])
        white=land("Plains","Basic Land — Plains")
        blue=land("Island","Basic Land — Island")
        colorless=land("Wastes","Basic Land",produced_mana=["C"])
        target=spell("Target","{W}{U}")
        for cards,exact in [([(dual,4),(white,16),(blue,16),(target,63)],76.69),
                            ([(dual,20),(colorless,16),(target,63)],57.97)]:
            result=simulate([(c,"Mazzo",q) for c,q in cards])
            lo,hi=result["cards"][0]["interval"]
            self.assertLessEqual(lo,exact)
            self.assertGreaterEqual(hi,exact)

    def test_paired_baseline_and_reproducibility(self):
        e=[(land(), "Mazzo", 36),(spell("Spell","{2}{G}"),"Mazzo",63)]
        a=simulate(e,trials=50);b=simulate(e,trials=50)
        self.assertEqual(a,b);self.assertEqual(a["benefit"],0)
        self.assertEqual(a["score"],a["paired_baseline"])
        self.assertEqual(a["covered"],63)
        r=a["cards"][0];self.assertAlmostEqual(r["probability"]+r["mana_screw"]+r["color_screw"],100,places=1)
        self.assertTrue(all(x<=y for x,y in zip(r["turns"],r["turns"][1:])))
        self.assertEqual(cache_key(e,True),cache_key([(dict(c,price=99),z,q) for c,z,q in e],True))
        self.assertNotEqual(cache_key(e,True),cache_key(e,False))

if __name__=="__main__":unittest.main()
