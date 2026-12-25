"""Desktop typical-deck explorer and read-only comparison window."""
import tkinter as tk
from tkinter import ttk,messagebox
import webbrowser
from deck_compare import commander_search,load_typical,compare_decks,SCOPES,FILTERS
from collection_data import commander_group_valid,norm,compatible_pair
from deck_stats import SUGGEST_TYPES,matches_type,LABELS
from card_display import price_text
from card_preview import PreviewPanel
from loading_ui import LoadingBanner

def cost(c):return price_text(c.get("price_eur")) if c.get("price_eur") is not None else "—"
def selected(tree,rows):
    s=tree.selection();return rows.get(s[0]) if s else None
def preview_card(preview,c):
    if c and not c.get("unresolved"):preview.show(c)
    else:preview.clear()
def source_from_deck(app,did):
    rows=app.db.rows("SELECT * FROM decks WHERE id=?",(did,))
    if not rows:raise ValueError("Mazzo non trovato.")
    return {**dict(rows[0]),"entries":app.db.deck_entries(did)}
def current_commanders(d):
    return [c for c,z,q in d["entries"] if z=="Comandante" for _ in range(q)]
class TypicalPanel(ttk.Frame):
    def __init__(self,parent,app):
        super().__init__(parent,padding=14);self.app=app;self.commanders=[];self.results={};self.list_rows={};self.data=None;self.search_seq=0;self.load_seq=0
        ttk.Label(self,text="Mazzi tipici",style="Hero.TLabel").pack(anchor="w")
        search=app.frame(self);search.pack(fill="x",pady=8)
        self.query=tk.StringVar();entry=ttk.Entry(search,textvariable=self.query);entry.pack(side="left",fill="x",expand=True);entry.bind("<Return>",lambda e:self.search())
        self.online=tk.BooleanVar(value=True);ttk.Checkbutton(search,text="Online",variable=self.online).pack(side="left",padx=7)
        app.button(search,"Cerca comandante",self.search,True).pack(side="left")
        choose=app.frame(self);choose.pack(fill="x")
        self.chosen=ttk.Label(choose,text="Seleziona un comandante");self.chosen.pack(side="left",fill="x",expand=True)
        app.button(choose,"Imposta comandante",lambda:self.choose(False)).pack(side="left",padx=2)
        app.button(choose,"+ Partner / Background",lambda:self.choose(True)).pack(side="left",padx=2)
        app.button(choose,"Carica mazzo tipico",self.load,True).pack(side="left",padx=2)
        self.loading=LoadingBanner(self,"Cerca un comandante per iniziare");self.loading.pack(fill="x",pady=6)
        body=ttk.Panedwindow(self,orient="horizontal");body.pack(fill="both",expand=True)
        left=app.frame(body,padding=5);right=app.frame(body,padding=5);body.add(left,weight=1);body.add(right,weight=3)
        ttk.Label(left,text="Risultati comandante",style="Head.TLabel").pack(anchor="w")
        self.search_tree=app.tree(left,("Nome","Identità"),(220,70));self.search_tree.bind("<Double-1>",lambda e:self.choose(False))
        app.hover.bind(self.search_tree,lambda row:self.results.get(row))
        self.info=ttk.Label(right,text="Nessun mazzo caricato",style="Metric.TLabel",wraplength=730);self.info.pack(anchor="w",pady=3)
        actions=app.frame(right);actions.pack(fill="x",pady=4)
        self.compare=app.button(actions,"Compare",lambda:CompareWindow(app,self.data),True);self.compare.pack(side="left");self.compare.state(["disabled"])
        self.link=app.button(actions,"Apri EDHREC",lambda:webbrowser.open(self.data["url"]));self.link.pack(side="left",padx=3);self.link.state(["disabled"])
        app.button(actions,"Aggiorna",lambda:self.load(True)).pack(side="left",padx=3)
        self.filter=tk.StringVar();self.kind=tk.StringVar(value="Tutte")
        ttk.Entry(actions,textvariable=self.filter,width=20).pack(side="right")
        cb=ttk.Combobox(actions,values=list(SUGGEST_TYPES),textvariable=self.kind,state="readonly",width=14);cb.pack(side="right");cb.bind("<<ComboboxSelected>>",lambda e:self.render())
        self.filter.trace_add("write",lambda *_:self.render())
        self.tree=app.tree(right,("Zona","Q.tà","Nome","Tipo","Possedute","€"),(90,45,230,200,75,70))
        app.hover.bind(self.tree,lambda row:(self.list_rows.get(row) if not self.list_rows.get(row,{}).get("unresolved") else None))
        self.preview=PreviewPanel(right,app.preview_service,app.icons);self.preview.pack(fill="x",pady=4)
        self.tree.bind("<<TreeviewSelect>>",lambda e:preview_card(self.preview,selected(self.tree,self.list_rows)))
    def search(self):
        q=self.query.get().strip()
        if not q:return
        self.search_seq+=1;seq=self.search_seq;online=self.online.get()
        def done(cards):
            if seq!=self.search_seq:return
            self.results={};self.search_tree.delete(*self.search_tree.get_children())
            for c in cards:
                row=self.search_tree.insert("","end",values=(c["name"],c.get("colors") or "C"));self.results[row]=c
        self.app.run_job("Ricerca comandanti…",lambda:commander_search(self.app.db,self.app.api,q,online),done,scope=self.loading)
    def choose(self,partner):
        c=selected(self.search_tree,self.results)
        if not c:return
        if partner:
            if not self.commanders or not compatible_pair(self.commanders[0],c):
                messagebox.showinfo("Comandante","La coppia non è compatibile.",parent=self);return
            self.commanders=[self.commanders[0],c]
        else:self.commanders=[c]
        self.load_seq+=1;self.data=None;self.info["text"]="Carica il mazzo tipico della nuova selezione.";self.compare.state(["disabled"]);self.link.state(["disabled"]);self.render()
        self.chosen["text"]=" / ".join(c["name"] for c in self.commanders)
    def load(self,force=False):
        cmd=list(self.commanders)
        if not commander_group_valid(cmd):messagebox.showinfo("Mazzo tipico","Seleziona un comandante o una coppia valida.",parent=self);return
        self.load_seq+=1;seq=self.load_seq
        def done(data):
            if seq!=self.load_seq:return
            self.data=data;self.info["text"]=data["name"]+" · "+data["source"]+" · 100 carte"+(f" · {len(data['unresolved'])} senza dettagli" if data["unresolved"] else "")
            self.compare.state(["!disabled"]);self.link.state(["!disabled"]);self.render()
        self.app.run_job("Caricamento mazzo tipico…",lambda:load_typical(self.app.collection_tab.edhrec,self.app.db,self.app.api,cmd,self.app.report_progress,force),done,scope=self.loading)
    def render(self):
        if not hasattr(self,"tree"):return
        self.tree.delete(*self.tree.get_children());self.list_rows={};self.preview.clear()
        if not self.data:return
        owned=self.app.collection.counts()
        for c,z,q in sorted(self.data["entries"],key=lambda x:(x[1]!="Comandante",x[0]["name"].casefold())):
            if norm(self.filter.get()) not in norm(c["name"]) or not matches_type(c,self.kind.get()):continue
            row=self.tree.insert("","end",values=(LABELS[z],q,c["name"],c.get("type") or "Non risolta",owned.get(c["id"],0),cost(c)));self.list_rows[row]=c

