"""Tk window for open-ended manual deck rehearsal."""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from shared.card_preview import PreviewPanel, HoverPreview
from practice.options import load_automation
from practice.rehearsal import Rehearsal, LIBRARY, HAND, FIELD, GRAVE, EXILE, COMMAND, ZONES

class TestWindow(tk.Toplevel):
    def __init__(self,app,name,fmt,entries):
        super().__init__(app)
        self.app=app;self.icons=app.icons;self.hover=HoverPreview(self,app.preview_service,self.icons);self.game=self.make_game(name,fmt,entries);self.title("Test mazzo · "+name);self.geometry("1340x860");self.minsize(1000,690)
        self.configure(bg="#10151e");self.selected_tree=None;self.reveal=False
        self.protocol("WM_DELETE_WINDOW",self.destroy)
        prefs=load_automation(app.db)
        self.draw_first=tk.BooleanVar(value=prefs["draw_first"]);self.auto_draw=tk.BooleanVar(value=prefs["auto_draw"]);self.free_mulligan=tk.BooleanVar(value=prefs["free_mulligan"])
        self.zone=tk.StringVar(value=COMMAND);self.dest=tk.StringVar(value=GRAVE)
        self.build(name,fmt);self.render()
    def make_game(self,name,fmt,entries):return Rehearsal(entries,fmt)
    def frame(self,p,padding=0):return ttk.Frame(p,padding=padding)
    def btn(self,p,text,fn,accent=False):
        return ttk.Button(p,text=text,command=fn,style="Accent.TButton" if accent else "TButton")
    def add_buttons(self,p,items):
        for label,cmd in items:self.btn(p,label,cmd).pack(side="left",padx=(0,4))
    def tree(self,parent,cols,widths):
        f=self.frame(parent);f.pack(fill="both",expand=True)
        t=ttk.Treeview(f,columns=cols,show="headings",selectmode="extended")
        bar=ttk.Scrollbar(f,orient="vertical",command=t.yview);t.configure(yscrollcommand=bar.set);bar.pack(side="right",fill="y");h=ttk.Scrollbar(f,orient="horizontal",command=t.xview);t.configure(xscrollcommand=h.set);h.pack(side="bottom",fill="x");t.pack(fill="both",expand=True)
        for c,w in zip(cols,widths):t.heading(c,text=c);t.column(c,width=w,minwidth=38,stretch=c in ("Carta","Tipo"))
        t.tag_configure("tapped",foreground="#f2bf75",background="#302f32")
        t.tag_configure("token",foreground="#80dcca")
        t.bind("<<TreeviewSelect>>",lambda e:self.select(t))
        return t
    def build(self,name,fmt):
        header=self.frame(self,12);header.pack(fill="x",padx=10,pady=(10,5))
        top=self.frame(header);top.pack(fill="x")
        ttk.Label(top,text="Test mazzo",style="Hero.TLabel").pack(side="left")
        ttk.Label(top,text="   "+name+"  ·  "+fmt,style="Head.TLabel").pack(side="left")
        self.btn(top,"Ricomincia",self.restart).pack(side="right")
        metrics=self.frame(header);metrics.pack(fill="x",pady=(12,0))
        self.turn_label=ttk.Label(metrics,text="",style="Metric.TLabel");self.turn_label.pack(side="left",padx=(0,16))
        self.life_label=ttk.Label(metrics,text="",style="Head.TLabel");self.life_label.pack(side="left")
        self.add_buttons(metrics,[("± vita",lambda:self.life("Tu"))])
        self.ghost_label=ttk.Label(metrics,text="",style="Head.TLabel");self.ghost_label.pack(side="left",padx=(15,5))
        self.add_buttons(metrics,[("± Ghost",lambda:self.life("Ghost"))])
        self.info_label=ttk.Label(metrics,text="",style="Muted.TLabel");self.info_label.pack(side="right")
        toolbar=self.frame(self,10);toolbar.pack(fill="x",padx=10,pady=4)
        line=self.frame(toolbar);line.pack(fill="x")
        self.mull_btn=self.btn(line,"Mulligan",self.mulligan);self.mull_btn.pack(side="left",padx=(0,4))
        self.keep_btn=self.btn(line,"Tieni mano",self.keep,True);self.keep_btn.pack(side="left",padx=(0,12))
        self.turn_btn=self.btn(line,"Prossimo turno (STAP + pesca)",lambda:self.do(self.game.next_turn,self.auto_draw.get()),True);self.turn_btn.pack(side="left",padx=(0,4))
        self.add_buttons(line,[("Pesca",lambda:self.do(self.game.draw)),("Pesca N",self.draw_n),("Prossima fase",lambda:self.do(self.game.next_phase)),("STAP tutti",lambda:self.do(self.game.untap_all))])
        opts=self.frame(toolbar);opts.pack(fill="x",pady=(8,0))
        self.free_check=ttk.Checkbutton(opts,text="Primo mulligan gratuito",variable=self.free_mulligan);self.free_check.pack(side="left")
        self.first_check=ttk.Checkbutton(opts,text="Pesca automaticamente dopo Tieni mano",variable=self.draw_first);self.first_check.pack(side="left",padx=12)
        ttk.Checkbutton(opts,text="Pesca automatica ai nuovi turni",variable=self.auto_draw).pack(side="left")
        self.opening=ttk.Label(opts,text="",style="Muted.TLabel");self.opening.pack(side="right")
        board=ttk.Panedwindow(self,orient="horizontal");board.pack(fill="both",expand=True,padx=10,pady=4)
        left=self.frame(board,9);center=self.frame(board,9);right=self.frame(board,9);board.add(left,weight=2);board.add(center,weight=4);board.add(right,weight=2)
        self.hand_title=ttk.Label(left,text="Mano",style="Head.TLabel");self.hand_title.pack(anchor="w",pady=(0,6))
        self.hand=self.tree(left,("Carta","Mana"),(180,75))
        self.icons.tree_column(self.hand,"Mana",105)
        self.hover.bind(self.hand,self.hover_card)
        self.hand.bind("<Double-1>",lambda e:self.play())
        self.btn(left,"Gioca / risolvi carta selezionata",self.play,True).pack(fill="x",pady=(6,0))
        self.field_title=ttk.Label(center,text="Campo",style="Head.TLabel");self.field_title.pack(anchor="w",pady=(0,6))
        self.field=self.tree(center,("Carta","Tipo","Stato","Segnalini"),(180,150,76,108))
        self.hover.bind(self.field,self.hover_card)
        self.field.bind("<Double-1>",lambda e:self.tap())
        field_actions=self.frame(center);field_actions.pack(fill="x",pady=(6,4))
        self.add_buttons(field_actions,[("TAP / STAP",self.tap),("Crea pedina",self.token),("Segnalini",self.counter),("Attacca Ghost",self.attack)])
        move=self.frame(center);move.pack(fill="x")
        ttk.Combobox(move,textvariable=self.dest,values=(HAND,FIELD,GRAVE,EXILE,COMMAND,"Cima biblioteca","Fondo biblioteca"),state="readonly",width=17).pack(side="left",padx=(0,5))
        self.btn(move,"Sposta selezione",self.move).pack(side="left")
        ttk.Label(right,text="Altre zone",style="Head.TLabel").pack(anchor="w",pady=(0,6))
        self.zone_select=ttk.Combobox(right,textvariable=self.zone,values=(COMMAND,GRAVE,EXILE,LIBRARY),state="readonly")
        self.zone_select.pack(fill="x",pady=(0,5));self.zone_select.bind("<<ComboboxSelected>>",lambda e:self.change_zone())
        self.zone_count=ttk.Label(right,text="",style="Muted.TLabel");self.zone_count.pack(anchor="w",pady=(0,5))
        self.other=self.tree(right,("Carta","Info"),(170,105))
        self.icons.tree_column(self.other,None,105)
        self.hover.bind(self.other,self.hover_card)
        self.other.bind("<Double-1>",lambda e:self.play() if self.zone.get()==COMMAND else None)
        rr=self.frame(right);rr.pack(fill="x",pady=(6,4))
        self.btn(rr,"Rivela / nascondi",self.toggle_reveal).pack(side="left",padx=(0,4))
        self.btn(rr,"Mescola",lambda:self.do(self.game.shuffle)).pack(side="left")
        self.btn(right,"Macina N carte",self.mill).pack(fill="x")
        mana=self.frame(self,9);mana.pack(fill="x",padx=10,pady=3)
        ttk.Label(mana,text="Mana manuale",style="Head.TLabel").pack(side="left",padx=(0,8))
        self.mana_labels={}
        for color,label in zip("WUBRGC",("W","U","B","R","G","C")):
            fr=self.frame(mana);fr.pack(side="left",padx=5)
            self.btn(fr,"−",lambda c=color:self.mana(c,-1)).pack(side="left")
            self.mana_labels[color]=ttk.Label(fr,text="0",image=self.icons.icon(color),compound="left",anchor="center");self.mana_labels[color].pack(side="left")
            self.btn(fr,"+",lambda c=color:self.mana(c,1)).pack(side="left")
        bottom=ttk.Panedwindow(self,orient="horizontal");bottom.pack(fill="x",padx=10,pady=(3,10))
        details=self.frame(bottom,8);log=self.frame(bottom,8);bottom.add(details,weight=2);bottom.add(log,weight=2)
        self.preview=PreviewPanel(details,self.app.preview_service,self.icons);self.preview.pack(fill="both",expand=True)
        ttk.Label(log,text="Registro del test",style="Head.TLabel").pack(anchor="w")
        self.log_text=self.text(log,8)
    def text(self,parent,height):
        f=self.frame(parent);f.pack(fill="both",expand=True,pady=(5,0))
        t=tk.Text(f,height=height,bg="#222f40",fg="#edf3fb",font=("Segoe UI",10),relief="flat",wrap="word",padx=6,pady=5,state="disabled")
        bar=ttk.Scrollbar(f,orient="vertical",command=t.yview);t.configure(yscrollcommand=bar.set);bar.pack(side="right",fill="y");t.pack(fill="both",expand=True);return t
    def set_text(self,t,text,scroll=False):
        t.configure(state="normal");t.delete("1.0","end");t.insert("1.0",text);t.configure(state="disabled")
        if scroll:t.see("end")
    def choose(self):
        if not self.selected_tree:return []
        return [int(i) for i in self.selected_tree.selection()]
    def select(self,t):
        if not t.selection():return
        self.selected_tree=t
        for other in (self.hand,self.field,self.other):
            if other is not t and other.selection():other.selection_remove(*other.selection())
        try:z,p=self.game.locate(int(t.selection()[0]))
        except ValueError:return
        info=""
        if p.commander:info=f"Tassa prossimo lancio: +{2*p.casts} · danni comandante al Ghost: {self.game.commander_damage.get(p.uid,0)}"
        self.preview.show(self.piece_card(p),info,sequence=[self.piece_card(x) for x in self.game.zones[z]])
    def piece_card(self,p):
        return {**p.card,"_nav_uid":p.uid,**({"is_token":True} if p.token else {})}
    def hover_card(self,row):
        try:return self.piece_card(self.game.locate(int(row))[1])
        except ValueError:return None
    def fill(self,t,items,zone):
        keep=set(t.selection());t.delete(*t.get_children())
        for p in items:
            if zone==HAND:values=(p.name,p.card.get("mana",""))
            elif zone==FIELD:
                flags="TAP" if p.tapped else "STAP"
                tags=", ".join(f"{n}: {v}" for n,v in p.counters.items())
                cardtype=p.card.get("type","")+(" "+p.card["pt"] if p.card.get("pt") else "")
                values=(p.name,cardtype,flags,tags)
            else:values=(p.name,f"Tassa +{2*p.casts}" if p.commander else "")
            t.insert("","end",iid=str(p.uid),image=self.icons.strip(p.card.get("mana","")) if zone!=FIELD else "",values=values,tags=("tapped",) if p.tapped else ("token",) if p.token else ())
        surviving=[i for i in keep if t.exists(i)]
        if surviving:t.selection_set(surviving)
    def render(self):
        g=self.game
        self.turn_label["text"]=f"Turno {g.turn} · {g.phase}" if g.turn else "Prepartita"
        self.life_label["text"]=f"Tu  {g.player_life} PV";self.ghost_label["text"]=f"Ghost  {g.ghost_life} PV"+(" · sconfitto" if g.ghost_life<=0 or any(d>=21 for d in g.commander_damage.values()) and g.fmt=="Commander" else "")
        self.info_label["text"]=f"Biblioteca: {len(g.zones[LIBRARY])}  ·  Terre giocate: {g.land_plays}"
        self.hand_title["text"]=f"Mano  ({len(g.zones[HAND])})";self.field_title["text"]=f"Campo  ({len(g.zones[FIELD])})"
        self.fill(self.hand,g.zones[HAND],HAND);self.fill(self.field,g.zones[FIELD],FIELD)
        z=self.zone.get();self.zone_count["text"]=f"{z}: {len(g.zones[z])} carte"+(" · nascosta" if z==LIBRARY and not self.reveal else "")
        self.fill(self.other,g.zones[z] if z!=LIBRARY or self.reveal else [],z)
        for c,label in self.mana_labels.items():label["text"]=str(g.mana[c])
        self.opening["text"]=(f"Seleziona {g.bottom_due} carte da mettere in fondo" if g.bottom_due else f"Mulligan: {g.mulligans}") if not g.turn else "Ghost passivo · effetti manuali"
        self.mull_btn.state(["disabled"] if g.turn else ["!disabled"]);self.keep_btn.state(["disabled"] if g.turn else ["!disabled"])
        self.free_check.state(["disabled"] if g.turn or g.mulligans else ["!disabled"])
        self.first_check.state(["disabled"] if g.turn else ["!disabled"]);self.turn_btn.state(["!disabled"] if g.turn else ["disabled"])
        self.set_text(self.log_text,"\n".join(g.log[-100:]),True)
    def do(self,fn,*args):
        try:fn(*args)
        except ValueError as e:messagebox.showinfo("Test mazzo",str(e),parent=self)
        self.render()
    def selected(self,zone=None):
        ids=self.choose()
        if not ids:raise ValueError("Seleziona una o più carte.")
        if zone and any(self.game.locate(i)[0]!=zone for i in ids):raise ValueError(f"Seleziona una carta nella zona {zone}.")
        return ids
    def execute_selected(self,fn,zone=None):
        def run():
            ids=self.selected(zone)
            for i in ids:fn(i)
        self.do(run)
    def mulligan(self):self.do(self.game.mulligan,self.free_mulligan.get())
    def keep(self):
        ids=[int(i) for i in self.hand.selection()] if self.game.bottom_due else []
        self.do(self.game.keep,ids,self.draw_first.get())
    def play(self):self.execute_selected(self.game.play)
    def tap(self):self.execute_selected(self.game.toggle_tap,FIELD)
    def move(self):
        target=self.dest.get();bottom=target=="Fondo biblioteca"
        if target in ("Cima biblioteca","Fondo biblioteca"):target=LIBRARY
        self.execute_selected(lambda uid:self.game.move(uid,target,bottom))
        if target==LIBRARY:self.reveal=False;self.render()
    def draw_n(self):
        n=simpledialog.askinteger("Pesca","Numero di carte:",minvalue=1,maxvalue=100,parent=self)
        if n:self.do(self.game.draw,n)
    def mill(self):
        n=simpledialog.askinteger("Macina","Numero di carte:",minvalue=1,maxvalue=100,parent=self)
        if n:self.do(self.game.mill,n)
    def toggle_reveal(self):
        if self.zone.get()!=LIBRARY:self.zone.set(LIBRARY)
        if not self.game.turn:messagebox.showinfo("Test mazzo","Prima tieni la mano.",parent=self);return
        self.reveal=not self.reveal;self.render()
    def change_zone(self):
        self.reveal=False;self.render()
    def token(self):
        if not self.game.turn:return self.do(self.game.require_started)
        win=tk.Toplevel(self);win.title("Crea pedina");win.transient(self);win.grab_set()
        f=self.frame(win,15);f.pack(fill="both",expand=True)
        fields=[]
        for label,default in (("Nome","Soldato"),("Tipo","Token Creature — Soldier"),("Forza/Costituzione","1/1"),("Quantità","1")):
            ttk.Label(f,text=label).pack(anchor="w");v=tk.StringVar(value=default);ttk.Entry(f,textvariable=v,width=34).pack(fill="x",pady=(3,8));fields.append(v)
        def create():
            try:
                self.create_manual_token(fields[0].get(),fields[1].get(),fields[2].get(),int(fields[3].get()))
            except ValueError as e:messagebox.showinfo("Pedina",str(e),parent=win);return
            win.destroy();self.render()
        self.btn(f,"Crea sul campo",create,True).pack(fill="x")
    def create_manual_token(self,name,kind,pt,qty):self.game.token(name,kind,pt,qty)
    def counter(self):
        try:ids=self.selected(FIELD)
        except ValueError as e:return messagebox.showinfo("Segnalini",str(e),parent=self)
        win=tk.Toplevel(self);win.title("Segnalini");win.transient(self);win.grab_set()
        f=self.frame(win,14);f.pack(fill="both",expand=True)
        existing=self.frame(f);existing.pack(fill="x")
        def update():
            for child in existing.winfo_children():child.destroy()
            for uid in ids:
                _,p=self.game.locate(uid)
                ttk.Label(existing,text=p.name,style="Head.TLabel").pack(anchor="w",pady=(4,2))
                for label,value in p.counters.items():
                    r=self.frame(existing);r.pack(fill="x",pady=2)
                    ttk.Label(r,text=f"{label} · {value}").pack(side="left",expand=True,fill="x")
                    self.btn(r,"−1",lambda i=uid,l=label:change(i,l,-1)).pack(side="right")
                    self.btn(r,"+1",lambda i=uid,l=label:change(i,l,1)).pack(side="right",padx=4)
        def change(uid,label,delta):self.do(self.game.counter,uid,label,delta);update()
        ttk.Label(f,text="Tipo di segnalino").pack(anchor="w",pady=(8,2))
        name=tk.StringVar(value="+1/+1");ttk.Entry(f,textvariable=name,width=32).pack(fill="x")
        qty=tk.StringVar(value="1");ttk.Spinbox(f,from_=1,to=999,textvariable=qty,width=8).pack(anchor="w",pady=6)
        def apply(sign):
            try:
                n=int(qty.get())
                if n<1 or n>999:raise ValueError("Quantità da 1 a 999.")
                for uid in ids:self.game.counter(uid,name.get(),sign*n)
                self.render();update()
            except ValueError as e:messagebox.showinfo("Segnalini",str(e),parent=win)
        actions=self.frame(f);actions.pack(fill="x")
        self.btn(actions,"Rimuovi",lambda:apply(-1)).pack(side="left")
        self.btn(actions,"Aggiungi",lambda:apply(1),True).pack(side="left",padx=6)
        self.btn(actions,"Chiudi",win.destroy).pack(side="right");update()
    def life(self,who):
        delta=simpledialog.askinteger("Punti vita",f"Variazione PV {who} (es. -3 o 5):",parent=self)
        if delta is not None:self.do(self.game.life,who,delta)
    def attack(self):
        try:ids=self.selected(FIELD)
        except ValueError as e:return messagebox.showinfo("Attacco",str(e),parent=self)
        for i in ids:
            p=self.game.locate(i)[1]
            damage=simpledialog.askinteger("Danno al Ghost",f"Danno inflitto da {p.name}:",minvalue=0,maxvalue=10000,parent=self)
            if damage is None:break
            vigil=messagebox.askyesno("Attacco","Attacca senza TAPpare (cautela)?",parent=self)
            self.do(self.game.attack,i,damage,vigil)
    def mana(self,c,delta):
        def run():
            self.game.require_started();self.game.mana[c]=max(0,self.game.mana[c]+delta)
        self.do(run)
    def restart(self):
        if messagebox.askyesno("Test mazzo","Ricominciare da una nuova mano iniziale?",parent=self):
            self.game.reset();self.reveal=False;self.selected_tree=None;self.zone.set(COMMAND);self.preview.clear();self.render()
