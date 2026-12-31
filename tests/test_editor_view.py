import tempfile,unittest,json
from types import SimpleNamespace
from unittest.mock import Mock
from pathlib import Path
from shared.editor_view import DEFAULTS,group_entries,group_key,card_color,load_layout,save_layout,tile_lines,tile_height,CardGrid
from core.catalog import DB,compact

def card(name,kind,mv=0,price=None,color="",rarity="common"):
    return {"id":name,"name":name,"type":kind,"cmc":mv,"price_eur":price,"card_colors":color,"rarity":rarity}

class EditorLayoutTests(unittest.TestCase):
    def setUp(self):
        self.cards=[card("Elf","Artifact Creature — Elf Druid",2,"4.25","G","rare"),card("Island","Basic Land — Island",0,"0.12","","common"),card("Spell","Instant",1,None,"U","uncommon"),card("Bear","Creature — Bear",2,"1.43","G","common"),card("Angel","Creature — Angel",5,"10.00","W","mythic")]
        self.entries={c["id"]:(c,"Mazzo",3 if c["name"]=="Island" else 1) for c in self.cards}
    def names(self,group="Default",sort="Nome",direction="Crescente"):
        return [(label,[k for k,c,q in rows]) for label,rows in group_entries(self.entries,group,sort,direction)]
    def test_default_and_types(self):
        self.assertEqual(self.names(),[("Creature",["Angel","Bear","Elf"]),("Non creature",["Spell"]),("Terre",["Island"])])
        for group in ("Tipo","Sottotipo","Mana value","Colore"):
            names=[k for label,keys in self.names(group) for k in keys]
            self.assertCountEqual(names,self.entries)
        self.assertEqual(group_key(self.cards[0],"Sottotipo")[1],"Elf Druid")
        self.assertEqual(group_key(self.cards[0],"Tipo")[1],"Creature")
    def test_numeric_sort_and_missing(self):
        self.assertEqual(self.names(sort="Prezzo")[0][1],["Bear","Elf","Angel"])
        self.assertEqual(self.names(sort="Prezzo",direction="Decrescente")[0][1],["Angel","Elf","Bear"])
        self.entries["Unknown"]=(card("Unknown","Creature",3,None,rarity=""),"Mazzo",1)
        self.assertEqual(self.names(sort="Prezzo",direction="Decrescente")[0][1][-1],"Unknown")
        self.assertEqual(self.names(sort="Mana value")[0][1],["Bear","Elf","Unknown","Angel"])
        self.assertEqual(self.names(sort="Rarità")[0][1],["Bear","Elf","Angel","Unknown"])
    def test_mana_value_group_order(self):
        self.assertEqual([label for label,_ in self.names("Mana value")],["MV 0","MV 1","MV 2","MV 5"])
    def test_color_real_and_legacy(self):
        self.assertEqual(card_color({"card_colors":"","colors":"U"}),"")
        self.assertEqual(card_color({"colors":"GU"}),"UG")
        self.assertEqual(group_key(self.cards[1],"Colore")[1],"Incolore")
    def test_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            db=DB(Path(d)/"db.sqlite")
            self.assertEqual(load_layout(db),DEFAULTS)
            layout=dict(view="Griglia",group="Colore",sort="Prezzo",direction="Decrescente")
            save_layout(db,layout);self.assertEqual(load_layout(db),layout)
            save_layout(db,{"view":"invalid"});self.assertEqual(load_layout(db),DEFAULTS)
    def test_grid_metadata(self):
        c=self.cards[0]
        self.assertEqual(tile_lines(c,1,2,{"Cardmarket €","Possedute"}),["Possedute: 2","€ 4,25"])
        self.assertEqual(tile_lines(c,1,2,{"Nome"}),[])
        self.assertEqual(tile_lines(c,1,20,{"In collezione"}),["✓"])
        self.assertEqual(tile_lines(c,1,0,{"In collezione"}),["○"])

    def test_type_priority_both_sort_directions(self):
        cards=[card(t,t) for t in ("Land","Enchantment","Artifact","Instant","Sorcery","Creature","Battle","Planeswalker")]
        cards.append(card("Hybrid","Artifact Creature"))
        cards.append(card("Bridge","Artifact Land"))
        cards.append(card("Tree","Artifact Land — Forest"))
        cards.append(card("MDFC","Instant // Land"))
        entries={c["id"]:(c,"Mazzo",1) for c in cards}
        expected=["Planeswalker","Battle","Creature","Stregonerie","Istantanei","Artefatti","Incantesimi","Terre"]
        for direction in ("Crescente","Decrescente"):
            groups=group_entries(entries,"Tipo","Nome",direction)
            self.assertEqual([label for label,rows in groups],expected)
            self.assertEqual(sum(len(rows) for label,rows in groups),len(cards))
            self.assertIn("Hybrid",[key for key,_,_ in groups[2][1]])
            self.assertEqual(set(key for key,_,_ in groups[-1][1]),{"Bridge","Tree","Land"})
            self.assertIn("MDFC",[key for key,_,_ in groups[4][1]])
    def test_grid_preference_migration(self):
        with tempfile.TemporaryDirectory() as d:
            db=DB(Path(d)/"db.sqlite")
            db.write("INSERT INTO meta(key,value) VALUES(?,?)",("editor:layout",json.dumps({**DEFAULTS,"view":"Griglia"})))
            self.assertEqual(load_layout(db)["view"],"Griglia dettagliata")
            save_layout(db,{**DEFAULTS,"view":"Griglia"})
            self.assertEqual(load_layout(db)["view"],"Griglia")
    def test_image_only_grid_draws_quantity_but_no_caption_metadata(self):
        c=self.cards[0];canvas=Mock()
        canvas.yview.return_value=(0.0,1.0);canvas.winfo_width.return_value=600;canvas.winfo_height.return_value=400
        grid=SimpleNamespace(canvas=canvas,resize_timer=None,W=156,H=218,detailed=False,compact=False,show_quantity=True,groups=[("Creature",[("Elf",c,2)])],counts={"Elf":4},visible={"Nome","Q.tà","Possedute","Cardmarket €","Game Changer","#0"},selected=None,photos={"Elf":"photo"},failed=set(),image_key=lambda card:card["id"])
        CardGrid.redraw(grid)
        self.assertEqual(canvas.create_image.call_count,1)
        self.assertEqual([call.kwargs["text"] for call in canvas.create_text.call_args_list],["Creature  ·  2","x2"])
        self.assertEqual(grid.boxes["Elf"][2]-grid.boxes["Elf"][1],tile_height(218,0,0,False))
        self.assertLess(tile_height(218,5,22,False),tile_height(218,5,22,True))
        # Single copy: no badge. A non-deck grid also keeps quantities hidden.
        canvas.reset_mock();grid.groups=[("",[("Elf",c,1)])];CardGrid.redraw(grid)
        self.assertEqual(canvas.create_text.call_count,0)
        canvas.reset_mock();grid.show_quantity=False;grid.groups=[("",[("Elf",c,4)])];CardGrid.redraw(grid)
        self.assertEqual(canvas.create_text.call_count,0)
        canvas.reset_mock();grid.show_quantity=True;grid.groups=[("",[("Elf",{**c,"game_changer":True},4)])];CardGrid.redraw(grid)
        labels={call.kwargs["text"]:call.args for call in canvas.create_text.call_args_list}
        self.assertEqual(set(labels),{"⚡","x4"});self.assertLess(labels["⚡"][1],labels["x4"][1])


    def test_compact_layout_preserves_order_and_quantities(self):
        from core.layout import compact_columns,compact_summary,VIEWS
        groups=group_entries(self.entries,"Tipo","Nome")
        for cols in (1,2,3):
            distributed=compact_columns(groups,cols)
            self.assertLessEqual(len(distributed),cols)
            self.assertEqual([r for col in distributed for _,rows in col for r in rows],[r for _,rows in groups for r in rows])
        self.assertIn("Elenco compatto",VIEWS)
        self.assertEqual(compact_summary([("Elf",self.cards[0],2),("Spell",self.cards[2],1)]),"3 · € 8,50 (parz.)")
        self.assertEqual(compact_summary([("Elf",self.cards[0],2)],False),"2")
        one=[("Carte",[(str(i),self.cards[0],1) for i in range(100)])]
        self.assertEqual(len(compact_columns(one,3)),3)
    def test_legacy_list_preference(self):
        with tempfile.TemporaryDirectory() as d:
            db=DB(Path(d)/"db.sqlite")
            db.write("INSERT INTO meta(key,value) VALUES(?,?)",("editor:layout",json.dumps({**DEFAULTS,"view":"Elenco"})))
            self.assertEqual(load_layout(db)["view"],"Elenco dettagliato")
            save_layout(db,{**DEFAULTS,"view":"Elenco compatto"})
            self.assertEqual(load_layout(db)["view"],"Elenco compatto")
