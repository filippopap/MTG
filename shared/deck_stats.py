"""Deck-local statistics plus cache-first EDHREC comparison, without invented data."""
from __future__ import annotations
from collections import Counter
from core.deck_math import deck_math
from services.deck_power import land_back,evaluate
import math,re,time,webbrowser,urllib.parse
from shared.card_display import enrich_cards,market_total,price_text
import tkinter as tk
from tkinter import ttk,messagebox
from core.collection_data import norm,commander_group_valid,candidate_error,context_for,identity
from services.commander_data import BASE,slug,tag_extract
from desktop.loading_ui import LoadingBanner
from core.layout import VIEWS,load_layout,save_layout,tile_lines,normalize_view
from shared.editor_view import CardGrid
from shared.card_preview import PreviewPanel

LABELS={"Mazzo":"Main","Comandante":"Commander","Sideboard":"Sideboard","Companion":"Companion","Maybeboard":"Maybeboard"}
COLOR_LABELS={"W":"Bianco","U":"Blu","B":"Nero","R":"Rosso","G":"Verde","C":"Incolore"}
COLORS={"W":"#eee5c8","U":"#67a8e7","B":"#a6a4ae","R":"#ec786a","G":"#76b78b","C":"#99aebd"}
def deck_metrics(entries,owned,scope="Deck"):
    chosen=[(c,z,q) for c,z,q in entries if scope=="Tutte le zone" or (scope=="Deck" and z in ("Mazzo","Comandante")) or z==scope]
    from core.card_tags import effective
    role_tags=Counter();curve=Counter();types=Counter();pips=Counter();color_ids=Counter();rarities=Counter();quantities=Counter();names={}
    lands=0;mdfc_lands=0;nonland=0;mv_sum=0
    for card,zone,q in chosen:
        head=card.get("type","").split(" // ")[0].split(" — ")[0]
        if land_back(card):mdfc_lands+=q
        if "Land" in head:kind="Terre";lands+=q
        else:
            kind=next((it for t,it in [("Creature","Creature"),("Planeswalker","Planeswalker"),("Artifact","Artefatti"),("Enchantment","Incantesimi"),("Instant","Istantanei"),("Sorcery","Stregonerie"),("Battle","Battaglie")] if t in head),"Altro")
            nonland+=q;mv=max(0,float(card.get("cmc") or 0));mv_sum+=mv*q;curve[min(7,int(mv))]+=q
        for tag in effective(card) or ["Senza etichetta"]:role_tags[tag]+=q
        types[kind]+=q
        for symbol in re.findall(r"\{([^}]+)\}",card.get("mana","")):
            for c in "WUBRGC":
                if c in symbol.split("/"):pips[c]+=q
        for c in card.get("colors","") or "C":color_ids[c]+=q
        rarities[card.get("rarity") or "—"]+=q
        quantities[card["id"]]+=q;names[card["id"]]=card["name"]
    missing=[(names[i],n-owned.get(i,0)) for i,n in quantities.items() if n>owned.get(i,0)]
    total=sum(quantities.values());covered=total-sum(q for _,q in missing)
    return dict(math=deck_math(entries),total=total,distinct=len(quantities),lands=lands,mdfc_lands=mdfc_lands,avg=mv_sum/nonland if nonland else 0,nonland=nonland,curve=curve,role_tags=role_tags,types=types,pips=pips,color_ids=color_ids,rarities=rarities,covered=covered,missing=sorted(missing),zones=Counter({z:sum(q for _,zz,q in entries if z==zz) for z in dict.fromkeys([*LABELS,*(zz for _,zz,_ in entries)])}))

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

