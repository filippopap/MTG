"""Card previews, shared asynchronous disk cache, and custom mana badges."""
from __future__ import annotations
from shared.card_display import price_text,game_changer_text,marketplace_links
import concurrent.futures
import hashlib
import json
import math
import os
from shared.image_render import render_photo
import re
import time
import threading
import uuid
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import ttk

SYMBOLS = {"W":"#f5f0d7","U":"#83c8ff","B":"#423a50","R":"#ec746c","G":"#76c895","C":"#bdc9d4"}
BG="#222f40"; TEXT="#edf3fb"; MUTED="#9aa9bd"
# A tiny original bitmap font, so Tk alone can render labelled icon strips.
FONT = {
 "0":("111","101","101","101","111"),"1":("010","110","010","010","111"),
 "2":("111","001","111","100","111"),"3":("111","001","111","001","111"),
 "4":("101","101","111","001","001"),"5":("111","100","111","001","111"),
 "6":("111","100","111","101","111"),"7":("111","001","010","010","010"),
 "8":("111","101","111","101","111"),"9":("111","101","111","001","111"),
 "W":("101","101","101","111","101"),"U":("101","101","101","101","111"),
 "B":("110","101","110","101","110"),"R":("110","101","110","101","101"),
 "G":("111","100","101","101","111"),"C":("111","100","100","100","111"),
 "X":("101","101","010","101","101"),"Y":("101","101","010","010","010"),
 "Z":("111","001","010","100","111"),"T":("111","010","010","010","010"),
 "Q":("111","101","101","111","001"),"S":("111","100","111","001","111"),
 "E":("111","100","110","100","111"),"P":("110","101","110","100","100"),
 "A":("010","101","111","101","101"),"D":("110","101","101","101","110"),
 "H":("101","101","111","101","101"),"F":("111","100","110","100","100"),
 "L":("100","100","100","100","111"),"M":("101","111","111","101","101"),
 "N":("101","111","111","111","101"),"O":("111","101","101","101","111"),
 "V":("101","101","101","101","010"),"I":("111","010","010","010","111"),
 "K":("101","101","110","101","101"),"J":("001","001","001","101","111"),
 "/":("001","001","010","100","100"),"+":("000","010","111","010","000"),
 "-":("000","000","111","000","000"),"?":("111","001","010","000","010"),
 "∞":("000","101","111","101","000"),
}
def split_symbols(text):
    """Yield (literal/symbol, contents); preserve unknown ordinary text."""
    for part in re.split(r"(\{[^{}]+\})",text or ""):
        if part:yield (part.startswith("{") and part.endswith("}"),part[1:-1] if part.startswith("{") and part.endswith("}") else part)
def symbol_colors(symbol):
    parts=symbol.upper().split("/")
    colors=[SYMBOLS[p[-1:]] for p in parts if p in SYMBOLS or (len(p)==2 and p.startswith("H") and p[-1] in SYMBOLS)]
    if not colors:return ("#d5dce5","#d5dce5")
    if len(parts)>1 and len(colors)==1:
        return (colors[0],"#d5dce5") if parts[0] in SYMBOLS else ("#d5dce5",colors[0])
    return colors[0],colors[-1]
def symbol_label(symbol):
    s=symbol.upper()
    if s=="CHAOS":return "CH"
    if s=="PW":return "PW"
    if s=="TK":return "TK"
    return s if len(s)<=3 else s.replace("/","")[:3]
def preview_metadata(raw):
    faces=raw.get("card_faces") or []
    images=[]
    if raw.get("image_uris",{}).get("png"):images=[raw["image_uris"]["png"]]
    else:images=[f["image_uris"]["png"] for f in faces if f.get("image_uris",{}).get("png")]
    return {"images":images,"rulings_uri":raw.get("rulings_uri",""),
            "face_names":[f.get("name","") for f in faces] if len(images)>1 else [raw.get("name","")]}

def commander_art_url(card):
    """Use Scryfall's artwork crop; old PNG catalog entries use the same printing."""
    if card.get("art_crop"):return card["art_crop"]
    url=(card.get("images") or [""])[0] or ""
    if re.match(r"https://cards\.scryfall\.io/png/(front|back)/",url):
        return url.replace("/png/","/art_crop/",1).replace(".png",".jpg",1)
    return ""

