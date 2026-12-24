"""Deck-local statistics plus cache-first EDHREC comparison, without invented data."""
from __future__ import annotations
from collections import Counter
import math,re,time,webbrowser
import tkinter as tk
from tkinter import ttk,messagebox
from collection_data import norm,commander_group_valid,candidate_error,context_for,identity
from commander_data import BASE,slug,tag_extract
from loading_ui import LoadingBanner

LABELS={"Mazzo":"Main","Comandante":"Commander","Sideboard":"Sideboard","Companion":"Companion","Maybeboard":"Maybeboard"}
COLOR_LABELS={"W":"Bianco","U":"Blu","B":"Nero","R":"Rosso","G":"Verde","C":"Incolore"}
COLORS={"W":"#eee5c8","U":"#67a8e7","B":"#a6a4ae","R":"#ec786a","G":"#76b78b","C":"#99aebd"}
def deck_metrics(entries,owned,scope="Deck"):
    chosen=[(c,z,q) for c,z,q in entries if scope=="Tutte le zone" or (scope=="Deck" and z in ("Mazzo","Comandante")) or z==scope]
    curve=Counter();types=Counter();pips=Counter();color_ids=Counter();rarities=Counter();quantities=Counter();names={}
    lands=0;nonland=0;mv_sum=0
    for card,zone,q in chosen:
        head=card.get("type","").split(" // ")[0].split(" — ")[0]
        if "Land" in head:kind="Terre";lands+=q
        else:
            kind=next((it for t,it in [("Creature","Creature"),("Planeswalker","Planeswalker"),("Artifact","Artefatti"),("Enchantment","Incantesimi"),("Instant","Istantanei"),("Sorcery","Stregonerie"),("Battle","Battaglie")] if t in head),"Altro")
            nonland+=q;mv=max(0,float(card.get("cmc") or 0));mv_sum+=mv*q;curve[min(7,int(mv))]+=q
        types[kind]+=q
        for symbol in re.findall(r"\{([^}]+)\}",card.get("mana","")):
            for c in "WUBRGC":
                if c in symbol.split("/"):pips[c]+=q
        for c in card.get("colors","") or "C":color_ids[c]+=q
        rarities[card.get("rarity") or "—"]+=q
        quantities[card["id"]]+=q;names[card["id"]]=card["name"]
    missing=[(names[i],n-owned.get(i,0)) for i,n in quantities.items() if n>owned.get(i,0)]
    total=sum(quantities.values());covered=total-sum(q for _,q in missing)
    return dict(total=total,distinct=len(quantities),lands=lands,avg=mv_sum/nonland if nonland else 0,nonland=nonland,curve=curve,types=types,pips=pips,color_ids=color_ids,rarities=rarities,covered=covered,missing=sorted(missing),zones=Counter({z:sum(q for _,zz,q in entries if z==zz) for z in LABELS}))

def integer(x):
    try:return int(x)
    except (ValueError,TypeError):return None
def decimal(x):
    try:return float(x)
    except (ValueError,TypeError):return None

def parse_edhrec(data):
    """Use actual counts/denominators or explicit percent labels, never guess."""
    container=data.get("container",{}).get("json_dict",{})
    rows={}
    for section in container.get("cardlists",[]):
        group=section.get("header") or section.get("tag") or "Carte"
        # Exclude commanders/partner suggestions; those are not cards in the 99.
        if any(s in str(group).casefold() for s in ("commander","partner","similar")):continue
        for item in section.get("cardviews",[]):
            name=item.get("name")
            if not name:continue
            n=integer(item.get("num_decks"));den=integer(item.get("potential_decks"))
            if n is None and den:n=integer(item.get("inclusion"))
            label=str(item.get("label") or "")
            m=re.search(r"(-?\d+(?:\.\d+)?)\s*%",label)
            # Some legacy records store absolute inclusion instead of num_decks.
            pct=round(100*n/den,1) if n is not None and den and 0<=n<=den else decimal(m[1]) if m else None
            if pct is not None and not 0<=pct<=100:pct=None
            synergy=decimal(item.get("synergy"));lift=decimal(item.get("lift"))
            # EDHREC synergy values may be fractional (current JSON) or percent labels.
            if synergy is not None and -1<=synergy<=1:synergy*=100
            if lift is not None:synergy=None
            key=norm(name)
            row=dict(name=name,pct=pct,synergy=synergy,lift=lift,num=n,den=den,group=str(group))
            if key not in rows or (rows[key]["pct"] is None and pct is not None):rows[key]=row
    commander=container.get("card",{})
    return rows,tag_extract(data),integer(commander.get("num_decks")) or integer(data.get("num_decks"))