def expand_recommendations(service,data,progress):
    sections=data.get("container",{}).get("json_dict",{}).get("cardlists",[])
    budget=60
    for section in sections:
        if any(s in str(section.get("header") or section.get("tag") or "").casefold() for s in ("commander","partner","similar")):continue
        seen=set()
        while section.get("more") and budget:
            url=urllib.parse.urljoin(BASE+"/pages/",str(section["more"]))
            if url in seen:break
            seen.add(url);budget-=1
            progress("EDHREC · ulteriori raccomandazioni…")
            try:
                page=service.get(url)
                nested=page.get("container",{}).get("json_dict",{}).get("cardlists",[])
                page=next((x for x in nested if x.get("tag")==section.get("tag")),nested[0] if nested else page)
                if not page.get("cardviews"):break
                section.setdefault("cardviews",[]).extend(page["cardviews"])
                if page.get("more"):section["more"]=page["more"]
                else:section.pop("more",None)
            except Exception:break
    return data

def load_comparison(service,commanders,progress=lambda x:None,force=False):
    candidates=edhrec_slug_candidates(commanders)
    last_error="Dati EDHREC non disponibili."
    for name in candidates:
        file="deckstats_"+name+".json";cached=service.read(file)
        if cached and not force and time.time()-cached["at"]<86400:
            data=cached["data"];expand_recommendations(service,data,progress)
            service.write(file,{"at":cached["at"],"data":data})
            return data,name,"EDHREC · cache locale"
        try:
            progress("EDHREC · caricamento delle raccomandazioni…")
            data=service.get(BASE+"/pages/commanders/"+name+".json")
            # An empty/mismatched response is not a successful lookup.
            if not data.get("container",{}).get("json_dict",{}).get("cardlists"):raise ValueError("Risposta EDHREC senza dati sulle carte.")
            expand_recommendations(service,data,progress)
            service.write(file,{"at":time.time(),"data":data})
            return data,name,"EDHREC · dati online"
        except Exception as e:
            last_error=str(e)
            if cached:return cached["data"],name,"EDHREC · cache precedente (rete non disponibile)"
    raise RuntimeError(last_error)

SUGGEST_TYPES={"Tutte":None,"Creature":"Creature","Artefatti":"Artifact","Incantesimi":"Enchantment","Istantanei":"Instant","Stregonerie":"Sorcery","Planeswalker":"Planeswalker","Terre":"Land","Battaglie":"Battle","Altro":None}
def matches_type(card,kind):
    if kind=="Tutte":return True
    heads=" ".join(face.split(" — ")[0] for face in card.get("type","").split(" // "))
    types=set(re.findall(r"\b\w+\b",heads))
    if kind=="Altro":return not any(t in types for t in SUGGEST_TYPES.values() if t)
    return SUGGEST_TYPES.get(kind) in types

def suggestion_rows(rows,cards,entries,fmt,kind="Tutte",query=""):
    existing_names={norm(c["name"]) for c,z,q in entries}
    existing_ids={c["id"] for c,z,q in entries}
    ctx=context_for(entries,fmt,"Mazzo")
    selected=[]
    for key,r in rows.items():
        c=cards.get(key)
        if not c or key in existing_names or c["id"] in existing_ids:continue
        if norm(query) not in norm(r["name"]) or not matches_type(c,kind):continue
        if candidate_error(c,ctx):continue
        selected.append((key,r,c))
    return sorted(selected,key=lambda item:(item[1]["pct"] is None,-(item[1]["pct"] or 0),-(item[1]["num"] or 0),item[1]["name"].casefold()))

EDHREC_VIEW_KEYS={"comparison":"edhrec_compare","suggestions":"edhrec_suggestions"}

def edhrec_views(db):
    return {mode:load_layout(db,key)["view"] for mode,key in EDHREC_VIEW_KEYS.items()}

def save_edhrec_view(db,mode,view):
    view=normalize_view(view)
    if mode not in EDHREC_VIEW_KEYS or view not in VIEWS:raise ValueError("Vista EDHREC non valida.")
    key=EDHREC_VIEW_KEYS[mode]
    prefs=load_layout(db,key);prefs["view"]=view;save_layout(db,prefs,key)
    return edhrec_views(db)