class CompareWindow(tk.Toplevel):
    def __init__(self,app,source):
        super().__init__(app);self.app=app;self.source=source;self.target=None;self.rows={};self.seq=0
        self.title("Compare · "+source["name"]);self.geometry("1150x770");self.minsize(820,570)
        frame=app.frame(self,padding=14);frame.pack(fill="both",expand=True)
        ttk.Label(frame,text="Compare",style="Hero.TLabel").pack(anchor="w")
        ttk.Label(frame,text="A · "+source["name"],style="Head.TLabel").pack(anchor="w",pady=(5,3))
        bar=app.frame(frame);bar.pack(fill="x",pady=4)
        self.targets={}
        if not source.get("source") and source.get("format")=="Commander" and commander_group_valid(current_commanders(source)):
            self.targets["Mazzo tipico · stesso commander"]="typical"
        for d in app.db.rows("SELECT id,name,format FROM decks ORDER BY name COLLATE NOCASE"):
            if d["id"]!=source.get("id"):self.targets[f"{d['name']} · {d['format']} (#{d['id']})"]=d["id"]
        self.choice=tk.StringVar(value=next(iter(self.targets),""))
        ttk.Label(bar,text="B").pack(side="left")
        ttk.Combobox(bar,textvariable=self.choice,values=list(self.targets),state="readonly").pack(side="left",fill="x",expand=True,padx=6)
        app.button(bar,"Compare",self.load,True).pack(side="left")
        self.loading=LoadingBanner(frame,"Seleziona il mazzo B");self.loading.pack(fill="x",pady=5)
        self.summary=ttk.Label(frame,text="Seleziona due liste da confrontare.",style="Metric.TLabel",wraplength=1050);self.summary.pack(anchor="w",pady=6)
        bar=app.frame(frame);bar.pack(fill="x",pady=5)
        self.scope=tk.StringVar(value="Main + Commander");self.status=tk.StringVar(value="Tutte");self.kind=tk.StringVar(value="Tutte");self.query=tk.StringVar()
        for v,choices in ((self.scope,SCOPES),(self.status,FILTERS),(self.kind,SUGGEST_TYPES)):
            cb=ttk.Combobox(bar,textvariable=v,values=list(choices),state="readonly",width=19);cb.pack(side="left",padx=3);cb.bind("<<ComboboxSelected>>",lambda e:self.render())
        ttk.Entry(bar,textvariable=self.query).pack(side="left",fill="x",expand=True,padx=4);self.query.trace_add("write",lambda *_:self.render())
        self.tree=app.tree(frame,("Nome","A","B","Δ B−A","Esito","Zona A","Zona B","Tipo","Possedute","€"),(230,40,40,65,125,100,100,170,70,70))
        for status,color in (("Solo A","#e9ae9d"),("Solo B","#79d9be"),("Quantità diverse","#e8c67d"),("Zone diverse","#e8c67d")):self.tree.tag_configure(status,foreground=color)
        self.app.hover.bind(self.tree,lambda row:self.rows.get(row) if not self.rows.get(row,{}).get("unresolved") else None)
        self.preview=PreviewPanel(frame,app.preview_service,app.icons);self.preview.pack(fill="x",pady=4)
        self.tree.bind("<<TreeviewSelect>>",lambda e:preview_card(self.preview,selected(self.tree,self.rows)))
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
        r=compare_decks(self.source["entries"],self.target["entries"],self.scope.get())
        simp="—" if r["similarity"] is None else str(r["similarity"])+"%"
        self.summary["text"]=f"B · {self.target['name']}   |   {r['total_a']} / {r['total_b']} carte   ·   Comuni {r['common']}   ·   Solo A {r['only_a']}   ·   Solo B {r['only_b']}   ·   Similarità {simp}\nA {r['value_a']['price']} ({r['value_a']['priced']}/{r['total_a']} quotate)   ·   B {r['value_b']['price']} ({r['value_b']['priced']}/{r['total_b']} quotate)"
        self.tree.delete(*self.tree.get_children());self.rows={};self.preview.clear();owned=self.app.collection.counts()
        for line in r["rows"]:
            c=line["card"];s=line["status"];f=self.status.get()
            if f!="Tutte" and not (f=="Differenze" and s!="In comune") and not (f=="In comune" and line["common"]) and f!=s:continue
            if norm(self.query.get()) not in norm(c["name"]) or not matches_type(c,self.kind.get()):continue
            row=self.tree.insert("","end",values=(c["name"],line["a"],line["b"],f"{line['delta']:+d}",s,", ".join(LABELS[z] for z in line["zones_a"]),", ".join(LABELS[z] for z in line["zones_b"]),c.get("type") or "Non risolta",owned.get(c["id"],0),cost(c)),tags=(s,));self.rows[row]=c