class ManaIcons:
    def __init__(self,master,size=20):
        self.master=master;self.size=size;self.icons={};self.strips={}
    def _badge(self,symbol):
        n=self.size;colors=symbol_colors(symbol);label=symbol_label(symbol)
        # 3x5 glyphs, two-pixel strokes for single-character mana.
        scale=2 if len(label)==1 else 1
        glyph_width=len(label)*4*scale-scale
        if glyph_width>n-4:label=label[:3];scale=1;glyph_width=len(label)*4-1
        ox=(n-glyph_width)//2;oy=(n-5*scale)//2
        pixels={}
        for y in range(n):
            for x in range(n):
                radius=math.hypot(x-(n-1)/2,y-(n-1)/2)
                if radius>(n-1)/2:continue
                color=colors[0] if x<=y else colors[1]
                pixels[x,y]="#a5adbb" if radius>(n-3)/2 else color
        for i,ch in enumerate(label):
            grid=FONT.get(ch,FONT["?"])
            for dy,row in enumerate(grid):
                for dx,val in enumerate(row):
                    if val=="1":
                        for yy in range(scale):
                            for xx in range(scale):
                                x=ox+i*4*scale+dx*scale+xx;y=oy+dy*scale+yy
                                if (x,y) in pixels:
                                    pixels[x,y]="#f6f7fb" if pixels[x,y]==SYMBOLS["B"] else "#171b25"
        return pixels
    def icon(self,symbol):
        key=symbol.upper()
        if key not in self.icons:
            n=self.size;img=tk.PhotoImage(master=self.master,width=n,height=n)
            for (x,y),color in self._badge(key).items():img.put(color,(x,y))
            self.icons[key]=img
        return self.icons[key]
    def strip(self,cost):
        """One transparent image for a Tk tree column (symbols + face divider)."""
        if not cost:return ""
        if cost in self.strips:return self.strips[cost]
        items=[part if is_sym else "|" for is_sym,part in split_symbols(cost) if is_sym or "//" in part]
        if not items:return ""
        n=self.size;w=sum(8 if x=="|" else n+1 for x in items)
        out=tk.PhotoImage(master=self.master,width=w,height=n);left=0
        for x in items:
            if x=="|":
                for dy in range(3,n-3):
                    dx=left+1+int(5*(n-4-dy)/max(1,n-7))
                    out.put("#c8d3df",(dx,dy,dx+2,dy+1))
                left+=8
            else:
                img=self.icon(x)
                out.tk.call(str(out),"copy",str(img),"-to",left,0)
                left+=n+1
        self.strips[cost]=out
        return out
    def insert(self,textwidget,text):
        for sym,part in split_symbols(text):
            if sym:
                textwidget.image_create("end",image=self.icon(part),align="center",padx=1)
            else:textwidget.insert("end",part)
    def tree_column(self,tree,cost_column=None,width=132):
        tree.configure(show="tree headings")
        tree.heading("#0",text="Mana")
        tree.column("#0",width=width,minwidth=60,stretch=False)
        if cost_column is not None:tree.configure(displaycolumns=[x for x in tree["columns"] if x!=cost_column])

class PreviewService:
    """Network/disk operations only. No Tk calls in worker threads."""
    def __init__(self,root,api,workers=3):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.api=api;self.touch_cache=workers==1;self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=workers);self.art_pool=concurrent.futures.ThreadPoolExecutor(max_workers=workers);self.jobs={};self.art_jobs={};self.meta_locks={};self.lock=threading.Lock()
    def cachepath(self,kind,key,suffix):return self.root/(kind+"_"+hashlib.sha256(key.encode()).hexdigest()+suffix)
    def read_json(self,path):
        try:return json.loads(path.read_text(encoding="utf-8"))
        except (OSError,ValueError):return None
    def write_json(self,path,data):
        tmp=path.with_suffix("."+uuid.uuid4().hex+".tmp");tmp.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8");tmp.replace(path)
    def request(self,card):
        key=(card.get("id") or card.get("name",""),card.get("printing_id"))
        previous=self.jobs.get(key)
        if previous:
            f,started=previous
            if not f.done() or time.monotonic()-started<120:return f
        if len(self.jobs)>256:
            self.jobs={k:v for k,v in self.jobs.items() if not v[0].done() or time.monotonic()-v[1]<120}
        f=self.pool.submit(self.load,dict(card));self.jobs[key]=(f,time.monotonic());return f
    def touch(self,path):
        # Approximate last use at most hourly on the Pi; maintenance skips recent files.
        if self.touch_cache:
            try:
                if time.time()-path.stat().st_mtime>3600:os.utime(path,None)
            except OSError:pass
    def image(self,url):
        parsed=urllib.parse.urlsplit(url)
        if parsed.scheme!="https" or not parsed.hostname or not parsed.hostname.endswith(".scryfall.io"):raise ValueError("URL immagine non valido.")
        path=self.cachepath("img",url,".png")
        if not path.exists():
            req=urllib.request.Request(url,headers={"User-Agent":"MTGDeckStudio/1.2 (desktop deck manager)","Accept":"image/png,*/*;q=0.8"})
            with urllib.request.urlopen(req,timeout=18) as r:data=r.read(8_000_001)
            if len(data)>8_000_000 or not data.startswith(b"\x89PNG\r\n\x1a\n"):raise ValueError("Immagine PNG non disponibile.")
            tmp=path.with_suffix("."+uuid.uuid4().hex+".tmp");tmp.write_bytes(data);tmp.replace(path)
        self.touch(path);return str(path)
    def metadata(self,card):
        if "images" in card and "rulings_uri" in card:return card
        key=card["id"];path=self.cachepath("meta",key,".json")
        with self.lock:
            guard=self.meta_locks.setdefault(key,threading.Lock())
        with guard:
            meta=self.read_json(path)
            if meta:return meta
            raw=self.api.request("https://api.scryfall.com/cards/named?"+urllib.parse.urlencode({"exact":card["name"]}))
            if not raw.get("id"):raise ValueError("Carta non trovata.")
            meta=preview_metadata(raw);meta["url"]=raw.get("scryfall_uri","");self.write_json(path,meta)
            return meta
    def invalidate(self,card):
        """Remove cached preview data; next visible image reloads from Scryfall."""
        key=card.get("id")
        if not key:return
        with self.lock:
            self.jobs={k:v for k,v in self.jobs.items() if k[0]!=key};self.art_jobs={k:v for k,v in self.art_jobs.items() if k[0]!=key}
        for kind,suffix in (("meta",".json"),("rules",".json")):
            try:self.cachepath(kind,key,suffix).unlink(missing_ok=True)
            except OSError:pass
        for url in card.get("images") or []:
            try:self.cachepath("img",url,".png").unlink(missing_ok=True)
            except OSError:pass
        url=commander_art_url(card)
        if url:
            try:self.cachepath("commander",url,".jpg").unlink(missing_ok=True)
            except OSError:pass
    def request_art(self,card):
        """Only images; no ruling requests while rendering the table."""
        key=(card.get("id"),card.get("printing_id"))
        if not key[0]:return None
        if len(self.art_jobs)>256:
            self.art_jobs={k:v for k,v in self.art_jobs.items() if not v.done()}
        f=self.art_jobs.get(key)
        if f is not None and f.done():
            try:failed=not any(f.result())
            except Exception:failed=True
            if failed:f=None
        if f is None:
            f=self.art_pool.submit(self.load_art,dict(card));self.art_jobs[key]=f
        return f
    def load_commander_art(self,card):
        try:
            url=commander_art_url(card)
            parsed=urllib.parse.urlsplit(url)
            if parsed.scheme=="https" and parsed.hostname=="cards.scryfall.io":
                path=self.cachepath("commander",url,".jpg")
                if not path.exists():
                    req=urllib.request.Request(url,headers={"User-Agent":"MTGDeckStudio/4.3","Accept":"image/jpeg"})
                    with urllib.request.urlopen(req,timeout=12) as res:data=res.read(4_000_001)
                    if len(data)>4_000_000 or not data.startswith(b"\xff\xd8"):raise ValueError("Artwork non disponibile")
                    tmp=path.with_suffix("."+uuid.uuid4().hex+".tmp");tmp.write_bytes(data);tmp.replace(path)
                self.touch(path);return [str(path)]
        except Exception:pass
        return self.load_art(card)
    def request_commander_art(self,card):
        return self.art_pool.submit(self.load_commander_art,dict(card))
    def load_art(self,card):
        try:meta=self.metadata(card)
        except Exception:return []
        paths=[]
        for url in meta.get("images",[]):
            try:paths.append(self.image(url))
            except Exception:paths.append(None)
        return paths
    def load(self,card):
        result={"paths":[],"rules":None,"warnings":[],"face_names":[],"url":card.get("url","")}
        if not card.get("id") or (card.get("is_token") and not card.get("images")):return {**result,"rules":[],"warnings":["Pedina personalizzata: nessuna immagine o ruling ufficiale."]}
        key=card["id"]
        try:meta=self.metadata(card)
        except Exception:
            result["warnings"].append("Metadati anteprima non disponibili: connessione necessaria per il primo caricamento.")
            return result
        result["face_names"]=meta.get("face_names",[]);result["url"]=meta.get("url") or result["url"]
        # Rulings cached separately with stale fallback when offline.
        rules_path=self.cachepath("rules",key,".json");cached=self.read_json(rules_path)
        fresh=cached is not None and time.time()-rules_path.stat().st_mtime<14*86400
        if fresh:result["rules"]=cached
        elif meta.get("rulings_uri"):
            try:
                uri=meta["rulings_uri"];parsed=urllib.parse.urlsplit(uri)
                if parsed.scheme!="https" or parsed.hostname!="api.scryfall.com":raise ValueError("URL ruling non valido.")
                data=self.api.request(uri)
                rules=[{"date":r.get("published_at",""),"text":r.get("comment",""),"source":r.get("source","")} for r in data["data"]]
                self.write_json(rules_path,rules);result["rules"]=rules
            except Exception:
                result["rules"]=cached;result["warnings"].append("Ruling non aggiornabili (cache utilizzata, se presente).")
        else:result["warnings"].append("Nessun endpoint ruling disponibile.")
        for url in meta.get("images",[]):
            try:result["paths"].append(self.image(url))
            except Exception:result["paths"].append(None)
        if not any(result["paths"]):result["warnings"].append("Immagine non disponibile.")
        return result
    def shutdown(self):self.pool.shutdown(wait=False,cancel_futures=True);self.art_pool.shutdown(wait=False,cancel_futures=True)

