"""MTG Deck Studio: desktop deck manager in Italian. Python 3.10+."""
from __future__ import annotations
import concurrent.futures
import json
import os
import queue
import re
import sqlite3
import time
import threading
import unicodedata
import urllib.request
import urllib.parse
import urllib.error
import webbrowser
from pathlib import Path
import tkinter as tk
from visual_table import VisualTestWindow
from collection_data import CollectionStore, context_for, candidate_error, identity, commander_group_valid, FORMAT_KEYS
from collection_ui import CollectionPanel
from loading_ui import JobTracker, LoadingBanner
from deck_stats import DeckStatsWindow
from compare_ui import TypicalPanel,CompareWindow,source_from_deck
from editor_view import CardGrid,load_layout,save_layout,group_entries
from token_data import related_token_parts
from practice_data import hydrate_loyalty,loyalty_missing
from card_display import market_metadata, EXTRA_COLUMNS, EXTRA_WIDTHS, extra_values, configure_card_list, column_dialog, enrich_cards, sortable, needs_refresh, market_total, price_text
from card_preview import ManaIcons, PreviewService, PreviewPanel, HoverPreview, preview_metadata
from tkinter import ttk, messagebox, simpledialog, filedialog

APP = "MTG Deck Studio"
ROOT = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share")) / "MTGDeckStudio"
API = "https://api.scryfall.com"
ZONES = ("Mazzo", "Sideboard", "Comandante", "Companion", "Maybeboard")
ZONE_LABELS = {"Mazzo":"Main","Sideboard":"Sideboard","Comandante":"Commander","Companion":"Companion","Maybeboard":"Maybeboard"}
FORMATS = ("Commander", "Modern", "Standard", "Pioneer", "Pauper", "Legacy", "Vintage", "Brawl", "Casual")
BG, PANEL, FIELD, TEXT, MUTED, ACCENT, LINE = "#10151e", "#192230", "#222f40", "#edf3fb", "#9aa9bd", "#6edbc0", "#344359"
def norm(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s.casefold()) if not unicodedata.combining(c)).strip()

def compact(c):
    faces = c.get("card_faces") or []
    return dict(id=c.get("oracle_id") or c["id"], name=c["name"],
                type=c.get("type_line", ""), loyalty=c.get("loyalty",faces[0].get("loyalty") if faces else None), card_colors="".join(c.get("colors") if c.get("colors") is not None else (faces[0].get("colors",c.get("color_identity",[])) if faces else c.get("color_identity",[]))), mana=c.get("mana_cost") or " // ".join(f.get("mana_cost","") for f in faces),
                produced_mana=c.get("produced_mana"), cmc=c.get("cmc",0), colors="".join(c.get("colors",[]) if "Token" in c.get("type_line","") else c.get("color_identity",[])),
                oracle=c.get("oracle_text") or "\n\n".join(f.get("oracle_text","") for f in faces),
                rarity=c.get("rarity",""), set=c.get("set","").upper(),
                url=c.get("scryfall_uri",""), legalities=c.get("legalities",{}),
                aliases=[f.get("name","") for f in faces]+[c.get("printed_name","")], printing_id=c.get("id",""), collector=c.get("collector_number",""), set_name=c.get("set_name",""), edhrec_rank=c.get("edhrec_rank"), keywords=c.get("keywords",[]), pt=(str(c["power"])+"/"+str(c["toughness"])) if "power" in c and "toughness" in c else "", token_parts=related_token_parts(c), **preview_metadata(c), **market_metadata(c))

