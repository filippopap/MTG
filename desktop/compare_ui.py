"""Desktop typical-deck explorer and read-only comparison window."""
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
import webbrowser
from services.deck_compare import random_commander,commander_search,load_typical,compare_decks,SCOPES,FILTERS,save_typical
from core.collection_data import commander_group_valid,norm,compatible_pair,needs_commander_choice
from shared.deck_stats import SUGGEST_TYPES,matches_type,LABELS
from shared.card_display import price_text,configure_card_list,EXTRA_COLUMNS,EXTRA_WIDTHS,extra_values,column_dialog,market_value_label
from shared.card_preview import PreviewPanel
from desktop.loading_ui import LoadingBanner
from services.commander_similarity import discover_similar
from shared.editor_view import CardGrid,load_layout,group_entries

from core.layout import VIEWS,CHOICES,save_layout
COMMANDER_VIEWS=VIEWS
def identity_cost(card):
    return "".join("{"+x+"}" for x in "WUBRG" if x in (card.get("colors") or "")) or "{C}"

def cost(c):return price_text(c.get("price_eur")) if c.get("price_eur") is not None else "—"
def selected(tree,rows):
    s=tree.selection();return rows.get(s[0]) if s else None
def preview_card(preview,c,rows=None,tree=None):
    if c and not c.get("unresolved"):preview.show(c,sequence=([rows[k] for k in tree.get_children() if k in rows] if tree is not None else list(rows.values())) if rows is not None else None)
    else:preview.clear()
def source_from_deck(app,did):
    rows=app.db.rows("SELECT * FROM decks WHERE id=? AND id NOT IN (SELECT deck_id FROM web_deck_owner)",(did,))
    if not rows:raise ValueError("Mazzo non trovato.")
    return {**dict(rows[0]),"entries":app.db.deck_entries(did)}
def current_commanders(d):
    return [c for c,z,q in d["entries"] if z=="Comandante" for _ in range(q)]
