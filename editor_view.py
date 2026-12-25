"""Persistent editor layout settings, deterministic grouping and visual card grid."""
from __future__ import annotations
import json,math
from collections import defaultdict
import tkinter as tk
from tkinter import ttk
from card_display import price_decimal, price_text, extra_values
from image_render import render_photo

VIEWS=("Elenco","Griglia","Griglia dettagliata")
LAYOUT_VERSION=2
GROUPS=("Default","Tipo","Sottotipo","Mana value","Colore")
SORTS=("Nome","Mana value","Prezzo","Rarità","Colore")
DIRECTIONS=("Crescente","Decrescente")
DEFAULTS=dict(view="Elenco",group="Default",sort="Nome",direction="Crescente")
CHOICES=dict(view=VIEWS,group=GROUPS,sort=SORTS,direction=DIRECTIONS)
TYPE_NAMES={"Creature":"Creature","Artifact":"Artefatti","Enchantment":"Incantesimi","Instant":"Istantanei","Sorcery":"Stregonerie","Planeswalker":"Planeswalker","Land":"Terre","Battle":"Battle","Kindred":"Kindred","Tribal":"Tribali"}
TYPE_PRIORITY=("Planeswalker","Battle","Creature","Sorcery","Instant","Artifact","Enchantment","Kindred","Tribal","Land")
COLOR_NAMES={"W":"Bianco","U":"Blu","B":"Nero","R":"Rosso","G":"Verde"}
RARITY={name:i for i,name in enumerate(("common","uncommon","rare","mythic","special","bonus"))}

def load_layout(db):
    try:
        rows=db.rows("SELECT value FROM meta WHERE key=?",("editor:layout",))
        data=json.loads(rows[0]["value"]) if rows else {}
    except (ValueError,TypeError):data={}
    if not isinstance(data,dict):data={}
    # In v2.3 "Griglia" was the detailed view; preserve that preference.
    if data.get("view")=="Griglia" and data.get("layout_version")!=LAYOUT_VERSION:
        data["view"]="Griglia dettagliata"
    return {k:data.get(k) if data.get(k) in CHOICES[k] else v for k,v in DEFAULTS.items()}

def save_layout(db,prefs):
    db.write("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",("editor:layout",json.dumps({**prefs,"layout_version":LAYOUT_VERSION})))

def primary_type(card):
    return card.get("type","").split(" // ")[0].partition("—")

def card_types(card):
    return [t for t in primary_type(card)[0].split() if t in TYPE_NAMES]

def card_color(card):
    # Newly resolved cards store the actual color, including explicit colorlessness.
    colors=card.get("card_colors")
    if colors is None:colors=card.get("colors","")
    return "".join(c for c in "WUBRG" if c in colors)

def color_key(card):
    colors=card_color(card)
    return (len(colors),tuple("WUBRG".index(c) for c in colors))

def color_label(card):
    colors=card_color(card)
    return "Incolore" if not colors else " · ".join(COLOR_NAMES[c] for c in colors)

def mana_value(card):
    try:
        n=float(card.get("cmc"))
        return n if math.isfinite(n) and n>=0 else None
    except (TypeError,ValueError):return None

def group_key(card,mode):
    types=card_types(card)
    if mode=="Default":
        if "Land" in types:return (2,"Terre")
        if "Creature" in types:return (0,"Creature")
        return (1,"Non creature")
    if mode=="Tipo":
        # Multiple card types are assigned once, to the highest-priority one.
        # Unknown/legacy types stay before lands, keeping lands at the bottom.
        primary=next((t for t in TYPE_PRIORITY if t in types),None)
        if primary is None:return (len(TYPE_PRIORITY)-1,"Altro")
        return (TYPE_PRIORITY.index(primary)+(1 if primary=="Land" else 0),TYPE_NAMES[primary])
    if mode=="Sottotipo":
        label=primary_type(card)[2].strip() or "Senza sottotipo"
        return (label.casefold(),label)
    if mode=="Mana value":
        n=mana_value(card)
        return (n if n is not None else math.inf,"MV "+(f"{n:g}" if n is not None else "—"))
    if mode=="Colore":return (color_key(card),color_label(card))
    return (0,"Carte")

def sort_value(card,mode):
    if mode=="Mana value":return mana_value(card)
    if mode=="Prezzo":return price_decimal(card.get("price_eur"))
    if mode=="Rarità":return RARITY.get(str(card.get("rarity","")).lower())
    if mode=="Colore":return color_key(card)
    return card.get("name","").casefold()

def group_entries(entries,mode,sort,direction="Crescente"):
    """Each entry is represented once; multitype cards use the highest-priority type."""
    groups=defaultdict(list)
    for k,(card,zone,qty) in entries.items():groups[group_key(card,mode)].append((k,card,qty))
    result=[]
    for (_,label),rows in sorted(groups.items(),key=lambda g:g[0]):
        rows.sort(key=lambda r:r[1].get("name","").casefold())
        known=[r for r in rows if sort_value(r[1],sort) is not None]
        unknown=[r for r in rows if sort_value(r[1],sort) is None]
        known.sort(key=lambda r:sort_value(r[1],sort),reverse=direction=="Decrescente")
        result.append((label,known+unknown))
    return result

