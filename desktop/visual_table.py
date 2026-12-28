"""Original visual tabletop for manual deck practice."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from shared.image_render import render_photo, rotate_clockwise, HD_AVAILABLE
from shared.card_preview import PreviewPanel
from practice.tokens import token_specs, token_label, fetch_related, may_have_related
from practice.metadata import resolve_token_art,apply_token_art,hydrate_loyalty,loyalty_missing
from desktop.loading_ui import LoadingBanner
from practice.options import load_display, save_options, DEFAULT_AUTOMATION, DEFAULT_DISPLAY, load_field_width, save_field_width
from practice.rehearsal import LIBRARY,HAND,FIELD,GRAVE,EXILE,COMMAND, FIELD_LANES, CREATURE_LANE, SUPPORT_LANE, LAND_LANE, default_field_lane
from practice.grid import GRID_COLS, GRID_ROWS, position, snap, TURN_COLORS, attachment_kind
from practice.match import PracticeMatch, MAX_GHOSTS, PUBLIC_ZONES
from desktop.practice_window import TestWindow as TextTestWindow

DEFAULT_CARD=205; DEFAULT_FIELD=DEFAULT_HAND=DEFAULT_CARD; MIN_ZOOM=100; MAX_ZOOM=340
MAT="#142f36"; SUPPORTMAT="#293443"; LANDMAT="#1a393b"; HANDMAT="#182636"; EDGE="#345761"; TEAL="#70dfc4"; WHITE="#eef5fc"; DIM="#94afb8"; GOLD="#fac77a"
def is_land(p):return default_field_lane(p.card)==LAND_LANE
FIELD_DESTS={f"Campo · {name}":name for name in FIELD_LANES}
def card_bounds(height,tapped=False):
    width=round(height*0.716)
    return (height,width) if tapped else (width,height)
def fit_card_height(width,height,row_overhead=58):
    """Three board rows fit inside the viewport, with one common card height.
    Extra-large manual zoom remains available; tiny windows can scroll.
    """
    vertical=(max(0,height)-3*row_overhead-12)//3
    # Reserve room for two field lanes and the three adjacent zone stacks.
    horizontal=int((max(0,width)-90)/(5*0.716))
    return max(MIN_ZOOM,min(DEFAULT_CARD,vertical,horizontal))

COUNTER_ROW=24
def counter_overhead(items):return max((len(p.counters) for p in items),default=0)*COUNTER_ROW+ (6 if any(p.counters for p in items) else 0)
def lane_layout(items,height,gap=10,with_counters=False):
    """Stable row slots sized to each rendered orientation."""
    x=12;positions=[]
    for p in items:
        w,h=card_bounds(height,p.tapped)
        slot=max(w,132) if with_counters and p.counters else w
        positions.append((p.uid,x+(slot-w)//2,w,h));x+=slot+gap
    return positions,max(1,x+2)

class ArtCache:
    def __init__(self,owner,service,changed,progress=lambda:None):
        self.owner=owner;self.service=service;self.changed=changed;self.progress=progress;self.waiting={};self.paths={};self.photos={};self.timer=owner.after(100,self.poll)
    def get(self,p,height,face=0):
        key=p.card.get("id")
        if not key or (p.token and not p.card.get("images")):return None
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
        super().__init__(parent,padding=(0,0));self.board=board;self.zone=zone;self.field_lane=field_lane;self.background=background;self.height=height;self.items=[];self.counter_buttons={}
        header=ttk.Frame(self);header.pack(fill="x",pady=(0,2))
        self.title=ttk.Label(header,text=title,style="Head.TLabel");self.title.pack(side="left",padx=6)
        self.count=ttk.Label(header,text="0",style="Muted.TLabel");self.count.pack(side="left",padx=5)
        self.load_label=ttk.Label(header,text="",style="LoadActive.TLabel");self.load_label.pack(side="left",padx=6)
        self.canvas=tk.Canvas(self,bg=background,highlightthickness=1,highlightbackground=EDGE,highlightcolor=TEAL,width=150,height=height+14,bd=0)
        self.canvas.pack(fill="both",expand=True)
        scroll=ttk.Scrollbar(self,orient="horizontal",command=self.canvas.xview);scroll.pack(fill="x")
        self.canvas.configure(xscrollcommand=scroll.set)
        self.canvas.bind("<Configure>",lambda e:self.draw())
        self.canvas.bind("<ButtonPress-1>",self.press)
        self.canvas.bind("<B1-Motion>",self.drag)
        self.canvas.bind("<ButtonRelease-1>",self.release)
        self.canvas.bind("<Double-Button-1>",self.double)
        self.canvas.bind("<Button-3>",self.menu)
        self.canvas.bind("<MouseWheel>",self.wheel)
        self.canvas.bind("<Button-4>",lambda e:self.canvas.xview_scroll(-2,"units"))
        self.canvas.bind("<Button-5>",lambda e:self.canvas.xview_scroll(2,"units"))
        self.press_xy=None;self.pressed=None;self.dragging=False;self.hold_uid=None;self.hold_started=0
    def wheel(self,e):
        delta=-1 if e.delta>0 else 1
        self.board.hide_hover()
        if e.state&0x0004:
            if self.zone==FIELD:self.board.adjust_field_width(-delta*10)
            else:self.board.adjust_zoom(-delta*20)
        elif e.state&0x0001 or self is self.board.browser_lane or self.board.mat_view.yview()==(0.0,1.0):self.canvas.xview_scroll(delta*2,"units")
        else:self.board.mat_view.yview_scroll(delta*2,"units")
        return "break"
    def set(self,items,height=None):
        self.items=list(items)
        if height is not None:self.height=height
        self.canvas.configure(height=self.height+14+(counter_overhead(self.items) if self.zone==FIELD else 0))
        self.count["text"]=str(len(items));self.draw()
    def draw(self):
        c=self.canvas
        if not c.winfo_exists():return
        c.delete("all");self.counter_buttons={}
        positions,total=lane_layout(self.items,self.height,with_counters=self.zone==FIELD)
        extra=counter_overhead(self.items) if self.zone==FIELD else 0
        ch=max(c.winfo_height(),self.height+12+extra);cw=max(c.winfo_width(),10)
        c.configure(scrollregion=(0,0,max(total,cw),ch))
        if not self.items:
            self.load_label["text"]=""
            c.create_text(18,max(25,c.winfo_height()//2),text="Trascina qui le carte" if self.zone in (FIELD,HAND) else "Nessuna carta",anchor="w",fill=DIM,font=("Segoe UI",11))
            return
        for p,(uid,x,w,h) in zip(self.items,positions):
            y=(ch-extra-h)//2;tag=f"p{uid}";selected=uid in self.board.selected_ids
            c.create_rectangle(x-3,y-3,x+w+3,y+h+3,fill="#0b1821",outline=TEAL if selected else EDGE,width=3 if selected else 1,tags=(tag,"sel" if selected else "card"))
            art=self.board.art.get(p,self.height,self.board.faces.get(uid,0))
            if art:
                c.create_image(x+w//2,y+h//2,image=art,tags=(tag,))
            else:
                tone="#24484b" if p.token else "#283b50"
                c.create_rectangle(x+2,y+2,x+w-2,y+h-2,fill=tone,outline="#72949f",tags=(tag,))
                c.create_text(x+w//2,y+9,text=p.name,anchor="n",width=w-12,fill=WHITE,font=("Segoe UI",9,"bold"),tags=(tag,))
                mana=self.board.icons.strip("".join("{"+c+"}" for c in p.card.get("colors","")) if p.token else p.card.get("mana",""))
                if mana and mana.width()<=w-8:c.create_image(x+w//2,y+h//2,image=mana,tags=(tag,))
                if not p.token or p.card.get("images") or p.card.get("art_status"):
                    state="Caricamento…" if p.card.get("id") in self.board.art.waiting or p.card.get("art_status")=="loading" else "Immagine non disponibile"
                    c.create_text(x+w//2,y+h*0.72,text=state,width=max(20,w-12),fill=GOLD,font=("Segoe UI",8),tags=(tag,))
                c.create_text(x+w//2,y+h-8,text=p.card.get("pt") or ("PEDINA" if p.token else p.card.get("type","").split(" — ")[0][:22]),width=w-8,anchor="s",fill=DIM,font=("Segoe UI",8),tags=(tag,))
            if p.tapped:
                c.create_rectangle(x+3,y+3,x+43,y+23,fill="#704c23",outline="",tags=(tag,))
                c.create_text(x+23,y+13,text="TAP",fill=GOLD,font=("Segoe UI",8,"bold"),tags=(tag,))
            if p.counters and self.zone==FIELD:
                rw=max(w,132);left=x+(w-rw)//2
                for index,(label,value) in enumerate(p.counters.items()):
                    top=y+h+5+index*COUNTER_ROW;bottom=top+COUNTER_ROW-3
                    c.create_rectangle(left,top,left+rw,bottom,fill="#102425",outline=EDGE,tags=(tag,))
                    c.create_text(left+rw//2,(top+bottom)//2,text=f"{label} {value}",width=rw-48,fill=WHITE,font=("Segoe UI",8,"bold"),tags=(tag,))
                    for dx,sign,delta in ((0,"−",-1),(rw-23,"+",1)):
                        bx=left+dx;control=f"counter:{uid}:{index}:{delta}"
                        self.counter_buttons[control]=(uid,label,delta)
                        c.create_rectangle(bx,top,bx+23,bottom,fill="#30545a",outline=TEAL,tags=(tag,control))
                        c.create_text(bx+11,(top+bottom)//2,text=sign,fill=WHITE,font=("Segoe UI",11,"bold"),tags=(tag,control))
            if p.commander:
                c.create_oval(x+w-24,y-5,x+w+3,y+22,fill="#88633b",outline=GOLD,tags=(tag,))
                c.create_text(x+w-10,y+8,text=f"+{2*p.casts}",fill=WHITE,font=("Segoe UI",8,"bold"),tags=(tag,))
        pending=sum(1 for p in self.items if p.card.get("id") in self.board.art.waiting)
        self.load_label["text"]=f"Immagini in caricamento: {pending}" if pending else ""
    def hit(self,x,y):
        c=self.canvas
        for i in reversed(c.find_overlapping(c.canvasx(x),c.canvasy(y),c.canvasx(x),c.canvasy(y))):
            for tag in c.gettags(i):
                if tag.startswith("p") and tag[1:].isdigit():return int(tag[1:])
        return None
    def insertion_before(self,canvas_x,excluded=()):
        """Choose the insertion point at the mouse; append past the last card."""
        positions,_=lane_layout(self.items,self.height,with_counters=getattr(self,"zone",FIELD)==FIELD)
        ignored=set(excluded)
        for uid,x,w,_ in positions:
            if uid not in ignored and canvas_x<x+w/2:return uid
        return None
    def counter_hit(self,x,y):
        c=self.canvas;cx=c.canvasx(x);cy=c.canvasy(y)
        for i in reversed(c.find_overlapping(cx-1,cy-1,cx+1,cy+1)):
            for tag in c.gettags(i):
                if tag in self.counter_buttons:return self.counter_buttons[tag]
        return None
    def start_hold(self,uid):
        import time
        self.hold_uid=uid;self.hold_started=time.monotonic()
    def finish_hold(self):
        import time
        uid=self.hold_uid;self.hold_uid=None
        if uid is None or self.dragging or time.monotonic()-self.hold_started<.5:return False
        try:
            owner,_,_,_=self.board.game.public_location(uid)
            if owner==self.board.game.active_index:self.board.open_ruling(uid)
            else:self.board.public_ruling(uid)
        except ValueError:pass
        return True
    def press(self,e):
        self.hold_uid=None
        self.board.drag_anchor=(0,0)
        control=self.counter_hit(e.x,e.y)
        if control:
            self.board.hide_hover();self.pressed=None;self.press_xy=None;self.dragging=False
            self.board.do(self.board.game.counter,*control);return "break"
        self.board.hide_hover();uid=self.hit(e.x,e.y);self.press_xy=(e.x_root,e.y_root);self.pressed=uid;self.dragging=False
        if uid is not None:self.start_hold(uid);self.board.select_uid(uid,toggle=bool(e.state&0x0004) or (self.zone==HAND and self.board.ctrl_persistent.get()))
        elif not e.state&0x0004:self.board.selected_ids=[];self.board.draw_lanes();self.board.update_opening()
    def drag(self,e):
        if self.press_xy and abs(e.x_root-self.press_xy[0])+abs(e.y_root-self.press_xy[1])>9:self.hold_uid=None
        if self.pressed is None or self.press_xy is None:return
        if not self.dragging and abs(e.x_root-self.press_xy[0])+abs(e.y_root-self.press_xy[1])>9:
            self.dragging=True;self.canvas.configure(cursor="fleur");self.board.start_drag(self.pressed)
        if self.dragging:self.board.drag_motion(e.x_root,e.y_root)
    def release(self,e):
        if self.finish_hold():self.pressed=None;self.press_xy=None;return "break"
        if self.dragging:self.board.drop(e.x_root,e.y_root,self)
        self.dragging=False;self.pressed=None;self.press_xy=None;self.canvas.configure(cursor="")
    def double(self,e):
        self.hold_uid=None
        control=self.counter_hit(e.x,e.y)
        if control:self.board.do(self.board.game.counter,*control);return "break"
        uid=self.hit(e.x,e.y)
        if uid is not None:
            self.board.select_uid(uid,force=True);self.board.quick_action(uid)
    def menu(self,e):
        uid=self.hit(e.x,e.y)
        if uid is not None:
            if uid not in self.board.selected_ids:self.board.select_uid(uid,force=True)
            self.board.card_menu(uid,e.x_root,e.y_root)

class BattlefieldGrid(CardLane):
    """Continuous canvas, with precise 5px snapping and independent card positions."""
    is_grid=True
    def set(self,items,height=None):
        self.items=list(items)
        if height is not None:self.height=height
        self.draw()
    def cell_at(self,x,y):return snap(x),snap(y)
    def draw(self):
        c=self.canvas
        if not c.winfo_exists():return
        game=self.board.game;records=game.battlefield_view(game.active_index)
        self.records={p.uid:(owner,p,x,y,offset) for owner,p,x,y,offset in records}
        self.count["text"]=f"{len(records)} · Snap 5 px"
        width=max(c.winfo_width(),450,max((x+self.height+30 for _,p,x,y,n in records),default=0))
        total=max(300,self.height*2+32,max((y+n*25+self.height+47+len(p.counters)*COUNTER_ROW for _,p,x,y,n in records),default=0))
        if int(c.cget("height"))!=total:c.configure(height=total)
        c.configure(bg=TURN_COLORS[game.active_index],scrollregion=(0,0,width,total))
        c.delete("all");self.counter_buttons={}
        for x in range(0,width+1,5):c.create_line(x,0,x,total,fill="#52605e" if x%50==0 else "#334546",stipple="gray25")
        for y in range(0,total+1,5):c.create_line(0,y,width,y,fill="#52605e" if y%50==0 else "#334546",stipple="gray25")
        if not records:c.create_text(16,16,text="Trascina le carte sul campo",anchor="nw",fill=DIM)
        for owner,p,x,base,offset in records:
            uid=p.uid;tag=f"p{uid}";w,h=card_bounds(self.height,p.tapped)
            y=base+offset*25;selected=uid in self.board.selected_ids
            stolen=p.owner_index is not None and owner!=p.owner_index
            color=GOLD if p.attached_to or stolen else TEAL if selected else EDGE
            c.create_rectangle(x,y,x+w,y+h,fill="#0b1821",outline=color,width=2 if selected or p.attached_to or stolen else 1,tags=(tag,))
            art=self.board.art.get(p,self.height,self.board.faces.get(uid,0))
            if art:c.create_image(x+w//2,y+h//2,image=art,tags=(tag,))
            else:
                c.create_rectangle(x+2,y+2,x+w-2,y+h-2,fill="#283b50",outline=EDGE,tags=(tag,))
                c.create_text(x+w//2,y+h//2,text=p.name,width=w-8,fill=WHITE,tags=(tag,))
            rw=max(w,132)
            if self.board.show_card_names.get():
                label=("↳ " if p.attached_to else "⛓ " if p.grid_group else "")+p.name
                max_chars=max(4,(w-10)//7)
                c.create_rectangle(x+2,y+2,x+w-2,y+22,fill="#203b43",outline=color,tags=(tag,))
                c.create_text(x+5,y+12,anchor="w",text=label[:max_chars]+"…" if len(label)>max_chars else label,fill=WHITE,font=("Segoe UI",8,"bold"),tags=(tag,))
            if stolen:
                label=f"Prop. {game.label(p.owner_index)}";badge=min(w-4,max(45,len(label)*6+8))
                c.create_rectangle(x+w-badge-2,y+h-20,x+w-2,y+h-2,fill=TURN_COLORS[p.owner_index],outline=GOLD,tags=(tag,))
                c.create_text(x+w-badge//2-2,y+h-11,text=label,fill=WHITE,font=("Segoe UI",7,"bold"),tags=(tag,))
            if p.tapped:
                c.create_rectangle(x+2,y+h-20,x+30,y+h-2,fill="#253f4c",outline=EDGE,tags=(tag,))
                c.create_text(x+16,y+h-11,text="TAP",fill=WHITE,font=("Segoe UI",7,"bold"),tags=(tag,))
            for k,(label,value) in enumerate(p.counters.items()):
                t=y+h+4+k*COUNTER_ROW;b=t+20
                c.create_rectangle(x,t,x+rw,b,fill="#102425",outline=EDGE,tags=(tag,))
                c.create_text(x+rw//2,(t+b)//2,text=f"{label} {value}",width=rw-48,fill=WHITE,font=("Segoe UI",8),tags=(tag,))
                for dx,sign,delta in ((0,"−",-1),(rw-21,"+",1)):
                    ctl=f"counter:{uid}:{k}:{delta}";self.counter_buttons[ctl]=(uid,label,delta)
                    c.create_rectangle(x+dx,t,x+dx+21,b,fill="#30545a",outline=TEAL,tags=(tag,ctl))
                    c.create_text(x+dx+10,(t+b)//2,text=sign,fill=WHITE,tags=(tag,ctl))
        pending=sum(1 for _,p,*_ in records if p.card.get("id") in self.board.art.waiting)
        self.load_label["text"]=f"Immagini in caricamento: {pending}" if pending else ""
    def change_counter(self,control):
        uid,label,delta=control
        owner=self.records[uid][0]
        if owner==self.board.game.active_index:self.board.do(self.board.game.counter,uid,label,delta)
        else:self.board.do(self.board.game.public_effect,uid,"counter",None,delta,label)
    def counter_hit(self,x,y):
        control=super().counter_hit(x,y)
        return control if control and self.hit(x,y)==control[0] else None
    def press(self,e):
        control=self.counter_hit(e.x,e.y)
        if control:self.change_counter(control);self.pressed=None;self.press_xy=None;return "break"
        uid=self.hit(e.x,e.y)
        if uid is not None and self.records[uid][0]!=self.board.game.active_index:
            self.start_hold(uid);self.pressed=None;self.press_xy=(e.x_root,e.y_root);return "break"
        super().press(e)
        if uid is not None:
            _,p,x,y,offset=self.records[uid]
            self.board.drag_anchor=(self.canvas.canvasx(e.x)-x,self.canvas.canvasy(e.y)-y-offset*25)
            if p.attached_to:self.pressed=None
    def double(self,e):
        control=self.counter_hit(e.x,e.y)
        if control:self.change_counter(control);return "break"
        uid=self.hit(e.x,e.y)
        if uid is not None and self.records[uid][0]!=self.board.game.active_index:
            self.board.do(self.board.game.public_effect,uid,"tap");return "break"
        super().double(e)
    def menu(self,e):
        uid=self.hit(e.x,e.y)
        if uid is not None and self.records[uid][0]!=self.board.game.active_index:self.board.public_menu(uid,e.x_root,e.y_root)
        else:super().menu(e)

class Pile(tk.Canvas):
    """Zone stack at the same card size as the rest of the table."""
    def __init__(self,parent,board,zone,height=DEFAULT_CARD):
        self.board=board;self.zone=zone;self.card_height=height
        w,h=card_bounds(height)
        super().__init__(parent,width=w+18,height=h+48,bg="#182b39",highlightthickness=1,highlightbackground=EDGE,bd=0)
        self.bind("<Button-1>",lambda e:board.do(board.game.draw) if zone==LIBRARY else board.browse(zone))
        self.bind("<Button-3>",self.menu)
        self.bind("<Configure>",lambda e:self.render())
    def set_height(self,height):
        if height!=self.card_height:
            self.card_height=height;w,h=card_bounds(height);self.configure(width=w+18,height=h+48)
        self.render()
    def render(self):
        self.delete("all");w=max(1,self.winfo_width());items=self.board.game.zones[self.zone]
        cw,ch=card_bounds(self.card_height);x=w//2;y=27+ch//2
        self.create_text(x,13,text=f"{self.zone} · {len(items)}",fill=WHITE,font=("Segoe UI",10,"bold"))
        if items:
            for d in (5,2,0):self.create_rectangle(x-cw//2+d,y-ch//2+d,x+cw//2+d,y+ch//2+d,fill="#25394b",outline="#7894a2")
            if self.zone==LIBRARY:
                self.create_rectangle(x-cw//2+6,y-ch//2+6,x+cw//2-6,y+ch//2-6,outline="#5e8b99",width=2)
                self.create_oval(x-cw*.33,y-ch*.38,x+cw*.33,y+ch*.38,fill="#29434b",outline="#98b9ad",width=2)
                self.create_text(x,y,text="✦",fill="#e1c88e",font=("Segoe UI",max(12,cw//3),"bold"))
            else:
                p=items[-1];img=self.board.art.get(p,self.card_height,self.board.faces.get(p.uid,0))
                if img:self.create_image(x,y,image=img)
                else:
                    self.create_text(x,y,text=p.name,width=max(cw-10,20),fill=WHITE,font=("Segoe UI",9,"bold"))
                    self.create_text(x,y+ch//3,text="Caricamento…" if p.card.get("id") in self.board.art.waiting else "Immagine non disponibile",width=max(cw-8,20),fill=GOLD,font=("Segoe UI",8))
        else:
            self.create_rectangle(x-cw//2,y-ch//2,x+cw//2,y+ch//2,outline="#476374",dash=(4,3))
            self.create_text(x,y,text="Vuota",fill=DIM,font=("Segoe UI",9))
    def menu(self,e):
        menu=tk.Menu(self,tearoff=False);menu.add_command(label="Apri zona",command=lambda:self.board.browse(self.zone))
        items=self.board.game.zones[self.zone]
        if self.zone!=LIBRARY and items:
            menu.add_command(label="Visualizza carta e ruling",command=lambda:self.board.open_ruling(items[-1].uid))
            self.board.add_token_menu(menu,items[-1])
        if self.zone==LIBRARY:
            menu.add_command(label="Pesca",command=lambda:self.board.do(self.board.game.draw))
            menu.add_command(label="Mescola",command=lambda:self.board.do(self.board.game.shuffle));menu.add_command(label="Macina",command=lambda:self.board.do(self.board.game.mill));menu.add_command(label="Macina N",command=self.board.mill)
        try:menu.tk_popup(e.x_root,e.y_root)
        finally:menu.grab_release()

class VisualTestWindow(TextTestWindow):
    """Visual replacement for the textual rehearsal; retains its model and actions."""
    def __init__(self,app,name,fmt,entries):
        self.drag_anchor=(0,0);self.selected_ids=[];self.lanes=[];self.piles=[];self.faces={};self.drag_window=None;self.drag_ids=[];self.browser=None;self.browser_lane=None;self.token_requests={};self.token_pending=set()
        super().__init__(app,name,fmt,entries)
        self.protocol("WM_DELETE_WINDOW",self.close_visual)
        self.shortcut_tag=f"PracticeKeys{id(self)}";self.bind_class(self.shortcut_tag,"<KeyPress>",self.key);self.install_shortcuts()
        try:self.state("zoomed")
        except tk.TclError:pass
        self.after_idle(self.setup_ghosts)
    def make_game(self,name,fmt,entries):return PracticeMatch(name,fmt,entries)
    def build(self,name,fmt):
        self.art=ArtCache(self,self.app.preview_service,self.art_updated,self.art_progress)
        self.field_width=tk.IntVar(value=load_field_width(self.app.db));self.card_size=tk.IntVar(value=DEFAULT_CARD);self.auto_fit=tk.BooleanVar(value=True);self.fit_job=None;self.ruling_window=None
        prefs=load_display(self.app.db);self.show_mana=tk.BooleanVar(value=prefs["show_mana"]);self.show_actions=tk.BooleanVar(value=prefs["show_actions"]);self.show_card_names=tk.BooleanVar(value=prefs["show_card_names"]);self.ctrl_persistent=tk.BooleanVar(value=prefs["ctrl_persistent"])
        header=self.frame(self,10);header.pack(fill="x",padx=8,pady=(8,3))
        top=self.frame(header);top.pack(fill="x")
        ttk.Label(top,text="Tavolo di prova",style="Hero.TLabel").pack(side="left")
        ttk.Label(top,text="  "+name+" · "+fmt,style="Head.TLabel").pack(side="left",padx=10)
        self.btn(top,"Ricomincia",self.restart).pack(side="right")
        self.setup_btn=self.btn(top,"Configura Ghost",self.setup_ghosts);self.setup_btn.pack(side="right",padx=4)
        self.btn(top,"Compare",lambda:self.app.open_compare(source={"name":self.game.deck_name,"format":self.game.deck_format,"id":getattr(self,"deck_id",None) if self.game.active_index==0 else None,"entries":self.game.entries})).pack(side="right",padx=5)
        self.btn(top,"Registro",self.show_log).pack(side="right",padx=5)
        self.btn(top,"Dashboard",lambda:(self.app.nav.select(self.app.dashboard),self.app.lift())).pack(side="right",padx=3);self.btn(top,"Ricarica immagini",self.retry_images).pack(side="right");self.btn(top,"Aggiorna dati",self.refresh_catalog).pack(side="right",padx=3)
        metrics=self.frame(header);metrics.pack(fill="x",pady=(7,0))
        self.turn_label=ttk.Label(metrics,text="",style="Metric.TLabel");self.turn_label.pack(side="left",padx=(0,18))
        self.life_label=ttk.Label(metrics,text="",style="Head.TLabel");self.life_label.pack(side="left")
        self.life_buttons(metrics,"Tu")
        self.ghost_label=ttk.Label(metrics,text="",style="Head.TLabel")
        self.ghost_panel=self.frame(header);self.ghost_panel.pack(fill="x",pady=(4,0));self.ghost_widgets={}
        self.info_label=ttk.Label(metrics,text="",style="Muted.TLabel");self.info_label.pack(side="right")
        self.opening=ttk.Label(metrics,text="",style="Muted.TLabel");self.opening.pack(side="right",padx=8)
        self.loading=LoadingBanner(self,"Tavolo pronto");self.loading.pack(fill="x",padx=8,pady=(0,2))
        toolbar=self.frame(self,4);toolbar.pack(fill="x",padx=8,pady=3)
        toolbar.columnconfigure(0,weight=1)
        commands=self.frame(toolbar);commands.grid(row=0,column=0,sticky="w")
        tools=self.frame(toolbar);tools.grid(row=0,column=1,sticky="e")
        style=ttk.Style(self)
        # Clam's default TButton is ten text units wide. Override the width
        # and padding only in this toolbar, leaving other app buttons alone.
        style.configure("PracticeCompact.TButton",padding=(6,5),width=0,font=("Segoe UI",9))
        style.configure("PracticeCompact.Accent.TButton",padding=(6,5),width=0,font=("Segoe UI",9,"bold"))
        def compact(parent,label,fn,accent=False):
            b=ttk.Button(parent,text=label,command=fn,width=0,style="PracticeCompact.Accent.TButton" if accent else "PracticeCompact.TButton")
            b.pack(side="left",padx=2)
            return b
        self.mull_btn=compact(commands,"Mulligan",self.mulligan)
        self.keep_btn=compact(commands,"Tieni mano",self.keep,True)
        self.turn_btn=compact(commands,"Prossimo turno ▶",lambda:self.do(self.game.next_turn,self.auto_draw.get()),True)
        for label,fn in [("Pesca · D",lambda:self.do(self.game.draw)),("Pesca N",self.draw_n),("Fase →",lambda:self.do(self.game.next_phase)),("STAP tutti",lambda:self.do(self.game.untap_all)),("+ Pedina",self.token),("Macina",lambda:self.do(self.game.mill)),("Macina N",self.mill),("Dado",self.roll_dialog),("Scarta random",lambda:self.do(self.game.discard_random))]:
            compact(commands,label,fn)
        self.zoom_label=ttk.Label(tools,text=f"Carte {DEFAULT_CARD} px",style="Muted.TLabel",width=18,anchor="e");self.zoom_label.pack(side="left",padx=3)
        compact(tools,"−",lambda:self.adjust_field_width(-10))
        compact(tools,"+",lambda:self.adjust_field_width(10))
        compact(tools,"Campo px",self.field_size_dialog)
        self.names_button=compact(tools,"Nomi: "+("Sì" if self.show_card_names.get() else "No"),self.toggle_names)
        compact(tools,"Tasti",self.shortcuts)
        compact(tools,"Adatta",self.fit_now)
        compact(tools,"Opzioni",self.options)
        # At ordinary desktop widths everything occupies one line. On a
        # narrower/high-DPI window keep controls accessible rather than clip.
        self.toolbar_wrapped=False
        def reflow(event=None):
            wrap=toolbar.winfo_width()<commands.winfo_reqwidth()+tools.winfo_reqwidth()+8
            if wrap!=self.toolbar_wrapped:
                self.toolbar_wrapped=wrap
                tools.grid(row=int(wrap),column=0 if wrap else 1,sticky="e")
        toolbar.bind("<Configure>",reflow)
        toolbar.after_idle(reflow)
        main=self.frame(self,4);main.pack(fill="both",expand=True,padx=8,pady=3)
        # One board, three rows. The side zones share the right column; the hand
        # spans the whole window. The board scrolls only if manual zoom requires it.
        self.mat_view=tk.Canvas(main,bg="#192230",highlightthickness=0,bd=0,height=100,width=100)
        self.mat_scroll=ttk.Scrollbar(main,orient="vertical",command=self.mat_view.yview);self.mat_scroll.pack(side="right",fill="y")
        self.mat_view.configure(yscrollcommand=self.mat_scroll.set);self.mat_view.pack(side="left",fill="both",expand=True)
        board=self.frame(self.mat_view)
        self.mat_window=self.mat_view.create_window(0,0,anchor="nw",window=board)
        self.mat_view.bind("<Configure>",self.board_resized)
        board.bind("<Configure>",lambda e:self.mat_view.configure(scrollregion=self.mat_view.bbox("all")))
        self.mat_view.bind("<MouseWheel>",lambda e:self.mat_view.yview_scroll(-1 if e.delta>0 else 1,"units"))
        board.columnconfigure(0,weight=1);board.columnconfigure(1,weight=0)
        height=self.card_size.get()
        self.permanents=BattlefieldGrid(board,self,"Campo di battaglia",FIELD,MAT,height);self.permanents.grid(row=0,column=0,rowspan=2,sticky="nsew",padx=(0,6),pady=(0,5))
        self.command_lane=CardLane(board,self,"Zona di comando",COMMAND,"#243644",height);self.command_lane.grid(row=0,column=1,sticky="nsew",pady=(0,5))
        sides=self.frame(board);sides.grid(row=1,column=1,sticky="nsew",pady=(0,5))
        for i,z in enumerate((LIBRARY,GRAVE,EXILE)):
            p=Pile(sides,self,z,height);p.grid(row=0,column=i,sticky="nsew",padx=2);sides.columnconfigure(i,weight=1);self.piles.append(p)
        self.hand_lane=CardLane(board,self,"Mano",HAND,HANDMAT,height);self.hand_lane.grid(row=2,column=0,columnspan=2,sticky="nsew")
        self.field_lanes=(self.permanents,)
        self.lanes=[*self.field_lanes,self.command_lane,self.hand_lane]
        action=self.action_bar=self.frame(self,6)
        self.add_buttons(action,[("Gioca",self.play),("TAP / STAP · T",self.tap),("Segnalini",self.counter),("Attacca",self.attack)])
        ttk.Combobox(action,textvariable=self.dest,values=(HAND,FIELD,GRAVE,EXILE,COMMAND,"Cima biblioteca","Fondo biblioteca"),state="readonly",width=21).pack(side="left",padx=4)
        self.btn(action,"Sposta",self.move).pack(side="left")
        self.btn(action,"Altra faccia",self.flip_selected).pack(side="left",padx=4)
        mana=self.mana_bar=self.frame(self,5)
        ttk.Label(mana,text="Mana",style="Head.TLabel").pack(side="left",padx=(0,5))
        self.mana_labels={}
        for c in "WUBRGC":
            fr=self.frame(mana);fr.pack(side="left",padx=3)
            self.btn(fr,"−",lambda color=c:self.mana(color,-1)).pack(side="left")
            label=ttk.Label(fr,text="0",image=self.icons.icon(c),compound="left");label.pack(side="left",padx=2);self.mana_labels[c]=label
            self.btn(fr,"+",lambda color=c:self.mana(color,1)).pack(side="left")
        self.sync_toolbars()
    def sync_toolbars(self):
        # Pack in canonical order regardless of which checkbox changed.
        self.action_bar.pack_forget();self.mana_bar.pack_forget()
        if self.show_actions.get():self.action_bar.pack(fill="x",padx=8,pady=3)
        if self.show_mana.get():self.mana_bar.pack(fill="x",padx=8,pady=(0,6))
    def life_buttons(self,parent,who):
        for label,delta in (("−",-1),("+",1)):
            ttk.Button(parent,text=label,width=3,command=lambda d=delta:self.do(self.game.life,who,d)).pack(side="left",padx=2)
        ttk.Button(parent,text="±",width=3,command=lambda:self.life(who)).pack(side="left",padx=(2,12))
    def roll_dialog(self):
        win=tk.Toplevel(self);win.title("Lancia dado");win.transient(self);win.grab_set()
        f=self.frame(win,15);f.pack(fill="both",expand=True)
        result=ttk.Label(f,text="Scegli un dado",style="Head.TLabel");result.pack(pady=8)
        row=self.frame(f);row.pack(fill="x")
        def roll(sides):
            try:result["text"]=self.game.roll(sides);self.render()
            except ValueError as e:messagebox.showinfo("Dado",str(e),parent=win)
        for sides in (2,4,6,8,10,12,20,100):
            self.btn(row,"Testa/Croce" if sides==2 else f"D{sides}",lambda n=sides:roll(n)).pack(side="left",padx=2)
        custom=self.frame(f);custom.pack(fill="x",pady=8)
        ttk.Label(custom,text="Facce personalizzate").pack(side="left")
        n=tk.StringVar(value="30");ttk.Entry(custom,textvariable=n,width=9).pack(side="left",padx=6)
        def custom_roll():
            try:roll(int(n.get()))
            except ValueError:messagebox.showinfo("Dado","Inserisci un numero intero.",parent=win)
        self.btn(custom,"Lancia",custom_roll).pack(side="left")
        self.btn(f,"Chiudi",win.destroy).pack(anchor="e")
    def options(self):
        win=tk.Toplevel(self);win.title("Opzioni tavolo di prova");win.transient(self);win.resizable(False,False);win.grab_set()
        f=self.frame(win,18);f.pack(fill="both",expand=True)
        ttk.Label(f,text="Opzioni tavolo di prova",style="Hero.TLabel").pack(anchor="w",pady=(0,12))
        # Draft values: Annula or closing the window leaves the current settings intact.
        first=tk.BooleanVar(win,value=self.draw_first.get());draw=tk.BooleanVar(win,value=self.auto_draw.get())
        free=tk.BooleanVar(win,value=self.free_mulligan.get());fit=tk.BooleanVar(win,value=self.auto_fit.get())
        size=tk.IntVar(win,value=self.current_size());field_width=tk.IntVar(win,value=self.field_width.get())
        show_mana=tk.BooleanVar(win,value=self.show_mana.get());show_actions=tk.BooleanVar(win,value=self.show_actions.get());show_names=tk.BooleanVar(win,value=self.show_card_names.get());ctrl_persistent=tk.BooleanVar(win,value=self.ctrl_persistent.get())
        automation=ttk.LabelFrame(f,text="Automazioni di gioco",padding=12);automation.pack(fill="x",pady=(0,12))
        check=ttk.Checkbutton(automation,text="Pesca automaticamente quando clicco Tieni mano",variable=first);check.pack(anchor="w")
        if self.game.turn:check.state(["disabled"])
        ttk.Label(automation,text="Dopo eventuali carte in fondo per il mulligan, pesca 1 carta e inizia il turno 1.",style="Muted.TLabel",wraplength=460).pack(anchor="w",padx=(24,0),pady=(2,10))
        ttk.Checkbutton(automation,text="Pesca automaticamente a inizio dei turni successivi",variable=draw).pack(anchor="w")
        ttk.Label(automation,text="Prossimo turno effettua sempre lo STAP; con questa opzione pesca anche 1 carta.",style="Muted.TLabel",wraplength=460).pack(anchor="w",padx=(24,0),pady=(2,10))
        check=ttk.Checkbutton(automation,text="Primo mulligan gratuito",variable=free);check.pack(anchor="w")
        if self.game.turn or self.game.mulligans:check.state(["disabled"])
        ttk.Label(automation,text="Opzioni salvate per i prossimi test. Prima pescata e mulligan si modificano prima del relativo passaggio.",style="Muted.TLabel",wraplength=460).pack(anchor="w",pady=(10,0))
        display=ttk.LabelFrame(f,text="Visualizzazione",padding=12);display.pack(fill="x",pady=(0,12))
        ttk.Checkbutton(display,text="Adatta le altre zone allo spazio disponibile",variable=fit).pack(anchor="w")
        ttk.Checkbutton(display,text="Mostra barra mana manuale",variable=show_mana).pack(anchor="w",pady=(5,0))
        ttk.Checkbutton(display,text="Mostra barra azioni carta (Gioca, TAP/STAP, Sposta…)",variable=show_actions).pack(anchor="w",pady=(5,0))
        ttk.Checkbutton(display,text="Mostra nomi sovrapposti alle carte sul campo",variable=show_names).pack(anchor="w",pady=(5,0))
        ttk.Checkbutton(display,text="CTRL persistente (selezione multipla in mano)",variable=ctrl_persistent).pack(anchor="w",pady=(5,0))
        ttk.Label(display,text="Le azioni restano disponibili con il tasto destro sulle carte.",style="Muted.TLabel",wraplength=460).pack(anchor="w",pady=(4,0))
        row=self.frame(display);row.pack(fill="x",pady=(8,0))
        ttk.Label(row,text="Altezza carte altre zone (px)").pack(side="left",padx=(0,8))
        ttk.Spinbox(row,from_=MIN_ZOOM,to=MAX_ZOOM,increment=10,textvariable=size,width=7).pack(side="left")
        row2=self.frame(display);row2.pack(fill="x",pady=(8,0))
        ttk.Label(row2,text="Larghezza carte campo (px; 0 = Auto)").pack(side="left",padx=(0,8))
        ttk.Spinbox(row2,from_=0,to=340,increment=10,textvariable=field_width,width=7).pack(side="left")
        def apply():
            try:
                width=field_width.get()
                if width!=0 and not 40<=width<=340:raise ValueError
                height=size.get()
                if not MIN_ZOOM<=height<=MAX_ZOOM:raise ValueError
            except (ValueError,tk.TclError):messagebox.showinfo("Dimensioni","Altezza 100–340 px; campo 40–340 px oppure 0.",parent=win);return
            prefs={"draw_first":first.get(),"auto_draw":draw.get(),"free_mulligan":free.get(),"show_mana":show_mana.get(),"show_actions":show_actions.get(),"show_card_names":show_names.get(),"ctrl_persistent":ctrl_persistent.get()}
            try:save_options(self.app.db,prefs);save_field_width(self.app.db,width);self.field_width.set(width)
            except Exception as e:
                messagebox.showerror("Opzioni",f"Impossibile salvare le preferenze: {e}",parent=win);return
            self.draw_first.set(prefs["draw_first"]);self.auto_draw.set(prefs["auto_draw"]);self.free_mulligan.set(prefs["free_mulligan"])
            self.auto_fit.set(fit.get());self.show_mana.set(show_mana.get());self.show_actions.set(show_actions.get());self.show_card_names.set(show_names.get());self.ctrl_persistent.set(ctrl_persistent.get());self.names_button.configure(text="Nomi: "+("Sì" if show_names.get() else "No"));win.destroy()
            self.sync_toolbars();self.update_idletasks()
            if self.auto_fit.get():self.fit_now()
            else:self.apply_zoom(height)
            self.update_opening()
        def defaults():
            if not self.game.turn:first.set(DEFAULT_AUTOMATION["draw_first"])
            draw.set(DEFAULT_AUTOMATION["auto_draw"])
            if not self.game.turn and not self.game.mulligans:free.set(DEFAULT_AUTOMATION["free_mulligan"])
            fit.set(True);size.set(DEFAULT_CARD);field_width.set(0);show_mana.set(DEFAULT_DISPLAY["show_mana"]);show_actions.set(DEFAULT_DISPLAY["show_actions"]);show_names.set(DEFAULT_DISPLAY["show_card_names"]);ctrl_persistent.set(DEFAULT_DISPLAY["ctrl_persistent"])
        buttons=self.frame(f);buttons.pack(fill="x")
        self.btn(buttons,"Ripristina predefinite",defaults).pack(side="left")
        self.btn(buttons,"Applica e salva",apply,True).pack(side="right")
        self.btn(buttons,"Annulla",win.destroy).pack(side="right",padx=6)
        win.bind("<Escape>",lambda e:win.destroy())
    def board_resized(self,e):
        self.mat_view.itemconfigure(self.mat_window,width=e.width)
        if self.auto_fit.get():
            if self.fit_job:self.after_cancel(self.fit_job)
            self.fit_job=self.after(80,self.fit_now)
    def fit_now(self):
        if self.fit_job:
            try:self.after_cancel(self.fit_job)
            except tk.TclError:pass
        self.fit_job=None;self.auto_fit.set(True)
        # Measure actual headers and scrollbars to accommodate Windows DPI.
        overhead=max([58]+[lane.winfo_reqheight()-lane.canvas.winfo_reqheight()+14 for lane in self.lanes])
        height=fit_card_height(self.mat_view.winfo_width(),self.mat_view.winfo_height(),overhead)
        if height!=self.current_size():self.apply_zoom(height)
        else:self.render()
        self.mat_view.yview_moveto(0)
    def toggle_names(self):
        value=not self.show_card_names.get()
        try:save_options(self.app.db,{"show_card_names":value})
        except Exception as e:return messagebox.showerror("Opzioni",str(e),parent=self)
        self.show_card_names.set(value);self.names_button.configure(text="Nomi: "+("Sì" if value else "No"));self.draw_lanes()
    def battlefield_height(self):
        width=self.field_width.get()
        return round(width/.716) if width else self.current_size()
    def set_field_width(self,width):
        try:save_field_width(self.app.db,width)
        except (ValueError,OSError) as exc:messagebox.showinfo("Campo",str(exc),parent=self);return
        self.field_width.set(width);self.art.photos.clear();self.render()
    def adjust_field_width(self,delta):
        self.set_field_width(max(40,min(340,(self.field_width.get() or round(self.current_size()*.716))+delta)))
    def field_size_dialog(self):
        value=simpledialog.askinteger("Dimensione campo","Larghezza carta (40–340 px, 0 = Auto)",initialvalue=self.field_width.get(),minvalue=0,maxvalue=340,parent=self)
        if value is not None:self.set_field_width(value)
    def shortcuts(self):
        messagebox.showinfo("Scorciatoie","Spazio/N: prossimo turno\nD: pesca · M: macina · Shift+M: mulligan · K: tieni mano\nT: TAP/STAP · U: STAP tutti · P: gioca · E: fase\nR: scarta random · S: mescola · G: cimitero · X: esilio · H: mano\nF: altra faccia · C: segnalini · A: attacca · O: pedina",parent=self)
    def current_size(self):
        try:return max(MIN_ZOOM,min(MAX_ZOOM,self.card_size.get()))
        except (ValueError,tk.TclError):return DEFAULT_CARD
    def apply_zoom(self,height):
        self.card_size.set(max(MIN_ZOOM,min(MAX_ZOOM,height)));self.art.photos.clear();self.render()
    def adjust_zoom(self,delta):
        if self.fit_job:self.after_cancel(self.fit_job);self.fit_job=None
        self.auto_fit.set(False);self.apply_zoom(self.current_size()+delta)
    def choose(self):return list(self.selected_ids)
    def select_uid(self,uid,toggle=False,force=False):
        if toggle:
            if uid in self.selected_ids:self.selected_ids.remove(uid)
            else:
                z,_=self.game.locate(uid)
                self.selected_ids=[i for i in self.selected_ids if self.game.locate(i)[0]==z]+[uid]
        else:self.selected_ids=[uid]
        self.draw_lanes();self.update_opening()
    def open_ruling(self,uid):
        self.hide_hover()
        try:z,p=self.game.locate(uid)
        except ValueError:return
        info=z+(f" · Posizione {p.grid_x}, {p.grid_y} px" if z==FIELD else "")+(" · TAP" if p.tapped else "")
        if p.commander:info+=f" · tassa +{2*p.casts} · danni comandante {self.game.commander_damage.get(p.uid,0)}"
        if self.ruling_window and self.ruling_window.winfo_exists():self.ruling_window.destroy()
        win=tk.Toplevel(self);self.ruling_window=win;win.title(p.name+" · Carta e ruling");win.geometry("850x530");win.minsize(630,400);win.transient(self)
        f=self.frame(win,12);f.pack(fill="both",expand=True)
        panel=PreviewPanel(f,self.app.preview_service,self.icons,large=True);panel.pack(fill="both",expand=True)
        panel.show(self.piece_card(p),info,sequence=[self.piece_card(x) for x in self.game.zones[z]])
        self.btn(f,"Chiudi",win.destroy).pack(anchor="e",pady=(6,0));win.bind("<Escape>",lambda e:win.destroy())
    def close_ruling(self):
        if self.ruling_window and self.ruling_window.winfo_exists():self.ruling_window.destroy()
        self.ruling_window=None
    def draw_lanes(self):
        for lane in self.lanes:lane.draw()
        if self.browser_lane and self.browser_lane.winfo_exists():self.browser_lane.draw()
    def art_progress(self):
        if not hasattr(self,"loading"):return
        n=len(self.art.waiting)+len(self.token_pending);failed=sum(1 for paths in self.art.paths.values() if not any(paths))+sum(1 for p in self.game.zones[FIELD] if p.token and p.card.get("art_status")=="unavailable")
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
        self.turn_label["text"]=(f"{getattr(g,'active_label','Tu')} · TURNO {g.turn} · {g.phase}" if g.turn else f"{getattr(g,'active_label','Tu')} · MANO INIZIALE")
        self.life_label["text"]=f"{getattr(g,'deck_name','Tu')}  {g.player_life} PV";self.ghost_label["text"]=""
        self.info_label["text"]=f"Grimorio {len(g.zones[LIBRARY])} · Terre giocate {g.land_plays} · Mano {len(g.zones[HAND])}"
        if getattr(getattr(self,"permanents",None),"is_grid",False) is True:
            color=TURN_COLORS[g.active_index]
            style=f"PracticeTurn{g.active_index}.TLabel";ttk.Style(self).configure(style,background=color,foreground=WHITE,font=("Segoe UI",13,"bold"),padding=5)
            self.turn_label.configure(style=style)
            for lane in (self.hand_lane,self.command_lane):lane.canvas.configure(bg=color)
            for pile in self.piles:pile.configure(bg=color)
            self.mat_view.configure(bg=color)
        h=self.current_size();self.zoom_label["text"]=f"Campo {round(self.battlefield_height()*.716)} px" if hasattr(self,"field_width") else f"Carte {h} px"+(" · Auto" if self.auto_fit.get() else "")
        for lane,items in [(lane,g.zones[FIELD] if getattr(lane,"is_grid",False) is True else g.field_cards(lane.field_lane)) for lane in self.field_lanes]+[(self.hand_lane,g.zones[HAND] if getattr(g,"configured",True) else []),(self.command_lane,g.zones[COMMAND])]:
            lane.set(items,self.battlefield_height() if getattr(lane,"is_grid",False) is True else h)
        for pile in self.piles:pile.set_height(h)
        for c,label in self.mana_labels.items():label["text"]=str(g.mana[c])
        configured=getattr(g,"configured",True)
        self.mull_btn.state(["disabled"] if g.turn or not configured else ["!disabled"]);self.keep_btn.state(["disabled"] if g.turn or not configured else ["!disabled"])
        if hasattr(self,"ghost_panel"):
            self.setup_btn.state(["disabled"] if configured else ["!disabled"]);self.render_ghosts()
            self.turn_btn.configure(text="Prossimo turno ▶"+(" · "+g.label((g.active_index+1)%len(g.players)) if len(g.players)>1 else ""))
        self.turn_btn.state(["!disabled"] if g.turn else ["disabled"])
        self.update_opening()
        if hasattr(self,"shortcut_tag"):self.install_shortcuts()
        if self.browser and self.browser.winfo_exists():self.refresh_browser()

    def setup_ghosts(self):
        if self.game.configured or not self.winfo_exists():return
        existing=getattr(self,"setup_window",None)
        if existing and existing.winfo_exists():existing.lift();return
        win=tk.Toplevel(self);self.setup_window=win;win.title("Configura tavolo di prova");win.transient(self);win.grab_set()
        f=self.frame(win,16);f.pack(fill="both",expand=True)
        ttk.Label(f,text="Avversari Ghost",style="Head.TLabel").pack(anchor="w")
        ttk.Label(f,text="Controllo manuale a turno. Ogni giocatore ha il proprio mazzo.").pack(anchor="w",pady=4)
        number=tk.StringVar(value="0")
        ttk.Combobox(f,textvariable=number,values=tuple(map(str,range(MAX_GHOSTS+1))),state="readonly",width=5).pack(anchor="w",pady=4)
        choices={f"{d['name']} · {d['format']} (#{d['id']})":d for d in self.app.deck_map.values()}
        slots=self.frame(f);slots.pack(fill="x",pady=5);variables=[];commander_vars=[];typical="Mazzo tipico EDHREC…"
        confirm=self.btn(f,"Prepara mani iniziali",lambda:apply(),True);confirm.pack(fill="x",pady=6)
        def rebuild(*_):
            prior=[v.get() for v in variables];prior_cmd=[[v.get() for v in pair] for pair in commander_vars]
            for w in slots.winfo_children():w.destroy()
            variables.clear();commander_vars.clear()
            for i in range(int(number.get())):
                ttk.Label(slots,text=f"Ghost {i+1} · mazzo").pack(anchor="w")
                v=tk.StringVar(value=prior[i] if i<len(prior) else "");variables.append(v)
                ttk.Combobox(slots,textvariable=v,values=[*choices,typical],state="readonly",width=52).pack(fill="x",pady=3)
                details=self.frame(slots);pair=[]
                for j,label in enumerate(("Nome comandante","Secondo comandante (facoltativo)")):
                    ttk.Label(details,text=label).pack(anchor="w")
                    cmd=tk.StringVar(value=prior_cmd[i][j] if i<len(prior_cmd) else "");pair.append(cmd)
                    ttk.Entry(details,textvariable=cmd,width=48).pack(fill="x")
                commander_vars.append(pair)
                def switch(*_,var=v,panel=details):
                    if var.get()==typical:panel.pack(fill="x",pady=3,after=panel.master.winfo_children()[panel.master.winfo_children().index(panel)-1])
                    else:panel.pack_forget()
                v.trace_add("write",switch);switch()
        def apply():
            selected=[v.get() for v in variables];names=[[v.get().strip() for v in pair] for pair in commander_vars]
            if any(v not in choices and v!=typical for v in selected) or any(v==typical and not names[i][0] for i,v in enumerate(selected)):
                return messagebox.showinfo("Ghost","Seleziona un mazzo o indica il nome del comandante per ogni Ghost.",parent=win)
            def finish(result):
                if not win.winfo_exists():return
                try:self.game.configure(result)
                except ValueError as e:
                    confirm.state(["!disabled"]);messagebox.showinfo("Ghost",str(e),parent=win);return
                win.destroy();self.render()
            def work():
                from services.deck_compare import commander_search,load_typical
                from core.collection_data import norm
                specs=[]
                for i,v in enumerate(selected):
                    if v==typical:
                        commanders=[]
                        for name in filter(None,names[i]):
                            found=commander_search(self.app.db,self.app.api,name,True)
                            exact=[c for c in found if norm(c["name"])==norm(name)]
                            if len(exact)==1:commanders.append(exact[0])
                            elif len(found)==1:commanders.append(found[0])
                            else:raise ValueError(f"Ghost {i+1}: indica un nome univoco per {name}. "+", ".join(c["name"] for c in found[:5]))
                        d=load_typical(self.app.collection_tab.edhrec,self.app.db,self.app.api,commanders,self.app.report_progress)
                        entries=d["entries"];n=d["name"];fmt=d.get("format","Commander")
                    else:
                        d=choices[v];n=d["name"];fmt=d["format"];entries=self.app.db.deck_entries(d["id"])
                    e,_=hydrate_loyalty(self.app.db,self.app.api,entries,self.app.report_progress);specs.append((n,fmt,e))
                return specs
            def fail(e):
                if win.winfo_exists():
                    confirm.state(["!disabled"]);messagebox.showinfo("Ghost",str(e),parent=win)
            confirm.state(["disabled"]);self.app.run_job("Preparazione mazzi Ghost…",work,finish,fail)
        number.trace_add("write",rebuild);rebuild()
    def render_ghosts(self):
        g=self.game
        opponents=g.public_players()
        ids=tuple(i for i,_ in opponents)
        if ids!=tuple(self.ghost_widgets):
            for w in self.ghost_panel.winfo_children():w.destroy()
            self.ghost_widgets={}
            for i,p in opponents:
                color=TURN_COLORS[i];prefix=f"GhostSeat{i}";style=ttk.Style(self)
                style.configure(prefix+".TLabelframe",background=color);style.configure(prefix+".TLabelframe.Label",background=color,foreground=WHITE);style.configure(prefix+".TFrame",background=color);style.configure(prefix+".TLabel",background=color,foreground=WHITE);style.configure(prefix+".TButton",background=color,foreground=WHITE);style.configure(prefix+".Treeview",background=color,fieldbackground=color,foreground=WHITE);style.configure(prefix+".Treeview.Heading",background=color,foreground=WHITE)
                box=ttk.LabelFrame(self.ghost_panel,text=g.label(i),style=prefix+".TLabelframe",padding=3);box.pack(side="left",expand=True,fill="both",padx=3)
                top=ttk.Frame(box,style=prefix+".TFrame");top.pack(fill="x")
                stats=ttk.Label(top,text="",style=prefix+".TLabel",wraplength=230);stats.pack(side="left",fill="x",expand=True)
                self.btn(top,"−",lambda j=i:self.do(g.life,f"p{j}",-1)).pack(side="right")
                self.btn(top,"+",lambda j=i:self.do(g.life,f"p{j}",1)).pack(side="right")
                tree=ttk.Treeview(box,columns=("name","zone","state"),show="headings",height=3,selectmode="browse",style=prefix+".Treeview")
                for key,label,width in (("name","Carta",120),("zone","Zona",70),("state","Stato",65)):
                    tree.heading(key,text=label);tree.column(key,width=width,minwidth=38)
                tree.tag_configure("attached",foreground=GOLD)
                tree.pack(fill="both",expand=True)
                tree.bind("<Double-1>",lambda e,t=tree:self.public_ruling(int(t.selection()[0])) if t.selection() else None)
                tree.bind("<Button-3>",lambda e,t=tree:self.tree_public_menu(e,t))
                tree.bind("<ButtonPress-1>",lambda e,t=tree:self.ghost_drag_press(e,t),add="+")
                tree.bind("<B1-Motion>",self.ghost_drag_motion,add="+")
                tree.bind("<ButtonRelease-1>",self.ghost_drag_release,add="+")
                row=ttk.Frame(box,style=prefix+".TFrame");row.pack(fill="x")
                zone_row=ttk.Frame(box,style=prefix+".TFrame");zone_row.pack(fill="x")
                hand=ttk.Button(zone_row,text="Mano",style=prefix+".TButton",command=lambda j=i:self.blind_zone(j,HAND));hand.pack(side="left",padx=2)
                library=ttk.Button(zone_row,text="Grimorio",style=prefix+".TButton",command=lambda j=i:self.blind_zone(j,LIBRARY));library.pack(side="left",padx=2)
                self.btn(row,"Azioni",lambda t=tree:self.public_menu(int(t.selection()[0]),t.winfo_rootx(),t.winfo_rooty()+20) if t.selection() else None).pack(side="left",padx=2)
                self.btn(row,"Cimitero",lambda j=i:self.public_zone(j,GRAVE)).pack(side="left",padx=2)
                self.btn(row,"Esilio",lambda j=i:self.public_zone(j,EXILE)).pack(side="left",padx=2)
                for parent in (top,row):
                    for child in parent.winfo_children():
                        if isinstance(child,ttk.Button):child.configure(style=prefix+".TButton")
                self.ghost_widgets[i]=(box,stats,tree,hand,library)
        for i,p in opponents:
            box,stats,tree,hand,library=self.ghost_widgets[i]
            hand.configure(text=f"Mano {len(p.zones[HAND])}");library.configure(text=f"Grimorio {len(p.zones[LIBRARY])}")
            box.configure(text=f"{g.label(i)} · {p.deck_name}")
            stats.configure(text=f"{p.player_life} PV · Mano {len(p.zones[HAND])} · Grimorio {len(p.zones[LIBRARY])} · Cim. {len(p.zones[GRAVE])} · Es. {len(p.zones[EXILE])}"+(" · Danni cmd "+str(max(d["damage"] for d in g.received_commander_damage(i))) if g.received_commander_damage(i) else ""))
            tree.delete(*tree.get_children())
            records=[(FIELD,owner,piece,x,y) for owner,piece,x,y,_ in g.battlefield_view(i)]+[(COMMAND,i,piece,0,0) for piece in p.zones[COMMAND]]
            for z,owner,piece,x,y in records:
                    state=("TAP " if piece.tapped else "")+", ".join(f"{n} {q}" for n,q in piece.counters.items())
                    if z==FIELD and piece.owner_index is not None and piece.owner_index!=owner:state+=" · Prop. "+g.label(piece.owner_index)
                    tree.insert("","end",iid=str(piece.uid),values=(("↳ "+g.label(owner)+" · " if piece.attached_to else "")+piece.name,(f"{x}, {y} px" if z==FIELD else z),("⛓ " if piece.grid_group is not None else "")+state),tags=("attached",) if piece.attached_to else ())
    def ghost_drag_press(self,e,tree):
        self.ghost_drag=None
        uid=tree.identify_row(e.y)
        if not uid or not self.game.turn or self.game.opening:return
        try:controller,_,z,p=self.game.public_location(int(uid))
        except ValueError:return
        if z==FIELD and controller!=self.game.active_index:self.ghost_drag=(int(uid),e.x_root,e.y_root,False)
    def ghost_drag_motion(self,e):
        drag=getattr(self,"ghost_drag",None)
        if not drag:return
        uid,x,y,moving=drag
        if abs(e.x_root-x)+abs(e.y_root-y)>9 or moving:
            self.ghost_drag=(uid,x,y,True);e.widget.configure(cursor="fleur")
            c=self.permanents.canvas
            if c.winfo_rootx()<=e.x_root<c.winfo_rootx()+c.winfo_width() and c.winfo_rooty()<=e.y_root<c.winfo_rooty()+c.winfo_height():
                c.configure(highlightbackground=TEAL)
            else:c.configure(highlightbackground=EDGE)
    def ghost_drag_release(self,e):
        drag=getattr(self,"ghost_drag",None);self.ghost_drag=None
        if not drag:return
        e.widget.configure(cursor="");c=self.permanents.canvas;c.configure(highlightbackground=EDGE)
        uid,x,y,moving=drag;view=self.mat_view
        if moving and view.winfo_rootx()<=e.x_root<view.winfo_rootx()+view.winfo_width() and view.winfo_rooty()<=e.y_root<view.winfo_rooty()+view.winfo_height() and c.winfo_rootx()<=e.x_root<c.winfo_rootx()+c.winfo_width() and c.winfo_rooty()<=e.y_root<c.winfo_rooty()+c.winfo_height():
            grid=self.permanents.cell_at(c.canvasx(e.x_root-c.winfo_rootx()),c.canvasy(e.y_root-c.winfo_rooty()))
            self.do(self.game.take_control,uid,grid);return "break"
    def blind_zone(self,index,zone):
        if not self.game.turn or self.game.opening:return
        action="discard" if zone==HAND else "mill";label="Scarta random" if zone==HAND else "Macina"
        menu=tk.Menu(self,tearoff=False);target=f"p{index}"
        enabled="normal" if self.game.players[index].zones[zone] else "disabled"
        menu.add_command(label=label,state=enabled,command=lambda:self.do(self.game.opponent_zone_effect,target,action,1))
        def many():
            n=simpledialog.askinteger(label,self.game.label(index)+" · quantità",minvalue=1,maxvalue=100,parent=self)
            if n is not None:self.do(self.game.opponent_zone_effect,target,action,n)
        menu.add_command(label=label+" N",state=enabled,command=many)
        try:menu.tk_popup(self.winfo_pointerx(),self.winfo_pointery())
        finally:menu.grab_release()
    def public_zone(self,index,zone):
        if zone not in PUBLIC_ZONES:return self.blind_zone(index,zone) if zone in (HAND,LIBRARY) else None
        p=self.game.players[index]
        win=tk.Toplevel(self);self.public_window=win;win.title(f"{self.game.label(index)} · {zone}");win.transient(self)
        f=self.frame(win,10);f.pack(fill="both",expand=True)
        tree=ttk.Treeview(f,columns=("name",),show="headings",height=10);tree.heading("name",text=zone);tree.column("name",width=320)
        tree.pack(fill="both",expand=True)
        for piece in p.zones[zone]:tree.insert("","end",iid=str(piece.uid),values=(piece.name,))
        tree.bind("<Double-1>",lambda e:self.public_ruling(int(tree.selection()[0])) if tree.selection() else None)
        tree.bind("<Button-3>",lambda e:self.tree_public_menu(e,tree))
        self.btn(f,"Azioni",lambda:self.public_menu(int(tree.selection()[0]),tree.winfo_rootx(),tree.winfo_rooty()+20) if tree.selection() else None).pack(anchor="e")
    def tree_public_menu(self,e,tree):
        uid=tree.identify_row(e.y)
        if uid:tree.selection_set(uid);self.public_menu(int(uid),e.x_root,e.y_root)
    def group_dialog(self,uid):
        try:_,seat,z,p=self.game.public_location(uid)
        except ValueError:return
        choices={f"{i+1}. {q.name} · ({q.grid_x}, {q.grid_y} px)":q.uid for i,q in enumerate(seat.zones[FIELD]) if q.uid!=uid}
        if not choices:return messagebox.showinfo("Gruppo","Non ci sono altri permanenti.",parent=self)
        win=tk.Toplevel(self);win.title("Raggruppa con");win.transient(self);win.grab_set()
        f=self.frame(win,12);f.pack(fill="both",expand=True)
        ttk.Label(f,text=p.name).pack(anchor="w");v=tk.StringVar(value=next(iter(choices)))
        ttk.Combobox(f,textvariable=v,values=list(choices),state="readonly",width=48).pack(fill="x",pady=8)
        def apply():
            target=choices[v.get()];win.destroy();self.do(self.game.group_public,uid,target)
        self.btn(f,"Raggruppa",apply).pack(anchor="e")
    def add_separation_menu(self,menu,p):
        if not (p.grid_group or p.grid_stack or p.attached_to):return
        menu.add_command(label="Separa solo questa carta",command=lambda:self.do(self.game.ungroup_public,p.uid))
        _,seat,_,_=self.game.public_location(p.uid)
        members=[q for q in seat.zones[FIELD] if q.uid==p.uid or (p.grid_group and q.grid_group==p.grid_group) or (p.grid_stack and q.grid_stack==p.grid_stack)]
        if len(members)<2:return
        def choose():
            win=tk.Toplevel(self);win.title("Separa una carta del gruppo");win.transient(self);win.grab_set()
            f=self.frame(win,12);f.pack(fill="both",expand=True)
            choices={f"{i+1}. {q.name}":q.uid for i,q in enumerate(members)};v=tk.StringVar(value=next(iter(choices)))
            ttk.Combobox(f,textvariable=v,values=list(choices),state="readonly",width=48).pack(fill="x",pady=6)
            def apply():
                uid=choices[v.get()];win.destroy();self.do(self.game.ungroup_public,uid)
            self.btn(f,"Separa",apply).pack(anchor="e")
        menu.add_command(label="Separa una carta del gruppo…",command=choose)
    def attach_dialog(self,uid):
        try:_,seat,z,p=self.game.public_location(uid)
        except ValueError:return
        choices={f"{self.game.label(i)} · {q.name} (#{q.uid%1000000000})":q.uid for i,q in self.game.all_field() if q.uid!=uid}
        if not choices:return messagebox.showinfo("Assegna","Nessun bersaglio sul campo.",parent=self)
        win=tk.Toplevel(self);win.title("Assegna a permanente");win.transient(self);win.grab_set()
        f=self.frame(win,12);f.pack(fill="both",expand=True)
        ttk.Label(f,text=p.name).pack(anchor="w");v=tk.StringVar(value=next(iter(choices)))
        ttk.Combobox(f,textvariable=v,values=list(choices),state="readonly",width=52).pack(fill="x",pady=8)
        def apply():
            target=choices[v.get()];win.destroy();self.do(self.game.attach_public,uid,target)
        self.btn(f,"Assegna",apply).pack(anchor="e")
    def add_control_menu(self,menu,p,controller):
        if controller!=self.game.active_index:
            menu.add_command(label="Prendi il controllo",command=lambda:self.do(self.game.take_control,p.uid))
        if p.owner_index is not None and p.owner_index!=controller:
            menu.add_command(label="Restituisci a "+self.game.label(p.owner_index),command=lambda:self.do(self.game.return_control,p.uid))
    def add_attachment_menu(self,menu,p):
        if attachment_kind(p):
            menu.add_command(label="Assegna a permanente…",command=lambda:self.attach_dialog(p.uid))
            if p.attached_to:menu.add_command(label="Rimuovi assegnazione",command=lambda:self.do(self.game.detach_public,p.uid))
    def grid_dialog(self,uid):
        _,p=self.game.locate(uid)
        x=simpledialog.askinteger("Posizione","X (px)",initialvalue=p.grid_x,minvalue=0,maxvalue=8190,parent=self)
        if x is None:return
        y=simpledialog.askinteger("Posizione","Y (px)",initialvalue=p.grid_y,minvalue=0,maxvalue=8190,parent=self)
        if y is not None:self.do(self.game.place_grid,uid,snap(x),snap(y))
    def counter_choices(self,menu,p,opponent=False):
        sub=tk.Menu(menu,tearoff=False)
        def add(name,n):
            if opponent:self.do(self.game.public_effect,p.uid,"counter",None,n,name)
            else:self.do(self.game.counter,p.uid,name,n)
        for name in dict.fromkeys(["+1/+1","-1/-1","Loyalty","Charge","Shield","Stun","Poison","Oil","Flying","Trample","Deathtouch",*p.counters]):
            sub.add_command(label="+1 · "+name,command=lambda name=name:add(name,1))
        def custom():
            name=simpledialog.askstring("Segnalini","Tipo di segnalino",initialvalue=next(iter(p.counters),"+1/+1"),parent=self)
            if name:
                n=simpledialog.askinteger("Segnalini","Variazione (+ / −)",minvalue=-999,maxvalue=999,parent=self)
                if n is not None:add(name,n)
        sub.add_command(label="Custom…",command=custom)
        menu.add_cascade(label="Aggiungi segnalini",menu=sub)
    def copy_dialog(self,p):
        n=simpledialog.askinteger("Crea pedina copia",p.name+" · quantità",initialvalue=1,minvalue=1,maxvalue=100,parent=self)
        if n is not None:self.do(self.game.copy_token,p.uid,n)
    def library_position_dialog(self,p,bottom):
        owner=self.game.players[p.owner_index if p.owner_index is not None else self.game.active_index]
        maximum=len(owner.zones[LIBRARY])+(p not in owner.zones[LIBRARY])
        n=simpledialog.askinteger("Sposta nel grimorio","Posizione "+("dal fondo" if bottom else "dalla cima")+" (1 = estremità)",initialvalue=1,minvalue=1,maxvalue=maximum,parent=self)
        if n is not None:self.do(self.game.library_position,p.uid,n,bottom)
    def library_position_menu(self,menu,p):
        menu.add_command(label="Posizione dalla cima…",command=lambda:self.library_position_dialog(p,False))
        menu.add_command(label="Posizione dal fondo…",command=lambda:self.library_position_dialog(p,True))
    def public_menu(self,uid,x,y):
        try:owner,seat,z,p=self.game.public_location(uid)
        except ValueError:return
        if owner==self.game.active_index:
            self.select_uid(uid,force=True);return self.card_menu(uid,x,y)
        menu=tk.Menu(self,tearoff=False);menu.add_command(label=p.name+(" · Prop. "+self.game.label(p.owner_index) if p.owner_index is not None and p.owner_index!=owner else ""),state="disabled")
        menu.add_command(label="Visualizza carta e ruling",command=lambda:self.public_ruling(uid))
        def effect(action,target=None,bottom=False):
            self.do(self.game.public_effect,uid,action,target,0,"",bottom)
            win=getattr(self,"public_window",None)
            if action=="move" and win and win.winfo_exists():win.destroy()
        if z==FIELD:
            self.add_control_menu(menu,p,owner);self.add_attachment_menu(menu,p)
            menu.add_command(label="STAP" if p.tapped else "TAP",command=lambda:effect("tap"))
            self.counter_choices(menu,p,True)
            menu.add_command(label="Raggruppa con…",command=lambda:self.group_dialog(uid))
            self.add_separation_menu(menu,p)
        for label,target,bottom in (("Distruggi / cimitero",GRAVE,False),("Esilia",EXILE,False),("Torna in mano",HAND,False),("Cima grimorio",LIBRARY,False),("Fondo grimorio",LIBRARY,True),("Zona di comando",COMMAND,False),("Sul campo",FIELD,False)):
            if target!=z and (target!=COMMAND or p.commander):menu.add_command(label=label,command=lambda t=target,b=bottom:effect("move",t,b))
        sub=tk.Menu(menu,tearoff=False);self.library_position_menu(sub,p);menu.add_cascade(label="Posizione nel grimorio",menu=sub)
        menu.add_command(label="Crea pedina copia…",command=lambda:self.copy_dialog(p))
        try:menu.tk_popup(x,y)
        finally:menu.grab_release()
    def public_ruling(self,uid):
        try:p=self.game.public_piece(uid)
        except ValueError:return
        self.close_ruling();win=tk.Toplevel(self);self.ruling_window=win;win.title(p.name);win.transient(self);win.geometry("850x530")
        panel=PreviewPanel(win,self.app.preview_service,self.icons,large=True);panel.pack(fill="both",expand=True,padx=10,pady=10);panel.show(self.piece_card(p),"Carta pubblica")
    def do(self,fn,*args):
        old=self.game.active_index
        try:fn(*args)
        except ValueError as e:messagebox.showinfo("Test mazzo",str(e),parent=self)
        if old!=self.game.active_index:
            self.selected_ids=[];self.faces={};self.reveal=False;self.close_ruling();self.hide_hover()
            for w in self.winfo_children():
                if isinstance(w,tk.Toplevel) and w.winfo_exists():w.destroy()
            self.browser=None;self.browser_lane=None
            self.mat_view.yview_moveto(0)
        self.render()
    def attack(self):
        opponents=self.game.public_players()
        if not opponents:return messagebox.showinfo("Attacco","Nessun avversario configurato.",parent=self)
        try:ids=self.selected(FIELD)
        except ValueError as e:return messagebox.showinfo("Attacco",str(e),parent=self)
        if len(opponents)==1:target=opponents[0][0]
        else:
            labels="\n".join(f"{i}: {self.game.label(i)} · {p.deck_name}" for i,p in opponents)
            target=simpledialog.askinteger("Bersaglio",f"Scegli il numero dell'avversario:\n{labels}",minvalue=0,maxvalue=len(self.game.players)-1,parent=self)
            if target not in [i for i,_ in opponents]:return
        for uid in ids:
            p=self.game.locate(uid)[1]
            damage=simpledialog.askinteger("Danni",f"Danni inflitti da {p.name}:",minvalue=0,maxvalue=1000,parent=self)
            if damage is None:break
            vigil=messagebox.askyesno("Attacco","Attacca senza TAPpare (cautela)?",parent=self)
            self.do(self.game.attack,uid,damage,vigil,f"p{target}")
    def update_opening(self):
        g=self.game
        if not g.turn:
            hint=f"Seleziona {g.bottom_due} carte in mano (Ctrl)" if g.bottom_due else f"Mulligan {g.mulligans}"
            self.opening["text"]=hint+(" · Prima pescata automatica: Sì" if self.draw_first.get() else " · Prima pescata automatica: No")
        else:self.opening["text"]=f"Selezionate: {len(self.selected_ids)}"
    def keep(self):
        if not self.game.configured:return self.setup_ghosts()
        ids=[i for i in self.selected_ids if self.game.locate(i)[0]==HAND] if self.game.bottom_due else []
        self.do(self.game.keep,ids,self.draw_first.get())
        if self.game.turn:self.selected_ids=[];self.render()
    def mulligan(self):
        if not self.game.configured:return self.setup_ghosts()
        self.selected_ids=[];self.close_ruling();super().mulligan()
    def quick_action(self,uid):
        z,p=self.game.locate(uid)
        if z in (HAND,COMMAND):self.do(self.game.play,uid,None,None,True)
        elif z==FIELD:self.do(self.game.toggle_tap,uid)
    def flip_selected(self):
        try:ids=self.selected()
        except ValueError as e:return messagebox.showinfo("Tavolo",str(e),parent=self)
        for i in ids:
            _,p=self.game.locate(i);paths=self.art.paths.get(p.card.get("id"),[])
            if len(paths)>1:self.faces[i]=(self.faces.get(i,0)+1)%len(paths)
        self.draw_lanes()
    def move_selected(self,target,bottom=False,play=False,field_lane=None,before_uid=None,grid=None):
        def run():
            ids=self.selected()
            if target==COMMAND and any(not self.game.locate(i)[1].commander for i in ids):raise ValueError("Solo i comandanti possono tornare nella zona di comando.")
            moved_groups=set()
            for i in ids:
                z,p=self.game.locate(i)
                if z==FIELD and target==FIELD:
                    if grid is not None and (p.grid_group is None or p.grid_group not in moved_groups):
                        self.game.place_grid(i,*grid)
                        if p.grid_group is not None:moved_groups.add(p.grid_group)
                    continue
                if play and target==FIELD and z in (HAND,COMMAND):self.game.play(i,field_lane,grid,False)
                else:self.game.move(i,target,bottom,field_lane=field_lane,grid=grid)
            if target==FIELD and field_lane:self.game.place_field(ids,field_lane,before_uid)
        self.do(run)
    def move(self):
        target=self.dest.get()
        if target in FIELD_DESTS:self.move_selected(FIELD,field_lane=FIELD_DESTS[target])
        else:self.move_selected(LIBRARY if target in ("Cima biblioteca","Fondo biblioteca") else target,target=="Fondo biblioteca")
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
                        if getattr(lane,"is_grid",False):
                            ax,ay=self.drag_anchor
                            gx,gy=lane.cell_at(c.canvasx(x-c.winfo_rootx())-ax,c.canvasy(y-c.winfo_rooty())-ay)
                            c.create_rectangle(gx,gy,gx+max(132,round(lane.height*.716)),gy+lane.height,outline=TEAL,width=2,tags=("drop_preview",))
                            break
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
            view=self.mat_view
            if not (view.winfo_rootx()<=x<view.winfo_rootx()+view.winfo_width() and view.winfo_rooty()<=y<view.winfo_rooty()+view.winfo_height()):continue
            if c.winfo_rootx()<=x<c.winfo_rootx()+c.winfo_width() and c.winfo_rooty()<=y<c.winfo_rooty()+c.winfo_height():target=lane.zone;target_lane=lane;break
        view=self.mat_view
        if target is None and view.winfo_rootx()<=x<view.winfo_rootx()+view.winfo_width() and view.winfo_rooty()<=y<view.winfo_rooty()+view.winfo_height():
            for p in self.piles:
                if p.winfo_rootx()<=x<p.winfo_rootx()+p.winfo_width() and p.winfo_rooty()<=y<p.winfo_rooty()+p.winfo_height():target=p.zone;break
        if target:
            try:
                if target_lane and getattr(target_lane,"is_grid",False):
                    c=target_lane.canvas
                    ax,ay=self.drag_anchor
                    grid=target_lane.cell_at(c.canvasx(x-c.winfo_rootx())-ax,c.canvasy(y-c.winfo_rooty())-ay)
                    self.selected_ids=list(self.drag_ids);self.move_selected(FIELD,play=True,grid=grid)
                    self.drag_ids=[];return
                if target_lane and target_lane.field_lane:
                    c=target_lane.canvas
                    before=target_lane.insertion_before(c.canvasx(x-c.winfo_rootx()),self.drag_ids) if c.winfo_rooty()<=y<c.winfo_rooty()+c.winfo_height() else None
                    self.selected_ids=list(self.drag_ids)
                    self.move_selected(FIELD,play=True,field_lane=target_lane.field_lane,before_uid=before)
                    self.drag_ids=[]
                    return
                if target_lane and source is target_lane and len(self.drag_ids)==1 and self.game.turn:
                    c=target_lane.canvas;other=target_lane.hit(x-c.winfo_rootx(),y-c.winfo_rooty());uid=self.drag_ids[0]
                    if other and other!=uid:
                        z,p=self.game.locate(uid);items=self.game.zones[z];items.remove(p);pos=next(j for j,k in enumerate(items) if k.uid==other);items.insert(pos,p)
                        self.render();return
                self.selected_ids=self.drag_ids;self.move_selected(target,play=True)
            except ValueError as e:messagebox.showinfo("Tavolo",str(e),parent=self)
        self.drag_ids=[]
    def add_token_menu(self,menu,p):
        specs=token_specs(p.card)
        enabled="normal" if self.game.turn else "disabled"
        if len(specs)==1:
            spec=specs[0]
            menu.add_command(label="Crea pedina: "+token_label(spec),command=lambda:self.create_related_token(spec,p.card),state=enabled)
        elif specs:
            sub=tk.Menu(menu,tearoff=False)
            for spec in specs:sub.add_command(label=token_label(spec),command=lambda s=spec:self.create_related_token(s,p.card))
            menu.add_cascade(label="Crea pedine…",menu=sub,state=enabled)
        # Newly indexed cards expose exact related token prints. Older cards
        # can retrieve associations on demand even if the local text is unusual.
        if not p.token and may_have_related(p.card):
            menu.add_command(label="Cerca pedine associate su Scryfall…",command=lambda:self.choose_related_token(p.card),state=enabled)
        if specs:menu.add_separator()
    def create_related_token(self,spec,source=None):
        if not self.game.turn:return self.do(self.game.require_started)
        qty=simpledialog.askinteger("Crea pedina",token_label(spec)+"\nQuante pedine vuoi creare sul campo?",initialvalue=spec.get("qty",1),minvalue=1,maxvalue=100,parent=self)
        if qty is None:return
        pt=spec.get("pt","")
        if "X" in pt.upper() or "*" in pt:
            pt=simpledialog.askstring("Forza / costituzione","Imposta la forza/costituzione della pedina (es. 3/3):",initialvalue=pt,parent=self)
            if pt is None:return
            if not pt.strip():pt=spec.get("pt","")
        data=dict(spec.get("metadata") or {})
        data.update(colors=spec.get("colors",""),oracle=spec.get("oracle",""),token_tapped=spec.get("tapped",False))
        self.do(self.create_token_with_art,spec["name"],spec["type"],pt,qty,data,spec,source)
    def create_manual_token(self,name,kind,pt,qty):
        self.create_token_with_art(name,kind,pt,qty,{},dict(name=name,type=kind,pt=pt))
    def create_token_with_art(self,name,kind,pt,qty,data,spec,source=None):
        pieces=self.game.token(name,kind,pt,qty,data)
        if not pieces:return
        if pieces[0].card.get("images"):
            for p in pieces:apply_token_art(p,spec.get("metadata") or dict(p.card));p.card["art_status"]="ready"
            return
        key=pieces[0].uid;self.token_requests[key]=(pieces,dict(spec),dict(source or {}))
        self.load_token_images(key)
    def load_token_images(self,key):
        request=self.token_requests.get(key)
        if not request or key in self.token_pending:return
        pieces,spec,source=request;self.token_pending.add(key)
        for p in pieces:p.card["art_status"]="loading"
        self.art_progress()
        def work():return resolve_token_art(self.app.preview_service,spec,source)
        def done(metadata):
            if not self.winfo_exists() or self.token_requests.get(key) is not request:return
            self.token_pending.discard(key)
            for p in pieces:
                p.card["art_status"]="ready" if apply_token_art(p,metadata) else "unavailable"
            if metadata:self.token_requests.pop(key,None)
            self.render();self.art_progress()
        self.app.run_job("Ricerca immagini pedine…",work,done,lambda error:done(None))
    def refresh_catalog(self):
        cards=[p.card for pieces in self.game.zones.values() for p in pieces if not p.token]
        def done():
            if self.winfo_exists():
                self.art.paths.clear();self.art.photos.clear();self.art.waiting.clear();self.retry_images()
        self.app.refresh_online(cards,done)
    def retry_images(self):
        self.art.retry()
        active={p.uid for seat in self.game.players for p in seat.zones[FIELD]}
        for key,(pieces,spec,source) in list(self.token_requests.items()):
            if not any(p.uid in active for p in pieces):self.token_requests.pop(key,None);continue
            self.load_token_images(key)
        self.render()
    def choose_related_token(self,card):
        if not self.game.turn:return self.do(self.game.require_started)
        win=tk.Toplevel(self);win.title("Pedine associate · "+card["name"]);win.geometry("660x430");win.transient(self)
        f=self.frame(win,12);f.pack(fill="both",expand=True)
        ttk.Label(f,text=card["name"],style="Head.TLabel").pack(anchor="w")
        banner=LoadingBanner(f,"Ricerca pedine…");banner.pack(fill="x",pady=8)
        tree=ttk.Treeview(f,columns=("name","type","qty"),show="headings",selectmode="browse")
        for col,title,w in (("name","Pedina",235),("type","Tipo",270),("qty","Qtà proposta",85)):
            tree.heading(col,text=title);tree.column(col,width=w)
        bar=ttk.Scrollbar(f,orient="vertical",command=tree.yview);tree.configure(yscrollcommand=bar.set);bar.pack(side="right",fill="y");tree.pack(fill="both",expand=True)
        rows={}
        def select():
            selection=tree.selection()
            if selection:
                spec=rows[selection[0]];win.destroy();self.create_related_token(spec,card)
        self.btn(f,"Crea pedina selezionata",select,True).pack(fill="x",pady=(8,0))
        tree.bind("<Double-1>",lambda e:select())
        def work():
            svc=self.app.preview_service;key=card.get("id") or card["name"]
            path=svc.cachepath("related_tokens",key,".json");cached=svc.read_json(path)
            if isinstance(cached,list):return cached
            result=fetch_related(card,self.app.api,self.app.report_progress)
            svc.write_json(path,result);return result
        def done(result):
            if not win.winfo_exists():return
            banner.finish(f"{len(result)} pedine associate" if result else "Nessuna pedina associata · usa + Pedina")
            for i,spec in enumerate(result):
                k=str(i);rows[k]=spec;tree.insert("","end",iid=k,values=(token_label(spec),spec["type"],spec["qty"]))
            if result:tree.selection_set("0")
        def fail(e):
            if win.winfo_exists():banner.finish("Pedine online non disponibili · usa + Pedina",True)
        self.app.run_job("Caricamento pedine associate…",work,done,fail,scope=banner)
    def card_menu(self,uid,x,y):
        self.hide_hover();z,p=self.game.locate(uid);menu=tk.Menu(self,tearoff=False)
        menu.add_command(label=p.name+(" · Prop. "+self.game.label(p.owner_index) if p.owner_index is not None and p.owner_index!=self.game.active_index else ""),state="disabled")
        menu.add_command(label="Visualizza carta e ruling",command=lambda:self.open_ruling(uid))
        if not p.token and p.card.get("id"):
            menu.add_command(label="Ricerca carta",command=lambda:self.app.jump_research(p.card))
            from core.collection_data import eligible_commander
            if eligible_commander(p.card):menu.add_command(label="Mazzo tipico",command=lambda:self.app.jump_typical([p.card]))
            menu.add_command(label="Aggiorna dati carta",command=lambda:self.app.refresh_online([p.card],lambda:(self.art.paths.pop(p.card["id"],None),self.render())))
        self.add_token_menu(menu,p)
        menu.add_command(label="Crea pedina copia…",command=lambda:self.copy_dialog(p))
        if z in (HAND,COMMAND):menu.add_command(label="Gioca / risolvi",command=self.play)
        if z==HAND:menu.add_command(label="Scarta carta random dalla mano",command=lambda:self.do(self.game.discard_random))
        if z==FIELD:
            self.add_control_menu(menu,p,self.game.active_index);self.add_attachment_menu(menu,p)
            menu.add_command(label="Raggruppa con…",command=lambda:self.group_dialog(uid));self.add_separation_menu(menu,p);menu.add_command(label="Sposta nella griglia…",command=lambda:self.grid_dialog(uid))
            menu.add_command(label="TAP / STAP",command=self.tap);self.counter_choices(menu,p);menu.add_command(label="Attacca avversario",command=self.attack,state="normal" if self.game.public_players() else "disabled")
        menu.add_command(label="Altra faccia",command=self.flip_selected)
        sub=tk.Menu(menu,tearoff=False)
        for label,target,bottom in ((HAND,HAND,False),(FIELD,FIELD,False),(GRAVE,GRAVE,False),(EXILE,EXILE,False),(COMMAND,COMMAND,False),("Cima grimorio",LIBRARY,False),("Fondo grimorio",LIBRARY,True)):
            sub.add_command(label=label,command=lambda t=target,b=bottom:self.move_selected(t,b))
        self.library_position_menu(sub,p)
        if z==HAND and len(self.selected_ids)>1:
            for bottom,label in ((False,"Cima · ordine casuale"),(True,"Fondo · ordine casuale")):
                sub.add_command(label=label,command=lambda b=bottom:self.do(self.game.random_hand_to_library,list(self.selected_ids),b))
        menu.add_cascade(label="Sposta in…",menu=sub)
        try:menu.tk_popup(x,y)
        finally:menu.grab_release()
    def hide_hover(self):
        # The table has no automatic card/ruling popup: use the context menu.
        self.hover.hide()
    def browse(self,zone):
        if not self.game.turn:return self.do(self.game.require_started)
        self.hide_hover()
        if self.browser and self.browser.winfo_exists():self.browser.destroy()
        win=tk.Toplevel(self);win.title(zone+" · consulta carte");win.geometry(f"1150x{max(430,self.current_size()+155)}");self.browser=win;self.browser_zone=zone;self.browser_page=0
        f=self.frame(win,12);f.pack(fill="both",expand=True)
        row=self.frame(f);row.pack(fill="x")
        self.browser_search=tk.StringVar()
        ttk.Label(row,text="Cerca").pack(side="left");ttk.Entry(row,textvariable=self.browser_search).pack(side="left",fill="x",expand=True,padx=8)
        self.browser_label=ttk.Label(row,text="");self.browser_label.pack(side="left",padx=5)
        self.btn(row,"←",lambda:self.page_browser(-1)).pack(side="left");self.btn(row,"→",lambda:self.page_browser(1)).pack(side="left")
        self.browser_search.trace_add("write",lambda *_:self.search_browser())
        self.browser_loading=LoadingBanner(f,"Zona pronta");self.browser_loading.pack(fill="x")
        self.browser_lane=CardLane(f,self,zone,zone,HANDMAT,self.current_size());self.browser_lane.pack(fill="both",expand=True,pady=8)
        buttons=self.frame(f);buttons.pack(fill="x")
        self.add_buttons(buttons,[("In mano",lambda:self.move_selected(HAND)),("Sul campo",lambda:self.move_selected(FIELD)),("Cimitero",lambda:self.move_selected(GRAVE)),("Esilio",lambda:self.move_selected(EXILE)),("In cima",lambda:self.move_selected(LIBRARY)),("In fondo",lambda:self.move_selected(LIBRARY,True)),("Mescola",lambda:self.do(self.game.shuffle))])
        self.refresh_browser()
    def search_browser(self):self.browser_page=0;self.refresh_browser()
    def page_browser(self,delta):self.browser_page+=delta;self.refresh_browser()
    def refresh_browser(self):
        if not self.browser or not self.browser.winfo_exists():return
        query=self.browser_search.get().casefold();items=[p for p in self.game.zones[self.browser_zone] if query in p.name.casefold()]
        max_page=max(0,(len(items)-1)//12);self.browser_page=max(0,min(self.browser_page,max_page))
        self.browser_label["text"]=f"{self.browser_page+1}/{max_page+1} · {len(items)} carte"
        h=self.current_size();self.browser.minsize(720,h+155)
        self.browser_lane.set(items[self.browser_page*12:(self.browser_page+1)*12],h);self.art_progress()
    def show_log(self):
        win=tk.Toplevel(self);self.private_log=win;win.title("Registro del test");win.geometry("650x450");f=self.frame(win,10);f.pack(fill="both",expand=True)
        t=self.text(f,20);self.set_text(t,"\n".join(self.game.log),True)
        self.btn(f,"Aggiorna",lambda:self.set_text(t,"\n".join(self.game.log),True)).pack(fill="x",pady=5)
    def install_shortcuts(self):
        def walk(w):
            if w is not self and isinstance(w,tk.Toplevel):return
            tags=w.bindtags()
            if self.shortcut_tag not in tags:w.bindtags((self.shortcut_tag,*tags))
            for child in w.winfo_children():walk(child)
        walk(self)
    def key(self,e):
        if e.widget.winfo_toplevel()!=self or isinstance(e.widget,(tk.Entry,ttk.Entry,ttk.Combobox,tk.Text,ttk.Spinbox)) or e.state&0x000c or not self.game.configured:return
        k=e.keysym.lower();shift=bool(e.state&1)
        if not self.game.turn:
            if k=="m" and shift:self.mulligan();return "break"
            if k=="k":self.keep();return "break"
            return
        if shift:return
        actions={"d":lambda:self.do(self.game.draw),"space":lambda:self.do(self.game.next_turn,self.auto_draw.get()),"n":lambda:self.do(self.game.next_turn,self.auto_draw.get()),"t":self.tap,"g":lambda:self.move_selected(GRAVE),"x":lambda:self.move_selected(EXILE),"h":lambda:self.move_selected(HAND),"s":lambda:self.do(self.game.shuffle),"p":self.play,"f":self.flip_selected,"m":lambda:self.do(self.game.mill),"u":lambda:self.do(self.game.untap_all),"a":self.attack,"o":self.token,"c":self.counter,"r":lambda:self.do(self.game.discard_random),"e":lambda:self.do(self.game.next_phase)}
        action=actions.get(k)
        if action:
            if k in ("space","n"):
                now=e.time;last=getattr(self,"last_turn_key",-1000)
                if 0<=now-last<350:return "break"
                self.last_turn_key=now
            action();return "break"
    def restart(self):
        if messagebox.askyesno("Test mazzo","Ricominciare da una nuova mano iniziale?",parent=self):
            self.game.reset();self.token_requests.clear();self.token_pending.clear();self.selected_ids=[];self.faces={};self.close_ruling();self.hide_hover()
            for w in self.winfo_children():
                if isinstance(w,tk.Toplevel) and w.winfo_exists():w.destroy()
            self.browser=None;self.browser_lane=None
            self.render();self.after_idle(self.setup_ghosts)
    def close_visual(self):
        self.hide_hover();self.close_ruling();self.art.close()
        if hasattr(self,"shortcut_tag"):self.unbind_class(self.shortcut_tag,"<KeyPress>")
        if self.fit_job:self.after_cancel(self.fit_job);self.fit_job=None
        if self.drag_window:self.drag_window.destroy()
        self.destroy()
