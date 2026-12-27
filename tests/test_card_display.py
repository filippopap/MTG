import tempfile,time,unittest
from pathlib import Path
from unittest.mock import Mock
from core.catalog import DB,compact
from shared.card_display import market_metadata,price_text,game_changer_text,market_total,market_value_label,enrich_cards,save_columns,load_columns,needs_refresh
from shared.deck_stats import suggestion_rows,expand_recommendations
from tests.test_collection import legal

class MarketTests(unittest.TestCase):
    def test_metadata_and_value(self):
        m=market_metadata({"prices":{"eur":"2.50","eur_foil":"5.01"},"game_changer":False})
        self.assertEqual(price_text(m["price_eur"]),"€ 2,50")
        self.assertEqual(game_changer_text(m),"No")
        self.assertEqual(game_changer_text({}),"—")
        self.assertEqual(price_text(None),"—")
        self.assertEqual(price_text("0"),"€ 0,00")
        self.assertEqual(market_total([(m,"Mazzo",2),({},"Mazzo",3)]),(5,2,5))
        self.assertFalse(needs_refresh(m))
    def test_list_value_coverage(self):
        self.assertEqual(market_value_label([({"price_eur":"1.25"},"Mazzo",4),({},"Mazzo",2)]),"€ 5,00 (parziale) · 4/6 copie quotate")
        self.assertEqual(market_value_label([({"price_eur":"0"},"Mazzo",2)]),"€ 0,00 · 2/2 copie quotate")
        self.assertEqual(market_value_label([({},"Mazzo",2)]),"— (parziale) · 0/2 copie quotate")
    def test_columns_and_prints(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=DB(Path(tmp)/"test.db")
            save_columns(db,"editor",["Nome","Cardmarket €"])
            self.assertEqual(load_columns(db,"editor",["Nome","Tipo","Cardmarket €"],["Nome","Tipo"]),["Nome","Cardmarket €"])
            c=legal("a","Alpha");c.update(printing_id="original",price_eur="1.00")
            db.upsert([c])
            other={**c,"printing_id":"other","price_eur":"9.00","game_changer":True}
            api=Mock();api.resolve_identifiers.return_value=[other]
            updated,error=enrich_cards(db,api,[c],force=True)
            self.assertEqual(updated["a"]["price_eur"],"1.00")
            self.assertTrue(updated["a"]["game_changer"])
            self.assertEqual(api.resolve_identifiers.call_args.args[0],[{"id":"original"}])
            api.resolve_identifiers.return_value=[{**c,"price_eur":"2.00","market_checked_at":int(time.time())}]
            enrich_cards(db,api,[c],force=True)
            self.assertEqual(db.find("Alpha")["price_eur"],"2.00")
    def test_suggestions(self):
        leader=legal("cmd","Leader","Legendary Creature","G")
        a=legal("a","A","Artifact Creature","G")
        b=legal("b","B","Creature","G")
        c=legal("c","C","Land","G")
        d=legal("d","D","Creature","R")
        e=legal("e","E","Creature","G");e["legalities"]["commander"]="banned"
        f=legal("f","F","Creature","G")
        cards={x["name"].lower():x for x in [a,b,c,d,e,f]}
        rows={k:{"name":x["name"],"pct":i*10,"num":i} for i,(k,x) in enumerate(cards.items())}
        entries=[(leader,"Comandante",1),(b,"Maybeboard",1)]
        def names(kind="Tutte"):return [x[0] for x in suggestion_rows(rows,cards,entries,"Commander",kind)]
        self.assertEqual(names(),["f","c","a"])
        self.assertEqual(names("Creature"),["f","a"])
        self.assertEqual(names("Artefatti"),["a"])
        self.assertEqual(names("Terre"),["c"])
    def test_pagination(self):
        section={"tag":"creatures","cardviews":[{"name":"A"}],"more":"more.json"}
        data={"container":{"json_dict":{"cardlists":[section]}}}
        service=Mock();service.get.return_value={"cardviews":[{"name":"B"}]}
        expand_recommendations(service,data,lambda _:None)
        self.assertEqual([x["name"] for x in section["cardviews"]],["A","B"])
        self.assertNotIn("more",section)