def edhrec_slug_candidates(commanders):
    names=[slug(c["name"]) for c in commanders]
    if len(names)==1:return names
    if len(names)==2:return list(dict.fromkeys(["-".join(sorted(names)),"-".join(names),"-".join(reversed(names))]))
    return []

def load_comparison(service,commanders,progress=lambda x:None,force=False):
    candidates=edhrec_slug_candidates(commanders)
    last_error="Dati EDHREC non disponibili."
    for name in candidates:
        file="deckstats_"+name+".json";cached=service.read(file)
        if cached and not force and time.time()-cached["at"]<86400:
            return cached["data"],name,"EDHREC · cache locale"
        try:
            progress("EDHREC · caricamento delle raccomandazioni…")
            data=service.get(BASE+"/pages/commanders/"+name+".json")
            # An empty/mismatched response is not a successful lookup.
            if not data.get("container",{}).get("json_dict",{}).get("cardlists"):raise ValueError("Risposta EDHREC senza dati sulle carte.")
            service.write(file,{"at":time.time(),"data":data})
            return data,name,"EDHREC · dati online"
        except Exception as e:
            last_error=str(e)
            if cached:return cached["data"],name,"EDHREC · cache precedente (rete non disponibile)"
    raise RuntimeError(last_error)

class DeckStatsWindow(tk.Toplevel):
    def __init__(self,app,deck,entries,owned):
        super().__init__(app);self.app=app;self.deck=deck;self.entries=list(entries);self.owned=owned;self.rows={};self.slug=None;self.seq=0
        self.title("EDHREC e statistiche · "+deck["name"]);self.geometry("1150x800");self.minsize(800,620);self.transient(app)
        outer=app.frame(self,padding=14);outer.pack(fill="both",expand=True)
        ttk.Label(outer,text=deck["name"]+" · "+deck["format"],style="Hero.TLabel").pack(anchor="w")
        self.tabs=ttk.Notebook(outer);self.tabs.pack(fill="both",expand=True,pady=(8,0))
        local=app.frame(self.tabs,padding=12);ed=app.frame(self.tabs,padding=12);self.tabs.add(local,text="Statistiche mazzo");self.tabs.add(ed,text="EDHREC · confronto")
        self.build_local(local);self.build_edhrec(ed);self.render_local();self.render_edhrec();self.fetch()
    def build_local(self,p):
        row=self.app.frame(p);row.pack(fill="x")
        ttk.Label(row,text="Analizza").pack(side="left")
        self.scope=tk.StringVar(value="Deck");cb=ttk.Combobox(row,textvariable=self.scope,values=("Deck","Tutte le zone",*LABELS.values()),state="readonly",width=18);cb.pack(side="left",padx=8);cb.bind("<<ComboboxSelected>>",lambda e:self.render_local())
        self.summary=self.app.frame(p);self.summary.pack(fill="x",pady=12);self.metrics=[]
        for title in ("Carte","Carte diverse","Terre","MV medio (non terre)","Copie possedute"):
            cell=self.app.frame(self.summary,padding=7);cell.pack(side="left",fill="x",expand=True)
            ttk.Label(cell,text=title,style="Muted.TLabel").pack(anchor="w")
            v=ttk.Label(cell,text="—",style="Hero.TLabel");v.pack(anchor="w");self.metrics.append(v)
        charts=self.app.frame(p);charts.pack(fill="x")
        self.curve=tk.Canvas(charts,height=200,bg="#15202d",highlightthickness=0);self.curve.pack(side="left",fill="both",expand=True,padx=(0,5))
        self.color=tk.Canvas(charts,height=200,bg="#15202d",highlightthickness=0);self.color.pack(side="left",fill="both",expand=True,padx=(5,0))
        self.curve.bind("<Configure>",lambda e:self.draw_charts());self.color.bind("<Configure>",lambda e:self.draw_charts())
        bottom=ttk.Panedwindow(p,orient="horizontal");bottom.pack(fill="both",expand=True,pady=8)
        left=self.app.frame(bottom,padding=5);right=self.app.frame(bottom,padding=5);bottom.add(left,weight=1);bottom.add(right,weight=1)
        ttk.Label(left,text="Distribuzione tipi, zone e rarità",style="Head.TLabel").pack(anchor="w")
        self.breakdown=self.app.tree(left,("Categoria","Voce","Carte"),(110,180,65))
        ttk.Label(right,text="Carte mancanti nella collezione",style="Head.TLabel").pack(anchor="w")
        self.missing=self.app.tree(right,("Nome","Copie mancanti"),(250,110))
    def render_local(self):
        scope=next((z for z,label in LABELS.items() if label==self.scope.get()),self.scope.get())
        self.m=deck_metrics(self.entries,self.owned,scope);m=self.m
        for label,v in zip(self.metrics,(m["total"],m["distinct"],m["lands"],f'{m["avg"]:.2f}',f'{m["covered"]}/{m["total"]}')):label["text"]=str(v)
        for t in (self.breakdown,self.missing):t.delete(*t.get_children())
        for cat,values in (("Tipo",m["types"]),("Zona",m["zones"]),("Rarità",m["rarities"]),("Identità colore",{COLOR_LABELS[k]:v for k,v in m["color_ids"].items() if k in COLOR_LABELS})):
            for name,q in values.items():self.breakdown.insert("","end",values=(cat,LABELS.get(name,name),q))
        for name,q in m["missing"]:self.missing.insert("","end",values=(name,q))
        self.draw_charts()
    def draw_charts(self):
        if not hasattr(self,"m"):return
        for c in (self.curve,self.color):c.delete("all")
        c=self.curve;w=max(300,c.winfo_width());h=max(190,c.winfo_height());base=h-30;peak=max([1,*self.m["curve"].values()])
        c.create_text(14,15,text="Curva di mana · escluse terre",fill="#eef5fc",font=("Segoe UI",11,"bold"),anchor="w")
        step=(w-32)/8
        for i in range(8):
            n=self.m["curve"][i];x=16+i*step;top=base-(base-45)*n/peak
            c.create_rectangle(x+5,top,x+step-5,base,fill="#70dfc4",outline="")
            c.create_text(x+step/2,top-9,text=str(n),fill="#eef5fc")
            c.create_text(x+step/2,base+12,text=str(i) if i<7 else "7+",fill="#94afb8")
        c=self.color;w=max(300,c.winfo_width());h=max(190,c.winfo_height())
        c.create_text(14,15,text="Simboli di mana nei costi",fill="#eef5fc",font=("Segoe UI",11,"bold"),anchor="w")
        peak=max([1,*self.m["pips"].values()]);step=(h-38)/6
        for i,k in enumerate("WUBRGC"):
            y=34+i*step;n=self.m["pips"][k]
            c.create_text(12,y+step/2,text=COLOR_LABELS[k],fill="#eef5fc",anchor="w")
            c.create_rectangle(80,y+3,80+(w-120)*n/peak,y+step-3,fill=COLORS[k],outline="")
            c.create_text(w-12,y+step/2,text=str(n),fill="#eef5fc",anchor="e")
    def build_edhrec(self,p):
        self.commanders=[c for c,z,q in self.entries if z=="Comandante" for _ in range(q)]
        self.ed_status=ttk.Label(p,text=" · ".join(c["name"] for c in self.commanders) or "Nessun comandante impostato",style="Head.TLabel");self.ed_status.pack(anchor="w")
        self.loading=LoadingBanner(p,"In attesa");self.loading.pack(fill="x",pady=7)
        self.tags=ttk.Label(p,text="",wraplength=950,style="Muted.TLabel");self.tags.pack(anchor="w",pady=(0,6))
        row=self.app.frame(p);row.pack(fill="x",pady=(0,7))
        self.view=tk.StringVar(value="Tutte");combo=ttk.Combobox(row,textvariable=self.view,values=("Tutte","Già nel mazzo","Suggerite assenti","Mie carte senza dato EDHREC"),state="readonly",width=28);combo.pack(side="left");combo.bind("<<ComboboxSelected>>",lambda e:self.render_edhrec())
        self.search=tk.StringVar();entry=ttk.Entry(row,textvariable=self.search);entry.pack(side="left",fill="x",expand=True,padx=6);self.search.trace_add("write",lambda *_:self.render_edhrec())
        self.app.button(row,"Aggiorna",lambda:self.fetch(True)).pack(side="right",padx=3)
        self.app.button(row,"Apri EDHREC",self.open_site).pack(side="right")
        self.info=ttk.Label(p,text="La pagina EDHREC include le raccomandazioni disponibili, non tutte le carte del formato.",style="Muted.TLabel",wraplength=1000);self.info.pack(anchor="w",pady=(0,4))
        self.tree=self.app.tree(p,("Nome","Inclusione %","Lift ×","Sinergia %","Mazzi","Nel mazzo","Possedute","Categoria"),(215,100,75,95,85,80,85,170))
        self.tree.column("Nome",stretch=True);self.tree.column("Categoria",stretch=True)
    def fetch(self,force=False):
        if self.deck["format"]!="Commander" or not commander_group_valid(self.commanders):
            self.loading.finish("EDHREC disponibile con un comandante Commander valido.",True);return
        self.seq+=1;seq=self.seq
        service=self.app.collection_tab.edhrec
        def work():return load_comparison(service,self.commanders,self.app.report_progress,force)
        def done(result):
            if not self.winfo_exists() or seq!=self.seq:return
            data,self.slug,source=result;self.rows,tags,total=parse_edhrec(data)
            self.loading.finish(source)
            self.tags["text"]=("Archetipi: "+" · ".join(f"{n} ({q:,})" for n,q in tags) if tags else "Archetipi non disponibili")+ (f"  |  {total:,} mazzi" if total is not None else "")
            self.render_edhrec()
        def fail(e):
            if self.winfo_exists() and seq==self.seq:
                self.loading.finish("EDHREC non disponibile · statistiche locali sempre accessibili",True)
                self.info["text"]="Dati EDHREC non disponibili. Riprova con Aggiorna."
        self.app.run_job("Caricamento statistiche EDHREC…",work,done,fail,scope=self.loading)
    def render_edhrec(self):
        if not hasattr(self,"tree"):return
        self.tree.delete(*self.tree.get_children())
        main={norm(c["name"]):(c,q) for c,z,q in self.entries if z=="Mazzo"}
        # Look up owned copies by name in a single local inventory pass.
        owned={norm(c["name"]):q for c,q in self.app.collection.cards()}
        rows=dict(self.rows)
        for key,(c,q) in main.items():
            rows.setdefault(key,dict(name=c["name"],pct=None,synergy=None,lift=None,num=None,den=None,group="Dato non disponibile"))
        view=self.view.get();query=norm(self.search.get())
        subset=sorted(rows.items(),key=lambda item:(item[1]["pct"] is None,-(item[1]["pct"] or 0),item[1]["name"].casefold()))
        for key,r in subset:
            if query not in norm(r["name"]):continue
            present=key in main
            if view=="Già nel mazzo" and not present or view=="Suggerite assenti" and present or view=="Mie carte senza dato EDHREC" and (not present or r["pct"] is not None):continue
            pct="—" if r["pct"] is None else f'{r["pct"]:.1f}'
            syn="—" if r["synergy"] is None else f'{r["synergy"]:+.1f}'
            lift="—" if r.get("lift") is None else f'{r["lift"]:.2f}×'
            self.tree.insert("","end",values=(r["name"],pct,lift,syn,r["num"] if r["num"] is not None else "—",main[key][1] if present else 0,owned.get(key,0),r["group"]))
        matched=sum(k in self.rows for k in main)
        known=[self.rows[k]["pct"] for k in main if k in self.rows and self.rows[k]["pct"] is not None]
        avg=f" · inclusione media delle {len(known)} carte con dato: {sum(known)/len(known):.1f}%" if known else ""
        self.info["text"]=f"{matched}/{len(main)} carte diverse del Main presenti nelle raccomandazioni EDHREC{avg}. — = dato assente, non 0%."
    def open_site(self):
        slugs=edhrec_slug_candidates(self.commanders)
        if self.slug or slugs:webbrowser.open("https://edhrec.com/commanders/"+(self.slug or slugs[0]))
