import unittest
from itertools import combinations
from core.mana_probability import parse_cost, probability, mask, mana_analysis, source_groups
from tests.test_collection import legal

class ManaProbabilityTests(unittest.TestCase):
    def test_dual_sources_are_not_two_lands(self):
        cost=parse_cost("{W}{U}")
        first=tuple(sorted([(mask("WU"),4),(mask("W"),16),(mask("U"),16)]))
        second=tuple(sorted([(mask("WU"),20),(mask("C"),16)]))
        self.assertAlmostEqual(probability(99,first,cost,2,9),76.69,places=2)
        self.assertAlmostEqual(probability(99,second,cost,2,9),57.97,places=2)
        self.assertEqual(probability(3,((mask("WU"),1),),cost,2,3),0)
        self.assertEqual(probability(3,((mask("WU"),2),),cost,1,3),0)

    def test_generic_repeated_hybrid_and_colorless(self):
        groups=tuple(sorted([(mask("B"),2),(mask("C"),1)]))
        self.assertEqual(probability(3,groups,parse_cost("{1}{B}{B}"),3,3),100)
        self.assertEqual(probability(3,groups,parse_cost("{C}{C}"),2,3),0)
        self.assertEqual(probability(3,groups,parse_cost("{W/B}{B}"),2,3),100)
        self.assertIsNone(parse_cost("{2/W}{B}"))
        self.assertIsNone(parse_cost("{X}{G}"))
        self.assertIsNone(parse_cost("{S}"))
        self.assertIsNone(parse_cost("{B/P}"))

    def test_exact_probability_against_small_enumeration(self):
        # Exhaustive reference uses all subsets of 3 independently drawn cards.
        from itertools import permutations
        pool=[mask("WU"),mask("W"),mask("U"),mask("C"),0,0]
        groups=tuple(sorted((m,pool.count(m)) for m in set(pool) if m))
        cost=parse_cost("{1}{W}{U}")
        good=sum(any(a&mask("W") and b&mask("U") and c for a,b,c in permutations(draw)) for draw in combinations(pool,3))
        self.assertAlmostEqual(probability(6,groups,cost,3,3),100*good/20)

    def test_profile_and_tapped_land_options(self):
        dual=legal("dual","Dual","Land","WU","This land enters tapped.",produced_mana=["W","U"])
        island=legal("i","Island","Basic Land — Island","U")
        spell=legal("s","Spell","Instant","WU",mana="{W}{U}",cmc=2)
        cmd=legal("cmd","Leader","Legendary Creature","WU",mana="{W}{U}",cmc=2)
        unknown=legal("x","Unknown","Creature","",mana="{X}")
        entries=[(dual,"Mazzo",1),(island,"Mazzo",1),(spell,"Mazzo",1),(unknown,"Mazzo",1),(cmd,"Comandante",1)]
        m=mana_analysis(entries)
        self.assertEqual(m["library"],4)
        self.assertEqual(m["score"],100)
        self.assertEqual(m["covered"],1)
        self.assertEqual(m["total"],2)
        self.assertEqual(mana_analysis(entries,turn=1)["score"],0)
        self.assertEqual(mana_analysis(entries,exclude_tapped=True)["score"],0)
        self.assertEqual(m["commander_probability"],100)
        self.assertEqual(source_groups(entries,True),((mask("U"),1),))

if __name__=="__main__":unittest.main()
