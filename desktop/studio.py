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
from desktop.visual_table import VisualTestWindow
from core.collection_data import CollectionStore, context_for, candidate_error, identity, commander_group_valid, FORMAT_KEYS
from core.version import VERSION
from core.layout import CHOICES
from desktop.research_ui import ResearchPanel
from desktop.collection_ui import CollectionPanel
from desktop.loading_ui import JobTracker, LoadingBanner
from desktop.android_download import show_android_download
from shared.deck_stats import DeckStatsWindow
from services.deck_power import Spellbook,evaluate,land_back,game_changer
from services import brackets as bracket_service
from services.auto_bracket import AutoBracket
from services.power_scores import PowerScores
from desktop.analysis_ui import AnalysisWindow
from shared.image_render import render_photo
from desktop.compare_ui import TypicalPanel,CompareWindow,source_from_deck
from shared.editor_view import CardGrid,load_layout,save_layout,group_entries
from practice.tokens import related_token_parts
from practice.metadata import hydrate_loyalty,loyalty_missing
from shared.card_display import market_metadata, EXTRA_COLUMNS, EXTRA_WIDTHS, extra_values, configure_card_list, column_dialog, enrich_cards, sortable, needs_refresh, market_total, price_text, VisiblePriceUpdater, needs_price_refresh, PRICE_PATCH_KEYS
from shared.card_preview import ManaIcons, PreviewService, PreviewPanel, HoverPreview, preview_metadata
from tkinter import ttk, messagebox, simpledialog, filedialog