def tile_lines(card,qty,owned,visible):
    lines=[]
    if "Q.tà" in visible:lines.append(f"{qty}× nel mazzo")
    if "Possedute" in visible:lines.append(f"Possedute: {owned}")
    if "Cardmarket €" in visible:lines.append(price_text(card.get("price_eur")))
    if "Tipo" in visible:lines.append(card.get("type") or "—")
    for col,value in zip(("Cardmarket €","Game Changer","Foil €","Stampa","Rarità","MV"),extra_values(card)):
        if col!="Cardmarket €" and col in visible:lines.append(f"{col}: {value}")
    return lines

def tile_height(image_height,metadata_lines,mana_height,detailed):
    return image_height+48+metadata_lines*17+mana_height if detailed else image_height+8

class GridCanvas(tk.Canvas):
    def card_at(self,x,y):
        for item in reversed(self.find_overlapping(self.canvasx(x)-1,self.canvasy(y)-1,self.canvasx(x)+1,self.canvasy(y)+1)):
            key=next((t[5:] for t in self.gettags(item) if t.startswith("card:")),"")
            if key:return key
        return ""
    def exists(self,row):return row in self.grid_owner.cards

class CardGrid(ttk.Frame):
    """Responsive scrollable full-card thumbnails; image downloads only near viewport."""
    W,H=156,218
    def __init__(self,parent,app,on_select,caption_lines=None,icon_cost=None):
        super().__init__(parent);self.app=app;self.on_select=on_select
        self.caption_lines=caption_lines or tile_lines;self.icon_cost=icon_cost or (lambda card:card.get("mana",""))
        self.groups=[];self.cards={};self.counts={};self.visible=set();self.selected=None;self.detailed=False
        self.photos={};self.futures={};self.failed=set();self.image_items={};self.boxes={};self.timer=None;self.resize_timer=None;self.last_width=0
        toolbar=ttk.Frame(self);toolbar.pack(fill="x",pady=(0,4))
        self.loading=ttk.Label(toolbar,text="Scorri per caricare le immagini",style="Muted.TLabel");self.loading.pack(side="left")
        app.button(toolbar,"Ricarica immagini",self.retry).pack(side="right")
        self.canvas=GridCanvas(self,bg="#15202d",highlightthickness=0);self.canvas.grid_owner=self
        bar=ttk.Scrollbar(self,orient="vertical",command=self.canvas.yview);self.canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y");self.canvas.pack(side="left",fill="both",expand=True)
        self.canvas.bind("<Configure>",self.resize)
        self.canvas.bind("<Button-1>",self.click)
        self.canvas.bind("<MouseWheel>",self.wheel)
        self.canvas.bind("<Button-4>",lambda e:self.canvas.yview_scroll(-3,"units"))
        self.canvas.bind("<Button-5>",lambda e:self.canvas.yview_scroll(3,"units"))
        self.app.hover.bind(self.canvas,lambda row:self.cards.get(row))
        self.bind("<Destroy>",self.destroyed,add="+")
    def destroyed(self,event):
        if event.widget is self:
            for timer in (self.timer,self.resize_timer):
                if timer:
                    try:self.after_cancel(timer)
                    except tk.TclError:pass
    def wheel(self,event):
        self.canvas.yview_scroll(-max(1,abs(event.delta)//120)*(1 if event.delta>0 else -1)*3,"units")
        return "break"
    def set_data(self,groups,counts,visible,selected=None,reset=False,detailed=False):
        self.groups=groups;self.cards={k:c for _,rows in groups for k,c,q in rows}
        self.counts=counts;self.visible=set(visible);self.detailed=detailed;self.selected=selected if selected in self.cards else None
        keep={self.image_key(c) for c in self.cards.values()}
        self.photos={k:v for k,v in self.photos.items() if k in keep};self.failed.intersection_update(keep)
        self.futures={k:v for k,v in self.futures.items() if k in keep}
        self.redraw(reset)
        if self.timer is None:self.timer=self.after(100,self.poll)
    def image_key(self,card):return card.get("printing_id") or card.get("id") or card.get("name")
    def resize(self,event):
        if event.width==self.last_width:return
        self.last_width=event.width
        if self.resize_timer:self.after_cancel(self.resize_timer)
        self.resize_timer=self.after(80,self.redraw)
    def redraw(self,reset=False):
        self.resize_timer=None;cv=self.canvas;position=0 if reset else cv.yview()[0]
        cv.delete("all");self.image_items={};self.boxes={}
        width=max(self.W+20,cv.winfo_width());gap=12 if self.detailed else 8;cols=max(1,(width-gap)//(self.W+gap))
        # Optional metadata lines fit inside a fixed tile in each layout.
        lines_count=max((len(self.caption_lines(c,q,self.counts.get(c["id"],0),self.visible)) for _,rows in self.groups for _,c,q in rows),default=0) if self.detailed else 0
        mana_height=22 if self.detailed and "#0" in self.visible else 0
        tile_h=tile_height(self.H,lines_count,mana_height,self.detailed)
        y=12
        if not self.groups:cv.create_text(18,y,text="Nessuna carta da visualizzare",fill="#9aa9bd",anchor="nw")
        for label,rows in self.groups:
            cv.create_rectangle(8,y,width-8,y+30,fill="#222f40",outline="")
            cv.create_text(16,y+15,text=f"{label}  ·  {sum(q for _,_,q in rows)}",fill="#6edbc0",font=("Segoe UI",11,"bold"),anchor="w")
            y+=40
            for index,(key,card,qty) in enumerate(rows):
                x=gap+(index%cols)*(self.W+gap);top=y+(index//cols)*(tile_h+gap);tag="card:"+key
                border=cv.create_rectangle(x,top,x+self.W,top+tile_h,fill="#192230",outline="#6edbc0" if key==self.selected else "#344359",width=2,tags=(tag,))
                self.boxes[key]=(border,top,top+tile_h)
                image_key=self.image_key(card)
                photo=self.photos.get(image_key)
                if not photo:
                    cv.create_text(x+self.W/2,top+self.H/2,text="Immagine non disponibile" if image_key in self.failed else "Caricamento…",fill="#9aa9bd",tags=(tag,),width=self.W-10)
                image=cv.create_image(x+self.W/2,top+4,anchor="n",image=photo or "",tags=(tag,))
                self.image_items[key]=image
                if self.detailed:
                    title=card.get("name","")
                    # Keep two lines for long names; full name remains in details/hover.
                    cv.create_text(x+7,top+self.H+9,text=title if len(title)<=45 else title[:42]+"…",fill="#edf3fb",font=("Segoe UI",9,"bold"),width=self.W-14,anchor="nw",tags=(tag,))
                    yy=top+self.H+46
                    if "#0" in self.visible:
                        icon=self.app.icons.strip(self.icon_cost(card))
                        if icon:cv.create_image(x+7,yy,anchor="nw",image=icon,tags=(tag,))
                        yy+=mana_height
                    for line in self.caption_lines(card,qty,self.counts.get(card["id"],0),self.visible):
                        cv.create_text(x+7,yy,text=line if len(line)<=26 else line[:23]+"…",fill="#a9bacb",font=("Segoe UI",9),anchor="nw",tags=(tag,))
                        yy+=17
            y+=math.ceil(len(rows)/cols)*(tile_h+gap)+10
        cv.configure(scrollregion=(0,0,width,max(y,cv.winfo_height())))
        cv.yview_moveto(position)
    def click(self,event):
        key=self.canvas.card_at(event.x,event.y)
        if key:self.select(key);self.on_select(key)
    def select(self,key):
        if self.selected in self.boxes:self.canvas.itemconfigure(self.boxes[self.selected][0],outline="#344359")
        self.selected=key if key in self.cards else None
        if self.selected in self.boxes:self.canvas.itemconfigure(self.boxes[self.selected][0],outline="#6edbc0")
    def retry(self):
        for card in self.cards.values():
            if self.image_key(card) in self.failed:self.app.preview_service.art_jobs.pop(card.get("id"),None)
        self.failed.clear();self.redraw()
    def poll(self):
        self.timer=None
        if self.winfo_ismapped():
            cv=self.canvas;top=cv.canvasy(0)-240;bottom=cv.canvasy(cv.winfo_height())+240
            for key,(_,start,end) in self.boxes.items():
                if end<top or start>bottom:continue
                card=self.cards[key];ik=self.image_key(card)
                if ik in self.photos or ik in self.failed or ik in self.futures:continue
                if len(self.futures)>=12:break
                f=self.app.preview_service.request_art(card)
                if f:self.futures[ik]=f
                else:self.failed.add(ik)
            changed=False
            for ik,f in list(self.futures.items()):
                if not f.done():continue
                self.futures.pop(ik);changed=True
                try:
                    paths=f.result();path=next((p for p in paths if p),None)
                    if not path:raise ValueError("No image")
                    self.photos[ik]=render_photo(cv,path,self.W-10,self.H-5)
                except (OSError,ValueError,TypeError,tk.TclError):self.failed.add(ik)
                except Exception:self.failed.add(ik)
            if changed:self.redraw()
            self.loading["text"]=("Caricamento immagini…  " if self.futures else "")+f"{len(self.photos)}/{len(self.cards)} immagini"+(f" · {len(self.failed)} non disponibili" if self.failed else "")+" · scorri per le altre"
        self.timer=self.after(120,self.poll)