def comparison_rows(rows,cards,entries):
    """Same comparison source for desktop and web, including Main cards without EDHREC data."""
    main={norm(c["name"]):(c,q) for c,z,q in entries if z=="Mazzo"}
    all_rows=dict(rows)
    for key,(c,q) in main.items():
        all_rows.setdefault(key,dict(name=c["name"],pct=None,synergy=None,lift=None,num=None,den=None,group="Dato non disponibile"))
    result=[]
    for key,r in sorted(all_rows.items(),key=lambda item:(item[1]["pct"] is None,-(item[1]["pct"] or 0),item[1]["name"].casefold())):
        c=cards.get(key) or (main[key][0] if key in main else None)
        result.append((key,r,c,main[key][1] if key in main else 0))
    return result

def edhrec_values(r):
    return ("—" if r.get("pct") is None else f'{r["pct"]:.1f}',
            "—" if r.get("lift") is None else f'{r["lift"]:.2f}×',
            "—" if r.get("synergy") is None else f'{r["synergy"]:+.1f}',
            r.get("num") if r.get("num") is not None else "—")

def edhrec_caption(card,qty,owned,visible):
    """Compact metrics below the full image; respect the selected list columns."""
    r=card.get("_edhrec",{});pct,lift,syn,n=edhrec_values(r)
    metrics=(("Inclusione %","Inclusione: "+(pct+"%" if pct!="—" else pct)),
             ("Lift ×","Lift: "+lift),("Sinergia %","Sinergia: "+(syn+"%" if syn!="—" else syn)),
             ("Mazzi","Mazzi: "+str(n)),("Nel mazzo","Nel mazzo: "+str(r.get("in_deck",0))),
             ("Categoria",str(r.get("group","—"))))
    return [text for col,text in metrics if col in visible]+tile_lines(card,qty,owned,visible)

def resolve_cards(db,api,rows,entries,progress,force=False):
    local={key:db.find(row["name"]) for key,row in rows.items()}
    for c,z,q in entries:local.setdefault(norm(c["name"]),c)
    candidates=[c if c else {"name":rows[key]["name"]} for key,c in local.items()]
    fresh,error=enrich_cards(db,api,candidates,progress,force)
    for key in list(local):
        c=local[key]
        local[key]=(fresh.get(c["id"]) or c) if c else db.find(rows[key]["name"])
    return local,error