from core.deck_folders import DeckFolders
from core.collection_data import eligible_commander
from core.catalog import DB, Scryfall, ROOT, APP, API, ZONES, ZONE_LABELS, FORMATS, norm, compact, parse_list, make_import
BG, PANEL, FIELD, TEXT, MUTED, ACCENT, LINE = "#10151e", "#192230", "#222f40", "#edf3fb", "#9aa9bd", "#6edbc0", "#344359"
class Studio(tk.Tk):
    def __init__(self,db,api):
        super().__init__()
        self.db=db;self.api=api;
        if isinstance(api,Scryfall):api.price_db=db
        self.folders=DeckFolders(db);self.collection=CollectionStore(db);self.deck=None;self.deck_map={};self.results={};self.entries={};self.next_page=None;self.current_query="";self.current_online=True;self.search_seq=0;self.pool=concurrent.futures.ThreadPoolExecutor(4);self.events=queue.Queue();self.busy=0;self.jobs=JobTracker();self.job_thread=threading.local();self.dash_seq=0;self.card_lists=[];self.market_pending=set();self.market_attempted=set();self.price_grids=[];self.price_panels=[];self.price_updater=VisiblePriceUpdater(db,api);self.price_future=None;self.price_retry_until=0;self.price_retry_ids={}
        self.title(APP+" · v"+VERSION);self.geometry("1440x830");self.minsize(1030,660);self.configure(bg=BG);self.protocol("WM_DELETE_WINDOW",self.close)
        self.setup_brand();self.bind_all("<Map>",self.version_window,add="+");self.style();self.icons=ManaIcons(self);self.preview_service=PreviewService(ROOT/"preview_cache",self.api);self.spellbook=Spellbook(db.path.parent/"spellbook_cache",db);self.auto_bracket=AutoBracket(self.spellbook,enabled=os.environ.get("MTG_AUTO_BRACKET","1")!="0");self.bracket_poll=None;self.power_scores=PowerScores(db);self.commander_signature=None;self.hover=HoverPreview(self,self.preview_service,self.icons);self.build();self.refresh_decks();self.after(100,self.poll);self.after(900,self.poll_visible_prices)
    def setup_brand(self):
        assets=Path(__file__).resolve().parents[1]/"frontend"/"public"/"icons"
        self._brand_photo=None
        try:
            self._window_photo=tk.PhotoImage(master=self,file=str(assets/"brand-96.png"))
            self._brand_photo=self._window_photo.subsample(2,2)
            self._window_small=self._window_photo.subsample(3,3)
            self.iconphoto(True,self._window_photo,self._window_small)
            if os.name=="nt":
                self.iconbitmap(default=str(assets/"studio.ico"))
        except (tk.TclError,OSError):
            # Branding is optional for startup; do not prevent deck management.
            pass
    def secondary_navigation(self,parent):
        bar=self.frame(parent,padding=(4,2));bar.pack(fill="x",side="top")
        for label,target in (("MTG Deck Studio",self.dashboard),("Editor mazzo",self.editor),("Collezione",self.collection_tab),("Ricerca carte",self.research_tab),("Mazzi tipici",self.typical_tab)):
            self.button(bar,label,lambda tab=target:self.show_section(tab)).pack(side="left",padx=2)
    def show_section(self,tab):
        self.nav.select(tab);self.deiconify();self.lift();self.focus_set()
    def version_window(self,event):
        w=event.widget
        if isinstance(w,tk.Toplevel):
            title=w.title()
            if title and " · v"+VERSION not in title:w.title(title+" · v"+VERSION)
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
    def card_tree(self,parent,cols,widths,key,has_mana=False,auto=lambda:True,show_refresh=True):
        tools=self.frame(parent);tools.pack(fill="x",pady=(2,4))
        tree=self.tree(parent,tuple(cols)+EXTRA_COLUMNS,tuple(widths)+EXTRA_WIDTHS)
        if has_mana:self.icons.tree_column(tree,"Mana",112)
        configure_card_list(self,tree,key,has_mana);tree._market_auto=auto
        self.card_lists=[t for t in self.card_lists if t.winfo_exists()];self.card_lists.append(tree)
        self.button(tools,"Opzioni visualizzazione",lambda:column_dialog(self,tree)).pack(side="right")
        if show_refresh:self.button(tools,"Aggiorna prezzi / dati",lambda:self.refresh_market(tree,True)).pack(side="right",padx=5)
        return tree
    def card_insert(self,tree,card,values,iid=None,image=None):
        from core.card_tags import effective
        labels=effective(card) if card else []
        values=list(values)
        if labels:
            for i,v in enumerate(values):
                if v==card.get("name"):
                    values[i]=str(v)+" "+"●"*len(labels);break
        opts={"values":tuple(values)+extra_values(card)}
        if iid is not None:opts["iid"]=iid
        if image is not None:opts["image"]=image
        row=tree.insert("","end",**opts)
        if card and card.get("id"):tree._card_rows[row]=card
        return row
    def visible_tree_cards(self,tree):
        if not tree.winfo_viewable() or not getattr(tree,"_market_auto",lambda:True)():return []
        rows=getattr(tree,"_price_rows",lambda:getattr(tree,"_card_rows",{}))()
        # Identify rows in the actual vertical viewport, not every loaded row.
        keys={tree.identify_row(y) for y in range(0,tree.winfo_height(),8)}
        return [rows[k] for k in keys if k in rows and tree.bbox(k)]
    def poll_visible_prices(self):
        try:
            if self.price_future and self.price_future.done():
                future=self.price_future;self.price_future=None
                try:
                    result=future.result()
                    if result.get("retry"):self.price_retry_until=time.monotonic()+10
                    self.apply_visible_prices(result.get("cards",[]))
                except Exception:self.price_retry_until=time.monotonic()+60
            if self.price_future or time.monotonic()<self.price_retry_until:return
            self.card_lists=[t for t in self.card_lists if t.winfo_exists()]
            self.price_grids=[g for g in self.price_grids if g.winfo_exists()]
            self.price_panels=[p for p in self.price_panels if p.winfo_exists()]
            candidates={}
            def add(c):
                if needs_price_refresh(c) and c["id"] not in self.market_pending and self.price_retry_ids.get(c["id"],0)<time.monotonic():candidates[c["id"]]=c
            for t in self.card_lists:
                for c in self.visible_tree_cards(t):add(c)
            for g in self.price_grids:
                if not g.winfo_viewable() or not getattr(g,"_market_auto",lambda:True)():continue
                cv=g.canvas;top=cv.canvasy(0);bottom=cv.canvasy(cv.winfo_height())
                for k,(_,start,end) in g.boxes.items():
                    if end>top and start<bottom:add(g.cards.get(k))
            for panel in self.price_panels:
                if panel.winfo_viewable():add(panel.card)
            if candidates:
                ids=list(candidates)[:60];self.price_retry_ids.update({k:time.monotonic()+60 for k in ids});self.price_future=self.pool.submit(self.price_updater.refresh,ids)
        finally:self.after(900,self.poll_visible_prices)
    def apply_visible_prices(self,patches):
        by_id={p["id"]:p for p in patches}
        if not by_id:return
        def apply(c):
            patch=by_id.get(c.get("id")) if c else None
            if not patch or c.get("_partner_pair") or (c.get("price_scope")=="oracle_min_positive" and float(c.get("market_checked_at") or 0)>float(patch.get("market_checked_at") or 0)):return False
            changed=any(c.get(k)!=patch.get(k) for k in ("price_eur","price_foil_eur","price_etched_eur","price_scope"))
            c.update({k:patch[k] for k in PRICE_PATCH_KEYS if k in patch})
            return changed
        callbacks=[]
        for t in self.card_lists:
            if not t.winfo_exists():continue
            rows=getattr(t,"_price_rows",lambda:getattr(t,"_card_rows",{}))();changed=False
            for iid,c in list(rows.items()):
                if not t.exists(iid):continue
                # Rows can share the same dictionary as other views; repaint whenever
                # a patch exists rather than relying solely on dictionary identity.
                if c.get("id") not in by_id:continue
                apply(c);changed=True
                for name in ("Cardmarket €","Prezzo","€"):
                    if name in t["columns"]:t.set(iid,name,price_text(c.get("price_eur")))
                if "Foil €" in t["columns"]:t.set(iid,"Foil €",price_text(c.get("price_foil_eur")))
            if changed and getattr(t,"_on_market_changed",None):callbacks.append(t._on_market_changed)
        for g in self.price_grids:
            if not g.winfo_exists():continue
            changed=False
            for c in g.cards.values():
                if c.get("id") in by_id:apply(c);changed=True
            if changed and g.winfo_viewable():g.redraw()
        for p in self.price_panels:
            if p.winfo_exists() and p.card and p.card.get("id") in by_id:
                apply(p.card);p.market_label["text"]="Cardmarket: "+price_text(p.card.get("price_eur"))
                for c in p.sequence:apply(c)
        for cb in callbacks:cb()
        if self.deck:
            # Updated deck total and, if sorting by price, reorder the zone.
            if any(c.get("id") in by_id for c,z,q in self.entries.values()):
                if self.editor_layout["sort"]=="Prezzo":self.refresh_entries()
                else:
                    for c,z,q in self.entries.values():apply(c)
            entries=self.db.deck_entries(self.deck)
            value,known,total=market_total([(c,z,q) for c,z,q in entries if z in ("Mazzo","Comandante")])
            if "  •  Cardmarket: " in self.stats["text"]:
                self.stats["text"]=re.sub(r"Cardmarket: [^•]+", "Cardmarket: "+(price_text(value) if known else "—")+f" ({known}/{total})  ",self.stats["text"])
    def refresh_online(self,cards,callback=lambda:None):
        candidates={c["id"]:c for c in cards if c and c.get("id") and not c.get("unresolved") and not c.get("is_token") and not c.get("_partner_pair")}
        if not candidates:return
        def work():
            fresh,error=enrich_cards(self.db,self.api,list(candidates.values()),self.report_progress,True)
            for k,c in fresh.items():
                self.preview_service.invalidate(candidates[k]);self.preview_service.invalidate(c)
            return fresh,error
        def done(result):
            fresh,error=result
            for c in cards:
                new=fresh.get(c.get("id")) if c else None
                if new and (not c.get("printing_id") or c.get("printing_id")==new.get("printing_id")):c.update(new)
            callback()
            if error:messagebox.showinfo("Aggiornamento dati",error,parent=self)
        self.run_job("Aggiornamento dati carte e immagini…",work,done)
    def jump_research(self,card):
        self.nav.select(self.research_tab);self.research_tab.q.set(card["name"]);self.research_tab.explore(card,True);self.lift()
    def jump_typical(self,cards):
        if not cards or not all(eligible_commander(c) for c in cards):return
        t=self.typical_tab;self.nav.select(t);t.commanders=list(cards);t.load_seq+=1;t.data=None;t.similar_seq+=1;t.similar_ref=None;t.similar_data=None;t.similar_selected=None;t.render_similar();t.render()
        t.compare.state(["disabled"]);t.link.state(["disabled"]);t.save_button.state(["disabled"]);t.chosen["text"]=" / ".join(c["name"] for c in cards);t.info["text"]="Carica il mazzo tipico della nuova selezione.";self.lift();t.maybe_auto_load()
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
        def work():
            fresh,error=enrich_cards(self.db,self.api,list(candidates.values()),self.report_progress,force)
            if force:
                for k,c in fresh.items():self.preview_service.invalidate(candidates[k]);self.preview_service.invalidate(c)
            return fresh,error
        def done(result):
            self.market_pending.difference_update(candidates);fresh,error=result
            for other in self.card_lists:
                if not other.winfo_exists():continue
                changed=False
                for iid,c in list(getattr(other,"_price_rows",lambda:getattr(other,"_card_rows",{}))().items()):
                    if not other.exists(iid):continue
                    new=fresh.get(c.get("id"))
                    if not new:continue
                    if c.get("printing_id") and new.get("printing_id")!=c.get("printing_id"):continue
                    c.update(new);changed=True
                    for name,v in zip(EXTRA_COLUMNS,extra_values(c)):
                        if name in other["columns"]:other.set(iid,name,v)
                callback=getattr(other,"_on_market_changed",None)
                if changed and callback:callback()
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
        brand=ttk.Label(header,text=APP,style="Hero.TLabel",cursor="hand2",image=self._brand_photo or "",compound="left");brand.pack(side="left");brand.bind("<Button-1>",lambda e:self.nav.select(self.dashboard))
        ttk.Label(header,text="  •  Gestione mazzi",style="Muted.TLabel").pack(side="left")
        ttk.Label(header,text="v"+VERSION,style="Muted.TLabel").pack(side="right",padx=8)
        self.countlabel=ttk.Label(header,text="",style="Muted.TLabel");self.countlabel.pack(side="right",padx=10)
        self.button(header,"Scarica / aggiorna catalogo",self.sync).pack(side="right")
        self.button(header,"Scarica APK (QR)",lambda:show_android_download(self)).pack(side="right",padx=4)
        self.loading=LoadingBanner(self,"Nessuna operazione in corso");self.loading.pack(fill="x",padx=12,pady=(0,5))
        self.nav=ttk.Notebook(self);self.nav.pack(fill="both",expand=True,padx=12,pady=4)
        self.dashboard=self.frame(self.nav,padding=18);self.editor=self.frame(self.nav,padding=0)
        self.nav.add(self.dashboard,text="Dashboard");self.nav.add(self.editor,text="Editor mazzo")
        self.collection_tab=CollectionPanel(self.nav,self);self.nav.add(self.collection_tab,text="Collezione")
        self.research_tab=ResearchPanel(self.nav,self);self.nav.add(self.research_tab,text="Ricerca carte")
        self.typical_tab=TypicalPanel(self.nav,self);self.nav.add(self.typical_tab,text="Mazzi tipici")
        self.build_dashboard()
        self.nav_history=[];self.nav_future=[];self.nav_page=None;self.nav_skip=False
        self.nav.bind("<<NotebookTabChanged>>",self.tab_changed)
        self.bind_all("<Alt-Left>",lambda e:self.nav_step(False),add="+");self.bind_all("<Alt-Right>",lambda e:self.nav_step(True),add="+")
        self.button(header,"‹",lambda:self.nav_step(False)).pack(side="left",padx=(8,2));self.button(header,"›",lambda:self.nav_step(True)).pack(side="left")
        self.editor_loading=LoadingBanner(self.editor,"Editor pronto");self.editor_loading.pack(fill="x",padx=4,pady=(3,0))
        head=self.frame(self.editor,padding=(14,9));head.pack(fill="x")
        title_row=self.frame(head);title_row.pack(fill="x")
        self.commander_header=self.frame(title_row);self.commander_header.pack(side="left",padx=(0,10))
        self.deck_title=ttk.Label(title_row,text="Nessun mazzo selezionato",style="Hero.TLabel");self.deck_title.pack(side="left")
        self.button(title_row,"Rinomina",self.quick_rename).pack(side="left",padx=8)
        self.button(title_row,"Torna alla dashboard",lambda:self.nav.select(self.dashboard)).pack(side="right")
        self.deck_menu=ttk.Menubutton(title_row,text="Gestisci mazzo  ▾");self.deck_menu.pack(side="right",padx=6)
        menu=tk.Menu(self.deck_menu,tearoff=False)
        for label,cmd in [("Rinomina / formato",self.rename),("Duplica mazzo",self.duplicate),("Elimina mazzo",self.delete_deck)]:menu.add_command(label=label,command=cmd)
        self.deck_menu.configure(menu=menu)
        self.stats=ttk.Label(head,text="Crea o apri un mazzo dalla dashboard.",style="Metric.TLabel");self.stats.pack(anchor="w",pady=(5,8))
        self.assessment=self.frame(head);self.assessment.pack(fill="x",pady=(0,5))
        self.assessment_label=ttk.Label(self.assessment,text="",style="Metric.TLabel");self.assessment_label.pack(side="left",padx=(0,8))
        self.button(self.assessment,"Power / bracket / combo",self.open_analysis).pack(side="left")
        self.assessment.pack_forget()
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
        self.quick_layout_vars={}
        layout_row=self.frame(mid);layout_row.pack(fill="x",pady=(0,7),before=self.zone_tabs)
        for k in ("view","group","sort","direction"):
            v=tk.StringVar(value=self.editor_layout[k]);self.quick_layout_vars[k]=v
            cb=ttk.Combobox(layout_row,textvariable=v,values=CHOICES[k],state="readonly",width=20 if k=="view" else 13);cb.pack(side="left",padx=3);cb.bind("<<ComboboxSelected>>",lambda e,k=k:self.quick_layout(k))
        for zone in ZONES:
            page=self.frame(self.zone_tabs,padding=4);self.zone_pages[zone]=page;self.zone_tabs.add(page,text=ZONE_LABELS[zone]+" (0)")
            tree=self.card_tree(page,("Q.tà","Nome","Mana","Tipo","In collezione"),(55,260,110,220,100),"editor",True)
            tree.column("Nome",stretch=True);tree.column("Tipo",stretch=True)
            tree.bind("<<TreeviewSelect>>",lambda e,t=tree:self.detail_from_deck() if t is self.deck_cards else None)
            tree.bind("<Button-3>",lambda e,t=tree:self.editor_tree_menu(e,t))
            self.hover.bind(tree,lambda row,t=tree:self.entries[row][0] if t is self.deck_cards and row in self.entries else None)
            tree.tag_configure("group",background="#222f40",foreground=ACCENT,font=("Segoe UI",10,"bold"))
            grid=CardGrid(page,self,lambda key,z=zone:self.select_grid_card(z,key));self.zone_grids[zone]=grid
            grid.show_quantity=True;grid.context_menu=self.editor_card_menu;grid.canvas.bind("<Button-3>",grid.open_context)
            self.zone_trees[zone]=tree
        self.deck_cards=self.zone_trees["Mazzo"]
        self.zone_tabs.bind("<<NotebookTabChanged>>",self.zone_changed)
        edits=self.frame(mid);edits.pack(fill="x",pady=(8,0))
        for label,cmd in [("+1",lambda:self.change_qty(1)),("−1",lambda:self.change_qty(-1)),("Rimuovi",lambda:self.change_qty(None)),("Sposta in…",self.move_zone),("Scegli illustrazione",self.choose_deck_art)]:self.button(edits,label,cmd).pack(side="left",padx=2)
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
    def nav_step(self,forward):
        source,target=(self.nav_future,self.nav_history) if forward else (self.nav_history,self.nav_future)
        if source:
            target.append(self.nav.select());self.nav_skip=True;self.nav.select(source.pop());self.lift()
    def tab_changed(self,event=None):
        page=self.nav.select()
        if self.nav_page and page!=self.nav_page and not self.nav_skip:self.nav_history.append(self.nav_page);self.nav_future.clear()
        self.nav_page=page;self.nav_skip=False
        if page!=str(self.editor) and hasattr(self,"catalog_window"):self.close_catalog()
        if page==str(self.dashboard):self.refresh_dashboard()
        elif page==str(self.collection_tab):self.collection_tab.refresh_inventory()
    def build_dashboard(self):
        top=self.frame(self.dashboard);top.pack(fill="x")
        ttk.Label(top,text="I miei mazzi",style="Hero.TLabel").pack(side="left")
        self.button(top,"+ Nuovo mazzo",self.new_deck,True).pack(side="right")
        self.button(top,"Scarica APK (QR)",lambda:show_android_download(self)).pack(side="right",padx=6)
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
        folderbar=self.frame(self.dashboard);folderbar.pack(fill="x",pady=(0,8))
        self.dash_folder=tk.StringVar(value="Tutte");self.dash_folder_choices={}
        self.dash_folder_cb=ttk.Combobox(folderbar,textvariable=self.dash_folder,state="readonly",width=28);self.dash_folder_cb.pack(side="left");self.dash_folder_cb.bind("<<ComboboxSelected>>",lambda e:self.refresh_dashboard())
        for label,action in (("+ Cartella",self.folder_create),("Rinomina",self.folder_rename),("Elimina cartella",self.folder_delete),("Sposta mazzo",self.folder_move)):
            self.button(folderbar,label,action).pack(side="left",padx=3)
        saved=self.db.rows("SELECT value FROM meta WHERE key='dashboard:view'")
        self.dash_view=tk.StringVar(value=saved[0]["value"] if saved else "Griglia")
        cb=ttk.Combobox(folderbar,textvariable=self.dash_view,values=("Griglia","Elenco"),state="readonly",width=12);cb.pack(side="right");cb.bind("<<ComboboxSelected>>",lambda e:self.dashboard_view())
        self.dash_loading=LoadingBanner(self.dashboard,"Dashboard pronta");self.dash_loading.pack(fill="x",pady=(0,4))
        self.dash_tree=self.tree(self.dashboard,("Mazzo","Formato","Comandante","Carte","Terre","Sideboard","Cardmarket €","Cartella"),(260,120,350,85,80,95,145,140))
        self.dash_tree.column("Comandante",stretch=True)
        self.dash_tree.bind("<Double-1>",lambda e:self.dashboard_open())
        self.dash_tree.bind("<<TreeviewSelect>>",lambda e:self.dashboard_selection())
        self.dash_grid=self.frame(self.dashboard);self.dash_canvas=tk.Canvas(self.dash_grid,bg=PANEL,highlightthickness=0);scroll=ttk.Scrollbar(self.dash_grid,orient="vertical",command=self.dash_canvas.yview);self.dash_canvas.configure(yscrollcommand=scroll.set);scroll.pack(side="right",fill="y");self.dash_canvas.pack(fill="both",expand=True)
        self.dash_tiles=self.frame(self.dash_canvas);self.dash_window=self.dash_canvas.create_window(0,0,anchor="nw",window=self.dash_tiles)
        self.dash_tiles.bind("<Configure>",lambda e:self.dash_canvas.configure(scrollregion=self.dash_canvas.bbox("all")));self.dash_canvas.bind("<Configure>",lambda e:self.dash_canvas.itemconfigure(self.dash_window,width=e.width))
        bottom=self.frame(self.dashboard);self.dash_bottom=bottom;bottom.pack(fill="x",pady=(12,0))
        self.dash_selected=ttk.Label(bottom,text="Seleziona un mazzo",style="Muted.TLabel");self.dash_selected.pack(side="left")
        self.dash_open_btn=self.button(bottom,"Apri editor",self.dashboard_open);self.dash_open_btn.pack(side="right",padx=(6,0))
        self.dash_compare_btn=self.button(bottom,"Compare",lambda:self.open_compare(int(self.dash_tree.selection()[0])));self.dash_compare_btn.pack(side="right",padx=6)
        self.dash_test_btn=self.button(bottom,"Test mazzo",self.dashboard_test,True);self.dash_test_btn.pack(side="right",padx=6)
        self.dashboard_selection()
    def folder_options(self):
        self.dash_folder_choices={f'{f["name"]} · #{f["id"]}':f["id"] for f in self.folders.list("owner") if not f["community"]}
        opts=["Tutte","Senza cartella",*self.dash_folder_choices];self.dash_folder_cb["values"]=opts
        if self.dash_folder.get() not in opts:self.dash_folder.set("Tutte")
    def folder_create(self):
        name=simpledialog.askstring("Nuova cartella","Nome cartella:",parent=self)
        if name:
            try:self.folders.create(name,"owner");self.refresh_dashboard()
            except ValueError as e:messagebox.showerror("Cartella",str(e),parent=self)
    def folder_rename(self):
        fid=self.dash_folder_choices.get(self.dash_folder.get())
        if fid is None:return
        name=simpledialog.askstring("Rinomina cartella","Nuovo nome:",parent=self)
        if name:
            try:self.folders.rename(fid,name,"owner");self.refresh_dashboard()
            except ValueError as e:messagebox.showerror("Cartella",str(e),parent=self)
    def folder_delete(self):
        fid=self.dash_folder_choices.get(self.dash_folder.get())
        if fid is not None and messagebox.askyesno("Elimina cartella","Eliminare solo la cartella? I mazzi resteranno disponibili.",parent=self):
            self.folders.delete(fid,"owner");self.refresh_dashboard()
    def folder_move(self):
        sel=self.dash_tree.selection()
        if not sel:return
        did=int(sel[0]);w=tk.Toplevel(self);w.title("Sposta mazzo");w.geometry("420x170");w.transient(self)
        choice=tk.StringVar(value="Senza cartella");ttk.Combobox(w,textvariable=choice,values=["Senza cartella",*self.dash_folder_choices],state="readonly").pack(fill="x",padx=16,pady=14)
        def save():
            self.folders.move(did,self.dash_folder_choices.get(choice.get()),"owner");w.destroy();self.refresh_dashboard()
        self.button(w,"Sposta",save,True).pack(pady=5)
    def dashboard_view(self):
        self.db.write("INSERT OR REPLACE INTO meta(key,value) VALUES('dashboard:view',?)",(self.dash_view.get(),))
        if self.dash_view.get()=="Griglia":
            self.dash_tree.master.pack_forget();self.dash_grid.pack(fill="both",expand=True,before=self.dash_bottom)
        else:
            self.dash_grid.pack_forget();self.dash_tree.master.pack(fill="both",expand=True,before=self.dash_bottom)
    def dashboard_tiles(self):
        for ch in self.dash_tiles.winfo_children():ch.destroy()
        groups={}
        for iid in self.dash_tree.get_children():
            v=self.dash_tree.item(iid,"values");groups.setdefault(v[-1],[]).append((iid,v))
        row=0
        for folder,items in groups.items():
            ttk.Label(self.dash_tiles,text=folder,style="Head.TLabel").grid(row=row,column=0,columnspan=3,sticky="w",padx=6,pady=5);row+=1
            for i,(iid,v) in enumerate(items):
                box=self.frame(self.dash_tiles,padding=10,relief="ridge");box.grid(row=row+i//3,column=i%3,sticky="nsew",padx=5,pady=5)
                ttk.Label(box,text=v[0],style="Head.TLabel",wraplength=280).pack(anchor="w");ttk.Label(box,text=f"{v[1]} · {v[3]} carte",style="Muted.TLabel").pack(anchor="w")
                ttk.Label(box,text=v[2],wraplength=280).pack(anchor="w");ttk.Label(box,text=v[6],style="Metric.TLabel").pack(anchor="w")
                def select(iid=iid):self.dash_tree.selection_set(iid);self.dashboard_selection()
                self.button(box,"Seleziona",select).pack(side="left");self.button(box,"Apri",lambda f=select:(f(),self.dashboard_open()),True).pack(side="left",padx=4)
                self.button(box,"Test",lambda f=select:(f(),self.dashboard_test())).pack(side="left")
            row+=(len(items)+2)//3
        for i in range(3):self.dash_tiles.columnconfigure(i,weight=1,uniform="deck")
    def refresh_dashboard(self):
        if not hasattr(self,"dash_tree"):return
        self.dash_seq+=1;seq=self.dash_seq
        self.folder_options();folder=self.dash_folder.get();mapping=self.folders.mapping();folder_names={v:k.rsplit(" · #",1)[0] for k,v in self.dash_folder_choices.items()};f=self.dash_format.get();query=norm(self.dash_query.get())
        # Keep the existing results while the database is being read.
        def work():
            rows=self.db.rows("""SELECT d.id,d.name,d.format,COALESCE(SUM(CASE WHEN e.zone IN ('Mazzo','Comandante') THEN e.qty ELSE 0 END),0) AS total,
                COALESCE(SUM(CASE WHEN e.zone='Mazzo' AND instr(CASE WHEN instr(c.type,' // ')>0 THEN substr(c.type,1,instr(c.type,' // ')-1) ELSE c.type END,'Land')>0 THEN e.qty ELSE 0 END),0) AS lands,
                COALESCE(SUM(CASE WHEN e.zone='Sideboard' THEN e.qty ELSE 0 END),0) AS side,
                SUM(CASE WHEN e.zone IN ('Mazzo','Comandante') THEN CAST(json_extract(c.data,'$.price_eur') AS REAL)*e.qty END) AS value,
                COALESCE(SUM(CASE WHEN e.zone IN ('Mazzo','Comandante') AND json_extract(c.data,'$.price_eur') IS NOT NULL THEN e.qty ELSE 0 END),0) AS priced,
                GROUP_CONCAT(CASE WHEN e.zone='Comandante' THEN c.name END,' / ') AS commanders
                FROM decks d LEFT JOIN entries e ON d.id=e.deck_id LEFT JOIN cards c ON e.card_id=c.id WHERE d.id NOT IN (SELECT deck_id FROM web_deck_owner) GROUP BY d.id ORDER BY d.name COLLATE NOCASE""")
            return rows
        def done(rows):
            if seq!=self.dash_seq:return
            selected=self.dash_tree.selection();self.dash_tree.delete(*self.dash_tree.get_children());shown=0
            for row in rows:
                fid=mapping.get(row["id"])
                if folder!="Tutte" and fid!=self.dash_folder_choices.get(folder):continue
                if f!="Tutti" and row["format"]!=f:continue
                if query not in norm(row["name"]+" "+(row["commanders"] or "")):continue
                total=str(row["total"])+("/100" if row["format"]=="Commander" else "")
                self.dash_tree.insert("","end",iid=str(row["id"]),values=(row["name"],row["format"],row["commanders"] or "—",total,row["lands"],row["side"],(price_text(row["value"]) if row["priced"] else "—")+f" ({row['priced']}/{row['total']})",folder_names.get(fid,"Senza cartella")));shown+=1
            for label,n in zip(self.dashboard_metrics,(len(rows),shown,sum(r["total"] for r in rows),len({r["format"] for r in rows}))):label["text"]=str(n)
            if selected and self.dash_tree.exists(selected[0]):self.dash_tree.selection_set(selected[0])
            self.dashboard_selection();self.dashboard_tiles();self.dashboard_view()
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
        self.auto_bracket.shutdown();self.preview_service.shutdown();self.pool.shutdown(wait=False,cancel_futures=True);self.destroy()
    def refresh_decks(self,select=None):
        existing=select if select is not None else self.deck
        self.deck_map={str(d["id"]):d for d in self.db.rows("SELECT * FROM decks WHERE id NOT IN (SELECT deck_id FROM web_deck_owner) ORDER BY name COLLATE NOCASE")}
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
            c.execute("INSERT INTO deck_art SELECT ?,card_id,data FROM deck_art WHERE deck_id=?",(new,self.deck))
        self.refresh_decks(new)
    def delete_deck(self):
        if self.get_deck() and messagebox.askyesno(APP,f"Eliminare il mazzo «{self.deck_map[str(self.deck)]['name']}»? Le carte del catalogo resteranno disponibili.",parent=self):
            with self.db.connect() as c:
                deleted=c.execute("DELETE FROM decks WHERE id=? AND id NOT IN (SELECT deck_id FROM web_deck_owner)",(self.deck,))
                if deleted.rowcount:c.execute("DELETE FROM meta WHERE key=?",("deck_power:"+str(self.deck),))
            self.deck=None;self.refresh_decks()
    def quick_rename(self):
        if not self.get_deck():return
        old=self.deck_map[str(self.deck)]
        name=simpledialog.askstring("Rinomina mazzo","Nome del mazzo:",initialvalue=old["name"],parent=self)
        if name and name.strip():
            self.db.write("UPDATE decks SET name=?,updated=CURRENT_TIMESTAMP WHERE id=?",(name.strip()[:150],self.deck));self.refresh_decks()
    def choose_commander(self):
        self.select_zone("Comandante");self.open_catalog()
    def update_commander_header(self,cards,fmt):
        commanders=[c for c,z,q in cards if z=="Comandante"] if fmt in ("Commander","Brawl") else []
        signature=(self.deck,fmt,tuple(c["id"] for c in commanders))
        if signature==self.commander_signature:return
        self.commander_signature=signature
        for w in self.commander_header.winfo_children():w.destroy()
        if fmt not in ("Commander","Brawl"):return
        for c in commanders:
            b=self.button(self.commander_header,c["name"],lambda card=c:(self.select_zone("Comandante"),self.show_card(card)))
            b.configure(width=12,compound="top");b.pack(side="left",padx=2)
            future=self.preview_service.request_commander_art(c)
            # Each callback owns its own future and widget.
            def watch(b=b,future=future):
                if not b.winfo_exists() or future is None:return
                if not future.done():self.after(100,lambda b=b,future=future,watch=watch:watch(b,future));return
                try:
                    path=next((p for p in future.result() if p),None)
                    if path:b.photo=render_photo(b,path,90,79);b.configure(image=b.photo,text="",width=0)
                except Exception:pass
            watch()
        if len(commanders)<(2 if fmt=="Commander" else 1):
            self.button(self.commander_header,"+ Partner" if commanders else "+ Commander",self.choose_commander,not commanders).pack(side="left",padx=2)
    def open_analysis(self):
        if not self.get_deck():return
        did=self.deck;d=self.deck_map[str(did)]
        if d["format"]=="Commander":AnalysisWindow(self,did,d,self.db.deck_entries(did))
    def select_grid_card(self,zone,key):
        if zone!=self.active_zone or key not in self.entries:return
        self.deck_cards.selection_set(key);self.deck_cards.focus(key);self.detail_from_deck()
    def choose_deck_art(self):
        entry=self.selected_entry()
        if entry and self.get_deck():self.preview.open_printings(entry[0],self.deck)
    def editor_tree_menu(self,event,tree):
        key=tree.identify_row(event.y)
        if tree is not self.deck_cards or key not in self.entries:return
        tree.selection_set(key);tree.focus(key);self.detail_from_deck()
        self.editor_card_menu(event,key)
        return "break"
    def editor_card_menu(self,event,key):
        menu=tk.Menu(self,tearoff=False)
        menu.add_command(label="Dettagli carta",command=self.detail_from_deck)
        menu.add_command(label="Scegli illustrazione",command=self.choose_deck_art)
        menu.add_separator()
        menu.add_command(label="Aggiungi una copia",command=lambda:self.change_qty(1))
        menu.add_command(label="Togli una copia",command=lambda:self.change_qty(-1))
        menu.add_command(label="Sposta in…",command=self.move_zone)
        menu.add_command(label="Rimuovi",command=lambda:self.change_qty(None))
        try:menu.tk_popup(event.x_root,event.y_root)
        finally:menu.grab_release()
    def quick_layout(self,key):
        self.editor_layout[key]=self.quick_layout_vars[key].get();save_layout(self.db,self.editor_layout);self.refresh_entries()
    def apply_editor_view(self,groups,counts,selected,reset):
        for k,v in self.quick_layout_vars.items():v.set(self.editor_layout[k])
        tree=self.deck_cards;grid=self.zone_grids[self.active_zone]
        if self.editor_layout["view"]!="Elenco dettagliato":
            tree.master.pack_forget();grid.pack(fill="both",expand=True)
            visible=set(tree["displaycolumns"])
            if "tree" in str(tree["show"]):visible.add("#0")
            grid.set_data(groups,counts,visible,selected,reset,detailed=self.editor_layout["view"]=="Griglia dettagliata",compact=self.editor_layout["view"]=="Elenco compatto")
        else:
            grid.pack_forget();tree.master.pack(fill="both",expand=True)
    def watch_auto_bracket(self,did,cards):
        if self.bracket_poll is not None:self.after_cancel(self.bracket_poll);self.bracket_poll=None
        def poll():
            self.bracket_poll=None
            if self.deck!=did:return
            status=self.auto_bracket.status(did,cards)["state"]
            if status=="pending":self.bracket_poll=self.after(2000,poll)
            else:self.refresh_entries()
        self.bracket_poll=self.after(2000,poll)
    def refresh_entries(self):
        tree=self.deck_cards;context=(self.deck,self.active_zone)
        reset=context!=self.rendered_deck_zone;self.rendered_deck_zone=context
        sel=tree.selection();selected=sel[0] if sel and not reset else None
        yview=tree.yview()
        self.hover.hide()
        tree.delete(*tree.get_children());tree._card_rows.clear();self.entries={}

        if not self.deck:
            self.update_commander_header([],None);self.assessment.pack_forget();self.deck_title["text"]="Nessun mazzo selezionato";self.stats["text"]="Crea o apri un mazzo dalla dashboard."
            for zone,page in self.zone_pages.items():self.zone_tabs.tab(page,text=ZONE_LABELS[zone]+" (0)")
            self.add_card_btn.state(["disabled"]);self.preview.clear();self.apply_editor_view([],{},None,True);return
        self.add_card_btn.state(["!disabled"]);d=self.deck_map[str(self.deck)];self.deck_title["text"]=d["name"]+"  ·  "+d["format"]
        cards=self.db.deck_entries(self.deck);self.update_commander_header(cards,d["format"]);main=sum(q for c,z,q in cards if z=="Mazzo");cmd=sum(q for c,z,q in cards if z=="Comandante");lands=sum(q for c,z,q in cards if z=="Mazzo" and "Land" in c["type"].split(" // ")[0]);side=sum(q for c,z,q in cards if z=="Sideboard")
        avgcards=[(c,q) for c,z,q in cards if z in ("Mazzo","Comandante") and "Land" not in c["type"].split(" // ")[0]]
        avg=sum(c["cmc"]*q for c,q in avgcards)/max(1,sum(q for c,q in avgcards))
        total=main+cmd;target=f"/100" if d["format"]=="Commander" else ""
        mdfc=sum(q for c,z,q in cards if z=="Mazzo" and land_back(c));land_label=str(lands)+(f" (+{mdfc})" if mdfc else "")
        self.stats["text"]=f"{total}{target} carte  •  {cmd} comandante/i  •  {land_label} terre  •  MV {avg:.2f}  •  Side {side}"
        value,known,priced_total=market_total([(c,z,q) for c,z,q in cards if z in ("Mazzo","Comandante")])
        self.stats["text"]+="  •  Cardmarket: "+(price_text(value) if known else "—")+f" ({known}/{priced_total})"
        if d["format"]=="Commander":
            ctx=context_for(cards,"Commander","Mazzo")
            self.stats["text"]+="  •  Identità: "+((identity(ctx["commanders"]) or "C") if commander_group_valid(ctx["commanders"]) else "scegli comandante")
        a=evaluate(cards,d["format"],self.spellbook.cached(cards,allow_stale=True))
        if a:
            auto=self.auto_bracket.request(self.deck,cards)
            if auto["state"]=="pending":self.watch_auto_bracket(self.deck,cards)
            self.assessment.pack(fill="x",pady=(0,5),after=self.stats)
            b=bracket_service.details(self.db,self.deck,cards,d["format"],self.spellbook.cached(cards,allow_stale=True))
            scores=self.power_scores.output(self.deck,cards)
            def value_text(value,scale=10):return f"{value}/{scale}" if value is not None else "—"
            powers=[f"Power locale: {value_text(a['power'])}"+(" (provvisorio)" if a["power"] is not None and a["power_provisional"] else "")]
            for k,label,scale in (("edhpower","EDH Power",10),("scrycheck","ScryCheck",10),("otterly","Otterly",10.9)):
                powers.append(f"{label}: {value_text(scores['external'].get(k,{}).get('value'),scale)}")
            self.assessment_label["text"]="  ·  ".join(powers)+f"\nConsistenza: {value_text(scores['consistency']['value'])}  ·  Sinergia {a['synergy']}/10 · Salt {a['saltness']}/10  ·  Bracket S/SG/D: {b['estimated']} / {b['suggested'] or '—'} / {b['declared'] or '—'}{'*' if b['declared_stale'] else ''}  ·  Combo: {len(a['combos']) if a['combo_status']=='ok' else 'da analizzare'}  ·  GC: {len(a['gc'])}"
            if auto["state"]=="pending":self.assessment_label["text"]+=" · Aggiornamento bracket…"
            elif auto["state"]=="failed":self.assessment_label["text"]+=" · Bracket online non disponibile"
            cards=[({**c,"game_changer":game_changer(c)},z,q) for c,z,q in cards]
        else:self.assessment.pack_forget()
        counts=self.collection.counts()
        for zone,page in self.zone_pages.items():self.zone_tabs.tab(page,text=f"{ZONE_LABELS[zone]} ({sum(q for _,z,q in cards if z==zone)})")
        from core.local_query import compile_query
        try:predicate=compile_query(self.filter.get())
        except ValueError as exc:
            self.stats["text"]+="  •  "+str(exc);predicate=lambda c:False
        for i,(card,zone,qty) in enumerate(cards):
            if zone!=self.active_zone:continue
            if not predicate(card):continue
            k=str(card["id"]);self.entries[k]=(card,zone,qty)
        prefs=self.editor_layout
        groups=group_entries(self.entries,prefs["group"],prefs["sort"],prefs["direction"])
        for n,(label,rows) in enumerate(groups):
            if label:tree.insert("","end",iid="group:"+str(n),values=("",f"{label}  ·  {sum(q for _,_,q in rows)}",*[""]*(len(tree["columns"])-2)),tags=("group",))
            for k,card,qty in rows:
                self.card_insert(tree,card,(qty,card["name"],card["mana"],card["type"],"✓" if counts.get(card["id"],0)>0 else "○"),iid=k,image=self.icons.strip(card["mana"]))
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
        if card:self.catalog_preview.show(card,sequence=[self.results[k] for k in self.catalog.get_children() if k in self.results])
    def detail_from_deck(self):
        entry=self.selected_entry()
        if entry:
            self.zone_grids[self.active_zone].select(self.deck_cards.selection()[0]);self.show_card(entry[0])
        else:
            self.zone_grids[self.active_zone].select(None);self.preview.clear()
    def show_card(self,c):
        self.preview.show(c,sequence=[self.entries[k][0] for k in self.deck_cards.get_children() if k in self.entries],on_navigate=self.navigate_preview)
    def navigate_preview(self,c):
        key=c["id"]
        if self.deck_cards.exists(key):
            self.deck_cards.selection_set(key);self.deck_cards.see(key);self.zone_grids[self.active_zone].select(key)
        self.show_card(c)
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
    def import_window(self,title):
        """Tall, resizable import window bounded by the current display."""
        win=tk.Toplevel(self);win.title(title);win.transient(self);win.configure(bg=PANEL)
        # Leave room for title/taskbar; higher DPI/smaller displays can shrink.
        width=max(320,min(820,win.winfo_screenwidth()-60))
        height=max(320,min(780,win.winfo_screenheight()-110))
        win.geometry(f"{width}x{height}");win.minsize(min(600,width),min(500,height))
        win.grab_set()
        frame=self.frame(win,padding=16);frame.pack(fill="both",expand=True)
        footer=self.frame(frame);footer.pack(side="bottom",fill="x",pady=(8,0))
        return win,frame,footer
    def import_text(self,parent,wrap="word",size=11):
        """Scrollable central area. The footer is reserved before this expands."""
        area=self.frame(parent);area.pack(fill="both",expand=True,pady=(4,0))
        text=tk.Text(area,bg=FIELD,fg=TEXT,insertbackground=TEXT,font=("Consolas",size),relief="flat",undo=True,wrap=wrap,padx=10,pady=10,height=8)
        scroll=ttk.Scrollbar(area,orient="vertical",command=text.yview);text.configure(yscrollcommand=scroll.set);scroll.pack(side="right",fill="y")
        if wrap=="none":
            horizontal=ttk.Scrollbar(area,orient="horizontal",command=text.xview);text.configure(xscrollcommand=horizontal.set);horizontal.pack(side="bottom",fill="x")
        text.pack(fill="both",expand=True)
        return text
    def import_dialog(self):
        deck=self.get_deck()
        if not deck:return
        win,f,footer=self.import_window("Importa lista")
        ttk.Label(f,text="Incolla la lista in "+self.deck_map[str(deck)]["name"],style="Head.TLabel").pack(anchor="w")
        ttk.Label(f,text="Una carta per riga: 1 Sol Ring. Supporta sezioni Commander, Deck, Sideboard, Companion e Maybeboard.",style="Muted.TLabel",wraplength=620).pack(anchor="w",pady=7)
        edit=self.import_text(f,"none")
        def paste():
            try:edit.delete("1.0","end");edit.insert("1.0",self.clipboard_get())
            except tk.TclError:pass
        def file():
            p=filedialog.askopenfilename(parent=win,filetypes=[("Testo","*.txt *.dec *.dck"),("Tutti","*.*")])
            if p:
                try:edit.delete("1.0","end");edit.insert("1.0",Path(p).read_text(encoding="utf-8-sig"))
                except Exception as e:messagebox.showerror(APP,str(e),parent=win)
        options=self.frame(footer);options.pack(fill="x",pady=(0,5))
        self.button(options,"Incolla dagli appunti",paste).pack(side="left",padx=(0,5));self.button(options,"Apri file",file).pack(side="left")
        online=tk.BooleanVar(value=self.online.get());ttk.Checkbutton(footer,text="Cerca online le carte mancanti dal database",variable=online).pack(anchor="w")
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
        loading=LoadingBanner(footer,"Pronto per verificare la lista");loading.pack(fill="x",pady=(5,0))
        verify=self.button(footer,"Verifica lista",go,True);verify.pack(fill="x",pady=(10,0));edit.focus_set()
        try:
            clip=self.clipboard_get()
            if clip.strip():edit.insert("1.0",clip)
        except tk.TclError:pass
    def import_preview(self,deck,result):
        found,missing,error=result;self.update_count()
        if str(deck) not in self.deck_map:messagebox.showinfo(APP,"Il mazzo di destinazione non esiste più.",parent=self);return
        win,f,footer=self.import_window("Verifica importazione")
        ttk.Label(f,text=f"{sum(q for _,_,q,_ in found)} carte riconosciute • {len(missing)} righe non risolte",style="Head.TLabel").pack(anchor="w")
        if error:ttk.Label(f,text=error,wraplength=580,foreground="#ffb38f").pack(anchor="w",pady=5)
        t=self.import_text(f,"word",10)
        t.insert("end","DA IMPORTARE\n"+"\n".join(f"{q} {n} [{z}]" for _,z,q,n in found)+"\n\nNON RISOLTE (non saranno aggiunte)\n"+"\n".join(missing));t.configure(state="disabled")
        mode=tk.StringVar(value="add")
        ttk.Radiobutton(footer,text="Aggiungi alla lista esistente",variable=mode,value="add").pack(anchor="w")
        ttk.Radiobutton(footer,text="Sostituisci tutto il contenuto del mazzo",variable=mode,value="replace").pack(anchor="w")
        loading=LoadingBanner(footer,"Pronto per importare");loading.pack(fill="x")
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
        b=self.button(footer,"Importa carte riconosciute",confirm,True);b.pack(fill="x",pady=8)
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
    db=DB(ROOT/"studio.sqlite3",audit_desktop=True)
    Studio(db,Scryfall()).mainloop()
if __name__=="__main__":main()