class TypicalPanel(ttk.Frame):
    def __init__(self,parent,app):
        super().__init__(parent,padding=14);self.app=app;self.commanders=[];self.results={};self.list_rows={};self.data=None;self.search_seq=0;self.load_seq=0;self.similar_seq=0;self.similar_ref=None;self.similar_data=None;self.similar_rows={};self.search_cards=[];self.similar_meta={};self.search_selected=None;self.similar_selected=None
        ttk.Label(self,text="Mazzi tipici",style="Hero.TLabel").pack(anchor="w")
        search=app.frame(self);search.pack(fill="x",pady=8)
        self.query=tk.StringVar();entry=ttk.Entry(search,textvariable=self.query);entry.pack(side="left",fill="x",expand=True);entry.bind("<Return>",lambda e:self.search())
        self.online=tk.BooleanVar(value=True);ttk.Checkbutton(search,text="Online",variable=self.online).pack(side="left",padx=7)
        app.button(search,"Cerca comandante",self.search,True).pack(side="left");app.button(search,"Aggiorna dati",lambda:app.refresh_online(list(self.results.values())+list(self.similar_rows.values()),lambda:(self.render_search(),self.render_similar()))).pack(side="left",padx=3)
        random_bar=app.frame(self);random_bar.pack(fill="x",pady=(0,4))
        self.random_colors=tk.StringVar(value="any")
        choices=[
            ("Monocolore",[("W","Bianco"),("U","Blu"),("B","Nero"),("R","Rosso"),("G","Verde")]),
            ("Due colori · Gilde",[("WU","Azorius"),("UB","Dimir"),("BR","Rakdos"),("RG","Gruul"),("WG","Selesnya"),("WB","Orzhov"),("UR","Izzet"),("BG","Golgari"),("WR","Boros"),("UG","Simic")]),
            ("Tre colori · Frammenti e clan",[("WUB","Esper"),("UBR","Grixis"),("BRG","Jund"),("WRG","Naya"),("WUG","Bant"),("WBG","Abzan"),("WUR","Jeskai"),("UBG","Sultai"),("WBR","Mardu"),("URG","Temur")]),
            ("Quattro colori",[("WUBR","Yore-Tiller"),("UBRG","Glint-Eye"),("WBRG","Dune-Brood"),("WURG","Ink-Treader"),("WUBG","Witch-Maw")]),
            ("Altre identità",[("WUBRG","Pentacolore"),("C","Incolore")])]
        ttk.Label(random_bar,text="Identità esatta").pack(side="left")
        self.identity_button=ttk.Menubutton(random_bar,text="Qualsiasi identità",compound="left");self.identity_button.pack(side="left",padx=5)
        identity_menu=tk.Menu(self.identity_button,tearoff=False);self.identity_button["menu"]=identity_menu
        self.identity_icons={}
        def pick(value,label):
            self.random_colors.set(value);self.identity_button.configure(text=label,image=self.identity_icons.get(value,""))
        identity_menu.add_command(label="Qualsiasi identità",command=lambda:pick("any","Qualsiasi identità"))
        for title,options in choices:
            group=tk.Menu(identity_menu,tearoff=False);identity_menu.add_cascade(label=title,menu=group)
            for value,label in options:
                icon=app.icons.strip(identity_cost({"colors":value}));self.identity_icons[value]=icon
                group.add_command(label=label,image=icon,compound="left",command=lambda v=value,l=label:pick(v,l))
        app.button(random_bar,"Random",self.random_pick).pack(side="left")
        choose=app.frame(self);choose.pack(fill="x")
        self.chosen=ttk.Label(choose,text="Seleziona un comandante");self.chosen.pack(side="left",fill="x",expand=True)
        app.button(choose,"Imposta comandante",lambda:self.choose(False)).pack(side="left",padx=2)
        app.button(choose,"+ Partner / Background",lambda:self.choose(True)).pack(side="left",padx=2)
        app.button(choose,"Carica mazzo tipico",self.load,True).pack(side="left",padx=2)
        self.loading=LoadingBanner(self,"Cerca un comandante per iniziare");self.loading.pack(fill="x",pady=6)
        body=ttk.Panedwindow(self,orient="horizontal");body.pack(fill="both",expand=True)
        left=app.frame(body,padding=5);right=app.frame(body,padding=5);body.add(left,weight=2);body.add(right,weight=3)
        self.commander_tabs=ttk.Notebook(left);self.commander_tabs.pack(fill="both",expand=True)
        self.search_page=app.frame(self.commander_tabs,padding=3);self.similar_page=app.frame(self.commander_tabs,padding=3)
        self.commander_tabs.add(self.search_page,text="Ricerca");self.commander_tabs.add(self.similar_page,text="Commander simili")
        self.search_view=tk.StringVar(value="Elenco dettagliato")
        search_modes=app.frame(self.search_page);search_modes.pack(fill="x",pady=3)
        ttk.Label(search_modes,text="Vista").pack(side="left")
        search_cb=ttk.Combobox(search_modes,textvariable=self.search_view,values=COMMANDER_VIEWS,state="readonly",width=21);search_cb.pack(side="left",padx=4);search_cb.bind("<<ComboboxSelected>>",lambda e:self.render_search())
        self.search_tree=app.tree(self.search_page,("Nome","Identità"),(220,100));self.search_tree._price_rows=lambda:self.results;app.card_lists.append(self.search_tree);self.search_tree.bind("<Double-1>",lambda e:self.choose(False))
        app.icons.tree_column(self.search_tree,"Identità",112);self.search_tree.heading("#0",text="Identità")
        self.search_tree.bind("<<TreeviewSelect>>",lambda e:self.select_commander("search",self.search_tree.selection()[0]) if self.search_tree.selection() else None)
        app.hover.bind(self.search_tree,lambda row:self.results.get(row))
        self.search_grid=CardGrid(self.search_page,app,lambda key:self.select_commander("search",key),caption_lines=self.search_caption,icon_cost=identity_cost)
        self.search_grid.canvas.bind("<Double-1>",lambda e:self.choose_grid("search",e))

        self.similar_info=ttk.Label(self.similar_page,text="Seleziona un comandante per trovare meccaniche simili.",style="Muted.TLabel",wraplength=390);self.similar_info.pack(fill="x",pady=4)
        sim_bar=app.frame(self.similar_page);sim_bar.pack(fill="x")
        self.similar_filter=tk.StringVar(value="Tutti")
        cb=ttk.Combobox(sim_bar,values=("Tutti","Stessa identità","Colori condivisi","EDHREC"),textvariable=self.similar_filter,state="readonly",width=16);cb.pack(side="left");cb.bind("<<ComboboxSelected>>",lambda e:self.render_similar())
        app.button(sim_bar,"Aggiorna",lambda:self.find_similar(True)).pack(side="right")
        self.similar_view=tk.StringVar(value="Elenco dettagliato")
        similar_modes=app.frame(self.similar_page);similar_modes.pack(fill="x",pady=3)
        ttk.Label(similar_modes,text="Vista").pack(side="left")
        similar_cb=ttk.Combobox(similar_modes,textvariable=self.similar_view,values=COMMANDER_VIEWS,state="readonly",width=21);similar_cb.pack(side="left",padx=4);similar_cb.bind("<<ComboboxSelected>>",lambda e:self.render_similar())
        self.similar_tree=app.tree(self.similar_page,("Nome","Affinità","Identità","Meccaniche in comune","Fonte"),(180,65,100,220,110));self.similar_tree._price_rows=lambda:self.similar_rows;app.card_lists.append(self.similar_tree)
        app.icons.tree_column(self.similar_tree,"Identità",112);self.similar_tree.heading("#0",text="Identità")
        self.similar_tree.bind("<Double-1>",lambda e:self.choose(False));app.hover.bind(self.similar_tree,lambda row:self.similar_rows.get(row))
        self.similar_tree.bind("<<TreeviewSelect>>",lambda e:self.select_commander("similar",self.similar_tree.selection()[0]) if self.similar_tree.selection() else None)
        self.similar_grid=CardGrid(self.similar_page,app,lambda key:self.select_commander("similar",key),caption_lines=self.similar_caption,icon_cost=identity_cost)
        self.similar_grid.canvas.bind("<Double-1>",lambda e:self.choose_grid("similar",e))

        self.commander_tabs.bind("<<NotebookTabChanged>>",lambda e:self.find_similar() if self.commander_tabs.select()==str(self.similar_page) else None)

        self.info=ttk.Label(right,text="Nessun mazzo caricato",style="Metric.TLabel",wraplength=730);self.info.pack(anchor="w",pady=3)
        self.deck_value=ttk.Label(right,text="",style="Metric.TLabel",wraplength=730);self.deck_value.pack(anchor="w",fill="x",pady=(0,4))
        actions=app.frame(right);actions.pack(fill="x",pady=4)
        self.compare=app.button(actions,"Compare",lambda:CompareWindow(app,self.data),True);self.compare.pack(side="left");self.compare.state(["disabled"])
        self.link=app.button(actions,"Apri EDHREC",lambda:webbrowser.open(self.data["url"]));self.link.pack(side="left",padx=3);self.link.state(["disabled"])
        app.button(actions,"Aggiorna EDHREC",lambda:self.load(True)).pack(side="left",padx=3);app.button(actions,"Dati carte",lambda:app.refresh_online([c for c,z,q in self.data["entries"]] if self.data else [],self.render)).pack(side="left",padx=3)
        self.save_button=app.button(actions,"Salva nei miei mazzi",self.save,True);self.save_button.pack(side="left",padx=3);self.save_button.state(["disabled"])
        self.filter=tk.StringVar();self.kind=tk.StringVar(value="Tutte")
        opts=app.frame(right);opts.pack(fill="x",pady=3)
        ttk.Entry(opts,textvariable=self.filter,width=20).pack(side="left",fill="x",expand=True)
        cb=ttk.Combobox(opts,values=list(SUGGEST_TYPES),textvariable=self.kind,state="readonly",width=14);cb.pack(side="left",padx=4);cb.bind("<<ComboboxSelected>>",lambda e:self.render())
        self.filter.trace_add("write",lambda *_:self.render())
        app.button(opts,"Opzioni visualizzazione",lambda:column_dialog(app,self.tree,"typical",self.render)).pack(side="right")
        self.tree=app.tree(right,("Zona","Q.tà","Nome","Mana","Tipo","Possedute")+EXTRA_COLUMNS,(90,45,230,100,200,75)+EXTRA_WIDTHS)
        app.icons.tree_column(self.tree,"Mana",112)
        configure_card_list(app,self.tree,"typical",True);app.card_lists.append(self.tree);self.tree._on_market_changed=self.update_price_value
        self.quick_vars={}
        quick=app.frame(right);quick.pack(fill="x",before=self.tree.master,pady=3)
        for k in ("view","group","sort","direction"):
            v=tk.StringVar(value=load_layout(app.db,"typical")[k]);self.quick_vars[k]=v;cb=ttk.Combobox(quick,textvariable=v,values=CHOICES[k],state="readonly",width=20 if k=="view" else 13);cb.pack(side="left",padx=3);cb.bind("<<ComboboxSelected>>",lambda e,k=k:self.quick_layout(k))
        self.deck_grid=CardGrid(right,app,self.select_deck_grid);self.deck_grid.show_quantity=True
        self.deck_grid.canvas.bind("<Double-1>",lambda e:self.select_deck_grid(self.deck_grid.canvas.card_at(e.x,e.y)))
        app.hover.bind(self.tree,lambda row:(self.list_rows.get(row) if not self.list_rows.get(row,{}).get("unresolved") else None))
        self.preview=PreviewPanel(right,app.preview_service,app.icons);self.preview.pack(fill="x",pady=4)
        self.tree.bind("<<TreeviewSelect>>",lambda e:preview_card(self.preview,selected(self.tree,self.list_rows),self.list_rows,self.tree))
    def search(self):
        q=self.query.get().strip()
        if not q:return
        self.commander_tabs.select(self.search_page);self.search_seq+=1;seq=self.search_seq;online=self.online.get()
        def done(cards):
            if seq!=self.search_seq:return
            self.search_cards=cards;self.search_selected=None;self.render_search(reset=True)
        self.app.run_job("Ricerca comandanti…",lambda:commander_search(self.app.db,self.app.api,q,online),done,scope=self.loading)
    def random_pick(self):
        self.commander_tabs.select(self.search_page);self.search_seq+=1;seq=self.search_seq
        colors=self.random_colors.get()
        def done(c):
            if seq!=self.search_seq:return
            self.search_cards=[c];self.search_selected=c["id"];self.render_search(reset=True);self.select_commander("search",c["id"])
        self.app.run_job("Comandante casuale Scryfall…",lambda:random_commander(self.app.db,self.app.api,colors),done,scope=self.loading)
    def select_commander(self,mode,key):
        if mode=="search":self.search_selected=key
        else:self.similar_selected=key
        rows=self.results if mode=="search" else self.similar_rows
        if key in rows and hasattr(self,"preview"):preview_card(self.preview,rows[key],rows,self.search_tree if mode=="search" else self.similar_tree)
    def choose_grid(self,mode,event):
        grid=self.search_grid if mode=="search" else self.similar_grid
        key=grid.canvas.card_at(event.x,event.y)
        if key:self.select_commander(mode,key);grid.select(key);self.choose(False)
    def search_caption(self,c,q,owned,visible):
        return [c.get("type",""),"MV: "+str(c.get("cmc","—")),"Possedute: "+str(owned),cost(c)]
    def similar_caption(self,c,q,owned,visible):
        r=self.similar_meta.get(c["id"],{})
        return ["Affinità: "+(str(r["score"])+"%" if r.get("score") is not None else "—"),*(r.get("shared",[])[:4]),"EDHREC" if r.get("edhrec") else "Stima dal testo",cost(c)]
    def show_commander_view(self,mode,reset=False):
        if mode=="search":
            view=self.search_view.get();tree=self.search_tree;grid=self.search_grid;rows=self.results;key=self.search_selected
        else:
            view=self.similar_view.get();tree=self.similar_tree;grid=self.similar_grid;rows=self.similar_rows;key=self.similar_selected
        if key not in rows:
            key=None;self.select_commander(mode,key)
        if view=="Elenco dettagliato":
            grid.pack_forget();tree.master.pack(fill="both",expand=True)
            if key and tree.exists(key):tree.selection_set(key)
        else:
            tree.master.pack_forget();grid.pack(fill="both",expand=True)
            grouped=[("Commander",[(i,{**c,"_compact_score":self.similar_meta.get(i,{}).get("score")} if mode=="similar" else c,1) for i,c in rows.items()])] if rows else []
            grid.set_data(grouped,self.app.collection.counts(),{"#0","Cardmarket €"},selected=key,reset=reset,detailed=view=="Griglia dettagliata",compact=view=="Elenco compatto")
    def render_search(self,reset=False):
        self.search_tree.delete(*self.search_tree.get_children());self.results={}
        for c in self.search_cards:
            key=c["id"];self.results[key]=c
            self.search_tree.insert("","end",iid=key,image=self.app.icons.strip(identity_cost(c)),values=(c["name"],""))
        self.show_commander_view("search",reset)
    def choose(self,partner):
        if self.commander_tabs.select()==str(self.similar_page):
            c=selected(self.similar_tree,self.similar_rows) if self.similar_view.get()=="Elenco dettagliato" else self.similar_rows.get(self.similar_selected)
        else:
            c=selected(self.search_tree,self.results) if self.search_view.get()=="Elenco dettagliato" else self.results.get(self.search_selected)
        if not c:return
        if partner:
            if not self.commanders or not compatible_pair(self.commanders[0],c):
                messagebox.showinfo("Comandante","La coppia non è compatibile.",parent=self);return
            self.commanders=[self.commanders[0],c]
        else:self.commanders=[c]
        self.load_seq+=1;self.data=None;self.info["text"]="Carica il mazzo tipico della nuova selezione.";self.compare.state(["disabled"]);self.link.state(["disabled"]);self.save_button.state(["disabled"]);self.render()
        self.chosen["text"]=" / ".join(c["name"] for c in self.commanders)
        self.similar_seq+=1;self.similar_ref=None;self.similar_data=None;self.similar_selected=None;self.render_similar()
        if self.commander_tabs.select()==str(self.similar_page):self.find_similar()
        self.maybe_auto_load()
    def maybe_auto_load(self):
        if commander_group_valid(self.commanders) and (len(self.commanders)==2 or not needs_commander_choice(self.commanders[0])):self.load()
    def find_similar(self,force=False):
        if not self.commanders:
            self.similar_info["text"]="Seleziona un comandante nella scheda Ricerca.";return
        cmd=list(self.commanders);ref=(tuple(c["id"] for c in cmd),self.online.get())
        if self.similar_ref==ref and not force:return
        self.similar_ref=ref;self.similar_seq+=1;seq=self.similar_seq
        self.similar_info["text"]="Ricerca delle meccaniche in comune…"
        def done(data):
            if seq!=self.similar_seq:return
            self.similar_data=data;self.render_similar()
        def fail(error):
            if seq==self.similar_seq:self.similar_ref=None;self.similar_info["text"]="Ricerca non riuscita: "+str(error)
        self.app.run_job("Ricerca commander simili…",lambda:discover_similar(self.app.db,self.app.api,self.app.collection_tab.edhrec,cmd,ref[1],self.app.report_progress),done,fail,scope=self.loading)
    def render_similar(self):
        if not hasattr(self,"similar_tree"):return
        self.similar_tree.delete(*self.similar_tree.get_children());self.similar_rows={};self.similar_meta={}
        if not self.similar_data:
            self.similar_info["text"]="Apri Commander simili per analizzare la selezione.";self.show_commander_view("similar",True);return
        data=self.similar_data
        self.similar_info["text"]=" · ".join(data["mechanics"])+"\n"+data["source"]+f" · {data['total']} risultati (max 200) · Affinità stimata, non frequenza EDHREC"
        f=self.similar_filter.get()
        for r in data["rows"]:
            c=r["card"]
            if f=="Stessa identità" and not r["same_identity"] or f=="Colori condivisi" and not r["shared_colors"] or f=="EDHREC" and not r["edhrec"]:continue
            key=c["id"];self.similar_rows[key]=c;self.similar_meta[key]=r
            self.similar_tree.insert("","end",iid=key,image=self.app.icons.strip(identity_cost(c)),values=(c["name"],str(r["score"])+"%" if r["score"] is not None else "—","",", ".join(r["shared"]) or "—","EDHREC + testo" if r["edhrec"] and r["shared"] else "EDHREC" if r["edhrec"] else "Stimata dal testo"))
        self.show_commander_view("similar")
    def load(self,force=False):
        cmd=list(self.commanders)
        if not commander_group_valid(cmd):messagebox.showinfo("Mazzo tipico","Seleziona un comandante o una coppia valida.",parent=self);return
        self.load_seq+=1;seq=self.load_seq
        def done(data):
            if seq!=self.load_seq:return
            self.data=data;self.info["text"]=data["name"]+" · "+data["source"]+f" · {data.get('total',sum(q for c,z,q in data['entries']))} carte"+(f" · {len(data['unresolved'])} senza dettagli" if data["unresolved"] else "")
            if data.get("warning"):self.info["text"]+="\n"+data["warning"]
            self.compare.state(["!disabled"]);self.link.state(["!disabled"]);self.save_button.state(["disabled"] if data["unresolved"] else ["!disabled"]);self.render()
        self.app.run_job("Caricamento mazzo tipico…",lambda:load_typical(self.app.collection_tab.edhrec,self.app.db,self.app.api,cmd,self.app.report_progress,force),done,scope=self.loading)
    def save(self):
        if not self.data:return
        name=simpledialog.askstring("Salva nei miei mazzi","Nome del nuovo mazzo:",initialvalue=self.data["name"],parent=self)
        if name is None:return
        try:did=save_typical(self.app.db,name,self.data["entries"])
        except ValueError as e:messagebox.showinfo("Salva mazzo",str(e),parent=self);return
        self.app.refresh_decks(did)
        messagebox.showinfo("Mazzo salvato","La copia è disponibile nella Dashboard.",parent=self)
    def select_deck_grid(self,key):
        if key and self.tree.exists(key):
            self.tree.selection_set(key);preview_card(self.preview,self.list_rows.get(key),self.list_rows,self.tree)
    def quick_layout(self,key):
        prefs=load_layout(self.app.db,"typical");prefs[key]=self.quick_vars[key].get();save_layout(self.app.db,prefs,"typical");self.render()
    def update_price_value(self):
        if load_layout(self.app.db,"typical")["sort"]=="Prezzo":
            position=self.tree.yview()[0];grid_position=self.deck_grid.canvas.yview()[0];self.render();self.tree.yview_moveto(position);self.deck_grid.canvas.yview_moveto(grid_position);return
        entries=self.data["entries"] if self.data else []
        filtered=[(c,z,q) for c,z,q in entries if norm(self.filter.get()) in norm(c["name"]) and matches_type(c,self.kind.get())]
        if entries:self.deck_value["text"]="Valore mazzo completo · Cardmarket: "+market_value_label(entries)+("\nValore lista filtrata: "+market_value_label(filtered) if len(filtered)!=len(entries) else "")
    def render(self):
        if not hasattr(self,"tree"):return
        t=self.tree
        key=t.selection()[0] if t.selection() else None
        t.delete(*t.get_children());t._card_rows.clear();self.list_rows={};self.preview.clear()
        owned=self.app.collection.counts();prefs=load_layout(self.app.db,"typical")
        for k,v in self.quick_vars.items():v.set(prefs[k])
        rows={}
        for c,z,q in (self.data["entries"] if self.data else []):
            if norm(self.filter.get()) not in norm(c["name"]) or not matches_type(c,self.kind.get()):continue
            rows[z+":"+c["id"]]=(c,z,q)
        entries=self.data["entries"] if self.data else []
        self.deck_value["text"]=("Valore mazzo completo · Cardmarket: "+market_value_label(entries)+(("\nValore lista filtrata: "+market_value_label(rows.values())) if len(rows)!=len(entries) else "")) if entries else ""
        # Keep commander separate, then group the Main with the editor's exact grouping.
        groups=[]
        for zone in (() if prefs["group"]=="Nessuno" else ("Comandante","Mazzo")):
            zone_groups=group_entries({k:v for k,v in rows.items() if v[1]==zone},prefs["group"],prefs["sort"],prefs["direction"])
            groups.extend(("Commander · "+label if zone=="Comandante" else label,group) for label,group in zone_groups)
        if prefs["group"]=="Nessuno":groups=group_entries(rows,prefs["group"],prefs["sort"],prefs["direction"])
        for i,(label,group) in enumerate(groups):
            if label:t.insert("","end",iid="group:"+str(i),values=("", "", f"{label} · {sum(q for _,_,q in group)}"),tags=("group",))
            for k,c,q in group:
                z=rows[k][1];self.list_rows[k]=c;t._card_rows[k]=c
                t.insert("","end",iid=k,image=self.app.icons.strip(c.get("mana","")),values=(LABELS[z],q,c["name"],c.get("mana",""),c.get("type") or "Non risolta",owned.get(c["id"],0),*extra_values(c)))
        if key in rows:t.selection_set(key);preview_card(self.preview,self.list_rows[key],self.list_rows,self.tree)
        if prefs["view"]=="Elenco dettagliato":
            self.deck_grid.pack_forget();t.master.pack(fill="both",expand=True,before=self.preview)
        else:
            t.master.pack_forget();self.deck_grid.pack(fill="both",expand=True,before=self.preview)
            visible=set(t["displaycolumns"])
            if "tree" in str(t["show"]):visible.add("#0")
            self.deck_grid.set_data(groups,owned,visible,selected=key,detailed=prefs["view"]=="Griglia dettagliata",compact=prefs["view"]=="Elenco compatto")