class DeckStatsWindow(tk.Toplevel):
    def __init__(self,app,deck,entries,owned):
        super().__init__(app);self.app=app;self.deck=deck;self.entries=list(entries);self.owned=owned;self.rows={};self.card_map={};self.suggest_selection={};self.slug=None;self.seq=0;self.edhrec_grids={};self.edhrec_modes={};self.edhrec_meta={};self.detail_window=None
        app.secondary_navigation(self);self.title("EDHREC e statistiche · "+deck["name"]);self.geometry("1150x800");self.minsize(800,620);self.transient(app)
        outer=app.frame(self,padding=14);outer.pack(fill="both",expand=True)
        header=app.frame(outer);header.pack(fill="x")
        ttk.Label(header,text=deck["name"]+" · "+deck["format"],style="Hero.TLabel").pack(side="left")
        app.button(header,"Compare",lambda:app.open_compare(deck["id"])).pack(side="right")
        self.tabs=ttk.Notebook(outer);self.tabs.pack(fill="both",expand=True,pady=(8,0))
        local=app.frame(self.tabs,padding=12);ed=app.frame(self.tabs,padding=12);self.tabs.add(local,text="Statistiche mazzo");self.tabs.add(ed,text="EDHREC · confronto");suggest=app.frame(self.tabs,padding=12);self.tabs.add(suggest,text="EDHREC · suggerimenti")
        self.build_local(local);self.build_edhrec(ed);self.build_suggestions(suggest);self.render_local();self.render_edhrec();self.render_suggestions();self.fetch()
    def build_local(self,p):
        row=self.app.frame(p);row.pack(fill="x")
        ttk.Label(row,text="Analizza").pack(side="left")
        self.scope=tk.StringVar(value="Deck");cb=ttk.Combobox(row,textvariable=self.scope,values=("Deck","Tutte le zone",*LABELS.values()),state="readonly",width=18);cb.pack(side="left",padx=8);cb.bind("<<ComboboxSelected>>",lambda e:self.render_local())
        self.summary=self.app.frame(p);self.summary.pack(fill="x",pady=12);self.metrics=[]
        for title in ("Carte","Carte diverse","Terre","MV medio (non terre)","Copie possedute","Valore Cardmarket"):
            cell=self.app.frame(self.summary,padding=7);cell.pack(side="left",fill="x",expand=True)
            ttk.Label(cell,text=title,style="Muted.TLabel").pack(anchor="w")
            v=ttk.Label(cell,text="—",style="Hero.TLabel");v.pack(anchor="w");self.metrics.append(v)
        self.analysis_summary=ttk.Label(p,text="",style="Muted.TLabel",wraplength=1050);self.analysis_summary.pack(anchor="w",pady=(0,8))
        charts=self.app.frame(p);charts.pack(fill="x")
        self.curve=tk.Canvas(charts,height=200,bg="#15202d",highlightthickness=0);self.curve.pack(side="left",fill="both",expand=True,padx=(0,5))
        self.color=tk.Canvas(charts,height=200,bg="#15202d",highlightthickness=0);self.color.pack(side="left",fill="both",expand=True,padx=(5,0))
        self.curve.bind("<Configure>",lambda e:self.draw_charts());self.color.bind("<Configure>",lambda e:self.draw_charts())
        self.tag_tab=self.app.frame(self.tabs,padding=10);self.tabs.add(self.tag_tab,text="Distribuzione etichette")
        self.tag_chart=tk.Canvas(self.tag_tab,bg="#15202d",highlightthickness=0);tag_scroll=ttk.Scrollbar(self.tag_tab,orient="vertical",command=self.tag_chart.yview);self.tag_chart.configure(yscrollcommand=tag_scroll.set);tag_scroll.pack(side="right",fill="y");self.tag_chart.pack(side="left",fill="both",expand=True);self.tag_chart.bind("<Configure>",lambda e:self.draw_tags())
        bottom=ttk.Panedwindow(p,orient="horizontal");bottom.pack(fill="both",expand=True,pady=8)
        left=self.app.frame(bottom,padding=5);right=self.app.frame(bottom,padding=5);bottom.add(left,weight=1);bottom.add(right,weight=1)
        ttk.Label(left,text="Distribuzione tipi, zone e rarità",style="Head.TLabel").pack(anchor="w")
        self.breakdown=self.app.tree(left,("Categoria","Voce","Carte"),(110,180,65))
        ttk.Label(right,text="Carte mancanti nella collezione",style="Head.TLabel").pack(anchor="w")
        self.missing=self.app.card_tree(right,("Nome","Copie mancanti"),(250,110),"stats_missing")
    def render_local(self):
        scope=next((z for z,label in LABELS.items() if label==self.scope.get()),self.scope.get())
        self.m=deck_metrics(self.entries,self.owned,scope);m=self.m
        a=evaluate(self.entries,self.deck["format"])
        self.analysis_summary["text"]=("Main + Commander · Power "+str(a["power"] if a["power"] is not None else "—")+" /10 · Sinergia "+str(a["synergy"] if a["synergy"] is not None else "—")+" /10 · Saltness "+str(a["saltness"] if a["saltness"] is not None else "—")+" /10 (stime locali, non EDHREC)") if a else ""
        value,known,total=market_total([(c,z,q) for c,z,q in self.entries if scope=="Tutte le zone" or (scope=="Deck" and z in ("Mazzo","Comandante")) or z==scope])
        for label,v in zip(self.metrics,(m["total"],m["distinct"],str(m["lands"])+(f" (+{m['mdfc_lands']})" if m["mdfc_lands"] else ""),f'{m["avg"]:.2f}',f'{m["covered"]}/{m["total"]}', (price_text(value) if known else "—")+f" ({known}/{total})")):label["text"]=str(v)
        for t in (self.breakdown,self.missing):t.delete(*t.get_children())
        for cat,values in (("Tipo",m["types"]),("Zona",m["zones"]),("Rarità",m["rarities"]),("Identità colore",{COLOR_LABELS[k]:v for k,v in m["color_ids"].items() if k in COLOR_LABELS})):
            for name,q in values.items():self.breakdown.insert("","end",values=(cat,LABELS.get(name,name),q))
        cards={c["name"]:c for c,z,q in self.entries}
        for name,q in m["missing"]:self.app.card_insert(self.missing,cards.get(name),(name,q))
        self.draw_charts();self.draw_tags()
    def draw_tags(self):
        if not hasattr(self,"m"):return
        c=self.tag_chart;c.delete("all");w=max(320,c.winfo_width());total=max(1,self.m["total"]);rows=sorted(self.m["role_tags"].items(),key=lambda x:(-x[1],x[0]))
        c.create_text(14,15,anchor="w",fill="#eef5fc",text="Copie per etichetta · una carta può contribuire a più categorie")
        for i,(tag,n) in enumerate(rows):
            y=42+i*25;c.create_text(12,y,anchor="w",text=tag,fill="#eef5fc");x=min(230,w*.45);length=max(10,w-x-80);c.create_rectangle(x,y-7,x+length*n/total,y+7,fill="#e8c34b",outline="");c.create_text(w-10,y,anchor="e",text=f"{n} ({n/total:.0%})",fill="#eef5fc")
        c.configure(scrollregion=(0,0,w,max(c.winfo_height(),65+25*len(rows))))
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
        self.tree=self.app.card_tree(p,("Nome","Inclusione %","Lift ×","Sinergia %","Mazzi","Nel mazzo","Possedute","Categoria","Tipo"),(215,100,75,95,85,80,85,170,140),"edhrec_compare")
        self.tree.column("Nome",stretch=True);self.tree.column("Categoria",stretch=True)
        self.app.hover.bind(self.tree,lambda row:self.tree._card_rows.get(row))
        self.build_result_views(p,self.tree,"comparison")
    def build_suggestions(self,p):
        ttk.Label(p,text=" · ".join(c["name"] for c in self.commanders) or "Nessun comandante impostato",style="Head.TLabel").pack(anchor="w")
        self.suggest_loading=LoadingBanner(p,"In attesa");self.suggest_loading.pack(fill="x",pady=7)
        bar=self.app.frame(p);bar.pack(fill="x",pady=(0,7))
        self.suggest_type=tk.StringVar(value="Tutte")
        combo=ttk.Combobox(bar,textvariable=self.suggest_type,values=tuple(SUGGEST_TYPES),state="readonly",width=17);combo.pack(side="left");combo.bind("<<ComboboxSelected>>",lambda e:self.render_suggestions())
        self.suggest_query=tk.StringVar();ttk.Entry(bar,textvariable=self.suggest_query).pack(side="left",fill="x",expand=True,padx=6)
        self.suggest_query.trace_add("write",lambda *_:self.render_suggestions())
        self.app.button(bar,"Aggiorna",lambda:self.fetch(True)).pack(side="right")
        self.app.button(bar,"Apri EDHREC",self.open_site).pack(side="right",padx=5)
        self.suggest_info=ttk.Label(p,text="",style="Muted.TLabel",wraplength=1050);self.suggest_info.pack(anchor="w",pady=(0,6))
        self.suggest_footer=self.app.frame(p);self.suggest_footer.pack(side="bottom",fill="x",pady=(6,0))
        self.add_button=self.app.button(self.suggest_footer,"+ Aggiungi al Main",self.add_suggestion,True);self.add_button.pack(side="right")
        self.suggest_tree=self.app.card_tree(p,("Nome","Tipo","Inclusione %","Mazzi","Lift ×","Sinergia %","Possedute","Categoria"),(230,150,95,85,75,90,85,160),"edhrec_suggestions")
        self.app.hover.bind(self.suggest_tree,lambda row:self.suggest_selection.get(row))
        self.build_result_views(p,self.suggest_tree,"suggestions")
    def build_result_views(self,parent,tree,mode):
        # Put the selector next to the existing list tools, not inside the
        # scrollable list. It keeps both the source data and search filters.
        toolbar=self.app.frame(parent)
        toolbar.pack(fill="x",pady=(0,4),before=tree.master)
        ttk.Label(toolbar,text="Vista").pack(side="left")
        choice=tk.StringVar(value=edhrec_views(self.app.db)[mode]);self.edhrec_modes[mode]=choice
        combo=ttk.Combobox(toolbar,textvariable=choice,values=VIEWS,state="readonly",width=21)
        combo.pack(side="left",padx=5);combo.bind("<<ComboboxSelected>>",lambda e:self.change_result_view(mode))
        self.app.button(toolbar,"Dettagli carta",lambda:self.show_result_details(mode)).pack(side="right")
        grid=CardGrid(parent,self.app,lambda key:self.select_result(mode,key),caption_lines=edhrec_caption)
        self.edhrec_grids[mode]=grid;self.edhrec_meta[mode]={}
        grid.canvas.bind("<Double-1>",lambda e:self.result_grid_details(mode,e))
        grid.context_menu=lambda e,k:self.result_context(mode,e)
        grid.canvas.bind("<Button-3>",lambda e:grid.open_context(e) if grid.compact else self.result_grid_details(mode,e))
        tree.bind("<Double-1>",lambda e:self.show_result_details(mode))
        tree.bind("<<TreeviewSelect>>",lambda e:self.result_tree_select(mode))
        tree._on_columns_changed=lambda:self.apply_result_view(mode)
        tree._on_market_changed=lambda:self.apply_result_view(mode)
    def result_tree(self,mode):
        return self.tree if mode=="comparison" else self.suggest_tree
    def result_tree_select(self,mode):
        tree=self.result_tree(mode);selection=tree.selection()
        self.edhrec_grids[mode].select(selection[0] if selection else None)
        if mode=="suggestions":self.add_button.state(["!disabled"] if selection and selection[0] in self.suggest_selection else ["disabled"])
    def select_result(self,mode,key):
        tree=self.result_tree(mode)
        if key and tree.exists(key):
            tree.selection_set(key);tree.focus(key);self.result_tree_select(mode)
    def result_grid_details(self,mode,event):
        key=self.edhrec_grids[mode].canvas.card_at(event.x,event.y)
        if key:self.select_result(mode,key);self.show_result_details(mode)
    def result_context(self,mode,event):
        menu=tk.Menu(self,tearoff=False)
        menu.add_command(label="Dettagli carta",command=lambda:self.show_result_details(mode))
        if mode=="suggestions":
            keys=self.result_tree(mode).selection()
            menu.add_command(label="Aggiungi al Main",command=self.add_suggestion,state="normal" if keys and keys[0] in self.suggest_selection else "disabled")
        try:menu.tk_popup(event.x_root,event.y_root)
        finally:menu.grab_release()
    def show_result_details(self,mode):
        tree=self.result_tree(mode);keys=tree.selection()
        card=tree._card_rows.get(keys[0]) if keys else None
        if not card:return
        self.app.hover.hide()
        if self.detail_window and self.detail_window.winfo_exists():self.detail_window.destroy()
        win=self.detail_window=tk.Toplevel(self);win.title(card["name"]);win.geometry("730x480");win.transient(self)
        panel=PreviewPanel(win,self.app.preview_service,self.app.icons,large=True);panel.pack(fill="both",expand=True);panel.show(card,sequence=[tree._card_rows[k] for k in tree.get_children() if k in tree._card_rows])
    def change_result_view(self,mode):
        save_edhrec_view(self.app.db,mode,self.edhrec_modes[mode].get())
        self.apply_result_view(mode)
    def apply_result_view(self,mode):
        tree=self.result_tree(mode);grid=self.edhrec_grids[mode]
        self.app.hover.hide()
        selection=tree.selection();key=selection[0] if selection else None
        view=self.edhrec_modes[mode].get()
        if view=="Elenco dettagliato":
            grid.pack_forget();tree.master.pack(fill="both",expand=True)
            if key:tree.see(key)
        else:
            tree.master.pack_forget();grid.pack(fill="both",expand=True)
            rows=[];counts={}
            for iid in tree.get_children():
                meta=self.edhrec_meta[mode][iid];card=tree._card_rows.get(iid)
                c={**(card or {"id":"unresolved:"+iid,"name":meta["name"],"unresolved":True}),"_edhrec":meta}
                rows.append((iid,c,1));counts[c["id"]]=meta["owned"]
            visible=set(tree["displaycolumns"])
            grid.set_data([("Carte",rows)] if rows else [],counts,visible,selected=key,detailed=view=="Griglia dettagliata",compact=view=="Elenco compatto")
        self.result_tree_select(mode)
    def render_suggestions(self):
        if not hasattr(self,"suggest_tree"):return
        tree=self.suggest_tree;selected=tree.selection();key_before=selected[0] if selected else None
        tree.delete(*tree.get_children());tree._card_rows.clear();self.suggest_selection={};self.edhrec_meta["suggestions"]={}
        self.owned=self.app.collection.counts()
        subset=suggestion_rows(self.rows,self.card_map,self.entries,self.deck["format"],self.suggest_type.get(),self.suggest_query.get())
        for key,r,c in subset:
            pct,lift,syn,n=edhrec_values(r);owned=self.owned.get(c["id"],0)
            iid=self.app.card_insert(tree,c,(r["name"],c.get("type","—"),pct,n,lift,syn,owned,r["group"]),iid=key)
            self.suggest_selection[iid]=c;self.edhrec_meta["suggestions"][iid]={**r,"owned":owned,"in_deck":0}
        if key_before and tree.exists(key_before):tree.selection_set(key_before)
        self.apply_result_view("suggestions")
        unresolved=sum(not self.card_map.get(key) for key in self.rows)
        self.suggest_info["text"]=f"{len(subset)} suggerimenti legali e assenti dalle zone del mazzo · ordinati per inclusione. Fonte: raccomandazioni disponibili EDHREC."+ (f" {unresolved} carte non riconosciute." if unresolved else "")
    def add_suggestion(self):
        selection=self.suggest_tree.selection()
        if not selection:return
        c=self.suggest_selection.get(selection[0])
        if not c:return
        entries=self.app.db.deck_entries(self.deck["id"])
        error=candidate_error(c,context_for(entries,self.deck["format"],"Mazzo"))
        if any(other["id"]==c["id"] or norm(other["name"])==norm(c["name"]) for other,z,q in entries):error="Carta già presente in una zona del mazzo."
        if error:messagebox.showinfo("EDHREC",error,parent=self);return
        self.app.db.add_many(self.deck["id"],[(c["id"],"Mazzo",1)])
        self.entries=self.app.db.deck_entries(self.deck["id"])
        self.render_local();self.render_edhrec();self.render_suggestions()
        if self.app.deck==self.deck["id"]:self.app.refresh_entries();self.app.invalidate_search()
        self.app.refresh_dashboard()
    def fetch(self,force=False):
        if self.deck["format"]!="Commander" or not commander_group_valid(self.commanders):
            self.loading.finish("EDHREC disponibile con un comandante Commander valido.",True);self.suggest_loading.finish("Imposta un comandante valido.",True);return
        self.seq+=1;seq=self.seq
        service=self.app.collection_tab.edhrec
        self.suggest_loading.show("Caricamento suggerimenti EDHREC e dati carte…")
        def work():
            data,slug_,source=load_comparison(service,self.commanders,self.app.report_progress,force)
            rows,tags,total=parse_edhrec(data)
            if any(sec.get("more") for sec in data.get("container",{}).get("json_dict",{}).get("cardlists",[]) if not any(x in str(sec.get("header") or sec.get("tag") or "").casefold() for x in ("commander","partner","similar"))):source+=" · raccomandazioni parziali"
            cards,error=resolve_cards(self.app.db,self.app.api,rows,self.entries,self.app.report_progress,force)
            return rows,tags,total,slug_,source,cards,error
        def done(result):
            if not self.winfo_exists() or seq!=self.seq:return
            self.rows,tags,total,self.slug,source,self.card_map,error=result
            self.entries=self.app.db.deck_entries(self.deck["id"])
            if error:source+=" · dati carte parziali"
            self.loading.finish(source);self.suggest_loading.finish(source)
            self.tags["text"]=("Archetipi: "+" · ".join(f"{n} ({q:,})" for n,q in tags) if tags else "Archetipi non disponibili")+ (f"  |  {total:,} mazzi" if total is not None else "")
            self.render_local();self.render_edhrec();self.render_suggestions()
        def fail(e):
            if self.winfo_exists() and seq==self.seq:
                self.loading.finish("EDHREC non disponibile · statistiche locali sempre accessibili",True)
                self.info["text"]="Dati EDHREC non disponibili. Riprova con Aggiorna.";self.suggest_loading.finish("EDHREC non disponibile · riprova",True)
        self.app.run_job("Caricamento statistiche EDHREC…",work,done,fail,scope=self.loading)
    def render_edhrec(self):
        if not hasattr(self,"tree"):return
        tree=self.tree;selection=tree.selection();key_before=selection[0] if selection else None
        tree.delete(*tree.get_children());tree._card_rows.clear();self.edhrec_meta["comparison"]={}
        main={norm(c["name"]):(c,q) for c,z,q in self.entries if z=="Mazzo"}
        owned={norm(c["name"]):q for c,q in self.app.collection.cards()}
        view=self.view.get();query=norm(self.search.get())
        for key,r,c,qty in comparison_rows(self.rows,self.card_map,self.entries):
            if query not in norm(r["name"]):continue
            present=qty>0
            if view=="Già nel mazzo" and not present or view=="Suggerite assenti" and present or view=="Mie carte senza dato EDHREC" and (not present or r["pct"] is not None):continue
            pct,lift,syn,n=edhrec_values(r)
            iid=self.app.card_insert(tree,c,(r["name"],pct,lift,syn,n,qty,owned.get(key,0),r["group"],c.get("type","—") if c else "—"),iid=key)
            self.edhrec_meta["comparison"][iid]={**r,"owned":owned.get(key,0),"in_deck":qty}
        if key_before and tree.exists(key_before):tree.selection_set(key_before)
        self.apply_result_view("comparison")
        matched=sum(k in self.rows for k in main)
        known=[self.rows[k]["pct"] for k in main if k in self.rows and self.rows[k]["pct"] is not None]
        avg=f" · inclusione media delle {len(known)} carte con dato: {sum(known)/len(known):.1f}%" if known else ""
        self.info["text"]=f"{matched}/{len(main)} carte diverse del Main presenti nelle raccomandazioni EDHREC{avg}. — = dato assente, non 0%."
    def open_site(self):
        slugs=edhrec_slug_candidates(self.commanders)
        if self.slug or slugs:webbrowser.open("https://edhrec.com/commanders/"+(self.slug or slugs[0]))
