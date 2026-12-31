"""Reusable Tk card-grid view."""
from __future__ import annotations
import math
import tkinter as tk
from tkinter import ttk, font as tkfont
from core.layout import *
from shared.image_render import render_photo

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
        if hasattr(app,"price_grids"):app.price_grids.append(self)
        self.caption_lines=caption_lines or tile_lines;self.icon_cost=icon_cost or (lambda card:card.get("mana",""))
        self.groups=[];self.cards={};self.counts={};self.visible=set();self.selected=None;self.show_quantity=False;self.detailed=False;self.compact=False;self.menu_boxes={};self.context_menu=None
        self.photos={};self.futures={};self.failed=set();self.image_items={};self.boxes={};self.timer=None;self.resize_timer=None;self.last_width=0
        toolbar=ttk.Frame(self);self.toolbar=toolbar;toolbar.pack(fill="x",pady=(0,4))
        self.loading=ttk.Label(toolbar,text="Scorri per caricare le immagini",style="Muted.TLabel");self.loading.pack(side="left")
        app.button(toolbar,"Ricarica immagini",self.retry).pack(side="right");app.button(toolbar,"Aggiorna dati",self.refresh_data).pack(side="right",padx=3)
        self.canvas=GridCanvas(self,bg="#15202d",highlightthickness=0);self.canvas.grid_owner=self
        bar=ttk.Scrollbar(self,orient="vertical",command=self.canvas.yview);self.canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y");self.canvas.pack(side="left",fill="both",expand=True)
        self.canvas.bind("<Configure>",self.resize)
        self.canvas.bind("<Button-1>",self.click)
        self.canvas.bind("<MouseWheel>",self.wheel)
        self.canvas.bind("<Button-4>",lambda e:self.canvas.yview_scroll(-3,"units"))
        self.canvas.bind("<Button-5>",lambda e:self.canvas.yview_scroll(3,"units"))
        self.app.hover.bind(self.canvas,lambda row:self.cards.get(row) if not self.cards.get(row,{}).get("unresolved") else None)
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
    def set_data(self,groups,counts,visible,selected=None,reset=False,detailed=False,compact=False):
        self.compact=compact
        if compact:self.toolbar.pack_forget()
        elif not self.toolbar.winfo_manager():self.toolbar.pack(fill="x",pady=(0,4),before=self.canvas)
        self.groups=groups;self.cards={k:c for _,rows in groups for k,c,q in rows}
        self.counts=counts;self.visible=set(visible);self.detailed=detailed;self.selected=selected if selected in self.cards else None
        keep={self.image_key(c) for c in self.cards.values()}
        self.photos={k:v for k,v in self.photos.items() if k in keep};self.failed.intersection_update(keep)
        self.futures={k:v for k,v in self.futures.items() if k in keep}
        self.redraw(reset)
        if self.timer is None:self.timer=self.after(100,self.poll)
    def image_key(self,card):return str(card.get("printing_id") or card.get("id") or card.get("name"))+":"+str(card.get("catalog_revision",0))
    def resize(self,event):
        if event.width==self.last_width:return
        self.last_width=event.width
        if self.resize_timer:self.after_cancel(self.resize_timer)
        self.resize_timer=self.after(80,self.redraw)
    def redraw(self,reset=False):
        self.resize_timer=None;cv=self.canvas;position=0 if reset else cv.yview()[0]
        cv.delete("all");self.image_items={};self.boxes={}
        if self.compact:self.redraw_compact(position);return
        width=max(self.W+20,cv.winfo_width());gap=12 if self.detailed else 8;cols=max(1,(width-gap)//(self.W+gap))
        # Optional metadata lines fit inside a fixed tile in each layout.
        lines_count=max((len(self.caption_lines(c,q,self.counts.get(c.get("id"),0),self.visible)) for _,rows in self.groups for _,c,q in rows),default=0) if self.detailed else 0
        mana_height=22 if self.detailed and "#0" in self.visible else 0
        tile_h=tile_height(self.H,lines_count,mana_height,self.detailed)
        y=12
        if not self.groups:cv.create_text(18,y,text="Nessuna carta da visualizzare",fill="#9aa9bd",anchor="nw")
        for label,rows in self.groups:
            if label:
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
                    cv.create_text(x+self.W/2,top+self.H/2,text=card.get("name","")+"\nImmagine non disponibile" if image_key in self.failed or card.get("unresolved") else "Caricamento…",fill="#9aa9bd",tags=(tag,),width=self.W-10)
                image=cv.create_image(x+self.W/2,top+4,anchor="n",image=photo or "",tags=(tag,))
                self.image_items[key]=image
                # Keep the overlay at the centre-right of the image in both grids.
                gc=card.get("game_changer") is True
                badge=self.show_quantity and qty>1
                mid=top+self.H/2
                if gc:
                    gy=mid-13 if badge else mid
                    cv.create_oval(x+self.W-32,gy-11,x+self.W-10,gy+11,fill="#6c4a0b",outline="#ffe6a2",tags=(tag,))
                    cv.create_text(x+self.W-21,gy,text="⚡",fill="#ffdd73",font=("Segoe UI",11,"bold"),tags=(tag,))
                if badge:
                    by=mid+13 if gc else mid
                    label=f"x{qty}";bw=max(31,8+len(label)*8)
                    cv.create_rectangle(x+self.W-bw-6,by-11,x+self.W-6,by+11,fill="#152733",outline="#a9c5cb",tags=(tag,))
                    cv.create_text(x+self.W-bw/2-6,by,text=label,fill="#f5fbff",font=("Segoe UI",11,"bold"),tags=(tag,))
                if not self.detailed and "In collezione" in self.visible:
                    owned=self.counts.get(card.get("id"),0)>0
                    cv.create_rectangle(x+5,top+6,x+28,top+29,fill="#192230",outline="",tags=(tag,))
                    cv.create_text(x+16,top+17,text="✓" if owned else "○",fill="#6edbc0" if owned else "#a9bacb",font=("Segoe UI",12,"bold"),tags=(tag,))
                if self.detailed:
                    title=card.get("name","")
                    # Keep two lines for long names; full name remains in details/hover.
                    cv.create_text(x+7,top+self.H+9,text=title if len(title)<=45 else title[:42]+"…",fill="#edf3fb",font=("Segoe UI",9,"bold"),width=self.W-14,anchor="nw",tags=(tag,))
                    yy=top+self.H+46
                    if "#0" in self.visible:
                        icon=self.app.icons.strip(self.icon_cost(card))
                        if icon:cv.create_image(x+7,yy,anchor="nw",image=icon,tags=(tag,))
                        yy+=mana_height
                    for line in self.caption_lines(card,qty,self.counts.get(card.get("id"),0),self.visible):
                        cv.create_text(x+7,yy,text=line if len(line)<=26 else line[:23]+"…",fill="#a9bacb",font=("Segoe UI",9),anchor="nw",tags=(tag,))
                        yy+=17
            y+=math.ceil(len(rows)/cols)*(tile_h+gap)+10
        cv.configure(scrollregion=(0,0,width,max(y,cv.winfo_height())))
        cv.yview_moveto(position)
    def redraw_compact(self,position):
        cv=self.canvas;width=max(220,cv.winfo_width());gap=10
        cols=max(1,min(3,(width+gap)//340));cw=(width-gap*(cols+1))/cols
        if not hasattr(self,"compact_font"):self.compact_font=tkfont.Font(root=cv,family="Segoe UI",size=9)
        font=self.compact_font
        self.menu_boxes={};max_y=12
        if not self.groups:cv.create_text(18,12,text="Nessuna carta da visualizzare",fill="#9aa9bd",anchor="nw")
        def trunc(text,space):
            if font.measure(text)<=space:return text
            while text and font.measure(text+"…")>space:text=text[:-1]
            return text+"…" if text else ""
        for col,groups in enumerate(compact_columns(self.groups,cols)):
            x=gap+col*(cw+gap);y=10
            for label,rows in groups:
                if label:
                    cv.create_rectangle(x,y,x+cw,y+26,fill="#253748",outline="")
                    cv.create_text(x+7,y+13,anchor="w",fill="#6edbc0",font=("Segoe UI",9,"bold"),text=trunc(label+" · "+compact_summary(rows,"Cardmarket €" in self.visible),cw-14))
                    y+=28
                for key,card,qty in rows:
                    tag="card:"+key;h=25;mid=y+h/2;right=x+cw-5
                    border=cv.create_rectangle(x,y,x+cw,y+h,fill="#1b2a38",outline="#6edbc0" if self.selected==key else "#344359",tags=(tag,))
                    self.boxes[key]=(border,y,y+h)
                    if self.context_menu:
                        cv.create_text(right-9,mid,text="⋯",fill="#9aa9bd",font=("Segoe UI",12,"bold"),tags=(tag,));self.menu_boxes[key]=(right-20,right+5);right-=24
                    if "Cardmarket €" in self.visible:
                        price=price_text(card.get("price_eur"))
                        cv.create_text(right,mid,text=price,anchor="e",font=font,fill="#c9ded9",tags=(tag,));right-=font.measure("€ 9999,99")+3
                    # Reserve fixed slots for ownership and recommendations, before mana.
                    if "In collezione" in self.visible:
                        owned=self.counts.get(card.get("id"),0)>0
                        cv.create_text(right,mid,text="✓" if owned else "○",anchor="e",font=font,fill="#6edbc0" if owned else "#9aa9bd",tags=(tag,));right-=18
                    if "Possedute" in self.visible:
                        owned=str(self.counts.get(card.get("id"),0))
                        cv.create_text(right,mid,text=owned,anchor="e",font=font,fill="#9aa9bd",tags=(tag,));right-=font.measure("9999")+3
                    if "Inclusione %" in self.visible or "Affinità" in self.visible:
                        pct=card.get("_edhrec",{}).get("pct") if "Inclusione %" in self.visible else card.get("_compact_score")
                        cv.create_text(right,mid,text=f"{pct:g}%" if pct is not None else "—",anchor="e",font=font,fill="#9aa9bd",tags=(tag,));right-=font.measure("100.0%")+3
                    if "#0" in self.visible:
                        icon=self.app.icons.strip(self.icon_cost(card))
                        if icon and icon.width()<cw*.43:
                            cv.create_image(right,mid,anchor="e",image=icon,tags=(tag,));right-=icon.width()+2
                    flags=("↻" if " // " in card.get("name","") else "")+("⚡" if card.get("game_changer") is True else "")
                    cv.create_text(right,mid,text=flags,anchor="e",fill="#eac66d",tags=(tag,));right-=19
                    left=x+6
                    if "Q.tà" in self.visible:
                        cv.create_text(left,mid,text=str(qty),anchor="w",font=font,fill="#9aa9bd",tags=(tag,));left+=22
                    title=card.get("name","")
                    if card.get("_partner_pair"):title=title.replace(" // "," + ")
                    elif " // " in title:title=title.split(" // ")[0]
                    cv.create_text(left,mid,text=trunc(title,right-left-3),anchor="w",font=font,fill="#edf3fb",tags=(tag,))
                    y+=h
                y+=12
            max_y=max(max_y,y)
        cv.configure(scrollregion=(0,0,width,max(max_y,cv.winfo_height())))
        cv.yview_moveto(position)
    def open_context(self,event):
        key=self.canvas.card_at(event.x,event.y)
        if key and self.context_menu:
            self.select(key);self.on_select(key);self.app.hover.hide();self.context_menu(event,key)
            return "break"
    def click(self,event):
        key=self.canvas.card_at(event.x,event.y)
        if key:
            if self.compact and key in self.menu_boxes and self.menu_boxes[key][0]<=self.canvas.canvasx(event.x)<=self.menu_boxes[key][1]:return self.open_context(event)
            self.select(key);self.on_select(key)
    def select(self,key):
        if self.selected in self.boxes:self.canvas.itemconfigure(self.boxes[self.selected][0],outline="#344359")
        self.selected=key if key in self.cards else None
        if self.selected in self.boxes:self.canvas.itemconfigure(self.boxes[self.selected][0],outline="#6edbc0")
    def refresh_data(self):
        def done():
            if self.winfo_exists():self.photos.clear();self.futures.clear();self.failed.clear();self.redraw()
        self.app.refresh_online(list(self.cards.values()),done)
    def retry(self):
        for card in self.cards.values():
            if self.image_key(card) in self.failed:self.app.preview_service.art_jobs.pop((card.get("id"),card.get("printing_id")),None)
        self.failed.clear();self.redraw()
    def poll(self):
        self.timer=None
        if self.winfo_ismapped() and not self.compact:
            cv=self.canvas;top=cv.canvasy(0)-240;bottom=cv.canvasy(cv.winfo_height())+240
            for key,(_,start,end) in self.boxes.items():
                if end<top or start>bottom:continue
                card=self.cards[key];ik=self.image_key(card)
                if ik in self.photos or ik in self.failed or ik in self.futures:continue
                if card.get("unresolved"):self.failed.add(ik);continue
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