from desktop.loading_ui import LoadingBanner

class PreviewPanel(ttk.Frame):
    """Shared click panel and hover popup; always show local text immediately."""
    def __init__(self,parent,service,icons,large=False,expanded=False):
        super().__init__(parent,padding=6);self.service=service;self.icons=icons;self.large=large;self.serial=0;self.card=None;self.result=None;self.face=0;self.photo=None;self.pending=None;self.sequence=[];self.on_navigate=None;self.swipe_start=None
        if hasattr(icons.master,"price_panels"):icons.master.price_panels.append(self)
        left=ttk.Frame(self,width=230 if large else 132,height=450 if large else 315);left.pack(side="left",fill="y",padx=(0,8));left.pack_propagate(False)
        self.picture=ttk.Label(left,text="Anteprima",anchor="center",justify="center",wraplength=105);self.picture.pack(fill="both",expand=True)
        self.market_label=ttk.Label(left,text="",anchor="center",style="Metric.TLabel" if large else "Muted.TLabel");self.market_label.pack(fill="x",pady=(3,2))
        self.market_buttons=ttk.Frame(left);self.market_buttons.pack(fill="x",pady=2)
        self.cm=ttk.Button(self.market_buttons,text="CardMarket ↗",command=self.open_market);self.cm.pack(fill="x");self.ct=ttk.Button(self.market_buttons,text="CardTrader ↗",command=self.open_trader);self.ct.pack(fill="x");self.cm.state(["disabled"]);self.ct.state(["disabled"])
        self.flip=ttk.Button(left,text="Altra faccia",command=self.flip_face);self.flip.pack(fill="x");self.flip.state(["disabled"])
        right=ttk.Frame(self);right.pack(side="left",fill="both",expand=True)
        row=ttk.Frame(right);row.pack(fill="x")
        self.title=ttk.Label(row,text="Seleziona una carta",style="Head.TLabel");self.title.pack(side="left",fill="x",expand=True)
        self.link=ttk.Button(row,text="Scryfall",command=self.open_link);self.link.pack(side="right");self.link.state(["disabled"])
        if large and not expanded:ttk.Button(row,text="↗ Espandi",command=self.expand_details).pack(side="right",padx=3)
        nav=ttk.Frame(right);nav.pack(fill="x",pady=2)
        self.prev=ttk.Button(nav,text="‹",width=4,command=lambda:self.step(-1));self.prev.pack(side="left")
        self.position=ttk.Label(nav,text="—",anchor="center");self.position.pack(side="left",fill="x",expand=True)
        self.next=ttk.Button(nav,text="›",width=4,command=lambda:self.step(1));self.next.pack(side="right")
        self.prev.state(["disabled"]);self.next.state(["disabled"])
        self.picture.bind("<ButtonPress-1>",self.swipe_begin);self.picture.bind("<ButtonRelease-1>",self.swipe_end)
        actions=ttk.Frame(right);actions.pack(fill="x",pady=2)
        self.research_btn=ttk.Button(actions,text="Ricerca carta",command=self.jump_research);self.research_btn.pack(side="left")
        self.typical_btn=ttk.Button(actions,text="Mazzo tipico",command=self.jump_typical);self.typical_btn.pack(side="left",padx=3)
        self.refresh_btn=ttk.Button(actions,text="Aggiorna dati",command=self.refresh_data);self.refresh_btn.pack(side="left")
        self.tags_btn=ttk.Button(actions,text="Etichette",command=self.edit_tags);self.tags_btn.pack(side="left",padx=3);self.tags_btn.state(["disabled"])
        self.art_btn=ttk.Button(actions,text="Illustrazioni",command=self.open_printings);self.art_btn.pack(side="left",padx=3);self.art_btn.state(["disabled"])
        self.salt_label=ttk.Label(right,text="",style="Muted.TLabel");self.salt_label.pack(anchor="w")
        for b in (self.research_btn,self.typical_btn,self.refresh_btn,self.tags_btn,self.art_btn):b.state(["disabled"])
        if large:
            self.nb=None
            oracle=ttk.Frame(right);oracle.pack(fill="both",expand=True,pady=(5,2))
            self.oracle=self.make_text(oracle,5)
            self.rules_title=ttk.Label(right,text="Ruling",style="Head.TLabel");self.rules_title.pack(anchor="w",pady=(4,2))
            rules=ttk.Frame(right);rules.pack(fill="both",expand=True)
            self.rules=self.make_text(rules,6)
        else:
            self.nb=ttk.Notebook(right);self.nb.pack(fill="both",expand=True,pady=(5,0))
            oracle=ttk.Frame(self.nb);rules=ttk.Frame(self.nb);self.nb.add(oracle,text="Carta");self.nb.add(rules,text="Ruling")
            self.oracle=self.make_text(oracle,6)
            self.rules=self.make_text(rules,6)
        self.status=ttk.Label(right,text="",style="Muted.TLabel",wraplength=430 if large else 490);self.status.pack(anchor="w",fill="x",pady=(4,0))
        self.loading=LoadingBanner(right,"",compact=True);self.loading.pack(fill="x")
        self.bind("<Destroy>",self.on_destroy,add="+")
    def expand_details(self):
        if not self.card:return
        win=tk.Toplevel(self);win.title("Dettagli e ruling · "+self.card["name"]);win.geometry(f"{win.winfo_screenwidth()}x{win.winfo_screenheight()}+0+0")
        try:win.state("zoomed")
        except tk.TclError:pass
        ttk.Button(win,text="↙ Riduci",command=win.destroy).pack(anchor="e",padx=8,pady=4)
        panel=PreviewPanel(win,self.service,self.icons,large=True,expanded=True);panel.pack(fill="both",expand=True)
        panel.show(self.card,getattr(self,"extra",""),sequence=self.sequence)
        win.bind("<Escape>",lambda e:win.destroy())
    @staticmethod
    def nav_key(card):
        return (card or {}).get("_nav_uid") or (card or {}).get("id") or (card or {}).get("name")
    def update_navigation(self,card):
        i=next((i for i,c in enumerate(self.sequence) if self.nav_key(c)==self.nav_key(card)),-1) if card else -1
        self.nav_index=i;self.prev.state(["!disabled"] if i>0 else ["disabled"]);self.next.state(["!disabled"] if 0<=i<len(self.sequence)-1 else ["disabled"])
        self.position["text"]=f"{i+1} / {len(self.sequence)}" if i>=0 else "—"
    def step(self,delta):
        i=getattr(self,"nav_index",-1);j=i+delta
        if i<0 or not 0<=j<len(self.sequence):return
        card=self.sequence[j]
        if self.on_navigate:self.on_navigate(card)
        else:self.show(card,sequence=self.sequence)
    def swipe_begin(self,e):
        self.swipe_start=(e.x_root,e.y_root)
    def swipe_end(self,e):
        start=self.swipe_start;self.swipe_start=None
        if start:
            dx=e.x_root-start[0];dy=e.y_root-start[1]
            if abs(dx)>55 and abs(dx)>1.5*abs(dy):self.step(1 if dx<0 else -1)
    def jump_research(self):
        app=self._root()
        if self.card and hasattr(app,"jump_research"):
            win=self.winfo_toplevel()
            if win is not app and win.grab_current()==win:win.grab_release()
            app.jump_research(self.card)
    def jump_typical(self):
        app=self._root()
        if self.card and hasattr(app,"jump_typical"):
            win=self.winfo_toplevel()
            if win is not app and win.grab_current()==win:win.grab_release()
            app.jump_typical([self.card])
    def refresh_data(self):
        if self.card and hasattr(self._root(),"refresh_online"):
            c=self.card
            def done():
                if self.winfo_exists():
                    self.card=None;self.show(c,getattr(self,"extra",""))
            self._root().refresh_online([c],done)
    def load_salt(self,card,serial):
        from services.card_research import card_salt
        from services.commander_data import EDHREC
        if not hasattr(self.service,"salt_edhrec"):self.service.salt_edhrec=EDHREC(self.service.root.parent/"edhrec_cache")
        self.salt_label["text"]="Salt EDHREC: …"
        f=self.service.pool.submit(card_salt,self.service.salt_edhrec,dict(card))
        def poll():
            if serial!=self.serial or not self.winfo_exists():return
            if not f.done():self.after(100,poll);return
            try:
                r=f.result();salt=r["salt"];self.salt_label["text"]="Salt EDHREC: "+(f"{salt:.2f}" if salt is not None else "—")+(" (cache)" if r["stale"] else "")+" · Peso locale: "+str(r["local_weight"])
            except Exception:self.salt_label["text"]="Salt EDHREC: —"
        self.after(100,poll)
    def open_printings(self,card=None,did=None):
        from services.card_printings import printings,apply_printing,set_choice
        from tkinter import messagebox
        app=self._root();card=dict(card or self.card or {})
        if not card.get("id") or not hasattr(app,"db"):return
        win=tk.Toplevel(self);win.title(("Scegli illustrazione · " if did is not None else "Illustrazioni alternative · ")+card["name"]);win.geometry("850x600");win.transient(self.winfo_toplevel())
        bar=ttk.Frame(win,padding=10);bar.pack(fill="x");query=tk.StringVar()
        ttk.Entry(bar,textvariable=query).pack(side="left",fill="x",expand=True)
        status=ttk.Label(win,text="Caricamento…");status.pack(fill="x",padx=10)
        body=ttk.Frame(win,padding=10);body.pack(fill="both",expand=True)
        left=ttk.Frame(body);left.pack(side="left",fill="both",expand=True)
        scroll=ttk.Scrollbar(left);scroll.pack(side="right",fill="y")
        lst=tk.Listbox(left,exportselection=False,yscrollcommand=scroll.set);lst.pack(fill="both",expand=True);scroll.configure(command=lst.yview)
        right=ttk.Frame(body,width=270);right.pack(side="right",fill="y",padx=5);pic=ttk.Label(right,text="Seleziona un’illustrazione");pic.pack(fill="both",expand=True)
        caption=ttk.Label(right,wraplength=260);caption.pack(fill="x")
        rows=[];visible=[];all_prints={};editions=[];state={"seq":0,"p":None,"face":0,"paths":[]}
        picker=ttk.Combobox(right,state="readonly",width=35)
        if did is not None:picker.pack(fill="x",pady=4)
        def refresh():
            state.update(seq=state["seq"]+1,p=None,paths=[]);picker.set("");picker.configure(values=[]);lst.delete(0,"end");visible[:]=[g for g in rows if any(query.get().casefold() in " ".join(str(p.get(k,"")) for k in ("set","set_name","collector","artist","lang")).casefold() for p in g["editions"])]
            for g in visible:
                p=g["representative"]
                active=any(e["printing_id"]==card.get("printing_id") for e in g["editions"])
                lst.insert("end",("✓ " if active else "")+p["artist"]+" · "+p["set_name"]+" · "+str(g["count"])+" stampe")
        query.trace_add("write",lambda *a:refresh())
        def face():
            paths=state["paths"];n=state["face"]
            try:
                photo=render_photo(pic,paths[n],240,335);pic.configure(image=photo,text="");pic.image=photo
            except Exception:pic.configure(image="",text="Immagine non disponibile")
        def select(*_):
            if not lst.curselection():return
            g=visible[lst.curselection()[0]];editions[:]=g["editions"];p=g["representative"]
            if did is not None:
                picker.configure(values=[f'{e["set_name"]} · {e["collector"]} · {e["lang"].upper()}' for e in editions])
                idx=next((i for i,e in enumerate(editions) if e["printing_id"]==card.get("printing_id")),next((i for i,e in enumerate(editions) if e["printing_id"]==p["printing_id"]),0))
                picker.current(idx);p=all_prints.get(editions[idx]["printing_id"],p)
            show_print(p,g)
        def select_edition(*_):
            if lst.curselection() and 0<=picker.current()<len(editions):
                g=visible[lst.curselection()[0]];show_print(all_prints.get(editions[picker.current()]["printing_id"],g["representative"]),g)
        def show_print(p,g):
            state.update(seq=state["seq"]+1,p=p,face=0,paths=[]);seq=state["seq"];caption["text"]=p["artist"]+" · "+p["set_name"]+" · "+p["collector"]+" · "+p["lang"].upper();pic.configure(image="",text="Caricamento…")
            f=self.service.request_art(apply_printing(card,p))
            def poll():
                if not win.winfo_exists() or seq!=state["seq"]:return
                if not f.done():win.after(80,poll);return
                try:state["paths"]=f.result();face()
                except Exception:pic.configure(image="",text="Immagine non disponibile")
            win.after(80,poll)
        lst.bind("<<ListboxSelect>>",select);picker.bind("<<ComboboxSelected>>",select_edition)
        def flip():
            if state["paths"]:state["face"]=(state["face"]+1)%len(state["paths"]);face()
        ttk.Button(right,text="Altra faccia",command=flip).pack(fill="x")
        def save(meta):
            if did is None:return
            try:
                with app.db.connect() as con:
                    set_choice(con,did,card["id"],meta)
                    if con.execute("SELECT 1 FROM web_deck_public WHERE deck_id=?",(did,)).fetchone():
                        con.execute("INSERT INTO web_deck_history(deck_id,actor,action,description) VALUES(?,?,?,?)",(did,"Desktop (proprietario)","Illustrazione",card["name"]+" · "+(meta["set"]+" "+meta["collector"] if meta else "Stampa predefinita")))
                if app.deck==did:app.refresh_entries()
                win.destroy()
            except Exception as exc:messagebox.showerror("Illustrazioni",str(exc),parent=win)
        if did is not None:
            ttk.Button(right,text="Usa nel mazzo",command=lambda:save(state["p"]) if state["p"] else None).pack(fill="x")
            ttk.Button(right,text="Stampa predefinita",command=lambda:save(None)).pack(fill="x")
        def load(force=False):
            status["text"]="Caricamento stampe…"
            def done(result):
                if not win.winfo_exists():return
                rows[:]=result["groups"];all_prints.clear();all_prints.update((p["printing_id"],p) for p in result["printings"]);refresh();status["text"]=f"{len(rows)} illustrazioni · {len(result['printings'])} stampe"+(" · "+result["error"] if result.get("error") else "")
            app.run_job("Stampe Scryfall…",lambda:printings(app.db,app.api,card,force),done)
        ttk.Button(bar,text="Aggiorna stampe",command=lambda:load(True)).pack(side="right");load()
    def edit_tags(self):
        from tkinter import messagebox
        from core.card_tags import automatic,effective,RULES,update
        import json
        db=getattr(self._root(),"db",None);card=self.card
        if not db or not card:return
        found=db.rows("SELECT data FROM cards WHERE id=?",(card["id"],))
        if not found:messagebox.showinfo("Etichette","Carta non presente nel catalogo.",parent=self);return
        card=json.loads(found[0]["data"]);auto=automatic(card);tags=effective(card)
        win=tk.Toplevel(self);win.title("Etichette · "+card["name"]);win.geometry("570x550");win.transient(self.winfo_toplevel())
        f=ttk.Frame(win,padding=10);f.pack(fill="both",expand=True)
        ttk.Label(f,text="Pallini gialli = etichette attive (seleziona per rimuovere)").pack(anchor="w")
        tree=tk.Listbox(f,selectmode="extended",height=7,exportselection=False);tree.pack(fill="x",pady=4)
        def refresh():
            tree.delete(0,"end")
            for tag in tags:tree.insert("end","● "+tag+(" (automatica)" if tag in auto else " (manuale)"))
        refresh()
        v=tk.StringVar()
        row=ttk.Frame(f);row.pack(fill="x")
        ttk.Combobox(row,textvariable=v,values=list(RULES)).pack(side="left",fill="x",expand=True)
        def add():
            tag=v.get().strip()
            if tag and tag.casefold() not in {t.casefold() for t in tags}:tags.append(tag);refresh();v.set("")
        def remove():
            for i in reversed(tree.curselection()):tags.pop(i)
            refresh()
        ttk.Button(row,text="Aggiungi",command=add).pack(side="left")
        ttk.Button(row,text="Rimuovi",command=remove).pack(side="left")
        ttk.Button(f,text="Ripristina automatiche",command=lambda:(tags.clear(),tags.extend(auto),refresh())).pack(anchor="w",pady=4)
        ttk.Label(f,text="Storico delle modifiche").pack(anchor="w",pady=4)
        hist=tk.Text(f,height=8,wrap="word");hist.pack(fill="both",expand=True)
        for h in db.rows("SELECT * FROM card_tag_history WHERE card_id=? ORDER BY id DESC",(card["id"],)):
            hist.insert("end",h["created"]+" · "+h["actor"]+"\n"+", ".join(json.loads(h["before_tags"]))+" → "+", ".join(json.loads(h["after_tags"]))+"\n\n")
        hist.configure(state="disabled")
        def save():
            try:
                fresh=update(db,card["id"],tags,"Desktop (proprietario)")
                self.card=None;self.show(fresh,self.extra)
                win.destroy()
                root=self._root()
                if getattr(root,"deck",None) and hasattr(root,"refresh_entries"):root.refresh_entries()
            except (ValueError,KeyError) as e:messagebox.showerror("Etichette",str(e),parent=win)
        ttk.Button(f,text="Salva",command=save).pack(anchor="e",pady=5)
    def ruling_title(self,text):
        if self.nb:self.nb.tab(1,text=text)
        else:self.rules_title["text"]=text
    def make_text(self,p,h):
        t=tk.Text(p,height=h,width=24,bg=BG,fg=TEXT,relief="flat",wrap="word",font=("Segoe UI",10),padx=7,pady=5,state="disabled")
        bar=ttk.Scrollbar(p,orient="vertical",command=t.yview);t.configure(yscrollcommand=bar.set);bar.pack(side="right",fill="y");t.pack(fill="both",expand=True);return t
    def replace(self,t,text):
        t.configure(state="normal");t.delete("1.0","end");self.icons.insert(t,text);t.configure(state="disabled");t.yview_moveto(0)
    def clear(self):
        self.sequence=[];self.on_navigate=None;self.update_navigation(None)
        self.cm.state(["disabled"]);self.ct.state(["disabled"]);
        for b in (self.research_btn,self.typical_btn,self.refresh_btn,self.tags_btn,self.art_btn):b.state(["disabled"])
        self.salt_label["text"]="";self.serial+=1;self.card=None;self.result=None;self.photo=None;self.market_label["text"]="";self.picture.configure(image="",text="Anteprima");self.title["text"]="Seleziona una carta";self.link.state(["disabled"]);self.flip.state(["disabled"]);self.status["text"]="";self.replace(self.oracle,"");self.replace(self.rules,"");self.ruling_title("Ruling");self.loading.finish("")
    def show(self,card,extra="",sequence=None,on_navigate=None):
        if not card:self.clear();return
        if sequence is not None:
            self.sequence=[c for c in sequence if c and not c.get("unresolved")];self.on_navigate=on_navigate
        elif not any(self.nav_key(c)==self.nav_key(card) for c in self.sequence):
            self.sequence=[card];self.on_navigate=None
        self.update_navigation(card)
        if self.card==card and getattr(self,"extra","")==extra:return
        self.serial+=1;serial=self.serial;self.card=dict(card);self.extra=extra;self.result=None;self.face=0
        self.title["text"]=card["name"];self.market_label["text"]="Cardmarket: "+price_text(card.get("price_eur")) if card.get("id") and not card.get("is_token") else "";self.photo=None;self.picture.configure(image="",text="Caricamento\nimmagine…");self.flip.state(["disabled"])
        self.link.state(["!disabled"] if card.get("url") else ["disabled"])
        state=["!disabled"] if card.get("id") and not card.get("is_token") and not card.get("unresolved") else ["disabled"]
        self.cm.state(state);self.ct.state(state);self.research_btn.state(state);self.refresh_btn.state(state);self.tags_btn.state(state);self.art_btn.state(state)
        self.salt_label["text"]=""
        if state==["!disabled"] and not self.winfo_toplevel().overrideredirect():self.load_salt(card,serial)
        from core.collection_data import eligible_commander
        self.typical_btn.state(["!disabled"] if eligible_commander(card) else ["disabled"])
        identity=" ".join("{"+c+"}" for c in card.get("colors","")) or "{C}"
        info=card.get("type","")+("  "+card["pt"] if card.get("pt") else "")
        if "cmc" in card:info+=f" · MV {card['cmc']:g} · Identità {identity}"
        if card.get("id") and not card.get("is_token"):info+="\nGame Changer: "+game_changer_text(card)
        from core.card_tags import effective
        labels=effective(card)
        if labels:info+="\nEtichette: "+" · ".join(labels)
        self.replace(self.oracle,card.get("mana","").replace(" // "," / ")+"\n"+info+("\n"+extra if extra else "")+"\n\n"+card.get("oracle",""))
        self.replace(self.rules,"Caricamento ruling…");self.ruling_title("Ruling (…)");self.status["text"]="";self.loading.show("Caricamento immagine e ruling…")
        if not card.get("id") or (card.get("is_token") and not card.get("images")):
            self.finish({"paths":[],"rules":[],"warnings":["Pedina personalizzata: nessun ruling ufficiale."],"url":""},serial);return
        future=self.service.request(card)
        self.await_result(future,serial)
    def await_result(self,future,serial):
        if serial!=self.serial:return
        if not future.done():
            self.pending=self.after(70,lambda:self.await_result(future,serial));return
        self.pending=None
        try:self.finish(future.result(),serial)
        except Exception:self.finish({"paths":[],"rules":None,"warnings":["Anteprima temporaneamente non disponibile."],"url":""},serial)
    def finish(self,res,serial):
        if serial!=self.serial:return
        self.result=res;rules=res.get("rules")
        if rules is None:self.replace(self.rules,"Ruling non disponibili. Verifica la connessione o riprova selezionando la carta.")
        elif not rules:self.replace(self.rules,"Nessun ruling registrato per questa carta.")
        else:self.replace(self.rules,"\n\n".join(f"{r['date']} · {r['source'].upper()}\n{r['text']}" for r in rules))
        self.ruling_title(f"Ruling ({len(rules)})" if rules is not None else "Ruling (—)")
        self.status["text"]=" · ".join(res.get("warnings",[]));self.loading.finish("Anteprima disponibile" if not res.get("warnings") else "Caricamento terminato · vedi avvisi")
        self.link.state(["!disabled"] if res.get("url") or self.card.get("url") else ["disabled"])
        self.flip.state(["!disabled"] if len(res.get("paths",[]))>1 else ["disabled"])
        self.show_face()
    def show_face(self):
        paths=self.result.get("paths",[]) if self.result else []
        path=paths[self.face] if self.face<len(paths) else None
        self.photo=None
        if path:
            try:
                self.photo=render_photo(self,path,220 if self.large else 124,318 if self.large else 175)
                self.picture.configure(image=self.photo,text="");return
            except (tk.TclError,OSError,ValueError):pass
        self.picture.configure(image="",text="Immagine\nnon disponibile")
    def flip_face(self):
        self.face=(self.face+1)%max(1,len(self.result.get("paths",[])));self.show_face()
    def open_market(self):
        if self.card:webbrowser.open(marketplace_links(self.card)["cardmarket"])
    def open_trader(self):
        if not self.card:return
        from services.card_research import cardtrader_link
        from services.commander_data import EDHREC
        serial=self.serial;card=dict(self.card);self.ct.state(["disabled"]);self.status["text"]="Ricerca CardTrader…"
        f=self.service.pool.submit(cardtrader_link,EDHREC(self.service.root.parent/"edhrec_cache"),card)
        def poll():
            if serial!=self.serial or not self.winfo_exists():return
            if not f.done():self.after(100,poll);return
            self.ct.state(["!disabled"])
            try:webbrowser.open(f.result());self.status["text"]="CardTrader"
            except Exception as e:self.status["text"]="Collegamento CardTrader non disponibile."
        self.after(100,poll)
    def open_link(self):
        url=(self.result or {}).get("url") or (self.card or {}).get("url")
        if url:webbrowser.open(url)
    def on_destroy(self,e):
        if e.widget is self:
            self.serial+=1
            if self.pending:
                try:self.after_cancel(self.pending)
                except tk.TclError:pass