class DB:
    def __init__(self, path):
        self.path=path
        path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
            CREATE TABLE IF NOT EXISTS decks(id INTEGER PRIMARY KEY, name TEXT NOT NULL, format TEXT NOT NULL, updated TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS cards(id TEXT PRIMARY KEY, name TEXT NOT NULL, key TEXT NOT NULL, type TEXT, oracle TEXT, colors TEXT, cmc REAL, rarity TEXT, data TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS card_key ON cards(key);
            CREATE TABLE IF NOT EXISTS aliases(key TEXT, card_id TEXT REFERENCES cards(id), PRIMARY KEY(key,card_id));
            CREATE TABLE IF NOT EXISTS entries(deck_id INTEGER REFERENCES decks(id) ON DELETE CASCADE, card_id TEXT REFERENCES cards(id), zone TEXT, qty INTEGER CHECK(qty>0), PRIMARY KEY(deck_id,card_id,zone));
            CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
            """)
    def connect(self):
        c=sqlite3.connect(self.path,timeout=60)
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        return c
    def rows(self,sql,args=()):
        with self.connect() as c:return c.execute(sql,args).fetchall()
    def write(self,sql,args=()):
        with self.connect() as c:return c.execute(sql,args).lastrowid
    def upsert(self,cards, progress=None):
        with self.connect() as c:
            for i, card in enumerate(cards):
                data=json.dumps(card,ensure_ascii=False)
                c.execute("""INSERT INTO cards VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,key=excluded.key,type=excluded.type,oracle=excluded.oracle,colors=excluded.colors,cmc=excluded.cmc,rarity=excluded.rarity,data=excluded.data""",
                    (card["id"],card["name"],norm(card["name"]),card["type"],card["oracle"],card["colors"],card["cmc"],card["rarity"],data))
                c.executemany("INSERT OR IGNORE INTO aliases VALUES(?,?)",[(norm(a),card["id"]) for a in [card["name"]]+card["aliases"] if a])
                if progress and i%5000==0:progress(f"Indicizzazione: {i:,} carte")
    def find(self,name):
        rows=self.rows("SELECT data FROM cards WHERE key=?",(norm(name),))
        if not rows:rows=self.rows("SELECT c.data FROM aliases a JOIN cards c ON c.id=a.card_id WHERE a.key=?",(norm(name),))
        return json.loads(rows[0]["data"]) if len(rows)==1 else None
    def catalog_count(self):return self.rows("SELECT COUNT(*) AS n FROM cards")[0]["n"]
    def offline(self,q,offset=0,collection_only=False,predicate=None,legal_format=None,color_identity=None):
        # A deliberately limited local syntax; full syntax is delegated to Scryfall.
        tokens=re.findall(r'(?:[^\s"]|"[^"]*")+',q)
        clauses=[]; args=[]
        for t in tokens:
            neg=t.startswith("-")
            if neg:t=t[1:]
            m=re.fullmatch(r'(cmc|mv)(:|<=|>=|=|<|>)(\d+(?:\.\d+)?)',t,re.I)
            if m:
                clause=f"cmc {m[2].replace(':','=')} ?"; val=[float(m[3])]
            else:
                field,sep,value=t.partition(":")
                if sep:
                    value=value.strip('"')
                    column={"t":"type","type":"type","o":"oracle","oracle":"oracle","r":"rarity","rarity":"rarity","name":"key"}.get(field.lower())
                    if field.lower() in ("id","ci","identity"):
                        colors=value.upper()
                        if not colors or any(c not in "WUBRGC" for c in colors) or ("C" in colors and len(colors)>1):raise ValueError("Identità colore non valida.")
                        forbidden=[c for c in "WUBRG" if c not in colors]
                        clause=" AND ".join("instr(colors,?)=0" for _ in forbidden) or "1"; val=forbidden
                    elif field.lower() in ("f","format","legal"):
                        if value.lower() not in set(FORMAT_KEYS.values()):raise ValueError("Formato locale non supportato.")
                        clause="json_extract(data,?) IN ('legal','restricted')";val=["$.legalities."+value.lower()]
                    elif field.lower()=="is" and value.lower()=="commander":
                        clause="(instr(type,'Legendary')>0 AND (instr(type,'Creature')>0 OR instr(type,'Background')>0)) OR instr(lower(oracle),'can be your commander')>0";val=[]
                    elif column:
                        clause=f"instr(lower({column}),?)>0"; val=[norm(value) if column=="key" else value.lower()]
                    else:raise ValueError(f"Operatore locale non supportato: {field}. Usa la ricerca online.")
                else:
                    if t.upper() in ("OR","AND") or any(x in t for x in "()"):raise ValueError("Sintassi avanzata: usa la ricerca online.")
                    clause="instr(key,?)>0"; val=[norm(t.strip('"'))]
            clauses.append(("NOT (" if neg else "(")+clause+")"); args+=val
        if collection_only:clauses.append("EXISTS (SELECT 1 FROM collection_lots l WHERE l.card_id=cards.id)")
        if legal_format:
            clauses.append("json_extract(data,?) IN ('legal','restricted')");args.append("$.legalities."+legal_format)
        if color_identity is not None:
            for c in "WUBRG":
                if c not in color_identity:clauses.append("instr(colors,?)=0");args.append(c)
        where=" AND ".join(clauses) or "1"
        if predicate:
            rows=self.rows(f"SELECT data FROM cards WHERE {where} ORDER BY name",args)
            cards=[card for r in rows if predicate(card:=json.loads(r["data"]))]
            return cards[offset:offset+100],offset+100 if len(cards)>offset+100 else None
        rows=self.rows(f"SELECT data FROM cards WHERE {where} ORDER BY name LIMIT 101 OFFSET ?",(*args,offset))
        return [json.loads(r["data"]) for r in rows[:100]],offset+100 if len(rows)>100 else None
    def add_many(self,deck,entries):
        with self.connect() as c:
            c.executemany("""INSERT INTO entries VALUES(?,?,?,?) ON CONFLICT(deck_id,card_id,zone) DO UPDATE SET qty=qty+excluded.qty""",[(deck,card,zone,qty) for card,zone,qty in entries])
            c.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(deck,))
    def deck_entries(self,deck):
        return [(json.loads(r["data"]),r["zone"],r["qty"]) for r in self.rows("SELECT c.data,e.zone,e.qty FROM entries e JOIN cards c ON c.id=e.card_id WHERE e.deck_id=? ORDER BY CASE e.zone WHEN 'Comandante' THEN 0 WHEN 'Mazzo' THEN 1 ELSE 2 END,c.name",(deck,))]
    def move(self,deck,card,source,target,qty):
        if source==target:return
        with self.connect() as c:
            c.execute("DELETE FROM entries WHERE deck_id=? AND card_id=? AND zone=?",(deck,card,source))
            c.execute("INSERT INTO entries VALUES(?,?,?,?) ON CONFLICT(deck_id,card_id,zone) DO UPDATE SET qty=qty+excluded.qty",(deck,card,target,qty))

class Scryfall:
    def __init__(self):self.lock=threading.Lock();self.last=0
    def request(self,url,body=None):
        headers={"User-Agent":"MTGDeckStudio/1.0 (desktop deck manager)","Accept":"application/json;q=0.9,*/*;q=0.8"}
        if body is not None:headers["Content-Type"]="application/json"
        req=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        if urllib.parse.urlsplit(url).hostname=="api.scryfall.com":
            with self.lock:
                time.sleep(max(0,.12-(time.monotonic()-self.last)))
                self.last=time.monotonic()
                return self._get(req)
        return self._get(req)
    def _get(self,req):
        try:
            with urllib.request.urlopen(req,timeout=90) as r:return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code==404:return {"data":[]}
            raise RuntimeError(f"Scryfall: errore HTTP {e.code}. Riprova più tardi.") from e
        except urllib.error.URLError as e:raise RuntimeError(f"Connessione a Scryfall non riuscita: {e.reason}") from e
    def search(self,q,next_url=None):
        result=self.request(next_url or API+"/cards/search?"+urllib.parse.urlencode({"q":q,"unique":"cards","order":"name"}))
        return [compact(c) for c in result.get("data",[])],result.get("next_page") if result.get("has_more") else None
    def resolve(self,names):
        # Collection endpoint: max 75 identifiers per request.
        found=[]
        for i in range(0,len(names),75):
            result=self.request(API+"/cards/collection",{"identifiers":[{"name":n} for n in names[i:i+75]]})
            found.extend(compact(c) for c in result.get("data",[]))
        return found
    def resolve_identifiers(self,identifiers):
        found=[]
        for i in range(0,len(identifiers),75):
            result=self.request(API+"/cards/collection",{"identifiers":identifiers[i:i+75]})
            found.extend(compact(c) for c in result.get("data",[]))
        return found
    def bulk(self,progress):
        progress("Lettura del catalogo Scryfall…")
        meta=self.request(API+"/bulk-data")
        item=next(x for x in meta["data"] if x["type"]=="oracle_cards")
        progress("Download del catalogo completo (può richiedere alcuni minuti)…")
        raw=self.request(item["download_uri"])
        return [compact(c) for c in raw],item["updated_at"]

def parse_list(text):
    """Supports plain lists, Arena, Forge and common section headings."""
    rows=[]; invalid=[]; zone="Mazzo"
    headings={"deck":"Mazzo","main":"Mazzo","mainboard":"Mazzo","mazzo":"Mazzo","commander":"Comandante","commanders":"Comandante","comandante":"Comandante","sideboard":"Sideboard","maybeboard":"Maybeboard","considering":"Maybeboard","companion":"Companion"}
    for raw in text.splitlines():
        s=raw.strip().lstrip("\ufeff")
        if not s:continue
        h=s.strip("[]:#/ ").lower()
        if h in headings:zone=headings[h];continue
        if s.startswith(("#","//",";")):continue
        z=zone
        if s.upper().startswith("SB:"):z="Sideboard";s=s[3:].strip()
        m=re.match(r"^(\d+)\s*[xX]?\s+(.+)$",s)
        qty=int(m[1]) if m else 1
        name=m[2] if m else s
        name=name.split("|")[0].strip()
        name=re.sub(r"\s+\([A-Za-z0-9]{2,8}\)\s+\S+(?:\s+\*F\*)?$","",name).strip()
        name=re.sub(r"\s+\[([A-Za-z0-9]{2,8})\]\s*$","",name).strip()
        if not name or qty<1 or qty>9999:invalid.append(raw);continue
        rows.append((qty,name,z))
    return rows,invalid

def make_import(db,api,text,online):
    rows,invalid=parse_list(text)
    missing=list(dict.fromkeys(name for _,name,_ in rows if not db.find(name)))
    error=None
    if missing and online:
        try:db.upsert(api.resolve(missing))
        except Exception as e:error=str(e)
    resolved=[]; unresolved=list(invalid)
    for qty,name,zone in rows:
        card=db.find(name)
        if card:resolved.append((card["id"],zone,qty,card["name"]))
        else:unresolved.append(f"{qty} {name} [{zone}]")
    return resolved,unresolved,error

class Studio(tk.Tk):
    def __init__(self,db,api):
        super().__init__()
        self.db=db;self.api=api;self.collection=CollectionStore(db);self.deck=None;self.deck_map={};self.results={};self.entries={};self.next_page=None;self.current_query="";self.current_online=True;self.search_seq=0;self.pool=concurrent.futures.ThreadPoolExecutor(4);self.events=queue.Queue();self.busy=0;self.jobs=JobTracker();self.job_thread=threading.local();self.dash_seq=0;self.card_lists=[];self.market_pending=set();self.market_attempted=set()
        self.title(APP);self.geometry("1440x830");self.minsize(1030,660);self.configure(bg=BG);self.protocol("WM_DELETE_WINDOW",self.close)
        self.style();self.icons=ManaIcons(self);self.preview_service=PreviewService(ROOT/"preview_cache",self.api);self.hover=HoverPreview(self,self.preview_service,self.icons);self.build();self.refresh_decks();self.after(100,self.poll)
    def style(self):
        s=ttk.Style(self);s.theme_use("clam")
        s.configure(".",background=PANEL,foreground=TEXT,font=("Segoe UI",10),bordercolor=LINE,fieldbackground=FIELD,lightcolor=LINE,darkcolor=LINE)
        s.configure("TFrame",background=PANEL);s.configure("Root.TFrame",background=BG)
        s.configure("TLabel",background=PANEL,foreground=TEXT);s.configure("Muted.TLabel",foreground=MUTED);s.configure("Hero.TLabel",font=("Segoe UI",21,"bold"),foreground=ACCENT);s.configure("Head.TLabel",font=("Segoe UI",13,"bold"));s.configure("Metric.TLabel",font=("Segoe UI",12,"bold"),foreground=ACCENT)
        s.configure("TButton",background=FIELD,padding=(10,7),borderwidth=0);s.map("TButton",background=[("active",LINE),("disabled",PANEL)],foreground=[("disabled",MUTED)])
        s.configure("Accent.TButton",background=ACCENT,foreground=BG,font=("Segoe UI",10,"bold"));s.map("Accent.TButton",background=[("active","#9debd8"),("disabled",LINE)],foreground=[("disabled",MUTED)])
        s.configure("TEntry",padding=7,insertcolor=TEXT);s.configure("TCombobox",padding=5,arrowsize=15);s.map("TCombobox",fieldbackground=[("readonly",FIELD)],foreground=[("readonly",TEXT)])
        s.configure("Treeview",rowheight=30,background=PANEL,fieldbackground=PANEL,foreground=TEXT,borderwidth=0)
        s.map("Treeview",background=[("selected","#365769")],foreground=[("selected",TEXT)])
        s.configure("Treeview.Heading",background=FIELD,foreground=MUTED,font=("Segoe UI",9,"bold"),padding=5)
        s.configure("TCheckbutton",background=PANEL,foreground=TEXT)
        s.configure("LoadActive.TLabel",foreground="#fac77a",font=("Segoe UI",10,"bold"))
        s.configure("LoadIdle.TLabel",foreground=MUTED)
        s.configure("LoadError.TLabel",foreground="#ffb38f",font=("Segoe UI",10,"bold"))
        s.configure("Loading.Horizontal.TProgressbar",background=ACCENT,troughcolor=FIELD,bordercolor=LINE,lightcolor=ACCENT,darkcolor=ACCENT)
        s.configure("Zone.TNotebook",background=PANEL,borderwidth=0);s.configure("Zone.TNotebook.Tab",padding=(12,8));
        s.configure("TNotebook",background=BG,borderwidth=0);s.configure("TNotebook.Tab",background=FIELD,foreground=MUTED,padding=(24,10));s.map("TNotebook.Tab",background=[("selected",PANEL)],foreground=[("selected",ACCENT)])
    def frame(self,parent,**kw):return ttk.Frame(parent,padding=kw.pop("padding",0),**kw)
    def button(self,parent,text,command,accent=False):return ttk.Button(parent,text=text,command=command,style="Accent.TButton" if accent else "TButton")
    def tree(self,parent,cols,widths):
        frame=self.frame(parent);frame.pack(fill="both",expand=True)
        t=ttk.Treeview(frame,columns=cols,show="headings",selectmode="browse")
        v=ttk.Scrollbar(frame,orient="vertical",command=t.yview);t.configure(yscrollcommand=v.set)
        v.pack(side="right",fill="y");h=ttk.Scrollbar(frame,orient="horizontal",command=t.xview);t.configure(xscrollcommand=h.set);h.pack(side="bottom",fill="x");t.pack(fill="both",expand=True)
        for col,w in zip(cols,widths):t.heading(col,text=col,command=lambda c=col:self.sort_tree(t,c));t.column(col,width=w,minwidth=38,stretch=col in ("Nome","Tipo","Mazzo"))
        return t
    def card_tree(self,parent,cols,widths,key,has_mana=False,auto=lambda:True):
        tools=self.frame(parent);tools.pack(fill="x",pady=(2,4))
        tree=self.tree(parent,tuple(cols)+EXTRA_COLUMNS,tuple(widths)+EXTRA_WIDTHS)
        if has_mana:self.icons.tree_column(tree,"Mana",112)
        configure_card_list(self,tree,key,has_mana);tree._market_auto=auto
        self.card_lists=[t for t in self.card_lists if t.winfo_exists()];self.card_lists.append(tree)
        self.button(tools,"Opzioni visualizzazione",lambda:column_dialog(self,tree)).pack(side="right")
        self.button(tools,"Aggiorna prezzi / dati",lambda:self.refresh_market(tree,True)).pack(side="right",padx=5)
        return tree
    def card_insert(self,tree,card,values,iid=None,image=None):
        opts={"values":tuple(values)+extra_values(card)}
        if iid is not None:opts["iid"]=iid
        if image is not None:opts["image"]=image
        row=tree.insert("","end",**opts)
        if card and card.get("id"):tree._card_rows[row]=card
        if card and card.get("id") and needs_refresh(card) and tree._market_auto() and not tree._refresh_timer:
            tree._refresh_timer=self.after(240,lambda:self.refresh_market(tree))
        return row
    def refresh_market(self,tree,force=False):
        if not tree.winfo_exists():return
        tree._refresh_timer=None
        if not force and not tree._market_auto():return
        tree._card_rows={i:c for i,c in tree._card_rows.items() if tree.exists(i)}
        candidates={}
        for c in tree._card_rows.values():
            k=c.get("id")
            if k and k not in self.market_pending and (force or (k not in self.market_attempted and needs_refresh(c))):candidates[k]=c
        if not candidates:return
        self.market_pending.update(candidates);self.market_attempted.update(candidates)
        def work():return enrich_cards(self.db,self.api,list(candidates.values()),self.report_progress,force)
        def done(result):
            self.market_pending.difference_update(candidates);fresh,error=result
            for other in self.card_lists:
                if not other.winfo_exists():continue
                for iid,c in list(other._card_rows.items()):
                    if not other.exists(iid):continue
                    new=fresh.get(c.get("id"))
                    if not new:continue
                    if c.get("printing_id") and new.get("printing_id")!=c.get("printing_id"):continue
                    c.update(new)
                    for name,v in zip(EXTRA_COLUMNS,extra_values(c)):other.set(iid,name,v)
            if getattr(self,"deck",None) and fresh:
                if any(c.get("id") in fresh for c,z,q in self.entries.values()):self.refresh_entries()
                entries=self.db.deck_entries(self.deck)
                value,known,total=market_total([(c,z,q) for c,z,q in entries if z in ("Mazzo","Comandante")])
                if "  •  Cardmarket: " in self.stats["text"]:
                    self.stats["text"]=re.sub(r"Cardmarket: [^•]+", "Cardmarket: "+(price_text(value) if known else "—")+f" ({known}/{total})  ",self.stats["text"])
            if error:self.status["text"]="Aggiornamento prezzi parziale · dati precedenti conservati"
        def fail(e):
            self.market_pending.difference_update(candidates);self.status["text"]="Prezzi non aggiornabili · riprova"
        self.run_job("Aggiornamento prezzi Cardmarket e dati carte…",work,done,fail)
    def sort_tree(self,t,col):
        if getattr(t,"_column_key",None)=="editor":
            mode={"Nome":"Nome","MV":"Mana value","Cardmarket €":"Prezzo","Rarità":"Rarità"}.get(col)
            if mode:
                p=self.editor_layout
                p["direction"]="Decrescente" if p["sort"]==mode and p["direction"]=="Crescente" else "Crescente";p["sort"]=mode
                save_layout(self.db,p);self.refresh_entries()
            else:
                # Preserve group boundaries for the remaining sortable columns.
                reverse=getattr(t,"sort_col",None)==col and not getattr(t,"sort_reverse",False)
                children=list(t.get_children());ordered=[];rows=[]
                for iid in children:
                    if iid.startswith("group:"):
                        ordered.extend(sorted(rows,key=lambda i:sortable(t.set(i,col)),reverse=reverse));rows=[];ordered.append(iid)
                    else:rows.append(iid)
                ordered.extend(sorted(rows,key=lambda i:sortable(t.set(i,col)),reverse=reverse))
                for n,iid in enumerate(ordered):t.move(iid,"",n)
                t.sort_col=col;t.sort_reverse=reverse
            return
        def key(i):
            v=t.set(i,col)
            return sortable(v)
        reverse=getattr(t,"sort_col",None)==col and not getattr(t,"sort_reverse",False)
        for n,i in enumerate(sorted(t.get_children(),key=key,reverse=reverse)):t.move(i,"",n)
        t.sort_col=col;t.sort_reverse=reverse
    def build(self):
        header=self.frame(self,padding=(18,13));header.pack(fill="x",padx=12,pady=(12,7))
        ttk.Label(header,text=APP,style="Hero.TLabel").pack(side="left")
        ttk.Label(header,text="  •  Gestione mazzi",style="Muted.TLabel").pack(side="left")
        self.countlabel=ttk.Label(header,text="",style="Muted.TLabel");self.countlabel.pack(side="right",padx=10)
        self.button(header,"Scarica / aggiorna catalogo",self.sync).pack(side="right")
        self.loading=LoadingBanner(self,"Nessuna operazione in corso");self.loading.pack(fill="x",padx=12,pady=(0,5))
        self.nav=ttk.Notebook(self);self.nav.pack(fill="both",expand=True,padx=12,pady=4)
        self.dashboard=self.frame(self.nav,padding=18);self.editor=self.frame(self.nav,padding=0)
        self.nav.add(self.dashboard,text="Dashboard");self.nav.add(self.editor,text="Editor mazzo")
        self.collection_tab=CollectionPanel(self.nav,self);self.nav.add(self.collection_tab,text="Collezione")
        self.typical_tab=TypicalPanel(self.nav,self);self.nav.add(self.typical_tab,text="Mazzi tipici")
        self.build_dashboard()
        self.nav.bind("<<NotebookTabChanged>>",self.tab_changed)
        self.editor_loading=LoadingBanner(self.editor,"Editor pronto");self.editor_loading.pack(fill="x",padx=4,pady=(3,0))
        head=self.frame(self.editor,padding=(14,9));head.pack(fill="x")
        title_row=self.frame(head);title_row.pack(fill="x")
        self.deck_title=ttk.Label(title_row,text="Nessun mazzo selezionato",style="Hero.TLabel");self.deck_title.pack(side="left")
        self.button(title_row,"Torna alla dashboard",lambda:self.nav.select(self.dashboard)).pack(side="right")
        self.deck_menu=ttk.Menubutton(title_row,text="Gestisci mazzo  ▾");self.deck_menu.pack(side="right",padx=6)
        menu=tk.Menu(self.deck_menu,tearoff=False)
        for label,cmd in [("Rinomina / formato",self.rename),("Duplica mazzo",self.duplicate),("Elimina mazzo",self.delete_deck)]:menu.add_command(label=label,command=cmd)
        self.deck_menu.configure(menu=menu)
        self.stats=ttk.Label(head,text="Crea o apri un mazzo dalla dashboard.",style="Metric.TLabel");self.stats.pack(anchor="w",pady=(5,8))
        actions=self.frame(head);actions.pack(fill="x")
        self.add_card_btn=self.button(actions,"+ Aggiungi carta",self.open_catalog,True);self.add_card_btn.pack(side="left",padx=(0,5))
        self.button(actions,"Incolla lista",self.import_dialog).pack(side="left",padx=3)
        self.button(actions,"Copia lista",self.copy_list).pack(side="left",padx=3)
        self.button(actions,"Esporta TXT",self.export).pack(side="left",padx=3)
        self.button(actions,"Compare",self.open_compare).pack(side="right",padx=3)
        self.button(actions,"EDHREC e statistiche",self.open_statistics,True).pack(side="right",padx=3)
        self.button(actions,"Test mazzo",self.test_deck,True).pack(side="right",padx=3)
        body=ttk.Panedwindow(self.editor,orient="horizontal");body.pack(fill="both",expand=True,padx=12,pady=4)
        mid=self.frame(body,padding=6);detail=self.frame(body,padding=8);body.add(mid,weight=4);body.add(detail,weight=2)
        self.zone=tk.StringVar(value="Mazzo")
        self.filter=tk.StringVar()
        row=self.frame(mid);row.pack(fill="x",pady=(0,7))
        ttk.Label(row,text="Filtra carte").pack(side="left",padx=(0,8))
        ttk.Entry(row,textvariable=self.filter).pack(fill="x",expand=True,side="left")
        self.filter.trace_add("write",lambda *_:self.refresh_entries())
        self.zone_tabs=ttk.Notebook(mid,style="Zone.TNotebook");self.zone_tabs.pack(fill="both",expand=True)
        self.zone_pages={};self.zone_trees={};self.zone_grids={};self.active_zone="Mazzo";self.editor_layout=load_layout(self.db);self.rendered_deck_zone=None
        for zone in ZONES:
            page=self.frame(self.zone_tabs,padding=4);self.zone_pages[zone]=page;self.zone_tabs.add(page,text=ZONE_LABELS[zone]+" (0)")
            tree=self.card_tree(page,("Q.tà","Nome","Mana","Tipo","Possedute"),(55,260,110,220,75),"editor",True,lambda:self.online.get())
            tree.column("Nome",stretch=True);tree.column("Tipo",stretch=True)
            tree.bind("<<TreeviewSelect>>",lambda e,t=tree:self.detail_from_deck() if t is self.deck_cards else None)
            self.hover.bind(tree,lambda row,t=tree:self.entries[row][0] if t is self.deck_cards and row in self.entries else None)
            tree.tag_configure("group",background="#222f40",foreground=ACCENT,font=("Segoe UI",10,"bold"))
            grid=CardGrid(page,self,lambda key,z=zone:self.select_grid_card(z,key));self.zone_grids[zone]=grid
            self.zone_trees[zone]=tree
        self.deck_cards=self.zone_trees["Mazzo"]
        self.zone_tabs.bind("<<NotebookTabChanged>>",self.zone_changed)
        edits=self.frame(mid);edits.pack(fill="x",pady=(8,0))
        for label,cmd in [("+1",lambda:self.change_qty(1)),("−1",lambda:self.change_qty(-1)),("Rimuovi",lambda:self.change_qty(None)),("Sposta in…",self.move_zone)]:self.button(edits,label,cmd).pack(side="left",padx=2)
        ttk.Label(detail,text="Dettagli carta",style="Head.TLabel").pack(anchor="w",pady=(0,6))
        self.preview=PreviewPanel(detail,self.preview_service,self.icons,large=True);self.preview.pack(fill="both",expand=True)
        self.catalog_window=tk.Toplevel(self);self.catalog_window.withdraw();self.catalog_window.title("Aggiungi carta");self.catalog_window.geometry("1000x720");self.catalog_window.minsize(720,550);self.catalog_window.transient(self)
        self.catalog_window.protocol("WM_DELETE_WINDOW",self.close_catalog)
        self.catalog_window.bind("<Escape>",lambda e:self.close_catalog())
        right=self.frame(self.catalog_window,padding=14);right.pack(fill="both",expand=True)
        self.catalog_loading=LoadingBanner(right,"Catalogo pronto");self.catalog_loading.pack(fill="x",pady=(0,6))
        ttk.Label(right,text="Catalogo carte",style="Head.TLabel").pack(anchor="w")
        self.query=tk.StringVar();search=self.frame(right);search.pack(fill="x",pady=(10,6))
        inp=ttk.Entry(search,textvariable=self.query);self.catalog_input=inp;inp.pack(side="left",fill="x",expand=True);inp.bind("<Return>",lambda e:self.search())
        self.button(search,"Cerca",self.search,True).pack(side="left",padx=(6,0))
        ttk.Label(right,text='Es. t:creature id:gr o:trample  •  Sol Ring',style="Muted.TLabel",wraplength=400).pack(anchor="w")
        options=self.frame(right);options.pack(fill="x",pady=7)
        self.online=tk.BooleanVar(value=True);ttk.Checkbutton(options,text="Online",variable=self.online,command=self.invalidate_search).pack(side="left")
        self.only_collection=tk.BooleanVar(value=False);ttk.Checkbutton(options,text="Solo collezione",variable=self.only_collection,command=self.invalidate_search).pack(side="left",padx=5)
        self.more=self.button(options,"Altri risultati",self.next_search);self.more.pack(side="right");self.more.state(["disabled"])
        self.result_label=ttk.Label(right,text="Cerca per nome o usa la sintassi Scryfall.",style="Muted.TLabel");self.result_label.pack(anchor="w",pady=(0,6))
        self.catalog=self.card_tree(right,("Nome","Mana","Tipo","Possedute"),(178,80,150,78),"catalog",True,lambda:self.online.get())
        self.hover.bind(self.catalog,lambda row:self.results.get(row))
        self.catalog.bind("<<TreeviewSelect>>",lambda e:self.detail_from_catalog());self.catalog.bind("<Double-1>",lambda e:self.add_selected())
        add=self.frame(right);add.pack(fill="x",pady=(8,7))
        self.qty=tk.StringVar(value="1");ttk.Spinbox(add,from_=1,to=9999,textvariable=self.qty,width=4).pack(side="left")
        zone_box=ttk.Combobox(add,textvariable=self.zone,values=ZONES,state="readonly",width=14);zone_box.pack(side="left",padx=5);zone_box.bind("<<ComboboxSelected>>",lambda e:self.select_zone(self.zone.get()))
        self.button(add,"+ Aggiungi al mazzo",self.add_selected,True).pack(side="left",fill="x",expand=True)
        self.button(add,"Chiudi",self.close_catalog).pack(side="right",padx=(6,0))
        self.catalog_preview=PreviewPanel(right,self.preview_service,self.icons);self.catalog_preview.pack(fill="x",pady=(4,0))
        self.status=ttk.Label(self,text="Pronto",background=BG,foreground=MUTED);self.status.pack(fill="x",padx=16,pady=(3,9))
        self.update_count()
    def open_catalog(self):
        if not self.get_deck():return
        self.zone.set(self.active_zone);self.catalog_window.title("Aggiungi carta · "+ZONE_LABELS[self.active_zone])
        self.catalog_window.deiconify();self.catalog_window.lift();self.catalog_input.focus_set()
    def close_catalog(self):
        self.hover.hide();self.catalog_window.withdraw()
    def open_statistics(self):
        if not self.get_deck():return
        DeckStatsWindow(self,self.deck_map[str(self.deck)],self.db.deck_entries(self.deck),self.collection.counts())
    def open_compare(self,did=None,source=None):
        if source is not None:return CompareWindow(self,source)
        did=did if did is not None else self.get_deck()
        if did is not None:
            try:return CompareWindow(self,source_from_deck(self,did))
            except ValueError as e:messagebox.showinfo("Compare",str(e),parent=self)
    def select_zone(self,zone):
        if zone not in self.zone_pages:return
        changed=zone!=self.active_zone
        self.active_zone=zone;self.zone.set(zone);self.deck_cards=self.zone_trees[zone]
        self.zone_tabs.select(self.zone_pages[zone])
        self.catalog_window.title("Aggiungi carta · "+ZONE_LABELS[zone])
        if changed:self.refresh_entries();self.invalidate_search();self.preview.clear()
    def zone_changed(self,event=None):
        if not hasattr(self,"catalog_window"):return
        selected=self.zone_tabs.select()
        for zone,page in self.zone_pages.items():
            if str(page)==selected:
                self.select_zone(zone);break
    def tab_changed(self,event=None):
        page=self.nav.select()
        if page!=str(self.editor) and hasattr(self,"catalog_window"):self.close_catalog()
        if page==str(self.dashboard):self.refresh_dashboard()
        elif page==str(self.collection_tab):self.collection_tab.refresh_inventory()
    def build_dashboard(self):
        top=self.frame(self.dashboard);top.pack(fill="x")
        ttk.Label(top,text="I miei mazzi",style="Hero.TLabel").pack(side="left")
        self.button(top,"+ Nuovo mazzo",self.new_deck,True).pack(side="right")
        metrics=self.frame(self.dashboard);metrics.pack(fill="x",pady=(16,18))
        self.dashboard_metrics=[]
        for title in ("Mazzi totali","Mazzi visualizzati","Carte nei mazzi","Formati presenti"):
            block=self.frame(metrics,padding=12);block.pack(side="left",fill="x",expand=True,padx=(0,8))
            ttk.Label(block,text=title,style="Muted.TLabel").pack(anchor="w")
            v=ttk.Label(block,text="0",style="Hero.TLabel");v.pack(anchor="w",pady=(5,0));self.dashboard_metrics.append(v)
        filters=self.frame(self.dashboard);filters.pack(fill="x",pady=(0,12))
        ttk.Label(filters,text="Formato").pack(side="left",padx=(0,7))
        self.dash_format=tk.StringVar(value="Tutti")
        combo=ttk.Combobox(filters,textvariable=self.dash_format,values=("Tutti",)+FORMATS,state="readonly",width=17);combo.pack(side="left",padx=(0,20));combo.bind("<<ComboboxSelected>>",lambda e:self.refresh_dashboard())
        ttk.Label(filters,text="Cerca mazzo o comandante").pack(side="left",padx=(0,7))
        self.dash_query=tk.StringVar();ttk.Entry(filters,textvariable=self.dash_query).pack(side="left",fill="x",expand=True)
        self.dash_query.trace_add("write",lambda *_:self.refresh_dashboard())
        self.dash_loading=LoadingBanner(self.dashboard,"Dashboard pronta");self.dash_loading.pack(fill="x",pady=(0,4))
        self.dash_tree=self.tree(self.dashboard,("Mazzo","Formato","Comandante","Carte","Terre","Sideboard","Cardmarket €"),(260,120,350,85,80,95,145))
        self.dash_tree.column("Comandante",stretch=True)
        self.dash_tree.bind("<Double-1>",lambda e:self.dashboard_open())
        self.dash_tree.bind("<<TreeviewSelect>>",lambda e:self.dashboard_selection())
        bottom=self.frame(self.dashboard);bottom.pack(fill="x",pady=(12,0))
        self.dash_selected=ttk.Label(bottom,text="Seleziona un mazzo",style="Muted.TLabel");self.dash_selected.pack(side="left")
        self.dash_open_btn=self.button(bottom,"Apri editor",self.dashboard_open);self.dash_open_btn.pack(side="right",padx=(6,0))
        self.dash_compare_btn=self.button(bottom,"Compare",lambda:self.open_compare(int(self.dash_tree.selection()[0])));self.dash_compare_btn.pack(side="right",padx=6)
        self.dash_test_btn=self.button(bottom,"Test mazzo",self.dashboard_test,True);self.dash_test_btn.pack(side="right",padx=6)
        self.dashboard_selection()
    def refresh_dashboard(self):
        if not hasattr(self,"dash_tree"):return
        self.dash_seq+=1;seq=self.dash_seq
        f=self.dash_format.get();query=norm(self.dash_query.get())
        # Keep the existing results while the database is being read.
        def work():
            rows=self.db.rows("""SELECT d.id,d.name,d.format,COALESCE(SUM(CASE WHEN e.zone IN ('Mazzo','Comandante') THEN e.qty ELSE 0 END),0) AS total,
                COALESCE(SUM(CASE WHEN e.zone='Mazzo' AND instr(CASE WHEN instr(c.type,' // ')>0 THEN substr(c.type,1,instr(c.type,' // ')-1) ELSE c.type END,'Land')>0 THEN e.qty ELSE 0 END),0) AS lands,
                COALESCE(SUM(CASE WHEN e.zone='Sideboard' THEN e.qty ELSE 0 END),0) AS side,
                SUM(CASE WHEN e.zone IN ('Mazzo','Comandante') THEN CAST(json_extract(c.data,'$.price_eur') AS REAL)*e.qty END) AS value,
                COALESCE(SUM(CASE WHEN e.zone IN ('Mazzo','Comandante') AND json_extract(c.data,'$.price_eur') IS NOT NULL THEN e.qty ELSE 0 END),0) AS priced,
                GROUP_CONCAT(CASE WHEN e.zone='Comandante' THEN c.name END,' / ') AS commanders
                FROM decks d LEFT JOIN entries e ON d.id=e.deck_id LEFT JOIN cards c ON e.card_id=c.id GROUP BY d.id ORDER BY d.name COLLATE NOCASE""")
            return rows
        def done(rows):
            if seq!=self.dash_seq:return
            selected=self.dash_tree.selection();self.dash_tree.delete(*self.dash_tree.get_children());shown=0
            for row in rows:
                if f!="Tutti" and row["format"]!=f:continue
                if query not in norm(row["name"]+" "+(row["commanders"] or "")):continue
                total=str(row["total"])+("/100" if row["format"]=="Commander" else "")
                self.dash_tree.insert("","end",iid=str(row["id"]),values=(row["name"],row["format"],row["commanders"] or "—",total,row["lands"],row["side"],(price_text(row["value"]) if row["priced"] else "—")+f" ({row['priced']}/{row['total']})"));shown+=1
            for label,n in zip(self.dashboard_metrics,(len(rows),shown,sum(r["total"] for r in rows),len({r["format"] for r in rows}))):label["text"]=str(n)
            if selected and self.dash_tree.exists(selected[0]):self.dash_tree.selection_set(selected[0])
            self.dashboard_selection()
        self.run_job("Caricamento dei mazzi salvati…",work,done,scope=self.dash_loading)
    def dashboard_selection(self):
        selected=self.dash_tree.selection()
        self.dash_selected["text"]=self.dash_tree.item(selected[0],"values")[0] if selected else "Seleziona un mazzo"
        for b in (self.dash_open_btn,self.dash_test_btn,self.dash_compare_btn):b.state(["!disabled"] if selected else ["disabled"])
    def dashboard_open(self):
        sel=self.dash_tree.selection()
        if not sel:return
        self.refresh_decks(int(sel[0]));self.nav.select(self.editor)
    def dashboard_test(self):
        sel=self.dash_tree.selection()
        if sel:self.test_deck(int(sel[0]))
    def test_deck(self,deck=None):
        deck=deck if deck is not None else self.get_deck()
        if deck is None:return
        d=self.deck_map.get(str(deck))
        if not d:return
        entries=self.db.deck_entries(deck)
        if not any(z=="Mazzo" for _,z,_ in entries):
            messagebox.showinfo(APP,"Aggiungi almeno una carta al mazzo principale per avviare il test.",parent=self);return
        def open_table(result):
            cards,missing=result
            win=VisualTestWindow(self,d["name"],d["format"],cards);win.deck_id=deck
            if missing:messagebox.showinfo("Loyalty","Valore originale non disponibile per: "+", ".join(missing)+". Puoi impostarlo manualmente nei segnalini.",parent=win)
        if any(loyalty_missing(c) for c,z,q in entries):
            self.run_job("Preparazione planeswalker…",lambda:hydrate_loyalty(self.db,self.api,entries,self.report_progress),open_table)
        else:open_table(hydrate_loyalty(self.db,self.api,entries))
    def update_count(self):self.countlabel["text"]=f"{self.db.catalog_count():,} carte nel catalogo locale".replace(",",".")
    def _render_loading(self,scope=None,result=None,error=False):
        for banner in (self.loading,scope):
            if banner is None or not banner.winfo_exists():continue
            active=self.jobs.message(None if banner is self.loading else banner)
            if active:banner.show(active)
            else:banner.finish(result,error)
    def report_progress(self,message):
        # Called from a worker; never touch Tk outside the main thread.
        job=getattr(self.job_thread,"job",None)
        if job is not None:self.events.put(("progress",job,message))
    def run_job(self,description,fn,done,fail=None,scope=None):
        job=self.jobs.begin(description,scope);self.busy+=1;self.status["text"]=description
        self._render_loading(scope)
        def work():
            self.job_thread.job=job
            try:return fn()
            finally:self.job_thread.job=None
        future=self.pool.submit(work)
        future.add_done_callback(lambda f:self.events.put(("done",job,f,done,fail)))
    def poll(self):
        while True:
            try:ev=self.events.get_nowait()
            except queue.Empty:break
            if ev[0]=="progress":
                _,job,message=ev
                if job in self.jobs.jobs:
                    self.jobs.update(job,message);self._render_loading(self.jobs.jobs[job][1])
                    self.status["text"]=self.jobs.message()
                continue
            _,job,future,done,fail=ev;self.busy-=1
            description,scope=self.jobs.finish(job)
            try:
                result=future.result()
            except Exception as e:
                self._render_loading(scope,"Operazione non riuscita · riprova",True)
                self.status["text"]=self.jobs.message() or "Operazione non riuscita"
                if fail:fail(e)
                else:messagebox.showerror(APP,str(e),parent=self)
            else:
                self._render_loading(scope,"Operazione completata")
                self.status["text"]=self.jobs.message() or "Pronto"
                try:done(result)
                except Exception as e:
                    self._render_loading(scope,"Errore durante la visualizzazione del risultato",True)
                    messagebox.showerror(APP,str(e),parent=self)
        self.after(100,self.poll)
    def close(self):
        if self.busy:
            messagebox.showinfo(APP,"Attendi il completamento delle operazioni in corso.",parent=self);return
        self.preview_service.shutdown();self.pool.shutdown(wait=False,cancel_futures=True);self.destroy()
    def refresh_decks(self,select=None):
        existing=select if select is not None else self.deck
        self.deck_map={str(d["id"]):d for d in self.db.rows("SELECT * FROM decks ORDER BY name COLLATE NOCASE")}
        old=self.deck;self.deck=int(existing) if existing and str(existing) in self.deck_map else None
        if old!=self.deck:
            self.select_zone("Mazzo");self.preview.clear();self.catalog_preview.clear()
        self.refresh_entries();self.refresh_dashboard();self.invalidate_search()
    def get_deck(self):
        if self.deck is None:messagebox.showinfo(APP,"Crea o seleziona un mazzo.",parent=self);return None
        return self.deck
    def deck_form(self,title,name="",fmt="Commander"):
        win=tk.Toplevel(self);win.title(title);win.transient(self);win.configure(bg=PANEL);win.resizable(False,False);win.grab_set()
        f=self.frame(win,padding=20);f.pack(fill="both",expand=True)
        n=tk.StringVar(value=name);v=tk.StringVar(value=fmt);result=[]
        ttk.Label(f,text="Nome del mazzo").pack(anchor="w");e=ttk.Entry(f,textvariable=n,width=42);e.pack(fill="x",pady=(6,12));e.focus_set()
        ttk.Label(f,text="Formato").pack(anchor="w");ttk.Combobox(f,textvariable=v,values=FORMATS,state="readonly").pack(fill="x",pady=(6,15))
        def save():
            if not n.get().strip():return
            result.append((n.get().strip(),v.get()));win.destroy()
        self.button(f,"Salva",save,True).pack(fill="x");win.bind("<Return>",lambda e:save());win.bind("<Escape>",lambda e:win.destroy())
        self.wait_window(win);return result[0] if result else None
    def new_deck(self):
        data=self.deck_form("Nuovo mazzo")
        if data:self.refresh_decks(self.db.write("INSERT INTO decks(name,format) VALUES(?,?)",data));self.nav.select(self.editor)
    def rename(self):
        if not self.get_deck():return
        old=self.deck_map[str(self.deck)];data=self.deck_form("Modifica mazzo",old["name"],old["format"])
        if data:self.db.write("UPDATE decks SET name=?,format=? WHERE id=?",(*data,self.deck));self.refresh_decks()
    def duplicate(self):
        if not self.get_deck():return
        old=self.deck_map[str(self.deck)]
        with self.db.connect() as c:
            new=c.execute("INSERT INTO decks(name,format) VALUES(?,?)",(old["name"]+" (copia)",old["format"])).lastrowid
            c.execute("INSERT INTO entries SELECT ?,card_id,zone,qty FROM entries WHERE deck_id=?",(new,self.deck))
        self.refresh_decks(new)
    def delete_deck(self):
        if self.get_deck() and messagebox.askyesno(APP,f"Eliminare il mazzo «{self.deck_map[str(self.deck)]['name']}»? Le carte del catalogo resteranno disponibili.",parent=self):
            self.db.write("DELETE FROM decks WHERE id=?",(self.deck,));self.deck=None;self.refresh_decks()
    def select_grid_card(self,zone,key):
        if zone!=self.active_zone or key not in self.entries:return
        self.deck_cards.selection_set(key);self.deck_cards.focus(key);self.detail_from_deck()
    def apply_editor_view(self,groups,counts,selected,reset):
        tree=self.deck_cards;grid=self.zone_grids[self.active_zone]
        if self.editor_layout["view"] in ("Griglia","Griglia dettagliata"):
            tree.master.pack_forget();grid.pack(fill="both",expand=True)
            visible=set(tree["displaycolumns"])
            if "tree" in str(tree["show"]):visible.add("#0")
            grid.set_data(groups,counts,visible,selected,reset,detailed=self.editor_layout["view"]=="Griglia dettagliata")
        else:
            grid.pack_forget();tree.master.pack(fill="both",expand=True)
    def refresh_entries(self):
        tree=self.deck_cards;context=(self.deck,self.active_zone)
        reset=context!=self.rendered_deck_zone;self.rendered_deck_zone=context
        sel=tree.selection();selected=sel[0] if sel and not reset else None
        yview=tree.yview()
        self.hover.hide()
        tree.delete(*tree.get_children());tree._card_rows.clear();self.entries={}

        if not self.deck:
            self.deck_title["text"]="Nessun mazzo selezionato";self.stats["text"]="Crea o apri un mazzo dalla dashboard."
            for zone,page in self.zone_pages.items():self.zone_tabs.tab(page,text=ZONE_LABELS[zone]+" (0)")
            self.add_card_btn.state(["disabled"]);self.preview.clear();self.apply_editor_view([],{},None,True);return
        self.add_card_btn.state(["!disabled"]);d=self.deck_map[str(self.deck)];self.deck_title["text"]=d["name"]+"  ·  "+d["format"]
        cards=self.db.deck_entries(self.deck);main=sum(q for c,z,q in cards if z=="Mazzo");cmd=sum(q for c,z,q in cards if z=="Comandante");lands=sum(q for c,z,q in cards if z=="Mazzo" and "Land" in c["type"].split(" // ")[0]);side=sum(q for c,z,q in cards if z=="Sideboard")
        avgcards=[(c,q) for c,z,q in cards if z in ("Mazzo","Comandante") and "Land" not in c["type"].split(" // ")[0]]
        avg=sum(c["cmc"]*q for c,q in avgcards)/max(1,sum(q for c,q in avgcards))
        total=main+cmd;target=f"/100" if d["format"]=="Commander" else ""
        self.stats["text"]=f"{total}{target} carte  •  {cmd} comandante/i  •  {lands} terre  •  MV {avg:.2f}  •  Side {side}"
        value,known,priced_total=market_total([(c,z,q) for c,z,q in cards if z in ("Mazzo","Comandante")])
        self.stats["text"]+="  •  Cardmarket: "+(price_text(value) if known else "—")+f" ({known}/{priced_total})"
        if d["format"]=="Commander":
            ctx=context_for(cards,"Commander","Mazzo")
            self.stats["text"]+="  •  Identità: "+((identity(ctx["commanders"]) or "C") if commander_group_valid(ctx["commanders"]) else "scegli comandante")
        counts=self.collection.counts()
        for zone,page in self.zone_pages.items():self.zone_tabs.tab(page,text=f"{ZONE_LABELS[zone]} ({sum(q for _,z,q in cards if z==zone)})")
        for i,(card,zone,qty) in enumerate(cards):
            if zone!=self.active_zone:continue
            if norm(self.filter.get()) not in norm(card["name"]+" "+card["type"]+" "+zone):continue
            k=str(card["id"]);self.entries[k]=(card,zone,qty)
        prefs=self.editor_layout
        groups=group_entries(self.entries,prefs["group"],prefs["sort"],prefs["direction"])
        for n,(label,rows) in enumerate(groups):
            tree.insert("","end",iid="group:"+str(n),values=("",f"{label}  ·  {sum(q for _,_,q in rows)}",*[""]*(len(tree["columns"])-2)),tags=("group",))
            for k,card,qty in rows:
                self.card_insert(tree,card,(qty,card["name"],card["mana"],card["type"],counts.get(card["id"],0)),iid=k,image=self.icons.strip(card["mana"]))
        if selected in self.entries:
            tree.selection_set(selected);tree.focus(selected);self.show_card(self.entries[selected][0])
        else:self.preview.clear()
        if not reset and yview:tree.yview_moveto(yview[0])
        self.apply_editor_view(groups,counts,selected,reset)
    def selected_entry(self):
        sel=self.deck_cards.selection()
        return self.entries.get(sel[0]) if sel else None
    def change_qty(self,delta):
        entry=self.selected_entry()
        if not entry:return
        c,z,q=entry;n=q+delta if delta is not None else 0
        if delta is None and not messagebox.askyesno(APP,f"Rimuovere {c['name']} dal mazzo?",parent=self):return
        if delta is not None and delta>0:
            error=candidate_error(c,self.deck_context(self.only_collection.get(),z),delta)
            if error:messagebox.showinfo(APP,error,parent=self);return
        if n>0:self.db.write("UPDATE entries SET qty=? WHERE deck_id=? AND card_id=? AND zone=?",(n,self.deck,c["id"],z))
        else:self.db.write("DELETE FROM entries WHERE deck_id=? AND card_id=? AND zone=?",(self.deck,c["id"],z))
        self.refresh_entries();self.invalidate_search()
    def move_zone(self):
        entry=self.selected_entry()
        if not entry:return
        card,zone,qty=entry;win=tk.Toplevel(self);win.title("Sposta carta");win.transient(self);win.grab_set();f=self.frame(win,padding=15);f.pack()
        v=tk.StringVar(value=zone);ttk.Label(f,text=card["name"]).pack(pady=5);ttk.Combobox(f,textvariable=v,values=ZONES,state="readonly").pack(pady=5)
        def move():
            target=v.get()
            if target!=zone:
                remaining=[(c,z,q) for c,z,q in self.db.deck_entries(self.deck) if not (c["id"]==card["id"] and z==zone)]
                fmt=self.deck_map[str(self.deck)]["format"]
                # Allow removal of a commander from the command zone while reworking a deck.
                if zone!="Comandante" or target in ("Comandante","Companion"):
                    ctx=context_for(remaining,fmt,target,self.collection.counts() if self.only_collection.get() else None)
                    error=candidate_error(card,ctx,qty)
                    if error:messagebox.showinfo(APP,error,parent=win);return
                self.db.move(self.deck,card["id"],zone,target,qty)
            win.destroy();self.select_zone(target);self.refresh_entries();self.invalidate_search()
        self.button(f,"Sposta",move,True).pack(fill="x",pady=5)
    def invalidate_search(self):
        if not hasattr(self,"catalog"):return
        self.search_seq+=1;self.results={};self.next_page=None;self.catalog.delete(*self.catalog.get_children());self.more.state(["disabled"])
        self.result_label["text"]="Avvia una nuova ricerca con i filtri attuali."
    def deck_context(self,owned=False,zone=None):
        if not self.deck:return None
        fmt=self.deck_map[str(self.deck)]["format"]
        return context_for(self.db.deck_entries(self.deck),fmt,zone or self.zone.get(),self.collection.counts() if owned else None)
    def search(self):
        q=self.query.get().strip();own=self.only_collection.get();online=self.online.get() and not own
        ctx=self.deck_context(own)
        if ctx and ctx["fmt"]=="Commander" and ctx["zone"]!="Comandante" and not commander_group_valid(ctx["commanders"]):
            if not ctx["commanders"]:
                self.select_zone("Comandante");ctx=self.deck_context(own)
                self.status["text"]="Scegli per primo un comandante."
            else:
                messagebox.showinfo(APP,"Imposta prima uno o due comandanti compatibili.",parent=self);return
        if not q and online and not ctx:messagebox.showinfo(APP,"Inserisci un nome o una query.",parent=self);return
        self.current_query=q;self.current_online=online;self.current_context=ctx;self.current_owned=own;self.next_page=None;self.search_seq+=1
        self.results={};self.catalog.delete(*self.catalog.get_children());self.result_label["text"]="Ricerca in corso…";self.more.state(["disabled"])
        self.run_search(q,online,None,self.search_seq,ctx,own)
    def next_search(self):
        if self.next_page is not None:self.more.state(["disabled"]);self.run_search(self.current_query,self.current_online,self.next_page,self.search_seq,self.current_context,self.current_owned)
    def run_search(self,q,online,page,seq,ctx,owned):
        def work():
            legal_format=FORMAT_KEYS.get(ctx["fmt"]) if ctx else None
            colors=identity(ctx["commanders"]) if ctx and ctx["fmt"]=="Commander" and ctx["zone"]!="Comandante" else None
            pred=lambda card:not candidate_error(card,ctx) if ctx else True
            if online:
                base="("+q+")" if q else ""
                if legal_format:base+=" f:"+legal_format
                if ctx and ctx["fmt"]=="Commander" and ctx["zone"]=="Comandante":base+=" is:commander"
                if ctx and ctx["zone"]=="Companion":base+=" keyword:companion"
                if colors is not None:base+=" id:"+(colors.lower() or "c")
                if not base.strip():base="game:paper"
                items,nextpage=self.api.search(base.strip(),page);self.db.upsert(items);return [c for c in items if pred(c)],nextpage
            return self.db.offline(q,page or 0,collection_only=owned,predicate=pred if ctx else None,legal_format=legal_format,color_identity=colors)
        def done(result):
            if seq!=self.search_seq:return
            items,self.next_page=result
            current=self.deck_context(owned);counts=self.collection.counts()
            for card in items:
                if current and candidate_error(card,current):continue
                i=card["id"]
                if i not in self.results:self.results[i]=card;self.card_insert(self.catalog,card,(card["name"],card["mana"],card["type"],counts.get(i,0)),iid=i,image=self.icons.strip(card["mana"]))
            self.result_label["text"]=f"{len(self.results)} risultati compatibili"+(" · collezione" if owned else "")
            if self.next_page is not None:self.more.state(["!disabled"])
            self.update_count()
        def fail(e):
            if seq!=self.search_seq:return
            self.result_label["text"]="Ricerca non riuscita";messagebox.showerror(APP,str(e),parent=self.catalog_window if self.catalog_window.state()!="withdrawn" else self)
            if self.next_page is not None:self.more.state(["!disabled"])
        self.run_job("Ricerca carte su Scryfall…" if online else "Ricerca nel catalogo locale…",work,done,fail,scope=self.catalog_loading)
    def catalog_card(self):
        s=self.catalog.selection();return self.results.get(s[0]) if s else None
    def add_selected(self):
        card=self.catalog_card();deck=self.get_deck()
        if not card or not deck:return
        try:
            qty=int(self.qty.get())
            if not 1<=qty<=9999:raise ValueError
        except ValueError:messagebox.showerror(APP,"Quantità da 1 a 9999.",parent=self);return
        ctx=self.deck_context(self.only_collection.get())
        error=candidate_error(card,ctx,qty) if ctx else ""
        if error:messagebox.showinfo(APP,error,parent=self);return
        zone=self.zone.get()
        self.db.add_many(deck,[(card["id"],zone,qty)]);self.refresh_entries();self.status["text"]=f"Aggiunta: {qty} × {card['name']}"
        if zone=="Comandante":
            self.invalidate_search()
        elif candidate_error(card,self.deck_context(self.only_collection.get())):
            self.results.pop(card["id"],None)
            if self.catalog.exists(card["id"]):self.catalog.delete(card["id"])
    def detail_from_catalog(self):
        card=self.catalog_card()
        if card:self.catalog_preview.show(card)
    def detail_from_deck(self):
        entry=self.selected_entry()
        if entry:
            self.zone_grids[self.active_zone].select(self.deck_cards.selection()[0]);self.show_card(entry[0])
        else:
            self.zone_grids[self.active_zone].select(None);self.preview.clear()
    def show_card(self,c):
        self.preview.show(c)
    def list_text(self):
        d=self.get_deck()
        if not d:return None
        entries=self.db.deck_entries(d);lines=[]
        for zone,heading in [("Comandante","Commander"),("Mazzo","Deck"),("Sideboard","Sideboard"),("Companion","Companion"),("Maybeboard","Maybeboard")]:
            part=[f"{q} {c['name']}" for c,z,q in entries if z==zone]
            if part:lines.extend([heading,*part,""])
        return "\n".join(lines).rstrip()+"\n"
    def copy_list(self):
        txt=self.list_text()
        if txt is not None:self.clipboard_clear();self.clipboard_append(txt);self.status["text"]="Lista copiata negli appunti"
    def export(self):
        txt=self.list_text()
        if txt is None:return
        name=re.sub(r'[<>:"/\\|?*]',"_",self.deck_map[str(self.deck)]["name"])
        path=filedialog.asksaveasfilename(parent=self,defaultextension=".txt",initialfile=name+".txt",filetypes=[("Lista di testo","*.txt")])
        if path:
            try:Path(path).write_text(txt,encoding="utf-8");self.status["text"]="Lista esportata"
            except OSError as e:messagebox.showerror(APP,str(e),parent=self)
    def import_dialog(self):
        deck=self.get_deck()
        if not deck:return
        win=tk.Toplevel(self);win.title("Importa lista");win.geometry("690x540");win.transient(self);win.grab_set();win.configure(bg=PANEL)
        f=self.frame(win,padding=16);f.pack(fill="both",expand=True)
        ttk.Label(f,text="Incolla la lista in "+self.deck_map[str(deck)]["name"],style="Head.TLabel").pack(anchor="w")
        ttk.Label(f,text="Una carta per riga: 1 Sol Ring. Supporta sezioni Commander, Deck, Sideboard, Companion e Maybeboard.",style="Muted.TLabel",wraplength=620).pack(anchor="w",pady=7)
        edit=tk.Text(f,bg=FIELD,fg=TEXT,insertbackground=TEXT,font=("Consolas",11),relief="flat",undo=True,wrap="none",padx=10,pady=10);edit.pack(fill="both",expand=True)
        def paste():
            try:edit.delete("1.0","end");edit.insert("1.0",self.clipboard_get())
            except tk.TclError:pass
        def file():
            p=filedialog.askopenfilename(parent=win,filetypes=[("Testo","*.txt *.dec *.dck"),("Tutti","*.*")])
            if p:
                try:edit.delete("1.0","end");edit.insert("1.0",Path(p).read_text(encoding="utf-8-sig"))
                except Exception as e:messagebox.showerror(APP,str(e),parent=win)
        options=self.frame(f);options.pack(fill="x",pady=8)
        self.button(options,"Incolla dagli appunti",paste).pack(side="left",padx=(0,5));self.button(options,"Apri file",file).pack(side="left")
        online=tk.BooleanVar(value=self.online.get());ttk.Checkbutton(f,text="Cerca online le carte mancanti dal database",variable=online).pack(anchor="w")
        def go():
            value=edit.get("1.0","end").strip()
            if not value:return
            use_online=online.get();verify.state(["disabled"])
            win.protocol("WM_DELETE_WINDOW",lambda:None)
            def done(result):
                win.destroy();self.import_preview(deck,result)
            def fail(e):
                verify.state(["!disabled"]);win.protocol("WM_DELETE_WINDOW",win.destroy)
                messagebox.showerror(APP,str(e),parent=win)
            self.run_job("Verifica della lista · riconoscimento delle carte…",lambda:make_import(self.db,self.api,value,use_online),done,fail,scope=loading)
        loading=LoadingBanner(f,"Pronto per verificare la lista");loading.pack(fill="x",pady=(5,0))
        verify=self.button(f,"Verifica lista",go,True);verify.pack(fill="x",pady=(10,0));edit.focus_set()
        try:
            clip=self.clipboard_get()
            if clip.strip():edit.insert("1.0",clip)
        except tk.TclError:pass
    def import_preview(self,deck,result):
        found,missing,error=result;self.update_count()
        if str(deck) not in self.deck_map:messagebox.showinfo(APP,"Il mazzo di destinazione non esiste più.",parent=self);return
        win=tk.Toplevel(self);win.title("Verifica importazione");win.geometry("640x490");win.transient(self);win.grab_set();win.configure(bg=PANEL)
        f=self.frame(win,padding=16);f.pack(fill="both",expand=True)
        ttk.Label(f,text=f"{sum(q for _,_,q,_ in found)} carte riconosciute • {len(missing)} righe non risolte",style="Head.TLabel").pack(anchor="w")
        if error:ttk.Label(f,text=error,wraplength=580,foreground="#ffb38f").pack(anchor="w",pady=5)
        t=tk.Text(f,bg=FIELD,fg=TEXT,font=("Consolas",10),relief="flat",wrap="word",padx=10,pady=10);t.pack(fill="both",expand=True,pady=10)
        t.insert("end","DA IMPORTARE\n"+"\n".join(f"{q} {n} [{z}]" for _,z,q,n in found)+"\n\nNON RISOLTE (non saranno aggiunte)\n"+"\n".join(missing));t.configure(state="disabled")
        mode=tk.StringVar(value="add")
        ttk.Radiobutton(f,text="Aggiungi alla lista esistente",variable=mode,value="add").pack(anchor="w")
        ttk.Radiobutton(f,text="Sostituisci tutto il contenuto del mazzo",variable=mode,value="replace").pack(anchor="w")
        loading=LoadingBanner(f,"Pronto per importare");loading.pack(fill="x")
        def confirm():
            if not found:return
            replace=mode.get()=="replace"
            if replace and not messagebox.askyesno(APP,"Sostituire il mazzo con le sole carte riconosciute?",parent=win):return
            b.state(["disabled"]);win.protocol("WM_DELETE_WINDOW",lambda:None)
            def work():
                if replace:
                    with self.db.connect() as c:
                        c.execute("DELETE FROM entries WHERE deck_id=?",(deck,))
                        c.executemany("INSERT INTO entries VALUES(?,?,?,?) ON CONFLICT(deck_id,card_id,zone) DO UPDATE SET qty=qty+excluded.qty",[(deck,i,z,q) for i,z,q,_ in found])
                else:self.db.add_many(deck,[(i,z,q) for i,z,q,_ in found])
            def done(_):
                win.destroy();self.refresh_decks(deck);self.status["text"]="Importazione completata"
            def fail(e):
                b.state(["!disabled"]);win.protocol("WM_DELETE_WINDOW",win.destroy)
                messagebox.showerror(APP,str(e),parent=win)
            self.run_job("Salvataggio delle carte nel mazzo…",work,done,fail,scope=loading)
        b=self.button(f,"Importa carte riconosciute",confirm,True);b.pack(fill="x",pady=8)
        if not found:b.state(["disabled"])
    def sync(self):
        if getattr(self,"syncing",False):return
        if not messagebox.askyesno(APP,"Scaricare il catalogo Oracle di Scryfall? Il download può occupare centinaia di MB; i mazzi verranno conservati.",parent=self):return
        self.syncing=True
        def progress(msg):self.report_progress(msg)
        def work():
            cards,date=self.api.bulk(progress);self.db.upsert(cards,progress);self.db.write("INSERT OR REPLACE INTO meta VALUES('bulk_updated',?)",(date,));return len(cards)
        def done(n):self.syncing=False;self.update_count();self.status["text"]=f"Catalogo aggiornato: {n:,} carte";messagebox.showinfo(APP,"Catalogo aggiornato. Puoi usare la ricerca locale.",parent=self)
        def fail(e):self.syncing=False;messagebox.showerror(APP,str(e),parent=self)
        self.run_job("Aggiornamento catalogo…",work,done,fail)

def main():
    db=DB(ROOT/"studio.sqlite3")
    Studio(db,Scryfall()).mainloop()
if __name__=="__main__":main()