class CompareWindow(tk.Toplevel):
    def __init__(self,app,source):
        super().__init__(app);self.app=app;self.source=source;self.target=None;self.rows={};self.seq=0
        app.secondary_navigation(self);self.title("Compare · "+source["name"]);self.geometry("1150x770");self.minsize(820,570)
        frame=app.frame(self,padding=14);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="Compare",style="Hero.TLabel").pack(anchor="w")
        ttk.Label(frame,text="A · "+source["name"],style="Head.TLabel").pack(anchor="w",pady=(5,3))
        bar=app.frame(frame);bar.pack(fill="x",pady=4)
        self.targets={}
        if not source.get("source") and source.get("format")=="Commander" and commander_group_valid(current_commanders(source)):
            self.targets["Mazzo tipico · stesso commander"]="typical"
        for d in app.db.rows("SELECT id,name,format FROM decks WHERE id NOT IN (SELECT deck_id FROM web_deck_owner) ORDER BY name COLLATE NOCASE"):
            if d["id"]!=source.get("id"):self.targets[f"{d['name']} · {d['format']} (#{d['id']})"]=d["id"]
        self.choice=tk.StringVar(value=next(iter(self.targets),""))
        ttk.Label(bar,text="B").pack(side="left")
        ttk.Combobox(bar,textvariable=self.choice,values=list(self.targets),state="readonly").pack(side="left",fill="x",expand=True,padx=6)
        app.button(bar,"Compare",self.load,True).pack(side="left");app.button(bar,"Aggiorna dati carte",lambda:app.refresh_online([c for d in (self.source,self.target) if d for c,z,q in d["entries"]],self.render)).pack(side="left",padx=3)
        self.loading=LoadingBanner(frame,"Seleziona il mazzo B");self.loading.pack(fill="x",pady=5)
        self.summary=ttk.Label(frame,text="Seleziona due liste da confrontare.",style="Metric.TLabel",wraplength=1050);self.summary.pack(anchor="w",pady=6)
        self.scope=tk.StringVar(value="Main + Commander")
        scopebar=app.frame(frame);scopebar.pack(fill="x",pady=3)
        ttk.Label(scopebar,text="Zone analizzate").pack(side="left")
        scopebox=ttk.Combobox(scopebar,textvariable=self.scope,values=list(SCOPES),state="readonly",width=22);scopebox.pack(side="left",padx=5);scopebox.bind("<<ComboboxSelected>>",lambda e:self.render())
        self.compare_tabs=ttk.Notebook(frame);self.compare_tabs.pack(fill="both",expand=True)
        cards_page=app.frame(self.compare_tabs,padding=4);stats_page=app.frame(self.compare_tabs,padding=4)
        self.compare_tabs.add(cards_page,text="Carte e differenze");self.compare_tabs.add(stats_page,text="Statistiche A / B")
        bar=app.frame(cards_page);bar.pack(fill="x",pady=5)
        self.status=tk.StringVar(value="Tutte");self.kind=tk.StringVar(value="Tutte");self.query=tk.StringVar()
        for v,choices in ((self.status,FILTERS),(self.kind,SUGGEST_TYPES)):
            cb=ttk.Combobox(bar,textvariable=v,values=list(choices),state="readonly",width=19);cb.pack(side="left",padx=3);cb.bind("<<ComboboxSelected>>",lambda e:self.render())
        ttk.Entry(bar,textvariable=self.query).pack(side="left",fill="x",expand=True,padx=4);self.query.trace_add("write",lambda *_:self.render())
        self.tree=app.tree(cards_page,("Nome","A","B","Δ B−A","Esito","Zona A","Zona B","Tipo","Possedute","€"),(230,40,40,65,125,100,100,170,70,70))
        self.tree._price_rows=lambda:self.rows;self.tree._on_market_changed=self.update_price_totals;app.card_lists.append(self.tree)
        for status,color in (("Solo A","#e9ae9d"),("Solo B","#79d9be"),("Quantità diverse","#e8c67d"),("Zone diverse","#e8c67d")):self.tree.tag_configure(status,foreground=color)
        self.app.hover.bind(self.tree,lambda row:self.rows.get(row) if not self.rows.get(row,{}).get("unresolved") else None)
        self.preview=PreviewPanel(cards_page,app.preview_service,app.icons);self.preview.pack(fill="x",pady=4)
        self.tree.bind("<<TreeviewSelect>>",lambda e:preview_card(self.preview,selected(self.tree,self.rows),self.rows,self.tree))
        stats_bar=app.frame(stats_page);stats_bar.pack(fill="x",pady=3)
        ttk.Label(stats_bar,text="Categoria").pack(side="left")
        self.stats_filter=tk.StringVar(value="Tutte");self.stats_choice=ttk.Combobox(stats_bar,textvariable=self.stats_filter,values=("Tutte",),state="readonly",width=35);self.stats_choice.pack(side="left",padx=6);self.stats_choice.bind("<<ComboboxSelected>>",lambda e:self.render_stats())
        self.stats_note=ttk.Label(stats_page,text="Seleziona una riga per la definizione della metrica.",style="Muted.TLabel",wraplength=1050);self.stats_note.pack(fill="x",pady=4)
        self.stats_tree=app.tree(stats_page,("Metrica","A","B","Δ B−A","Grafico A / B"),(285,120,120,100,230))
        self.stats_tree.tag_configure("section",background="#223646",foreground="#79d9be",font=("Segoe UI",10,"bold"))
        self.stats_notes={};self.stats_data=[]
        self.stats_tree.bind("<<TreeviewSelect>>",lambda e:self.stats_note.configure(text=self.stats_notes.get(self.stats_tree.selection()[0],"") if self.stats_tree.selection() else ""))
    def update_price_totals(self):
        if not self.target:return
        from shared.card_display import PRICE_PATCH_KEYS
        latest={c["id"]:c for c in self.rows.values()}
        for d in (self.source,self.target):
            for c,z,q in d["entries"]:
                new=latest.get(c.get("id"))
                if new:c.update({k:new.get(k) for k in PRICE_PATCH_KEYS})
        r=compare_decks(self.source["entries"],self.target["entries"],self.scope.get(),self.app.collection.counts())
        first=self.summary["text"].split("\n",1)[0]
        self.summary["text"]=first+f"\nA {r['value_a']['price']} ({r['value_a']['priced']}/{r['total_a']} quotate)   ·   B {r['value_b']['price']} ({r['value_b']['priced']}/{r['total_b']} quotate)"
        self.stats_data=r["statistics"];self.render_stats()
    def render_stats(self):
        if not hasattr(self,"stats_tree"):return
        self.stats_tree.delete(*self.stats_tree.get_children());self.stats_notes={}
        for g in self.stats_data:
            if self.stats_filter.get() not in ("Tutte",g["label"]):continue
            parent=self.stats_tree.insert("","end",values=(g["label"],"","","",""),tags=("section",));self.stats_notes[parent]=g["note"]
            vals=[v for r in g["rows"] for v in (r["a"],r["b"]) if isinstance(v,(int,float))]
            scale=max([1]+vals)
            graphical=g["label"] not in ("Riepilogo","Mana value","Copertura dati mana e colori","Collezione e valore")
            def fmt(v,u,delta=False):
                if v is None:return "—"
                if not isinstance(v,(int,float)):return str(v)
                return (("+" if v>0 and delta else "")+(f"{v:.2f}" if u in ("%","€","mv") else f"{v:g}").replace(".",",")+((" "+u) if u else ""))
            for r in g["rows"]:
                bars=""
                if graphical and isinstance(r["a"],(int,float)) and isinstance(r["b"],(int,float)):
                    bars="A "+"█"*round(8*r["a"]/scale)+"  B "+"█"*round(8*r["b"]/scale)
                row=self.stats_tree.insert("","end",values=(r["label"],fmt(r["a"],r["unit"]),fmt(r["b"],r["unit"]),fmt(r["delta"],r["unit"],True),bars));self.stats_notes[row]=g["note"]
    def load(self):
        target=self.targets.get(self.choice.get())
        if target is None:return
        self.seq+=1;seq=self.seq
        def done(d):
            if not self.winfo_exists() or seq!=self.seq:return
            self.target=d;self.render()
        if target=="typical":
            self.app.run_job("Caricamento mazzo tipico…",lambda:load_typical(self.app.collection_tab.edhrec,self.app.db,self.app.api,current_commanders(self.source),self.app.report_progress),done,scope=self.loading)
        else:
            try:done(source_from_deck(self.app,target))
            except ValueError as e:messagebox.showinfo("Compare",str(e),parent=self)
    def render(self):
        if not self.target or not hasattr(self,"tree"):return
        owned=self.app.collection.counts();r=compare_decks(self.source["entries"],self.target["entries"],self.scope.get(),owned)
        self.stats_data=r["statistics"];self.stats_choice["values"]=("Tutte",*(g["label"] for g in self.stats_data));self.render_stats()
        simp="—" if r["similarity"] is None else str(r["similarity"])+"%"
        self.summary["text"]=f"B · {self.target['name']}   |   {r['total_a']} / {r['total_b']} carte   ·   Comuni {r['common']}   ·   Solo A {r['only_a']}   ·   Solo B {r['only_b']}   ·   Similarità {simp}\nA {r['value_a']['price']} ({r['value_a']['priced']}/{r['total_a']} quotate)   ·   B {r['value_b']['price']} ({r['value_b']['priced']}/{r['total_b']} quotate)"
        for d in (self.source,self.target):
            if d.get("warning"):self.summary["text"]+="\n"+d["warning"]
        self.tree.delete(*self.tree.get_children());self.rows={};self.preview.clear();owned=self.app.collection.counts()
        for line in r["rows"]:
            c=line["card"];s=line["status"];f=self.status.get()
            if f!="Tutte" and not (f=="Differenze" and s!="In comune") and not (f=="In comune" and line["common"]) and f!=s:continue
            if norm(self.query.get()) not in norm(c["name"]) or not matches_type(c,self.kind.get()):continue
            row=self.tree.insert("","end",values=(c["name"],line["a"],line["b"],f"{line['delta']:+d}",s,", ".join(LABELS.get(z,z) for z in line["zones_a"]),", ".join(LABELS.get(z,z) for z in line["zones_b"]),c.get("type") or "Non risolta",owned.get(c["id"],0),cost(c)),tags=(s,));self.rows[row]=c