class HoverPreview:
    """Delayed hover window anchored beside a row. Remains open over popup."""
    def __init__(self,owner,service,icons):
        self.owner=owner;self.service=service;self.icons=icons;self.popup=None;self.panel=None;self.target=None;self.job=None;self.leave_job=None
        self.holding=None;self.detail_window=None
        owner.bind("<Destroy>",self.on_destroy,add="+")
    def bind(self,tree,lookup):
        tree.bind("<Motion>",lambda e:self.motion(tree,lookup,e),add="+")
        tree.bind("<Leave>",lambda e:self.schedule_hide(),add="+")
        tree.bind("<ButtonPress-1>",lambda e:self.hide(),add="+")
        tree.bind("<MouseWheel>",lambda e:self.hide(),add="+")
        self.bind_hold(tree,lookup)
    def bind_hold(self,tree,lookup):
        tree.bind("<ButtonPress-1>",lambda e:self.hold_press(tree,lookup,e),add="+")
        tree.bind("<B1-Motion>",self.hold_move,add="+")
        tree.bind("<ButtonRelease-1>",lambda e:self.hold_up(tree,e),add="+")
        tree.bind("<Leave>",lambda e:setattr(self,"holding",None),add="+")
    def hold_row(self,tree,event):
        if hasattr(tree,"card_at"):return tree.card_at(event.x,event.y)
        if tree.identify_region(event.x,event.y) in ("tree","cell"):return tree.identify_row(event.y)
        return ""
    def hold_press(self,tree,lookup,event):
        import time
        row=self.hold_row(tree,event)
        self.holding=(tree,row,lookup,event.x_root,event.y_root,time.monotonic()) if row else None
    def hold_move(self,event):
        if self.holding and abs(event.x_root-self.holding[3])+abs(event.y_root-self.holding[4])>12:self.holding=None
    def hold_up(self,tree,event):
        import time
        start=self.holding;self.holding=None
        if not start or start[0] is not tree or time.monotonic()-start[5]<.5 or self.hold_row(tree,event)!=start[1]:return
        card=start[2](start[1])
        if not card or card.get("unresolved"):return
        self.hide()
        if self.detail_window and self.detail_window.winfo_exists():self.detail_window.destroy()
        win=self.detail_window=tk.Toplevel(tree.winfo_toplevel());win.title(card.get("name","Carta")+" · Dettagli e ruling");win.geometry("850x530");win.minsize(630,400)
        win.transient(tree.winfo_toplevel())
        panel=PreviewPanel(win,self.service,self.icons,large=True);panel.pack(fill="both",expand=True,padx=10,pady=10);panel.show(card)
        win.bind("<Escape>",lambda e:win.destroy())
        return "break"
    def motion(self,tree,lookup,event):
        row=tree.card_at(event.x,event.y) if hasattr(tree,"card_at") else tree.identify_row(event.y)
        if not row or (not hasattr(tree,"card_at") and tree.identify_region(event.x,event.y) not in ("tree","cell")):
            self.hide();return
        if self.leave_job:
            self.owner.after_cancel(self.leave_job);self.leave_job=None
        target=(tree,row)
        if target==self.target:return
        self.hide();self.target=target
        self.job=self.owner.after(420,lambda:self.open(tree,row,lookup))
    def open(self,tree,row,lookup):
        self.job=None
        if self.target!=(tree,row) or not tree.winfo_exists() or not tree.exists(row):return
        card=lookup(row)
        if not card:return
        win=tk.Toplevel(self.owner);win.withdraw();win.overrideredirect(True)
        try:win.attributes("-topmost",True)
        except tk.TclError:pass
        self.popup=win;self.panel=PreviewPanel(win,self.service,self.icons,large=True);self.panel.pack(fill="both",expand=True)
        w,h=720,min(495,tree.winfo_screenheight()-70)
        x=tree.winfo_pointerx()+24;y=tree.winfo_pointery()-35
        # Avoid covering hovered row.
        if x+w>tree.winfo_screenwidth():x=tree.winfo_pointerx()-w-24
        x=max(0,x);y=max(0,min(y,tree.winfo_screenheight()-h-50))
        win.geometry(f"{w}x{h}+{x}+{y}");win.deiconify();self.panel.show(card)
        win.bind("<Enter>",lambda e:self.cancel_hide(),add="+")
        win.bind("<Leave>",lambda e:self.schedule_hide(),add="+")
        win.bind("<Escape>",lambda e:self.hide(),add="+")
    def cancel_hide(self):
        if self.leave_job:self.owner.after_cancel(self.leave_job);self.leave_job=None
    def schedule_hide(self):
        self.cancel_hide();self.leave_job=self.owner.after(250,self.check_hide)
    def check_hide(self):
        self.leave_job=None
        if self.popup:
            try:
                x,y=self.popup.winfo_pointerxy()
                w=self.popup.winfo_containing(x,y)
                if w and w.winfo_toplevel()==self.popup:return
            except tk.TclError:pass
        self.hide()
    def hide(self):
        self.cancel_hide()
        if self.job:self.owner.after_cancel(self.job);self.job=None
        if self.popup:
            self.popup.destroy();self.popup=None;self.panel=None
        self.target=None
    def on_destroy(self,e):
        if e.widget is self.owner:
            try:self.hide()
            except tk.TclError:pass
