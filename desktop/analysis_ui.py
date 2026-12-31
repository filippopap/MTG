"""Desktop counterpart of the web deck analysis panel."""
import tkinter as tk
from tkinter import ttk,messagebox,filedialog,simpledialog
import webbrowser
from datetime import datetime
from services.deck_power import evaluate,BRACKETS
from services import brackets as bracket_service
from services.power_scores import PROVIDERS,PROVIDER_URLS,PROVIDER_MAX, fingerprint
from services.rule0 import render_rule0
from io import BytesIO
from PIL import Image, ImageTk
from shared.card_preview import PreviewPanel
from shared.image_render import render_photo

BG="#10151e";PANEL="#192230";FIELD="#222f40";TEXT="#edf3fb";ACCENT="#6edbc0";MUTED="#9aa9bd"
class AnalysisWindow(tk.Toplevel):
    def __init__(self,studio,did,deck,entries):
        super().__init__(studio);self.studio=studio;self.did=did;self.deck=deck;self.entries=entries
        self.service=studio.power_scores;self.remote=studio.spellbook.cached(entries,allow_stale=True)
        self.title("Power level, bracket e combo · "+deck["name"]);self.geometry("1180x760");self.minsize(750,500);self.transient(studio)
        self.configure(bg=PANEL);self.working=False;self.cards={c["id"]:c for c,z,q in entries};self.combo_rows=[]
        studio.secondary_navigation(self);top=studio.frame(self,padding=10);top.pack(fill="x")
        ttk.Label(top,text=deck["name"],style="Hero.TLabel").pack(side="left")
        self.status=ttk.Label(top,text="",style="Muted.TLabel");self.status.pack(side="right")
        self.nb=ttk.Notebook(self);self.nb.pack(fill="both",expand=True,padx=10,pady=(0,10))
        self.power=studio.frame(self.nb,padding=10);self.bracket=studio.frame(self.nb,padding=10);self.combo=studio.frame(self.nb,padding=10)
        self.nb.add(self.power,text="Power level");self.nb.add(self.bracket,text="Bracket");self.nb.add(self.combo,text="Combo");self.near=studio.frame(self.nb,padding=10);self.nb.add(self.near,text="Suggerisci combo");self.wins=studio.frame(self.nb,padding=10);self.nb.add(self.wins,text="Win condition");self.rule0=studio.frame(self.nb,padding=10);self.nb.add(self.rule0,text="Rule 0")
        self.build_power();self.build_bracket();self.build_combos();self.build_near();self.win_text=self.text(self.wins);self.build_rule0();self.refresh();self.after(1500,self.watch_auto)
    def watch_auto(self):
        if not self.winfo_exists():return
        if not self.working:
            remote=self.studio.spellbook.cached(self.entries,allow_stale=True)
            if remote and remote!=self.remote:self.remote=remote;self.refresh()
        self.after(2000,self.watch_auto)
    def button(self,parent,text,fn,accent=False):return self.studio.button(parent,text,fn,accent)
    def text(self,parent):
        f=self.studio.frame(parent);f.pack(fill="both",expand=True)
        bar=ttk.Scrollbar(f);bar.pack(side="right",fill="y")
        text=tk.Text(f,wrap="word",bg=FIELD,fg=TEXT,insertbackground=TEXT,padx=12,pady=10,yscrollcommand=bar.set,font=("Segoe UI",11),state="disabled")
        text.pack(fill="both",expand=True);bar.configure(command=text.yview)
        text.tag_configure("title",foreground=ACCENT,font=("Segoe UI",15,"bold"),spacing1=8,spacing3=5)
        text.tag_configure("heading",foreground="#bde3dc",font=("Segoe UI",11,"bold"),spacing1=8,spacing3=4)
        text.tag_configure("result",foreground="#9ae7ba",spacing1=2,spacing3=3)
        return text
    def write(self,text,lines):
        text.configure(state="normal");text.delete("1.0","end")
        for value,tag in lines:
            if tag:text.insert("end",str(value)+"\n",tag)
            else:self.studio.icons.insert(text,str(value)+"\n")
        text.configure(state="disabled");text.yview_moveto(0)
    def build_power(self):
        self.score_panel=self.studio.frame(self.power);self.score_panel.pack(fill="x")
        self.score_rows={};self.expanded=set()
        for key,name in [("local","Power locale · MTG Deck Studio"),("consistency","Consistenza iniziale · MTG Deck Studio"),*PROVIDERS.items()]:
            box=self.studio.frame(self.score_panel,padding=6);box.pack(fill="x",pady=3)
            row=self.studio.frame(box);row.pack(fill="x")
            ttk.Label(row,text=name,style="Head.TLabel").pack(side="left")
            value=ttk.Label(row,text="—",style="Metric.TLabel");value.pack(side="left",padx=18)
            toggle=self.button(row,"Dettagli ▾",lambda k=key:self.toggle_score(k));toggle.pack(side="right",padx=4)
            btn=None
            if key in PROVIDERS:btn=self.button(row,"Calcola",lambda k=key:self.calculate(k),True);btn.pack(side="right",padx=4)
            detail=ttk.Label(box,text="",justify="left",wraplength=950,style="Muted.TLabel")
            self.score_rows[key]=(value,toggle,btn,detail)
            if key in PROVIDERS:
                link=self.button(box,"Fonte ↗",lambda k=key:self.open_provider(k));link.pack_forget()
                self.score_rows[key]+=(link,)
    def toggle_score(self,key):
        row=self.score_rows[key];detail=row[3]
        if key in self.expanded:
            self.expanded.remove(key);detail.pack_forget();row[1].configure(text="Dettagli ▾")
            if len(row)>4:row[4].pack_forget()
        else:
            self.expanded.add(key);detail.pack(fill="x",pady=5);row[1].configure(text="Dettagli ▴")
            if len(row)>4:row[4].pack(anchor="w")
    def build_rule0(self):
        bar=self.studio.frame(self.rule0);bar.pack(fill="x",pady=(0,8))
        self.button(bar,"Scarica PNG",self.download_rule0,True).pack(side="right")
        ttk.Label(bar,text="Etichetta per la conversazione prepartita",style="Head.TLabel").pack(side="left")
        self.rule_preview=ttk.Label(self.rule0,anchor="center");self.rule_preview.pack(fill="both",expand=True)
        self.rule0.bind("<Configure>",lambda e:self.preview_rule0())
    def preview_rule0(self):
        if not hasattr(self,"rule_bytes"):return
        image=Image.open(BytesIO(self.rule_bytes));image.thumbnail((max(120,self.rule0.winfo_width()-30),max(120,self.rule0.winfo_height()-65)))
        self.rule_image=ImageTk.PhotoImage(image,master=self);self.rule_preview.configure(image=self.rule_image)
    def update_rule0(self):
        self.rule_bytes=render_rule0(self.deck["name"],self.entries,self.a,self.scores);self.preview_rule0()
    def download_rule0(self):
        if fingerprint(self.studio.db.deck_entries(self.did))!=fingerprint(self.entries):messagebox.showinfo("Rule 0","Il mazzo è cambiato. Riapri la schermata.",parent=self);return
        path=filedialog.asksaveasfilename(parent=self,defaultextension=".png",initialfile="Rule0_"+str(self.did)+".png",filetypes=[("Immagine PNG","*.png")])
        if path:
            try:
                with open(path,"wb") as file:file.write(self.rule_bytes)
                self.status["text"]="Etichetta PNG salvata"
            except OSError as exc:messagebox.showerror("Rule 0",str(exc),parent=self)
    def build_bracket(self):
        top=self.studio.frame(self.bracket);top.pack(fill="x",pady=(0,8))
        self.button(top,"Calcola bracket suggerito",self.fetch,True).pack(side="left",padx=4)
        owner=self.studio.db.rows("SELECT scope FROM web_deck_owner WHERE deck_id=?",(self.did,))
        if not owner or owner[0]["scope"]=="owner":
            self.button(top,"Imposta / riconferma dichiarato",self.declare_bracket).pack(side="left",padx=4)
            self.button(top,"Rimuovi dichiarato",lambda:self.save_bracket(None)).pack(side="left",padx=4)
        self.bracket_text=self.text(self.bracket)
    def declare_bracket(self):
        value=simpledialog.askinteger("Bracket dichiarato","Scegli il bracket (1–5):\n"+"\n".join(f"{n} · {name}" for n,name in BRACKETS.items()),parent=self,minvalue=1,maxvalue=5,initialvalue=self.a["brackets"]["declared"] or 2)
        if value is not None:self.save_bracket(value)
    def save_bracket(self,value):
        db=self.studio.db
        with db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            owner=con.execute("SELECT scope FROM web_deck_owner WHERE deck_id=?",(self.did,)).fetchone()
            fmt=con.execute("SELECT format FROM decks WHERE id=?",(self.did,)).fetchone()
            if (owner and owner["scope"]!="owner") or not fmt or fmt["format"]!="Commander" or fingerprint(db.deck_entries(self.did))!=fingerprint(self.entries):
                messagebox.showwarning("Bracket","Mazzo cambiato o non appartenente al proprietario desktop. Riapri l'analisi.",parent=self);return
            if bracket_service.save(con,self.did,value,self.entries,"Desktop (proprietario)"):
                con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(self.did,))
                con.execute("INSERT INTO web_deck_history(deck_id,actor,action,description) VALUES(?,?,?,?)",(self.did,"Desktop (proprietario)","Bracket dichiarato","Rimosso" if value is None else f"Bracket {value} confermato"))
        self.refresh()
        if self.studio.deck==self.did:self.studio.refresh_entries()
    def build_near(self):
        bar=self.studio.frame(self.near);bar.pack(fill="x")
        self.button(bar,"Analizza combo",self.fetch,True).pack(side="left")
        self.button(bar,"Aggiungi alla Maybeboard",lambda:self.add_near("Maybeboard")).pack(side="left",padx=4)
        self.button(bar,"Aggiungi al Main",lambda:self.add_near("Mazzo")).pack(side="left",padx=4)
        self.button(bar,"Apri su Commander Spellbook",self.open_near).pack(side="right",padx=4)
        filters=self.studio.frame(self.near);filters.pack(fill="x",pady=(5,0))
        ttk.Label(filters,text="Carte coinvolte").pack(side="left")
        self.near_size=tk.StringVar(value="Tutte")
        self.near_filter=ttk.Combobox(filters,textvariable=self.near_size,values=("Tutte",),state="readonly",width=12)
        self.near_filter.pack(side="left",padx=6);self.near_filter.bind("<<ComboboxSelected>>",lambda e:self.fill_near())
        ttk.Label(filters,text="Mancanti").pack(side="left",padx=(8,0))
        self.near_missing=tk.StringVar(value="Tutte")
        self.near_missing_filter=ttk.Combobox(filters,textvariable=self.near_missing,values=("Tutte",),state="readonly",width=8)
        self.near_missing_filter.pack(side="left",padx=6);self.near_missing_filter.bind("<<ComboboxSelected>>",lambda e:self.fill_near())
        self.near_only_collection=tk.BooleanVar(value=False)
        ttk.Checkbutton(filters,text="Solo completabili dalla collezione",variable=self.near_only_collection,command=self.fill_near).pack(side="left",padx=6)
        self.near_count=ttk.Label(filters,text="",style="Muted.TLabel");self.near_count.pack(side="left",padx=8)
        self.near_list=tk.Listbox(self.near,bg=FIELD,fg=TEXT,selectbackground=ACCENT,selectforeground=BG,height=6)
        self.near_list.pack(fill="x",pady=8)
        legend=self.studio.frame(self.near);legend.pack(fill="x")
        tk.Label(legend,text="● Presente nel Main / Commander",fg="#9ae7ba",bg=PANEL).pack(side="left")
        tk.Label(legend,text="● Da aggiungere",fg="#ff9da7",bg=PANEL).pack(side="left",padx=12)
        body=ttk.Panedwindow(self.near,orient="horizontal");body.pack(fill="both",expand=True)
        left=self.studio.frame(body);right=self.studio.frame(body);body.add(left,weight=1);body.add(right,weight=2)
        canvas=tk.Canvas(left,bg=PANEL,highlightthickness=0,width=290);canvas.pack(side="left",fill="both",expand=True)
        scroll=ttk.Scrollbar(left,command=canvas.yview);scroll.pack(side="right",fill="y");canvas.configure(yscrollcommand=scroll.set)
        self.near_art=self.studio.frame(canvas);window=canvas.create_window(0,0,anchor="nw",window=self.near_art)
        self.near_art.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")));canvas.bind("<Configure>",lambda e:canvas.itemconfigure(window,width=e.width))
        self.near_canvas=canvas;self.near_cards={};self.near_attempted=set();self.near_rendered=None
        self.near_details=self.text(right)
        self.near_list.bind("<<ListboxSelect>>",lambda e:self.near_detail())
        self.nb.bind("<<NotebookTabChanged>>",lambda e:self.near_detail() if self.nb.select()==str(self.near) else None,add="+")
    def open_near(self):
        rows=self.near_list.curselection()
        if rows and self.near_rows[rows[0]].get("link"):webbrowser.open(self.near_rows[rows[0]]["link"])
    def near_detail(self):
        from services.combo_model import key
        from services.combo_cards import resolve_combo_cards
        selected=self.near_list.curselection()
        if not selected or self.nb.select()!=str(self.near):return
        c=self.near_rows[selected[0]]
        for w in self.near_art.winfo_children():w.destroy()
        self.near_canvas.yview_moveto(0)
        self.near_art.columnconfigure(0,weight=1);self.near_art.columnconfigure(1,weight=1)
        missing={key(m["name"]):m["quantity"] for m in c.get("missing",[])};fetch=[];owned=self.studio.collection.counts()
        for i,u in enumerate(c["uses"]):
            n=key(u["name"]);absent=missing.get(n,0);card=self.cards.get(u.get("card_id")) or self.near_cards.get(n) or self.studio.db.find(u["name"])
            bg,fg=("#482a32","#ff9da7") if absent else ("#193e37","#9ae7ba")
            box=tk.Frame(self.near_art,bg=bg,highlightthickness=1,highlightbackground=fg,padx=4,pady=4);box.grid(row=i//2,column=i%2,sticky="nsew",padx=3,pady=3)
            b=self.button(box,u["name"],lambda card=card:self.details(card));b.configure(compound="top",width=13);b.pack()
            if card:self.watch_art(b,self.studio.preview_service.request_art(card))
            else:
                b.state(["disabled"])
                if n not in self.near_attempted:fetch.append(u["name"]);self.near_attempted.add(n)
            label=f'{u.get("quantity",1)}× {u["name"]}' if u.get("quantity",1)>1 else u["name"]
            tk.Label(box,text=label+"\n"+(f"Da aggiungere · {absent}" if absent else "Presente"),fg=fg,bg=bg,wraplength=135,justify="center").pack()
            if absent:
                status="Collezione non verificata" if not card else "✓ In collezione" if owned.get(card["id"],0)>0 else "○ Non in collezione"
                tk.Label(box,text=status,fg="#9ae7ba" if card and owned.get(card["id"],0)>0 else "#ffb6bf" if card else MUTED,bg=bg,wraplength=135).pack()
            if u.get("zone_labels"):tk.Label(box,text=" / ".join(u["zone_labels"]),fg=TEXT,bg=bg,wraplength=135).pack()
            if u.get("must_be_commander"):tk.Label(box,text="Deve essere il commander",fg=TEXT,bg=bg,wraplength=135).pack()
        lines=[(" + ".join(u["name"] for u in c["uses"]),"heading"),(f"Mancanti: {c['missing_count']}/{c['pieces']} · {c['missing_percent']:g}% · Efficienza: {c['efficiency']:.0%} · Mana indicativo: {c['estimated_mana']}",None),("Carte da aggiungere: "+", ".join(m["name"] for m in c["missing"]),None)]
        lines.extend(self.combo_lines(c));self.write(self.near_details,lines)
        if fetch:
            def done(result):
                if not self.winfo_exists():return
                self.near_cards.update({key(n):card for n,card in result["cards"].items()})
                if result.get("error"):self.status["text"]=result["error"]
                self.near_detail()
            self.studio.run_job("Caricamento carte combo…",lambda:resolve_combo_cards(self.studio.db,self.studio.api,fetch),done,scope=self.studio.editor_loading)
    def fill_near(self):
        self.cards={c["id"]:c for c,z,q in self.entries}
        from services.combo_model import collection_completion
        candidates=collection_completion(self.studio.db,self.a["combo_evaluation"]["near"],self.studio.collection.counts())
        sizes=["Tutte",*[str(n)+" carte" for n in sorted({c["pieces"] for c in candidates if c["pieces"]>=2})]]
        self.near_filter.configure(values=sizes)
        if self.near_size.get() not in sizes:self.near_size.set("Tutte")
        missing_sizes=["Tutte",*[str(n) for n in sorted({c["missing_count"] for c in candidates})]]
        self.near_missing_filter.configure(values=missing_sizes)
        if self.near_missing.get() not in missing_sizes:self.near_missing.set("Tutte")
        selected=self.near_size.get();missing=self.near_missing.get()
        self.near_rows=[c for c in candidates if (selected=="Tutte" or str(c["pieces"])+" carte"==selected) and (missing=="Tutte" or str(c["missing_count"])==missing) and (not self.near_only_collection.get() or c["collection_completable"])]
        self.near_count.configure(text=f"{len(self.near_rows)} suggerimenti")
        self.near_list.delete(0,"end")
        for c in self.near_rows:self.near_list.insert("end",f'Bracket {c.get("bracket") or "—"} · {c["missing_percent"]:g}% mancanti ({c["missing_count"]}/{c["pieces"]}) · '+", ".join(m["name"] for m in c["missing"])+" · "+", ".join(c["results"]))
        if self.near_rows:self.near_list.selection_set(0);self.near_detail()
        else:
            for w in self.near_art.winfo_children():w.destroy()
            self.write(self.near_details,[("Nessuna combo corrisponde al filtro." if candidates else "Nessuna combo concreta da completare rilevata.",None)])
        lines=[("Win condition rilevate","title"),("Le chiusure potenziali non sono vittorie garantite.",None)]
        for w in self.a["wincons"]:lines.extend([(w["label"]+" · "+w["certainty"],"heading"),(" + ".join(w["cards"]),None)])
        self.write(self.win_text,lines)
    def add_near(self,zone):
        from core.collection_data import candidate_error,context_for,norm
        selected=self.near_list.curselection()
        if not selected or self.working:return
        c=self.near_rows[selected[0]]
        if zone=="Mazzo" and not messagebox.askyesno("Completa combo","Aggiungere al Main? Potrebbero essere necessari dei tagli.",parent=self):return
        db=self.studio.db;entries=self.entries
        def work():
            if fingerprint(db.deck_entries(self.did))!=fingerprint(entries):raise ValueError("Mazzo cambiato: riapri l'analisi.")
            additions=[];candidate=list(entries)
            for m in c["missing"]:
                card=db.find(m["name"])
                if not card:
                    cards=self.studio.api.resolve([m["name"]]);card=next((x for x in cards if norm(x["name"])==norm(m["name"])),None)
                    if card:db.upsert([card])
                if not card:raise ValueError("Carta non risolta: "+m["name"])
                if card.get("legalities",{}).get("commander")!="legal":raise ValueError("Carta non legale in Commander: "+card["name"])
                n=m["quantity"];existing=next((q for x,z,q in candidate if x["id"]==card["id"] and z==zone),0)
                if zone=="Maybeboard":n=max(0,n-existing)
                if not n:continue
                err=candidate_error(card,context_for(candidate,"Commander",zone),n)
                if err:raise ValueError(err)
                additions.append((card["id"],zone,n));candidate.append((card,zone,n))
            if fingerprint(db.deck_entries(self.did))!=fingerprint(entries):raise ValueError("Mazzo cambiato: riapri l'analisi.")
            db.add_many(self.did,additions);return db.deck_entries(self.did)
        def done(e):
            self.studio.spellbook.seed(e,self.remote);self.entries=e;self.remote=self.studio.spellbook.cached(e,allow_stale=True);self.refresh()
            if self.studio.deck==self.did:self.studio.refresh_entries()
        self.job("Aggiunta carte combo…",work,done)
    def bulk_catalog(self):
        bulk=self.studio.spellbook.bulk
        bulk.start()
        def poll():
            if not self.winfo_exists():return
            r=bulk.status()
            if r["running"]:
                self.status["text"]=f"Importazione Spellbook: {r['processed']:,} varianti";self.after(1000,poll)
            elif r["error"]:self.status["text"]="Importazione non riuscita: "+r["error"]
            else:self.status["text"]=f"Catalogo locale: {r['catalog']['count']:,} varianti. Premi Analizza combo."
        poll()
    def build_combos(self):
        top=self.studio.frame(self.combo);top.pack(fill="x",pady=(0,6))
        self.fetch_btn=self.button(top,"Analizza combo",self.fetch,True);self.fetch_btn.pack(side="left",padx=(0,8))
        self.button(top,"Catalogo combo SQLite",self.bulk_catalog).pack(side="left",padx=3)
        self.filter=tk.StringVar();search=ttk.Entry(top,textvariable=self.filter);search.pack(side="left",fill="x",expand=True);self.filter.trace_add("write",lambda *args:self.fill_combo_list())
        self.combo_count=ttk.Label(top,text="",style="Muted.TLabel");self.combo_count.pack(side="left",padx=6)
        ttk.Label(self.combo,text="Filtra per carta o risultato. Usa il catalogo SQLite se presente, altrimenti il servizio online.",style="Muted.TLabel").pack(anchor="w")
        # A compact selector above a wide visual detail: all combos remain accessible.
        selector=self.studio.frame(self.combo);selector.pack(fill="x",pady=6)
        bar=ttk.Scrollbar(selector);bar.pack(side="right",fill="y")
        self.combo_tree=ttk.Treeview(selector,columns=("name","result"),show="headings",height=5,selectmode="browse",yscrollcommand=bar.set);bar.configure(command=self.combo_tree.yview)
        self.combo_tree.heading("name",text="Carte");self.combo_tree.heading("result",text="Risultato")
        self.combo_tree.column("name",width=480);self.combo_tree.column("result",width=490)
        self.combo_tree.pack(fill="x",expand=True);self.combo_tree.bind("<<TreeviewSelect>>",lambda e:self.render_combo())
        self.combo_title=ttk.Label(self.combo,text="",style="Head.TLabel",wraplength=1000);self.combo_title.pack(fill="x",pady=(0,6))
        pane=ttk.Panedwindow(self.combo,orient="horizontal");pane.pack(fill="both",expand=True)
        artframe=self.studio.frame(pane);pane.add(artframe,weight=1)
        canvas=tk.Canvas(artframe,bg=PANEL,highlightthickness=0,width=290);canvas.pack(side="left",fill="both",expand=True)
        scroll=ttk.Scrollbar(artframe,command=canvas.yview);scroll.pack(side="right",fill="y");canvas.configure(yscrollcommand=scroll.set)
        self.art=self.studio.frame(canvas);window=canvas.create_window(0,0,anchor="nw",window=self.art)
        self.art.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")));canvas.bind("<Configure>",lambda e:canvas.itemconfigure(window,width=e.width))
        self.art_canvas=canvas
        right=self.studio.frame(pane);pane.add(right,weight=2)
        self.link_btn=self.button(right,"Apri su Commander Spellbook",self.open_combo);self.link_btn.pack(anchor="e",pady=(0,4))
        self.combo_text=self.text(right)
    def refresh(self):
        self.a=evaluate(self.entries,"Commander",self.remote)
        enriched=self.remote if self.remote and self.remote.get("status")=="ok" else self.studio.spellbook.cached(self.entries,allow_stale=True)
        self.a["brackets"]=bracket_service.details(self.studio.db,self.did,self.entries,"Commander",enriched)
        self.scores=self.service.output(self.did,self.entries);self.update_power();self.update_bracket();self.fill_combo_list();self.fill_near();self.update_rule0()
    def update_power(self):
        a=self.a;v=self.scores["consistency"];external=self.scores["external"]
        def score(x,scale=10):return "—" if x is None else f"{x:g}/{scale:g}"
        self.score_rows["local"][0]["text"]=score(a["power"])+(" · Provvisorio" if a["power"] is not None and a["power_provisional"] else "")
        self.score_rows["local"][3]["text"]=a["power_status"]+"\n"+a["method"]+f"\nChiusure autonome: {a['wincon_evaluation']['standalone']}/10 · Combo: {a['wincon_evaluation']['combo']}/10 · Accesso: {a['wincon_evaluation']['access']}/10"+f"\nSinergia: {a['synergy']} /10 · Saltness: {a['saltness']} /10\nTemi: "+", ".join(t["name"] for t in a["themes"])+"\n"+" · ".join(f"{k}: +{x}" for k,x in a["components"].items())+"\n"+"\n".join(a["warnings"])
        self.score_rows["consistency"][0]["text"]=score(v["value"])
        self.score_rows["consistency"][3]["text"]=v["method"]+f"\n2–4 terre: {v['opening_lands']}% · Ramp: {v['early_ramp']}% · Giocate: {v['early_play']}%"
        for k,name in PROVIDERS.items():
            r=external.get(k,{});row=self.score_rows[k];row[0]["text"]=score(r.get("value"),PROVIDER_MAX[k])
            row[2].state(["!disabled"] if self.scores["ready"][k] and not self.working else ["disabled"])
            lines=[r.get("mode","Da calcolare sulla lista attuale")]
            if not self.scores["ready"][k]:lines.append({"edhpower":"Esegui InstallaEDHPower.bat.","scrycheck":"Configura SCRYCHECK_API_KEY.","otterly":"Configura OTTERLY_API_KEY."}[k])
            for key,caption in (("bracket","Bracket"),("tier","Categoria"),("win_turn","Turno stimato"),("interval","Intervallo"),("version","Versione"),("recognized","Carte riconosciute")):
                if r.get(key) is not None:lines.append(caption+": "+str(r[key]))
            if r.get("at"):lines.append(datetime.fromtimestamp(r["at"]).strftime("%d/%m/%Y %H:%M"))
            for key,value in r.get("details",{}).items():
                if value is not None:lines.append(key+": "+str(value)[:1000])
            row[3]["text"]="\n".join(lines)
    def update_bracket(self):
        a=self.a;b=a["brackets"];lines=[]
        for k,label in (("estimated","Stimato"),("suggested","Suggerito"),("declared","Dichiarato")):
            lines.append((f"Bracket {label.lower()}: "+(f"{b[k]} · {b[k+'_name']}" if b[k] is not None else "—"),"title"))
            if b.get(k+"_stale"):lines.append(("Da riconfermare" if k=="declared" else "Cache non recente",None))
            if k=="suggested":
                lines.append(("Analisi locale + Commander Spellbook"+(" (parziale)" if b["suggested_partial"] else ""),None))
            lines.extend(("• "+r,None) for r in b.get(k+"_reasons",[]))
        lines.extend([(a["method"],None),("Regole: "+a["date"],None)])
        lines.extend((w,None) for w in a["warnings"]);lines.append(("Motivi del bracket","heading"))
        lines.extend(("• "+r,None) for r in a["reasons"])
        for k,label in [("gc","Game Changer"),("fast","Mana veloce"),("extra_turns","Turni extra"),("mass_land_denial","Mass land denial")]:lines.append((label+": "+(", ".join(a[k]) or "Nessuno rilevato"),None))
        self.write(self.bracket_text,lines)
    def open_provider(self,key):
        webbrowser.open(self.scores["external"].get(key,{}).get("link") or PROVIDER_URLS[key])
    def calculate(self,key):
        if self.working:return
        if fingerprint(self.studio.db.deck_entries(self.did))!=fingerprint(self.entries):messagebox.showinfo("Scorer","Il mazzo è cambiato. Riapri l'analisi.",parent=self);return
        note=" La lista può diventare pubblica." if key=="scrycheck" else ""
        if messagebox.askyesno(PROVIDERS[key],"Inviare nomi e quantità della lista attuale al servizio?"+note,parent=self):
            self.job(PROVIDERS[key]+" · calcolo…",lambda:self.service.calculate(self.did,self.entries,key),lambda _:self.after_save())
    def after_save(self):
        self.scores=self.service.output(self.did,self.entries);self.update_power();self.update_rule0()
        if self.studio.deck==self.did:self.studio.refresh_entries()
    def job(self,label,fn,render):
        if self.working:return
        self.working=True;self.status["text"]=label;self.fetch_btn.state(["disabled"]);self.update_power()
        def done(result):
            if not self.winfo_exists():return
            self.working=False;self.status["text"]="Operazione completata";self.fetch_btn.state(["!disabled"]);self.update_power();render(result)
        def fail(exc):
            if not self.winfo_exists():return
            self.working=False;self.status["text"]="Operazione non riuscita";self.fetch_btn.state(["!disabled"]);self.update_power();messagebox.showerror("Analisi",str(exc),parent=self)
        self.studio.run_job(label,fn,done,fail,scope=self.studio.editor_loading)
    def fetch(self):
        def done(remote):
            self.remote=remote;self.refresh()
            if self.studio.deck==self.did:self.studio.refresh_entries()
        self.job("Commander Spellbook · ricerca combo…",lambda:self.studio.spellbook.analyze(self.entries),done)
    def fill_combo_list(self):
        if not hasattr(self,"a"):return
        self.combo_tree.delete(*self.combo_tree.get_children());self.combo_rows=[]
        q=self.filter.get().casefold().strip()
        for c in self.a["combos"]:
            name=" + ".join((str(u["quantity"])+"× " if u["quantity"]>1 else "")+u["name"] for u in c["uses"])
            result=" · ".join(c["results"])
            if q and q not in (name+" "+result+" "+" ".join(c["templates"])).casefold():continue
            i=len(self.combo_rows);self.combo_rows.append(c);self.combo_tree.insert("","end",iid=str(i),values=(name,result))
        self.combo_count["text"]=str(len(self.combo_rows))+" combo" if self.a["combo_status"]=="ok" else "Da analizzare"
        if self.combo_rows:self.combo_tree.selection_set("0");self.combo_tree.focus("0")
        self.render_combo()
    def render_combo(self):
        for w in self.art.winfo_children():w.destroy()
        self.art_canvas.yview_moveto(0)
        sel=self.combo_tree.selection()
        if not sel:
            self.combo_title["text"]="";self.link_btn.state(["disabled"]);self.write(self.combo_text,[(self.a.get("error") or ("Nessuna combo completa riconosciuta." if self.a["combo_status"]=="ok" else "Cerca combo online per visualizzare carte e passaggi."),None)]);return
        c=self.combo_rows[int(sel[0])];self.combo_title["text"]=" + ".join(u["name"] for u in c["uses"])
        self.link_btn.state(["!disabled"] if c.get("link") else ["disabled"])
        self.art.columnconfigure(0,weight=1);self.art.columnconfigure(1,weight=1)
        for i,u in enumerate(c["uses"]):
            card=self.cards.get(u.get("card_id"));box=self.studio.frame(self.art,padding=4);box.grid(row=i//2,column=i%2,sticky="nsew")
            b=self.button(box,u["name"],lambda card=card:self.details(card));b.configure(compound="top",width=13);b.pack()
            if card:
                future=self.studio.preview_service.request_art(card)
                self.watch_art(b,future)
            else:b.state(["disabled"])
            text=(str(u["quantity"])+"× " if u["quantity"]>1 else "")+u["name"]
            if u.get("zone_labels"):text+="\n"+"/".join(u["zone_labels"])
            if u.get("must_be_commander"):text+="\nDeve essere il commander"
            ttk.Label(box,text=text,wraplength=135,justify="center",style="Muted.TLabel").pack()
        self.write(self.combo_text,self.combo_lines(c))
    def combo_lines(self,c):
        lines=[("PREREQUISITI","title")]
        if c.get("mana"):lines.append(("Mana richiesto: "+c["mana"],None))
        lines.extend(("• "+x,None) for x in c["templates"]+c["prerequisite_lines"])
        for u in c["uses"]:lines.extend(("• "+u["name"]+": "+x,None) for x in u["states"])
        if len(lines)==1:lines.append(("Nessun prerequisito aggiuntivo specificato.",None))
        lines.append(("PASSAGGI","title"));lines.extend((f"{i}. {x}",None) for i,x in enumerate(c["steps"],1))
        if not c["steps"]:lines.append(("Passaggi non disponibili.",None))
        lines.append(("COSA SI OTTIENE","title"));lines.extend(("✓ "+x,"result") for x in c["results"])
        if not c["results"]:lines.append(("Risultato non specificato.",None))
        return lines
    def watch_art(self,b,future):
        if not b.winfo_exists() or future is None:return
        if not future.done():self.after(90,lambda:self.watch_art(b,future));return
        try:
            p=next((x for x in future.result() if x),None)
            if p:b.photo=render_photo(b,p,130,182);b.configure(image=b.photo,text="",width=0)
        except Exception:pass
    def details(self,c):
        if not c:return
        win=tk.Toplevel(self);win.title(c["name"]);win.geometry("660x490");p=PreviewPanel(win,self.studio.preview_service,self.studio.icons,large=True);p.pack(fill="both",expand=True);p.show(c,sequence=[card for card,z,q in self.entries])
    def open_combo(self):
        sel=self.combo_tree.selection()
        if sel and self.combo_rows[int(sel[0])].get("link"):webbrowser.open(self.combo_rows[int(sel[0])]["link"])
