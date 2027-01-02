import unittest
from core.deck_math import deck_math, distribution, aggregate_deck_math, at_least
from tests.test_collection import legal

class DeckMathTests(unittest.TestCase):
    def test_exact_probability_and_weighted_curve(self):
        land=legal("land","Island","Basic Land — Island","U",produced_mana=["U"])
        low=legal("a","One","Artifact","",cmc=1)
        high=legal("b","Five","Creature","",cmc=5)
        cmd=legal("c","Commander","Legendary Creature","",cmc=20)
        entries=[(land,"Mazzo",4),(low,"Mazzo",4),(high,"Mazzo",2),(cmd,"Comandante",1),(land,"Sideboard",100)]
        m=deck_math(entries)
        self.assertEqual(m["library"],10)
        self.assertEqual(m["lands"],4)
        self.assertEqual(m["sources"]["U"],4)
        self.assertEqual(m["expected_opening_lands"],2.8)
        self.assertEqual(m["opening_2_4"],round(sum(distribution(10,4,7)[2:5]),2))
        self.assertEqual(m["median_mv"],1)
        self.assertEqual(m["mean_mv"],2.33)
        self.assertEqual(m["low_mv_share"],66.67)
        self.assertEqual(at_least(4,2,2),83.33)
        self.assertEqual(at_least(4,2,2,2),16.67)
        self.assertAlmostEqual(sum(distribution(99,36,7)),100)
    def test_empty_small_and_aggregate(self):
        self.assertIsNone(deck_math([])["opening_2_4"])
        a=legal("a","A",oracle="Draw a card.")
        b=legal("b","B")
        first=[(a,"Mazzo",2),(b,"Sideboard",1)]
        second=[(a,"Mazzo",1),(b,"Mazzo",2)]
        m=deck_math(first)
        self.assertEqual(m["role_opening"]["draw"],100)
        self.assertEqual(m["opening_lands"],[100,0,0])
        agg=aggregate_deck_math([m,deck_math(second)],[first,second])
        self.assertEqual(agg["common_cards"][0],{"name":"A","decks":2,"percent":100})
        self.assertEqual(agg["common_cards"][1]["decks"],1)
        self.assertEqual(aggregate_deck_math([],[])["averages"]["land_share"],None)

if __name__=="__main__":unittest.main()
