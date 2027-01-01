import unittest,tempfile
from pathlib import Path
from core.catalog import DB
from core.card_tags import automatic,effective,update
from core.layout import grouped_payload
from core.local_query import compile_query
from shared.deck_stats import deck_metrics
from services.power_model import features,measure
from tests.test_collection import legal

class CardTagsTests(unittest.TestCase):
    def test_multi_roles_and_negation(self):
        c=legal("x","Test","Artifact","","{T}: Add {G}. Draw a card. Untap target creature. Put a +1/+1 counter on target creature.")
        self.assertTrue({"Ramp","Pescata","STAP","Segnalini","Abilità TAP"}<=set(automatic(c)))
        self.assertNotIn("TAP",automatic(c))
        c["tag_removed"]=["Ramp"];c["tag_added"]=["Custom"]
        self.assertNotIn("Ramp",effective(c));self.assertIn("Custom",effective(c))
        self.assertNotIn("ramp",features(c)[1])
        self.assertTrue(compile_query('tag:"Abilità TAP" -tag:Ramp')(c))
        groups=grouped_payload({"x":(c,"Mazzo",1)},dict(group="Etichetta",sort="Nome",direction="Crescente"),multi_tags=True)
        self.assertEqual({g["label"] for g in groups},set(effective(c)))
    def test_land_mana_abilities_are_not_utility_tags(self):
        for oracle in (
            "This land enters tapped.\n{T}: Add {G}.",
            "This land enters the battlefield tapped.\n{T}, Pay 1 life: Add {U} or {B}.",
            "This land enters tapped.\n{1}, {T}: Add two mana of any one color.",
            "This land enters tapped.\n{T}: Add {C}. This land deals 1 damage to you.",
            "This land enters tapped.\n{T}: Add an amount of {G} equal to the number of creatures you control.",
        ):
            with self.subTest(oracle=oracle):
                card=legal("land","Mana land","Land","G",oracle)
                labels=automatic(card)
                self.assertNotIn("Abilità TAP",labels)
                self.assertNotIn("Entra TAPpata",labels)
                self.assertFalse(compile_query('tag:"Abilità TAP"')(card))
                self.assertFalse(compile_query('tag:"Entra TAPpata"')(card))
        basic=legal("dual","Tapped dual","Land — Forest Island","GU","This land enters tapped.")
        self.assertNotIn("Entra TAPpata",automatic(basic))
        implicit=legal("implicit","Mana source","Land","G","This land enters tapped.",produced_mana=["G"])
        self.assertNotIn("Entra TAPpata",automatic(implicit))
        card["tag_added"]=["Abilità TAP","Entra TAPpata"]
        self.assertTrue({"Abilità TAP","Entra TAPpata"}<=set(effective(card)))

    def test_land_utility_tap_and_other_card_types_remain_tagged(self):
        utility=legal("u","Utility land","Land","","This land enters tapped.\n{T}: Add {C}.\n{2}, {T}: Draw a card.")
        self.assertTrue({"Pescata","Abilità TAP"}<=set(automatic(utility)))
        self.assertNotIn("Entra TAPpata",automatic(utility))
        fetch=legal("f","Fetch land","Land","","This land enters tapped.\n{T}, Sacrifice this land: Search your library for a land card.")
        self.assertTrue({"Tutor","Entra TAPpata","Abilità TAP"}<=set(automatic(fetch)))
        targeted=legal("t","Targeted land","Land","","{T}: Target player adds {G}.")
        self.assertIn("Abilità TAP",automatic(targeted))
        rock=legal("r","Mana rock","Artifact","","This artifact enters tapped.\n{T}: Add {C}.")
        self.assertTrue({"Abilità TAP","Entra TAPpata","Ramp"}<=set(automatic(rock)))
        mdfc=legal("m","Two faces","Creature // Land","G","{T}: Draw a card.\n\nThis land enters tapped.\n{T}: Add {G}.")
        self.assertIn("Abilità TAP",automatic(mdfc))
        self.assertNotIn("Entra TAPpata",automatic(mdfc))
        mdfc["oracle"]="Flying\n\nThis land enters tapped.\n{T}: Add {G}."
        self.assertNotIn("Abilità TAP",automatic(mdfc))
        self.assertNotIn("Entra TAPpata",automatic(mdfc))

    def test_distribution_scope_and_quantities(self):
        c=legal("x","Test","Artifact","","Draw a card. Untap target creature.")
        plain=legal("y","Plain","Creature","G")
        rows=[(c,"Mazzo",2),(plain,"Comandante",1),(c,"Sideboard",3)]
        self.assertEqual(deck_metrics(rows,{})["role_tags"],{"Pescata":2,"STAP":2,"Senza etichetta":1})
        self.assertEqual(deck_metrics(rows,{},"Sideboard")["role_tags"],{"Pescata":3,"STAP":3})
        self.assertEqual(deck_metrics(rows,{})["total"],3)
    def test_persistence_history_and_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=DB(Path(tmp)/"studio.sqlite3")
            c=legal("a","A","Artifact","","Draw a card.");db.upsert([c])
            update(db,"a",["Custom"],"Alice")
            fresh=legal("a","A","Artifact","","Draw a card. Untap target creature.")
            db.upsert([fresh]);self.assertEqual(set(effective(db.find("A"))),{"Custom","STAP"})
            self.assertEqual(db.rows("SELECT actor FROM card_tag_history")[0]["actor"],"Alice")
    def test_untap_synergy(self):
        cmd=legal("c","Commander","Legendary Creature","G","Untap target creature you control.")
        en=legal("a","Tap ability","Creature","G","{T}: Draw a card.")
        neutral=legal("b","Neutral","Creature","G")
        basic=legal("l","Forest","Basic Land — Forest","G")
        a=measure([(cmd,"Comandante",1),(basic,"Mazzo",98),(neutral,"Mazzo",1)])
        b=measure([(cmd,"Comandante",1),(basic,"Mazzo",98),(en,"Mazzo",1)])
        self.assertGreater(b["synergy"],a["synergy"])
