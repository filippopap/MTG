"""Desktop discovery panel; shared EDHREC/Scryfall service with web."""
import tkinter as tk
from tkinter import ttk
import urllib.parse,webbrowser
from core.catalog import API
from core.layout import VIEWS
from services.commander_data import EDHREC
from services.card_research import research,search_cards
from shared.card_preview import PreviewPanel
from shared.editor_view import CardGrid

class ResearchPanel(ttk.Frame):
    def __init__(self,parent,app):
        super().__init__(parent,padding=12);self.app=app;self.service=EDHREC(app.db.path.parent/"edhrec_cache");self.seq=0;self.search_seq=0;self.selected=None;self.next=None
        self.rows={k:[] for k in ("results","commanders","similar")};self.maps={};self.trees={};self.grids={}
        ttk.Label(self,text="Ricerca carte",style="Hero.TLabel").pack(anchor="w")
        bar=app.frame(self);bar.pack(fill="x",pady=6);self.q=tk.StringVar()
        entry=ttk.Entry(bar,textvariable=self.q);entry.pack(side="left",fill="x",expand=True);entry.bind("<Return>",lambda e:self.search())
        self.order=tk.StringVar(value="Popolarità EDHREC");ttk.Combobox(bar,textvariable=self.order,values=("Popolarità EDHREC","Nome"),state="readonly",width=19).pack(side="left",padx=4)
        app.button(bar,"Aggiorna dati carte",self.refresh_data).pack(side="right",padx=3)
        app.button(bar,"Cerca",self.search,True).pack(side="left");self.more=app.button(bar,"Altri risultati",lambda:self.search(True));self.more.pack(side="left",padx=4);self.more.state(["disabled"])
        self.view=tk.StringVar(value="Elenco dettagliato")
        pref=app.db.rows("SELECT value FROM meta WHERE key=?",("card_research:view",))
        if pref and pref[0]["value"] in VIEWS:self.view.set(pref[0]["value"])
        cb=ttk.Combobox(bar,textvariable=self.view,values=VIEWS,state="readonly",width=21);cb.pack(side="left");cb.bind("<<ComboboxSelected>>",lambda e:self.change_view())
        self.status=ttk.Label(self,text="Cerca un nome o usa la sintassi Scryfall.",style="Muted.TLabel",wraplength=1050);self.status.pack(fill="x",pady=4)
        body=ttk.Panedwindow(self,orient="horizontal");body.pack(fill="both",expand=True)
        left=app.frame(body);right=app.frame(body,padding=7);body.add(left,weight=3);body.add(right,weight=2)
        self.tabs=ttk.Notebook(left);self.tabs.pack(fill="both",expand=True)
        for key,label in (("results","Risultati"),("commanders","Commander suggeriti"),("similar","Carte simili")):
            page=app.frame(self.tabs);self.tabs.add(page,text=label)
            tree=app.tree(page,("Nome","Tipo","Mazzi","Inclusione %","Prezzo"),(200,160,80,85,80));app.icons.tree_column(tree,width=115)
            tree.bind("<<TreeviewSelect>>",lambda e,k=key:self.pick(k,self.trees[k].selection()[0]) if self.trees[k].selection() else None)
            app.hover.bind(tree,lambda i,k=key:self.hover_card(k,i))
            grid=CardGrid(page,app,lambda i,k=key:self.pick(k,i));self.trees[key]=tree;self.grids[key]=grid;tree._price_rows=lambda k=key:{i:r["card"] for i,r in self.maps.get(k,{}).items() if r.get("card")};app.card_lists.append(tree)
            grid.context_menu=lambda ev,i,k=key:self.context(ev,k,i);grid.canvas.bind("<Button-3>",grid.open_context)
            tree.bind("<Button-3>",lambda e,k=key:self.context(e,k,self.trees[k].identify_row(e.y)))
        lang=app.frame(self.tabs);self.tabs.add(lang,text="Nomi in altre lingue");self.languages=app.tree(lang,("Lingua","Nome"),(145,400))
        line=app.frame(right);line.pack(fill="x");self.title=ttk.Label(line,text="Seleziona una carta",style="Head.TLabel");self.title.pack(side="left",fill="x",expand=True)
        app.button(line,"Aggiorna",lambda:self.explore(self.selected,True) if self.selected else None).pack(side="right")
        app.button(line,"Apri EDHREC",lambda:webbrowser.open(self.url) if getattr(self,"url","") else None).pack(side="right")
        self.info=ttk.Label(right,text="",style="Muted.TLabel",wraplength=455);self.info.pack(fill="x",pady=5)
        self.preview=PreviewPanel(right,app.preview_service,app.icons,large=True);self.preview.pack(fill="both",expand=True)
        self.render()
    def navigate_preview(self,c):
        self.explore(c,sequence=list(self.preview.sequence))
    def refresh_data(self):
        cards=[c for rows in self.rows.values() for r in rows for c in (r.get("partners") or [r.get("card")]) if c]
        self.app.refresh_online(cards,self.render)
    def hover_card(self,key,i):
        row=self.maps.get(key,{}).get(i,{});c=row.get("card")
        return c if c and not c.get("unresolved") and not row.get("partners") else None
    def change_view(self):
        self.app.db.write("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",("card_research:view",self.view.get()));self.render()
    def search(self,more=False):
        q=self.q.get().strip()
        if not q:return
        self.search_seq+=1;seq=self.search_seq;page=self.next if more else 0
        order="edhrec" if self.order.get()=="Popolarità EDHREC" else "name"
        self.status["text"]="Ricerca in corso…";self.more.state(["disabled"])
        def work():return search_cards(self.app.db,self.app.api,q,page,order)
        def done(res):
            if seq!=self.search_seq:return
            cards,self.next=res;self.rows["results"]=(self.rows["results"] if more else [])+[{"card":c} for c in cards]
            self.status["text"]=f'{len(self.rows["results"])} risultati · Scryfall';self.more.state(["!disabled"] if self.next else ["disabled"]);self.render();self.tabs.select(0)
            if not more and len(cards)==1:self.explore(cards[0],sequence=cards)
        self.app.run_job("Ricerca carte Scryfall",work,done,lambda e:self.status.configure(text=str(e)))
    def render(self):
        from shared.card_display import price_text
        for key,rows in self.rows.items():
            tree=self.trees[key];grid=self.grids[key];tree.delete(*tree.get_children());self.maps[key]={};items=[]
            for n,r in enumerate(rows):
                c=r["card"];i=str(n);self.maps[key][i]=r;items.append((i,c,1))
                cost=c.get("mana","") if key!="commanders" else "".join("{"+x+"}" for x in c.get("colors","")) or "{C}"
                tree.insert("","end",iid=i,values=(c.get("name"),c.get("type",""),r.get("num") if r.get("num") is not None else "—",f'{r["pct"]}%' if r.get("pct") is not None else "—",price_text(c.get("price_eur"))),image=self.app.icons.strip(cost))
            if self.view.get()=="Elenco dettagliato":grid.pack_forget();tree.master.pack(fill="both",expand=True)
            else:
                tree.master.pack_forget();grid.pack(fill="both",expand=True);grid.icon_cost=(lambda c:"".join("{"+x+"}" for x in c.get("colors","")) or "{C}") if key=="commanders" else lambda c:c.get("mana","")
                grid.set_data([("Carte",items)] if items else [],{},{"#0","Tipo","Cardmarket €","Game Changer"},detailed=self.view.get()=="Griglia dettagliata",compact=self.view.get()=="Elenco compatto")
    def context(self,event,key,i):
        if i not in self.maps.get(key,{}):return
        menu=tk.Menu(self,tearoff=False);menu.add_command(label="Esplora carta",command=lambda:self.pick(key,i));menu.add_command(label="Dettagli e ruling",command=lambda:self.pick(key,i));row=self.maps[key][i];c=row.get("card")
        from core.collection_data import eligible_commander
        cmd=row.get("partners") or [c]
        if all(x and eligible_commander(x) for x in cmd):menu.add_command(label="Mazzo tipico",command=lambda:self.app.jump_typical(cmd))
        menu.tk_popup(event.x_root,event.y_root)
    def pick(self,key,i):
        row=self.maps.get(key,{}).get(i,{})
        c=row.get("card")
        if not c:return
        if row.get("partners"):
            menu=tk.Menu(self,tearoff=False)
            for p in row["partners"]:menu.add_command(label="Esplora "+p["name"],command=lambda p=p:self.explore(p))
            menu.tk_popup(self.winfo_pointerx(),self.winfo_pointery());return
        if c.get("unresolved"):self.q.set(c["name"]);self.search();return
        self.explore(c,sequence=[card for i in self.trees[key].get_children() for r in [self.maps[key][i]] for card in (r.get("partners") or [r.get("card")])])
    def explore(self,c,force=False,sequence=None):
        if not c:return
        if not force and self.selected and c["id"]==self.selected["id"]:
            if sequence is not None:self.preview.show(c,sequence=sequence,on_navigate=self.navigate_preview)
            return
        self.selected=c;self.seq+=1;seq=self.seq;self.title["text"]=c["name"];self.preview.show(c,sequence=sequence if sequence is not None else (self.preview.sequence if force else [c]),on_navigate=self.navigate_preview)
        self.info["text"]="Caricamento EDHREC e nomi multilingue…";self.url="";self.rows["commanders"]=[];self.rows["similar"]=[];self.languages.delete(*self.languages.get_children());self.render()
        def done(res):
            if seq!=self.seq:return
            self.url=res["url"];self.rows["commanders"]=res["commanders"];self.rows["similar"]=res["similar"];self.render()
            for l in res["languages"]:self.languages.insert("","end",values=(l["language"]," · ".join(l["names"])))
            st=res["stats"];self.info["text"]=f'{res["source"]} · Mazzi: {st.get("num_decks") or "—"} · Salt: {st.get("salt") if st.get("salt") is not None else "—"}\n'+str(c.get("set_name",""))+" · "+str(c.get("rarity",""))+" · "+", ".join(f"{k}: {v}" for k,v in c.get("legalities",{}).items())+"\n"+" · ".join(res["warnings"])
        self.app.run_job("EDHREC e lingue",lambda:research(self.app.db,self.app.api,self.service,c,force),done,lambda e:self.info.configure(text=str(e)) if seq==self.seq else None)
