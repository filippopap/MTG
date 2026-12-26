"""Desktop counterpart of the web deck analysis panel."""
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
import webbrowser
from datetime import datetime
from services.deck_power import evaluate
from services.power_scores import PROVIDERS,SALT,EDH_POWER,SCRYCHECK
from shared.card_preview import PreviewPanel
from shared.image_render import render_photo

BG="#10151e";PANEL="#192230";FIELD="#222f40";TEXT="#edf3fb";ACCENT="#6edbc0";MUTED="#9aa9bd"
class AnalysisWindow(tk.Toplevel):
    def __init__(self,studio,did,deck,entries):
        super().__init__(studio);self.studio=studio;self.did=did;self.deck=deck;self.entries=entries
        self.service=studio.power_scores;self.remote=studio.spellbook.cached(entries)
        self.title("Power level, bracket e combo · "+deck["name"]);self.geometry("1180x760");self.minsize(750,500);self.transient(studio)
        self.configure(bg=PANEL);self.working=False;self.cards={c["id"]:c for c,z,q in entries};self.combo_rows=[]
        top=studio.frame(self,padding=10);top.pack(fill="x")
        ttk.Label(top,text=deck["name"],style="Hero.TLabel").pack(side="left")
        self.status=ttk.Label(top,text="",style="Muted.TLabel");self.status.pack(side="right")
        self.nb=ttk.Notebook(self);self.nb.pack(fill="both",expand=True,padx=10,pady=(0,10))
        self.power=studio.frame(self.nb,padding=10);self.bracket=studio.frame(self.nb,padding=10);self.combo=studio.frame(self.nb,padding=10)
        self.nb.add(self.power,text="Power level");self.nb.add(self.bracket,text="Bracket");self.nb.add(self.combo,text="Combo")
        self.build_power();self.build_bracket();self.build_combos();self.refresh()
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
        top=self.studio.frame(self.power);top.pack(fill="x",pady=(0,8))
        columns=("Scorer","Valore / 10","Origine","Dettaglio")
        self.score_tree=ttk.Treeview(top,columns=columns,show="headings",height=5,selectmode="browse")
        for col,w in zip(columns,(180,100,250,450)):self.score_tree.heading(col,text=col);self.score_tree.column(col,width=w,minwidth=60,stretch=col in ("Origine","Dettaglio"))
        self.score_tree.pack(fill="x")
        actions=self.studio.frame(self.power);actions.pack(fill="x",pady=(0,8))
        self.button(actions,"Copia lista",self.copy_list).pack(side="left",padx=2)
        self.button(actions,"Apri scorer",self.open_provider).pack(side="left",padx=2)
        self.button(actions,"Importa Commander Salt",self.import_salt).pack(side="left",padx=2)
        self.button(actions,"Inserisci punteggio",self.manual).pack(side="left",padx=2)
        self.button(actions,"Analizza ScryCheck",self.scrycheck,True).pack(side="left",padx=2)
        ttk.Label(self.power,text="Seleziona uno scorer. Commander Salt importa un risultato già esistente; ScryCheck richiede SCRYCHECK_API_KEY.",style="Muted.TLabel",wraplength=950).pack(anchor="w",pady=(0,5))
        self.power_text=self.text(self.power)
    def build_bracket(self):self.bracket_text=self.text(self.bracket)
    def build_combos(self):
        top=self.studio.frame(self.combo);top.pack(fill="x",pady=(0,6))
        self.fetch_btn=self.button(top,"Cerca combo online",self.fetch,True);self.fetch_btn.pack(side="left",padx=(0,8))
        self.filter=tk.StringVar();search=ttk.Entry(top,textvariable=self.filter);search.pack(side="left",fill="x",expand=True);self.filter.trace_add("write",lambda *args:self.fill_combo_list())
        self.combo_count=ttk.Label(top,text="",style="Muted.TLabel");self.combo_count.pack(side="left",padx=6)
        ttk.Label(self.combo,text="Filtra per carta o risultato. La ricerca invia solo nomi e quantità a Commander Spellbook.",style="Muted.TLabel").pack(anchor="w")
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
        self.a=evaluate(self.entries,"Commander",self.remote);self.scores=self.service.output(self.did,self.entries);self.update_power();self.update_bracket();self.fill_combo_list()
    def update_power(self):
        a=self.a;v=self.scores["consistency"];external=self.scores["external"]
        preserve=self.score_tree.selection()
        self.score_tree.delete(*self.score_tree.get_children())
        def score(x):return "—" if x is None else f"{x:g}"
        self.score_tree.insert("","end",iid="local",values=("MTG Deck Studio",score(a["power"]),"Stima locale","Ramp, draw, tutor, curva, interazione, GC, combo"))
        self.score_tree.insert("","end",iid="consistency",values=("Consistenza iniziale",score(v["value"]),"Modello probabilistico",f"2–4 terre: {v['opening_lands']}% · Ramp: {v['early_ramp']}% · Giocate: {v['early_play']}%"))
        for k,name in PROVIDERS.items():
            r=external.get(k,{})
            extra=[]
            if r.get("salt") is not None:extra.append("Salt: "+str(r["salt"]))
            if r.get("bracket"):extra.append("Bracket: "+str(r["bracket"]))
            if r.get("win_turn"):extra.append("Turno: "+str(r["win_turn"]))
            if r.get("incomplete"):extra.append("Lista parziale")
            if r.get("version"):extra.append("Versione: "+str(r["version"]))
            if r.get("at"):extra.append(datetime.fromtimestamp(r["at"]).strftime("%d/%m/%Y %H:%M"))
            self.score_tree.insert("","end",iid=k,values=(name,score(r.get("value")),r.get("mode","Da analizzare")," · ".join(extra) or ("Risultato salvato" if r else "Apri lo scorer / importa risultato")))
        if preserve and self.score_tree.exists(preserve[0]):self.score_tree.selection_set(preserve[0])
        else:self.score_tree.selection_set("local")
        lines=[("Power level locale","title"),(a["method"],None)]
        if a["combo_status"]!="ok":lines.append(("Combo non ancora verificate: valutazione provvisoria.",None))
        lines.extend((w,None) for w in a["warnings"])
        lines.extend((f"{k}: +{x}",None) for k,x in a["components"].items())
        lines.extend([("Consistenza iniziale","title"),(v["method"],None),("I risultati esterni vengono mostrati separatamente, senza media. Se la lista cambia non sono più associati.",None)])
        self.write(self.power_text,lines)
    def update_bracket(self):
        a=self.a;lines=[(f"Bracket indicativo {a['bracket']} · {a['bracket_name']}","title"),(a["method"],None),("Regole: "+a["date"],None)]
        lines.extend((w,None) for w in a["warnings"]);lines.append(("Motivi del bracket","heading"))
        lines.extend(("• "+r,None) for r in a["reasons"])
        for k,label in [("gc","Game Changer"),("fast","Mana veloce"),("extra_turns","Turni extra"),("mass_land_denial","Mass land denial")]:lines.append((label+": "+(", ".join(a[k]) or "Nessuno rilevato"),None))
        self.write(self.bracket_text,lines)
    def selected_provider(self):
        sel=self.score_tree.selection();return sel[0] if sel else None
    def copy_list(self):
        self.clipboard_clear();self.clipboard_append(self.scores["list_text"]);self.status["text"]="Lista copiata"
    def open_provider(self):
        k=self.selected_provider()
        if k not in PROVIDERS:messagebox.showinfo("Scorer","Seleziona una fonte esterna.",parent=self);return
        r=self.scores["external"].get(k,{})
        url=r.get("link") or {"salt":SALT,"edhpower":self.scores["edhpower_url"],"scrycheck":SCRYCHECK}[k]
        webbrowser.open(url)
    def manual(self):
        k=self.selected_provider()
        if k not in PROVIDERS:messagebox.showinfo("Scorer","Seleziona uno scorer esterno.",parent=self);return
        r=self.scores["external"].get(k,{})
        num=simpledialog.askfloat(PROVIDERS[k],"Power level (1–10):",initialvalue=r.get("value",7.0),minvalue=1,maxvalue=10,parent=self)
        if num is None:return
        salt=None
        if k=="salt":salt=simpledialog.askfloat(PROVIDERS[k],"Salt score facoltativo (Annulla per omettere):",initialvalue=r.get("salt") or 0,minvalue=0,parent=self)
        bracket=simpledialog.askstring(PROVIDERS[k],"Bracket facoltativo:",initialvalue=str(r.get("bracket") or ""),parent=self) or ""
        link=simpledialog.askstring(PROVIDERS[k],"URL risultato facoltativo:",initialvalue=r.get("link",""),parent=self) or ""
        try:self.service.manual(self.did,self.entries,k,num,link,salt,bracket);self.after_save()
        except ValueError as exc:messagebox.showerror("Scorer",str(exc),parent=self)
    def import_salt(self):
        if self.working:return
        link=simpledialog.askstring("Commander Salt","Incolla URL del risultato (details/deck/…) o ID:",parent=self)
        if link:self.job("Commander Salt · importazione…",lambda:self.service.from_salt(self.did,self.entries,link),lambda _:self.after_save())
    def scrycheck(self):
        if self.working:return
        if not self.scores["scrycheck_ready"]:messagebox.showinfo("ScryCheck","Configura SCRYCHECK_API_KEY prima di avviare l'app.",parent=self);return
        if messagebox.askyesno("ScryCheck","ScryCheck riceverà la lista e potrebbe pubblicare l'analisi. Continuare?",parent=self):self.job("ScryCheck · analisi…",lambda:self.service.from_scrycheck(self.did,self.entries),lambda _:self.after_save())
    def after_save(self):
        self.scores=self.service.output(self.did,self.entries);self.update_power()
        if self.studio.deck==self.did:self.studio.refresh_entries()
    def job(self,label,fn,render):
        if self.working:return
        self.working=True;self.status["text"]=label;self.fetch_btn.state(["disabled"])
        def done(result):
            if not self.winfo_exists():return
            self.working=False;self.status["text"]="Operazione completata";self.fetch_btn.state(["!disabled"]);render(result)
        def fail(exc):
            if not self.winfo_exists():return
            self.working=False;self.status["text"]="Operazione non riuscita";self.fetch_btn.state(["!disabled"]);messagebox.showerror("Analisi",str(exc),parent=self)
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
        lines=[("PREREQUISITI","title")]
        if c.get("mana"):lines.append(("Mana richiesto: "+c["mana"],None))
        lines.extend(("• "+x,None) for x in c["templates"]+c["prerequisite_lines"])
        for u in c["uses"]:lines.extend(("• "+u["name"]+": "+x,None) for x in u["states"])
        if len(lines)==1:lines.append(("Nessun prerequisito aggiuntivo specificato.",None))
        lines.append(("PASSAGGI","title"));lines.extend((f"{i}. {x}",None) for i,x in enumerate(c["steps"],1))
        if not c["steps"]:lines.append(("Passaggi non disponibili.",None))
        lines.append(("COSA SI OTTIENE","title"));lines.extend(("✓ "+x,"result") for x in c["results"])
        if not c["results"]:lines.append(("Risultato non specificato.",None))
        self.write(self.combo_text,lines)
    def watch_art(self,b,future):
        if not b.winfo_exists() or future is None:return
        if not future.done():self.after(90,lambda:self.watch_art(b,future));return
        try:
            p=next((x for x in future.result() if x),None)
            if p:b.photo=render_photo(b,p,130,182);b.configure(image=b.photo,text="",width=0)
        except Exception:pass
    def details(self,c):
        if not c:return
        win=tk.Toplevel(self);win.title(c["name"]);win.geometry("660x490");p=PreviewPanel(win,self.studio.preview_service,self.studio.icons,large=True);p.pack(fill="both",expand=True);p.show(c)
    def open_combo(self):
        sel=self.combo_tree.selection()
        if sel and self.combo_rows[int(sel[0])].get("link"):webbrowser.open(self.combo_rows[int(sel[0])]["link"])
