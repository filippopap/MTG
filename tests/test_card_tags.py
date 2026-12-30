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
