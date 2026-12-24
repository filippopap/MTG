"""Original visual tabletop for manual deck practice."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk, messagebox
from image_render import render_photo, rotate_clockwise, HD_AVAILABLE
from card_preview import PreviewPanel
from loading_ui import LoadingBanner
from deck_test import LIBRARY,HAND,FIELD,GRAVE,EXILE,COMMAND, FIELD_LANES, CREATURE_LANE, SUPPORT_LANE, LAND_LANE, default_field_lane
from test_window import TestWindow as TextTestWindow

DEFAULT_FIELD=205; DEFAULT_HAND=245; MIN_ZOOM=100; MAX_ZOOM=340
MAT="#142f36"; SUPPORTMAT="#293443"; LANDMAT="#1a393b"; HANDMAT="#182636"; EDGE="#345761"; TEAL="#70dfc4"; WHITE="#eef5fc"; DIM="#94afb8"; GOLD="#fac77a"
def is_land(p):return default_field_lane(p.card)==LAND_LANE
FIELD_DESTS={f"Campo · {name}":name for name in FIELD_LANES}
def card_bounds(height,tapped=False):
    width=round(height*0.716)
    return (height,width) if tapped else (width,height)
def lane_layout(items,height,gap=10):
    """Stable row slots sized to each rendered orientation."""
    x=12;positions=[]
    for p in items:
        w,h=card_bounds(height,p.tapped)
        positions.append((p.uid,x,w,h));x+=w+gap
    return positions,max(1,x+2)

class ArtCache:
    def __init__(self,owner,service,changed,progress=lambda:None):
        self.owner=owner;self.service=service;self.changed=changed;self.progress=progress;self.waiting={};self.paths={};self.photos={};self.timer=owner.after(100,self.poll)
    def get(self,p,height,face=0):
        key=p.card.get("id")
        if p.token or not key:return None
        if key not in self.paths:
            if key not in self.waiting:
                f=self.service.request_art(p.card)
                if f:self.waiting[key]=f;self.progress()
            return None
        paths=self.paths[key];path=paths[face%len(paths)] if paths else None
        if not path:return None
        cachekey=(path,height,p.tapped)
        if cachekey in self.photos:return self.photos[cachekey]
        try:
            img=render_photo(self.owner,path,round(height*.716),height,p.tapped)
            self.photos[cachekey]=img
            return img
        except (tk.TclError,ValueError,TypeError,OSError):
            return None
    def poll(self):
        changed=False
        for key,f in list(self.waiting.items()):
            if f.done():
                try:self.paths[key]=f.result()
                except Exception:self.paths[key]=[]
                del self.waiting[key];changed=True
        if changed:self.changed();self.progress()
        self.timer=self.owner.after(100,self.poll)
    def retry(self):
        failed=[key for key,paths in self.paths.items() if not any(paths)]
        for key in failed:
            self.paths.pop(key,None);self.service.art_jobs.pop(key,None)
        self.changed();self.progress()
    def close(self):
        try:self.owner.after_cancel(self.timer)
        except tk.TclError:pass

class CardLane(ttk.Frame):
    """Horizontal canvas for actual card images, interactive overlays and drag/drop."""
    def __init__(self,parent,board,title,zone,background=MAT,height=140,field_lane=None):
        super().__init__(parent,padding=(0,0));self.board=board;self.zone=zone;self.field_lane=field_lane;self.background=background;self.height=height;self.items=[]
        header=ttk.Frame(self);header.pack(fill="x",pady=(0,2))
        self.title=ttk.Label(header,text=title,style="Head.TLabel");self.title.pack(side="left",padx=6)
        self.count=ttk.Label(header,text="0",style="Muted.TLabel");self.count.pack(side="left",padx=5)
        self.load_label=ttk.Label(header,text="",style="LoadActive.TLabel");self.load_label.pack(side="left",padx=6)
        if zone in (FIELD,HAND):
            ttk.Button(header,text="+",width=3,command=lambda:self.board.adjust_zoom(zone,20)).pack(side="right",padx=2)
            ttk.Button(header,text="−",width=3,command=lambda:self.board.adjust_zoom(zone,-20)).pack(side="right",padx=2)
            self.zoom_label=ttk.Label(header,text=f"{height} px",style="Muted.TLabel");self.zoom_label.pack(side="right",padx=4)
        self.canvas=tk.Canvas(self,bg=background,highlightthickness=1,highlightbackground=EDGE,highlightcolor=TEAL,height=height+18,bd=0)
        self.canvas.pack(fill="both",expand=True)
        scroll=ttk.Scrollbar(self,orient="horizontal",command=self.canvas.xview);scroll.pack(fill="x")
        self.canvas.configure(xscrollcommand=scroll.set)
        self.canvas.bind("<Configure>",lambda e:self.draw())
        self.canvas.bind("<ButtonPress-1>",self.press)
        self.canvas.bind("<B1-Motion>",self.drag)
        self.canvas.bind("<ButtonRelease-1>",self.release)
        self.canvas.bind("<Double-Button-1>",self.double)
        self.canvas.bind("<Button-3>",self.menu)
        self.canvas.bind("<Motion>",self.motion)
        self.canvas.bind("<Leave>",lambda e:self.board.hover_leave())
        self.canvas.bind("<MouseWheel>",self.wheel)
        self.canvas.bind("<Button-4>",lambda e:self.canvas.xview_scroll(-2,"units"))
        self.canvas.bind("<Button-5>",lambda e:self.canvas.xview_scroll(2,"units"))
        self.press_xy=None;self.pressed=None;self.dragging=False
    def wheel(self,e):
        delta=-1 if e.delta>0 else 1
        self.board.hide_hover()
        if e.state&0x0004 and self.zone in (HAND,FIELD):self.board.adjust_zoom(self.zone,-delta*20)
        elif e.state&0x0001 or self.zone!=FIELD or self is self.board.browser_lane:self.canvas.xview_scroll(delta*2,"units")
        else:self.board.mat_view.yview_scroll(delta*2,"units")
        return "break"
    def set(self,items,height=None):
        self.items=list(items)
        if height is not None:self.height=height
        if hasattr(self,"zoom_label"):self.zoom_label["text"]=f"{self.height} px"
        self.count["text"]=str(len(items));self.draw()
    def draw(self):
        c=self.canvas
        if not c.winfo_exists():return
        c.delete("all")
        positions,total=lane_layout(self.items,self.height)
        ch=max(c.winfo_height(),self.height+12);cw=max(c.winfo_width(),10)
        c.configure(scrollregion=(0,0,max(total,cw),ch))
        if not self.items:
            self.load_label["text"]=""
            c.create_text(18,max(25,c.winfo_height()//2),text="Trascina qui le carte" if self.zone in (FIELD,HAND) else "Nessuna carta",anchor="w",fill=DIM,font=("Segoe UI",11))
            return
        for p,(uid,x,w,h) in zip(self.items,positions):
            y=(ch-h)//2;tag=f"p{uid}";selected=uid in self.board.selected_ids
            c.create_rectangle(x-3,y-3,x+w+3,y+h+3,fill="#0b1821",outline=TEAL if selected else EDGE,width=3 if selected else 1,tags=(tag,"sel" if selected else "card"))
            art=self.board.art.get(p,self.height,self.board.faces.get(uid,0))
            if art:
                c.create_image(x+w//2,y+h//2,image=art,tags=(tag,))
            else:
                tone="#24484b" if p.token else "#283b50"
                c.create_rectangle(x+2,y+2,x+w-2,y+h-2,fill=tone,outline="#72949f",tags=(tag,))
                c.create_text(x+w//2,y+9,text=p.name,anchor="n",width=w-12,fill=WHITE,font=("Segoe UI",9,"bold"),tags=(tag,))
                mana=self.board.icons.strip(p.card.get("mana",""))
                if mana and mana.width()<=w-8:c.create_image(x+w//2,y+h//2,image=mana,tags=(tag,))
                if not p.token:
                    state="Caricamento…" if p.card.get("id") in self.board.art.waiting else "Immagine non disponibile"
                    c.create_text(x+w//2,y+h*0.72,text=state,width=max(20,w-12),fill=GOLD,font=("Segoe UI",8),tags=(tag,))
                c.create_text(x+w//2,y+h-8,text=p.card.get("pt") or ("PEDINA" if p.token else p.card.get("type","").split(" — ")[0][:22]),width=w-8,anchor="s",fill=DIM,font=("Segoe UI",8),tags=(tag,))
            if p.tapped:
                c.create_rectangle(x+3,y+3,x+43,y+23,fill="#704c23",outline="",tags=(tag,))
                c.create_text(x+23,y+13,text="TAP",fill=GOLD,font=("Segoe UI",8,"bold"),tags=(tag,))
            if p.counters:
                text=" · ".join(f"{n} ×{v}" for n,v in p.counters.items())
                c.create_rectangle(x+4,y+h-24,x+w-4,y+h-4,fill="#102425",outline=TEAL,tags=(tag,))
                c.create_text(x+w//2,y+h-14,text=text,width=w-9,fill=WHITE,font=("Segoe UI",8,"bold"),tags=(tag,))
            if p.commander:
                c.create_oval(x+w-24,y-5,x+w+3,y+22,fill="#88633b",outline=GOLD,tags=(tag,))
                c.create_text(x+w-10,y+8,text=f"+{2*p.casts}",fill=WHITE,font=("Segoe UI",8,"bold"),tags=(tag,))
        pending=sum(1 for p in self.items if not p.token and p.card.get("id") in self.board.art.waiting)
        self.load_label["text"]=f"Immagini in caricamento: {pending}" if pending else ""
    def hit(self,x,y):
        c=self.canvas
        for i in reversed(c.find_overlapping(c.canvasx(x),c.canvasy(y),c.canvasx(x),c.canvasy(y))):
            for tag in c.gettags(i):
                if tag.startswith("p") and tag[1:].isdigit():return int(tag[1:])
        return None
    def insertion_before(self,canvas_x,excluded=()):
        """Choose the insertion point at the mouse; append past the last card."""
        positions,_=lane_layout(self.items,self.height)
        ignored=set(excluded)
        for uid,x,w,_ in positions:
            if uid not in ignored and canvas_x<x+w/2:return uid
        return None
    def press(self,e):
        self.board.hide_hover();uid=self.hit(e.x,e.y);self.press_xy=(e.x_root,e.y_root);self.pressed=uid;self.dragging=False
        if uid is not None:self.board.select_uid(uid,toggle=bool(e.state&0x0005))
        elif not e.state&0x0005:self.board.selected_ids=[];self.board.preview.clear();self.board.draw_lanes();self.board.update_opening()
    def drag(self,e):
        if self.pressed is None or self.press_xy is None:return
        if not self.dragging and abs(e.x_root-self.press_xy[0])+abs(e.y_root-self.press_xy[1])>9:
            self.dragging=True;self.canvas.configure(cursor="fleur");self.board.start_drag(self.pressed)
        if self.dragging:self.board.drag_motion(e.x_root,e.y_root)
    def release(self,e):
        if self.dragging:self.board.drop(e.x_root,e.y_root,self)
        self.dragging=False;self.pressed=None;self.press_xy=None;self.canvas.configure(cursor="")
    def double(self,e):
        uid=self.hit(e.x,e.y)
        if uid is not None:
            self.board.select_uid(uid,force=True);self.board.quick_action(uid)
    def menu(self,e):
        uid=self.hit(e.x,e.y)
        if uid is not None:
            if uid not in self.board.selected_ids:self.board.select_uid(uid,force=True)
            self.board.card_menu(uid,e.x_root,e.y_root)
    def motion(self,e):
        uid=self.hit(e.x,e.y)
        self.board.hover_at(uid,e.x_root,e.y_root)

class Pile(tk.Canvas):
    def __init__(self,parent,board,zone):
        super().__init__(parent,width=105,height=122,bg="#182b39",highlightthickness=1,highlightbackground=EDGE,bd=0)
        self.board=board;self.zone=zone;self.bind("<Button-1>",lambda e:board.browse(zone))
        self.bind("<Button-3>",self.menu)
        self.bind("<Configure>",lambda e:self.render())
    def render(self):
        self.delete("all");w=max(75,self.winfo_width());items=self.board.game.zones[self.zone]
        x=w//2; y=46
        if items:
            for d in (6,3,0):self.create_rectangle(x-30+d,y-37+d,x+30+d,y+37+d,fill="#25394b",outline="#7894a2")
            if self.zone==LIBRARY:
                self.create_rectangle(x-24,y-31,x+24,y+31,outline="#5e8b99",width=2)
                self.create_polygon(x,y-20,x+17,y,x,y+20,x-17,y,fill="#497b85",outline="#a1d9d3")
            else:
                img=self.board.art.get(items[-1],72)
                if img:self.create_image(x,y,image=img)
                else:self.create_text(x,y,text=items[-1].name,width=55,fill=WHITE,font=("Segoe UI",7,"bold"))
        else:self.create_rectangle(x-30,y-37,x+30,y+37,outline="#476374",dash=(4,3))
        self.create_text(x,98,text=f"{self.zone} · {len(items)}",fill=WHITE,font=("Segoe UI",9,"bold"))
    def menu(self,e):
        menu=tk.Menu(self,tearoff=False);menu.add_command(label="Apri zona",command=lambda:self.board.browse(self.zone))
        if self.zone==LIBRARY:
            menu.add_command(label="Pesca",command=lambda:self.board.do(self.board.game.draw))
            menu.add_command(label="Mescola",command=lambda:self.board.do(self.board.game.shuffle));menu.add_command(label="Macina",command=self.board.mill)
        try:menu.tk_popup(e.x_root,e.y_root)
        finally:menu.grab_release()

class VisualTestWindow(TextTestWindow):
    """Visual replacement for the textual rehearsal; retains its model and actions."""
    def __init__(self,app,name,fmt,entries):
        self.selected_ids=[];self.lanes=[];self.piles=[];self.faces={};self.drag_window=None;self.drag_ids=[];self.hover_uid=None;self.hover_timer=None;self.hover_pop=None;self.hover_hide_timer=None;self.browser=None;self.browser_lane=None
        super().__init__(app,name,fmt,entries)
        self.protocol("WM_DELETE_WINDOW",self.close_visual)
        self.bind("<KeyPress>",self.key)
        try:self.state("zoomed")
        except tk.TclError:pass
    def build(self,name,fmt):
        self.art=ArtCache(self,self.app.preview_service,self.art_updated,self.art_progress)
        self.hand_size=tk.IntVar(value=DEFAULT_HAND);self.field_size=tk.IntVar(value=DEFAULT_FIELD)
        header=self.frame(self,10);header.pack(fill="x",padx=8,pady=(8,3))
        top=self.frame(header);top.pack(fill="x")
        ttk.Label(top,text="Tavolo di prova",style="Hero.TLabel").pack(side="left")
        ttk.Label(top,text="  "+name+" · "+fmt,style="Head.TLabel").pack(side="left",padx=10)
        self.btn(top,"Ricomincia",self.restart).pack(side="right")
        self.btn(top,"Registro",self.show_log).pack(side="right",padx=5)
        self.btn(top,"Ricarica immagini",lambda:self.art.retry()).pack(side="right")
        metrics=self.frame(header);metrics.pack(fill="x",pady=(7,0))
        self.turn_label=ttk.Label(metrics,text="",style="Metric.TLabel");self.turn_label.pack(side="left",padx=(0,18))
        self.life_label=ttk.Label(metrics,text="",style="Head.TLabel");self.life_label.pack(side="left")
        self.btn(metrics,"±",lambda:self.life("Tu")).pack(side="left",padx=(5,12))
        self.ghost_label=ttk.Label(metrics,text="",style="Head.TLabel");self.ghost_label.pack(side="left")
        self.btn(metrics,"±",lambda:self.life("Ghost")).pack(side="left",padx=(5,12))
        self.info_label=ttk.Label(metrics,text="",style="Muted.TLabel");self.info_label.pack(side="right")
        self.loading=LoadingBanner(self,"Tavolo pronto");self.loading.pack(fill="x",padx=8,pady=(0,2))
        toolbar=self.frame(self,6);toolbar.pack(fill="x",padx=8,pady=3)
        self.mull_btn=self.btn(toolbar,"Mulligan",self.mulligan);self.mull_btn.pack(side="left",padx=3)
        self.keep_btn=self.btn(toolbar,"Tieni mano",self.keep,True);self.keep_btn.pack(side="left",padx=3)
        self.turn_btn=self.btn(toolbar,"Prossimo turno  ▶",lambda:self.do(self.game.next_turn,self.auto_draw.get()),True);self.turn_btn.pack(side="left",padx=9)
        self.add_buttons(toolbar,[("Pesca · D",lambda:self.do(self.game.draw)),("Pesca N",self.draw_n),("Fase →",lambda:self.do(self.game.next_phase)),("STAP tutti",lambda:self.do(self.game.untap_all)),("+ Pedina",self.token)])
        self.btn(toolbar,"Opzioni",self.options).pack(side="right")
        if not HD_AVAILABLE:ttk.Label(toolbar,text="Pillow non installato · qualità base",style="Muted.TLabel").pack(side="right",padx=6)
        main=ttk.Panedwindow(self,orient="horizontal");main.pack(fill="both",expand=True,padx=8,pady=3)
        left=self.frame(main,8);right=self.frame(main,8);main.add(left,weight=4);main.add(right,weight=1)
        # Vertically scroll the table instead of clipping the enlarged cards.
        # Keep the hand always visible at the bottom, even at high zoom.
        self.hand_lane=CardLane(left,self,"Mano",HAND,HANDMAT,self.hand_size.get());self.hand_lane.pack(side="bottom",fill="x",pady=(5,0))
        field_frame=self.frame(left);field_frame.pack(side="top",fill="both",expand=True)
        field_nav=self.frame(field_frame);field_nav.pack(fill="x",pady=(0,4))
        ttk.Label(field_nav,text="Campo",style="Muted.TLabel").pack(side="left",padx=(4,8))
        self.field_drop_buttons={}
        for lane_id,short in ((CREATURE_LANE,"Creature"),(SUPPORT_LANE,"Non creatura"),(LAND_LANE,"Terre")):
            button=self.btn(field_nav,short,lambda name=lane_id:self.scroll_to_lane(name));button.pack(side="left",padx=2)
            self.field_drop_buttons[lane_id]=button
        self.mat_view=tk.Canvas(field_frame,bg="#192230",highlightthickness=0,bd=0)
        self.mat_scroll=ttk.Scrollbar(field_frame,orient="vertical",command=self.mat_view.yview);self.mat_scroll.pack(side="right",fill="y")
        self.mat_view.configure(yscrollcommand=self.mat_scroll.set);self.mat_view.pack(side="left",fill="both",expand=True)
        lanes_frame=self.frame(self.mat_view)
        self.mat_window=self.mat_view.create_window(0,0,anchor="nw",window=lanes_frame)
        self.mat_view.bind("<Configure>",lambda e:self.mat_view.itemconfigure(self.mat_window,width=e.width))
        lanes_frame.bind("<Configure>",lambda e:self.mat_view.configure(scrollregion=self.mat_view.bbox("all")))
        self.mat_view.bind("<MouseWheel>",lambda e:self.mat_view.yview_scroll(-1 if e.delta>0 else 1,"units"))
        self.permanents=CardLane(lanes_frame,self,"Campo · Creature",FIELD,MAT,self.field_size.get(),CREATURE_LANE);self.permanents.pack(fill="x",pady=(0,5))
        self.support=CardLane(lanes_frame,self,"Permanenti non creatura",FIELD,SUPPORTMAT,self.field_size.get(),SUPPORT_LANE);self.support.pack(fill="x",pady=(0,5))
        self.lands=CardLane(lanes_frame,self,"Terre",FIELD,LANDMAT,self.field_size.get(),LAND_LANE);self.lands.pack(fill="x",pady=(0,5))
        self.field_lanes=(self.permanents,self.support,self.lands)
        self.lanes=[*self.field_lanes,self.hand_lane]
        sides=ttk.Frame(right);sides.pack(fill="x")
        for z in (LIBRARY,GRAVE,EXILE):
            p=Pile(sides,self,z);p.pack(side="left",fill="both",expand=True,padx=2);self.piles.append(p)
        self.command_lane=CardLane(right,self,"Zona di comando",COMMAND,"#243644",140);self.command_lane.pack(fill="x",pady=6);self.lanes.append(self.command_lane)
        self.preview=PreviewPanel(right,self.app.preview_service,self.icons);self.preview.pack(fill="both",expand=True,pady=(3,0))
        action=self.frame(self,6);action.pack(fill="x",padx=8,pady=3)
        self.add_buttons(action,[("Gioca",self.play),("TAP / STAP · T",self.tap),("Segnalini",self.counter),("Attacca Ghost",self.attack)])
        ttk.Combobox(action,textvariable=self.dest,values=(HAND,FIELD,*FIELD_DESTS,GRAVE,EXILE,COMMAND,"Cima biblioteca","Fondo biblioteca"),state="readonly",width=21).pack(side="left",padx=4)
        self.btn(action,"Sposta",self.move).pack(side="left")
        self.btn(action,"Altra faccia",self.flip_selected).pack(side="left",padx=4)
        self.opening=ttk.Label(action,text="",style="Muted.TLabel");self.opening.pack(side="right")
        mana=self.frame(self,5);mana.pack(fill="x",padx=8,pady=(0,6))
        ttk.Label(mana,text="Mana",style="Head.TLabel").pack(side="left",padx=(0,5))
        self.mana_labels={}
        for c in "WUBRGC":
            fr=self.frame(mana);fr.pack(side="left",padx=3)
            self.btn(fr,"−",lambda color=c:self.mana(color,-1)).pack(side="left")
            label=ttk.Label(fr,text="0",image=self.icons.icon(c),compound="left");label.pack(side="left",padx=2);self.mana_labels[c]=label
            self.btn(fr,"+",lambda color=c:self.mana(color,1)).pack(side="left")
        ttk.Label(mana,text="Trascina le carte · doppio clic gioca/TAP · destro per azioni",style="Muted.TLabel").pack(side="right",padx=8)
    def options(self):
        win=tk.Toplevel(self);win.title("Opzioni tavolo");win.transient(self);f=self.frame(win,15);f.pack(fill="both",expand=True)
        check=ttk.Checkbutton(f,text="Primo mulligan gratuito",variable=self.free_mulligan);check.pack(anchor="w")
        if self.game.turn or self.game.mulligans:check.state(["disabled"])
        check=ttk.Checkbutton(f,text="Pesca anche al turno 1",variable=self.draw_first);check.pack(anchor="w",pady=5)
        if self.game.turn:check.state(["disabled"])
        ttk.Checkbutton(f,text="Pesca automatica ai nuovi turni",variable=self.auto_draw).pack(anchor="w")
        for label,var in (("Dimensione mano",self.hand_size),("Dimensione campo",self.field_size)):
            ttk.Label(f,text=label).pack(anchor="w",pady=(9,2));ttk.Spinbox(f,from_=MIN_ZOOM,to=MAX_ZOOM,increment=10,textvariable=var,width=7).pack(anchor="w")
        def apply():
            try:
                for v in (self.hand_size,self.field_size):
                    if not MIN_ZOOM<=v.get()<=MAX_ZOOM:raise ValueError
            except (ValueError,tk.TclError):messagebox.showinfo("Dimensioni","Valori da 100 a 340 pixel.",parent=win);return
            win.destroy();self.art.photos.clear();self.render()
        self.btn(f,"Applica",apply,True).pack(fill="x",pady=10)
    def adjust_zoom(self,zone,delta):
        var=self.hand_size if zone==HAND else self.field_size
        try:value=var.get()
        except tk.TclError:value=DEFAULT_HAND if zone==HAND else DEFAULT_FIELD
        var.set(max(MIN_ZOOM,min(MAX_ZOOM,value+delta)))
        self.hide_hover();self.art.photos.clear();self.render()
    def choose(self):return list(self.selected_ids)
    def select_uid(self,uid,toggle=False,force=False):
        if toggle:
            if uid in self.selected_ids:self.selected_ids.remove(uid)
            else:
                z,_=self.game.locate(uid)
                self.selected_ids=[i for i in self.selected_ids if self.game.locate(i)[0]==z]+[uid]
        elif force or uid not in self.selected_ids:self.selected_ids=[uid]
        self.show_selected();self.draw_lanes();self.update_opening()
    def show_selected(self):
        if not self.selected_ids:self.preview.clear();return
        try:z,p=self.game.locate(self.selected_ids[-1])
        except ValueError:return
        info=f"{z}"+(f" · {p.field_lane or default_field_lane(p.card)}" if z==FIELD else "")+(" · TAP" if p.tapped else "")
        if p.commander:info+=f" · tassa +{2*p.casts} · danni comandante {self.game.commander_damage.get(p.uid,0)}"
        self.preview.show(self.piece_card(p),info)
    def draw_lanes(self):
        for lane in self.lanes:lane.draw()
        if self.browser_lane and self.browser_lane.winfo_exists():self.browser_lane.draw()
    def art_progress(self):
        if not hasattr(self,"loading"):return
        n=len(self.art.waiting);failed=sum(1 for paths in self.art.paths.values() if not any(paths))
        if n:self.loading.show(f"Caricamento immagini delle carte… {n} in attesa")
        else:self.loading.finish(f"Immagini disponibili · {failed} non disponibili (Ricarica immagini)" if failed else "Tavolo pronto")
        if getattr(self,"browser_loading",None) and self.browser_loading.winfo_exists():
            items=self.browser_lane.items if self.browser_lane else []
            count=sum(1 for p in items if p.card.get("id") in self.art.waiting)
            if count:self.browser_loading.show(f"Caricamento immagini della zona… {count} in attesa")
            else:self.browser_loading.finish("Zona pronta")
    def art_updated(self):
        if not self.drag_window:
            self.draw_lanes()
            for p in self.piles:p.render()
    def render(self):
        g=self.game
        available={p.uid for items in g.zones.values() for p in items};self.selected_ids=[i for i in self.selected_ids if i in available]
        self.turn_label["text"]=f"TURNO {g.turn} · {g.phase}" if g.turn else "MANO INIZIALE"
        self.life_label["text"]=f"Tu  {g.player_life} PV";self.ghost_label["text"]=f"Ghost  {g.ghost_life} PV"+(" · sconfitto" if g.ghost_life<=0 or (g.fmt=="Commander" and any(n>=21 for n in g.commander_damage.values())) else "")
        self.info_label["text"]=f"Grimorio {len(g.zones[LIBRARY])} · Terre giocate {g.land_plays} · Mano {len(g.zones[HAND])}"
        try:hs=max(MIN_ZOOM,min(MAX_ZOOM,self.hand_size.get()));fs=max(MIN_ZOOM,min(MAX_ZOOM,self.field_size.get()))
        except tk.TclError:hs,fs=DEFAULT_HAND,DEFAULT_FIELD
        for lane,items,height in [(lane,g.field_cards(lane.field_lane),fs) for lane in self.field_lanes]+[(self.hand_lane,g.zones[HAND],hs),(self.command_lane,g.zones[COMMAND],140)]:
            lane.canvas.configure(height=height+14 if items or lane.zone!=FIELD else 76);lane.set(items,height)
        for pile in self.piles:pile.render()
        for c,label in self.mana_labels.items():label["text"]=str(g.mana[c])
        self.mull_btn.state(["disabled"] if g.turn else ["!disabled"]);self.keep_btn.state(["disabled"] if g.turn else ["!disabled"])
        self.turn_btn.state(["!disabled"] if g.turn else ["disabled"])
        self.update_opening()
        if self.browser and self.browser.winfo_exists():self.refresh_browser()
        if self.selected_ids:self.show_selected()
        else:self.preview.clear()
    def update_opening(self):
        g=self.game
        self.opening["text"]=(f"Seleziona {g.bottom_due} carte in mano (Ctrl)" if g.bottom_due else f"Mulligan {g.mulligans}") if not g.turn else f"Selezionate: {len(self.selected_ids)}"
    def keep(self):
        ids=[i for i in self.selected_ids if self.game.locate(i)[0]==HAND] if self.game.bottom_due else []
        self.do(self.game.keep,ids,self.draw_first.get())
        if self.game.turn:self.selected_ids=[];self.preview.clear();self.render()
    def mulligan(self):
        self.selected_ids=[];self.preview.clear();super().mulligan()
    def quick_action(self,uid):
        z,p=self.game.locate(uid)
        if z in (HAND,COMMAND):self.do(self.game.play,uid)
        elif z==FIELD:self.do(self.game.toggle_tap,uid)
    def flip_selected(self):
        try:ids=self.selected()
        except ValueError as e:return messagebox.showinfo("Tavolo",str(e),parent=self)
        for i in ids:
            _,p=self.game.locate(i);paths=self.art.paths.get(p.card.get("id"),[])
            if len(paths)>1:self.faces[i]=(self.faces.get(i,0)+1)%len(paths)
        self.draw_lanes()
    def move_selected(self,target,bottom=False,play=False,field_lane=None,before_uid=None):
        def run():
            ids=self.selected()
            if target==COMMAND and any(not self.game.locate(i)[1].commander for i in ids):raise ValueError("Solo i comandanti possono tornare nella zona di comando.")
            for i in ids:
                z,p=self.game.locate(i)
                if z==FIELD and target==FIELD:continue
                if play and target==FIELD and z in (HAND,COMMAND):self.game.play(i,field_lane)
                else:self.game.move(i,target,bottom,field_lane=field_lane)
            if target==FIELD and field_lane:self.game.place_field(ids,field_lane,before_uid)
        self.do(run)
    def move(self):
        target=self.dest.get()
        if target in FIELD_DESTS:self.move_selected(FIELD,field_lane=FIELD_DESTS[target])
        else:self.move_selected(LIBRARY if target in ("Cima biblioteca","Fondo biblioteca") else target,target=="Fondo biblioteca")
    def scroll_to_lane(self,name):
        lane=next((item for item in self.field_lanes if item.field_lane==name),None)
        if not lane:return
        self.hide_hover();self.update_idletasks()
        bbox=self.mat_view.bbox("all")
        if bbox and bbox[3]>bbox[1]:self.mat_view.yview_moveto(lane.winfo_y()/(bbox[3]-bbox[1]))
    def start_drag(self,uid):
        self.hide_hover()
        if uid not in self.selected_ids:self.select_uid(uid,force=True)
        self.drag_ids=list(self.selected_ids)
        win=tk.Toplevel(self);win.overrideredirect(True)
        try:win.attributes("-topmost",True);win.attributes("-alpha",0.86)
        except tk.TclError:pass
        self.drag_window=win;_,p=self.game.locate(uid)
        img=self.art.get(p,105,self.faces.get(uid,0))
        label=tk.Label(win,bg="#253d49",fg=WHITE,text=p.name if len(self.drag_ids)==1 else f"{len(self.drag_ids)} carte",image=img or "",compound="top",padx=6,pady=5);label.pack()
    def clear_drop_marks(self):
        for lane in self.field_lanes:
            lane.canvas.delete("drop_preview")
            lane.canvas.configure(highlightbackground=EDGE)
    def drag_motion(self,x,y):
        if self.drag_window:
            self.drag_window.geometry(f"+{x+15}+{y+14}")
            self.clear_drop_marks()
            # Scroll the field while dragging near its upper/lower border.
            v=self.mat_view;top=v.winfo_rooty();bottom=top+v.winfo_height()
            if v.winfo_rootx()<=x<v.winfo_rootx()+v.winfo_width() and top<=y<bottom:
                if y-top<22:v.yview_scroll(-1,"units")
                elif bottom-y<22:v.yview_scroll(1,"units")
                for lane in self.field_lanes:
                    c=lane.canvas
                    if c.winfo_rootx()<=x<c.winfo_rootx()+c.winfo_width() and c.winfo_rooty()<=y<c.winfo_rooty()+c.winfo_height():
                        before=lane.insertion_before(c.canvasx(x-c.winfo_rootx()),self.drag_ids)
                        positions,_=lane_layout(lane.items,lane.height)
                        mark=next((px-6 for uid,px,w,h in positions if uid==before),None)
                        if mark is None:
                            mark=max((px+w+6 for uid,px,w,h in positions if uid not in self.drag_ids),default=6)
                        # Keep the insertion marker inside the visible part of the row.
                        mark=max(c.canvasx(2),min(c.canvasx(c.winfo_width()-3),mark))
                        c.create_line(mark,5,mark,c.winfo_height()-5,fill=TEAL,width=3,tags=("drop_preview",))
                        c.configure(highlightbackground=TEAL)
                        break
    def drop(self,x,y,source):
        self.clear_drop_marks()
        if self.drag_window:self.drag_window.destroy();self.drag_window=None
        target=None;target_lane=None
        for lane in self.lanes:
            c=lane.canvas
            if lane in self.field_lanes:
                view=self.mat_view
                if not (view.winfo_rootx()<=x<view.winfo_rootx()+view.winfo_width() and view.winfo_rooty()<=y<view.winfo_rooty()+view.winfo_height()):continue
            if c.winfo_rootx()<=x<c.winfo_rootx()+c.winfo_width() and c.winfo_rooty()<=y<c.winfo_rooty()+c.winfo_height():target=lane.zone;target_lane=lane;break
        if target is None:
            for name,button in self.field_drop_buttons.items():
                if button.winfo_rootx()<=x<button.winfo_rootx()+button.winfo_width() and button.winfo_rooty()<=y<button.winfo_rooty()+button.winfo_height():
                    target=FIELD;target_lane=next(l for l in self.field_lanes if l.field_lane==name);break
        if target is None:
            for p in self.piles:
                if p.winfo_rootx()<=x<p.winfo_rootx()+p.winfo_width() and p.winfo_rooty()<=y<p.winfo_rooty()+p.winfo_height():target=p.zone;break
        if target:
            try:
                if target_lane and target_lane.field_lane:
                    c=target_lane.canvas
                    before=target_lane.insertion_before(c.canvasx(x-c.winfo_rootx()),self.drag_ids) if c.winfo_rooty()<=y<c.winfo_rooty()+c.winfo_height() else None
                    self.selected_ids=list(self.drag_ids)
                    self.move_selected(FIELD,play=True,field_lane=target_lane.field_lane,before_uid=before)
                    self.drag_ids=[];self.scroll_to_lane(target_lane.field_lane)
                    return
                if target_lane and source is target_lane and len(self.drag_ids)==1 and self.game.turn:
                    c=target_lane.canvas;other=target_lane.hit(x-c.winfo_rootx(),y-c.winfo_rooty());uid=self.drag_ids[0]
                    if other and other!=uid:
                        z,p=self.game.locate(uid);items=self.game.zones[z];items.remove(p);pos=next(j for j,k in enumerate(items) if k.uid==other);items.insert(pos,p)
                        self.render();return
                self.selected_ids=self.drag_ids;self.move_selected(target,play=True)
            except ValueError as e:messagebox.showinfo("Tavolo",str(e),parent=self)
        self.drag_ids=[]
    def card_menu(self,uid,x,y):
        self.hide_hover();z,p=self.game.locate(uid);menu=tk.Menu(self,tearoff=False)
        menu.add_command(label=p.name,state="disabled")
        menu.add_command(label="Visualizza carta e ruling",command=self.show_selected)
        if z in (HAND,COMMAND):menu.add_command(label="Gioca / risolvi",command=self.play)
        if z==FIELD:
            menu.add_command(label="TAP / STAP",command=self.tap);menu.add_command(label="Segnalini",command=self.counter);menu.add_command(label="Attacca Ghost",command=self.attack)
        menu.add_command(label="Altra faccia",command=self.flip_selected)
        sub=tk.Menu(menu,tearoff=False)
        for label,target,bottom in ((HAND,HAND,False),(FIELD,FIELD,False),(GRAVE,GRAVE,False),(EXILE,EXILE,False),(COMMAND,COMMAND,False),("Cima grimorio",LIBRARY,False),("Fondo grimorio",LIBRARY,True)):
            sub.add_command(label=label,command=lambda t=target,b=bottom:self.move_selected(t,b))
        for label,name in FIELD_DESTS.items():sub.add_command(label=label,command=lambda lane=name:self.move_selected(FIELD,field_lane=lane))
        menu.add_cascade(label="Sposta in…",menu=sub)
        try:menu.tk_popup(x,y)
        finally:menu.grab_release()
    def hover_at(self,uid,x,y):
        if self.drag_window:return
        if uid==self.hover_uid:return
        self.hide_hover();self.hover_uid=uid
        if uid is not None:self.hover_timer=self.after(520,lambda:self.show_hover(uid,x,y))
    def show_hover(self,uid,x,y):
        self.hover_timer=None
        if uid!=self.hover_uid:return
        try:z,p=self.game.locate(uid)
        except ValueError:return
        win=tk.Toplevel(self);win.withdraw();win.overrideredirect(True)
        try:win.attributes("-topmost",True)
        except tk.TclError:pass
        self.hover_pop=win;panel=PreviewPanel(win,self.app.preview_service,self.icons,large=True);panel.pack(fill="both",expand=True)
        w,h=720,407;left=x+35 if x+35+w<self.winfo_screenwidth() else max(0,x-w-35)
        top=max(0,min(y-30,self.winfo_screenheight()-h-45))
        win.geometry(f"{w}x{h}+{left}+{top}");win.deiconify();panel.show(self.piece_card(p))
        win.bind("<Leave>",lambda e:self.hover_leave())
    def hover_leave(self):
        if self.hover_hide_timer:self.after_cancel(self.hover_hide_timer)
        self.hover_hide_timer=self.after(250,self.check_hover)
    def check_hover(self):
        self.hover_hide_timer=None
        if self.hover_pop:
            try:
                x,y=self.hover_pop.winfo_pointerxy();w=self.hover_pop.winfo_containing(x,y)
                if w and w.winfo_toplevel()==self.hover_pop:return
            except tk.TclError:pass
        self.hide_hover()
    def hide_hover(self):
        if self.hover_timer:self.after_cancel(self.hover_timer);self.hover_timer=None
        if self.hover_hide_timer:self.after_cancel(self.hover_hide_timer);self.hover_hide_timer=None
        if self.hover_pop:self.hover_pop.destroy();self.hover_pop=None
        self.hover_uid=None
    def browse(self,zone):
        if not self.game.turn:return self.do(self.game.require_started)
        self.hide_hover()
        if self.browser and self.browser.winfo_exists():self.browser.destroy()
        win=tk.Toplevel(self);win.title(zone+" · consulta carte");win.geometry("1150x430");self.browser=win;self.browser_zone=zone;self.browser_page=0
        f=self.frame(win,12);f.pack(fill="both",expand=True)
        row=self.frame(f);row.pack(fill="x")
        self.browser_search=tk.StringVar()
        ttk.Label(row,text="Cerca").pack(side="left");ttk.Entry(row,textvariable=self.browser_search).pack(side="left",fill="x",expand=True,padx=8)
        self.browser_label=ttk.Label(row,text="");self.browser_label.pack(side="left",padx=5)
        self.btn(row,"←",lambda:self.page_browser(-1)).pack(side="left");self.btn(row,"→",lambda:self.page_browser(1)).pack(side="left")
        self.browser_search.trace_add("write",lambda *_:self.search_browser())
        self.browser_loading=LoadingBanner(f,"Zona pronta");self.browser_loading.pack(fill="x")
        self.browser_lane=CardLane(f,self,zone,zone,HANDMAT,235);self.browser_lane.pack(fill="both",expand=True,pady=8)
        buttons=self.frame(f);buttons.pack(fill="x")
        self.add_buttons(buttons,[("In mano",lambda:self.move_selected(HAND)),("Sul campo",lambda:self.move_selected(FIELD)),("Non creatura",lambda:self.move_selected(FIELD,field_lane=SUPPORT_LANE)),("Cimitero",lambda:self.move_selected(GRAVE)),("Esilio",lambda:self.move_selected(EXILE)),("In cima",lambda:self.move_selected(LIBRARY)),("In fondo",lambda:self.move_selected(LIBRARY,True)),("Mescola",lambda:self.do(self.game.shuffle))])
        self.refresh_browser()
    def search_browser(self):self.browser_page=0;self.refresh_browser()
    def page_browser(self,delta):self.browser_page+=delta;self.refresh_browser()
    def refresh_browser(self):
        if not self.browser or not self.browser.winfo_exists():return
        query=self.browser_search.get().casefold();items=[p for p in self.game.zones[self.browser_zone] if query in p.name.casefold()]
        max_page=max(0,(len(items)-1)//12);self.browser_page=max(0,min(self.browser_page,max_page))
        self.browser_label["text"]=f"{self.browser_page+1}/{max_page+1} · {len(items)} carte"
        self.browser_lane.set(items[self.browser_page*12:(self.browser_page+1)*12]);self.art_progress()
    def show_log(self):
        win=tk.Toplevel(self);win.title("Registro del test");win.geometry("650x450");f=self.frame(win,10);f.pack(fill="both",expand=True)
        t=self.text(f,20);self.set_text(t,"\n".join(self.game.log),True)
        self.btn(f,"Aggiorna",lambda:self.set_text(t,"\n".join(self.game.log),True)).pack(fill="x",pady=5)
    def key(self,e):
        if isinstance(e.widget,(tk.Entry,ttk.Entry,ttk.Combobox,tk.Text,ttk.Spinbox)):return
        actions={"d":lambda:self.do(self.game.draw),"n":lambda:self.do(self.game.next_turn,self.auto_draw.get()),"t":self.tap,"g":lambda:self.move_selected(GRAVE),"x":lambda:self.move_selected(EXILE),"h":lambda:self.move_selected(HAND),"s":lambda:self.do(self.game.shuffle),"space":self.play,"f":self.flip_selected,"m":self.mulligan,"k":self.keep,"u":lambda:self.do(self.game.untap_all),"a":self.attack,"p":self.token,"c":self.counter}
        action=actions.get(e.keysym.lower())
        if action:action();return "break"
    def restart(self):
        if messagebox.askyesno("Test mazzo","Ricominciare da una nuova mano iniziale?",parent=self):
            self.game.reset();self.selected_ids=[];self.faces={};self.preview.clear();self.hide_hover()
            if self.browser and self.browser.winfo_exists():self.browser.destroy()
            self.render()
    def close_visual(self):
        self.hide_hover();self.art.close()
        if self.drag_window:self.drag_window.destroy()
        self.destroy()
