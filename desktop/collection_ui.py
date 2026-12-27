"""Desktop collection workspace and Commander discovery."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk,messagebox,filedialog,simpledialog
from shared.card_display import MARKET_KEYS,price_text,game_changer_text,configure_card_list,column_dialog,market_value_label
import json
from pathlib import Path
from core.collection_data import export_manabox
from core.collection_data import load_csv,resolve_import,printing_metadata,eligible_commander,commander_alone,compatible_pair,norm
from services.commander_data import EDHREC,rankings_sort,inferred_tags
from shared.card_preview import PreviewPanel
from desktop.loading_ui import LoadingBanner

class CollectionPanel(ttk.Frame):
    def __init__(self,parent,app):
        super().__init__(parent,padding=10)
        self.app=app;self.store=app.collection;self.inventory={};self.results={};self.inv_next=None;self.cat_next=None;self.inv_seq=0;self.cat_seq=0;self.inv_bulk=False;self.cat_bulk=False;self.inv_pending=False;self.cat_pending=False;self.inv_counts={}
        self.edhrec=EDHREC(app.db.path.parent/"edhrec_cache")
        header=self.app.frame(self);header.pack(fill="x",pady=(0,8))
        ttk.Label(header,text="Collezione",style="Hero.TLabel").pack(side="left")
        self.metrics=ttk.Label(header,text="",style="Metric.TLabel");self.metrics.pack(side="left",padx=20)
        self.app.button(header,"Esplora comandanti",self.commanders,True).pack(side="right",padx=5)
        import_export=ttk.Menubutton(header,text="Importa/esporta ▾");import_export.pack(side="right",padx=4)
        menu=tk.Menu(import_export,tearoff=False);menu.add_command(label="Importa CSV ManaBox",command=self.import_csv);menu.add_command(label="Esporta CSV ManaBox",command=self.export_csv);import_export.configure(menu=menu)
        self.loading=LoadingBanner(self,"Collezione pronta");self.loading.pack(fill="x",pady=(0,5))
        body=ttk.Panedwindow(self,orient="horizontal");body.pack(fill="both",expand=True)
        left=app.frame(body,padding=10);right=app.frame(body,padding=10);body.add(left,weight=1);body.add(right,weight=1)
        ttk.Label(left,text="Le mie carte",style="Head.TLabel").pack(anchor="w")
        self.inv_query=tk.StringVar()
        row=app.frame(left);row.pack(fill="x",pady=(8,5))
        inp=ttk.Entry(row,textvariable=self.inv_query);inp.pack(side="left",fill="x",expand=True);inp.bind("<Return>",lambda e:self.refresh_inventory())
        app.button(row,"Cerca",self.refresh_inventory).pack(side="left",padx=5)
        app.button(row,"Tutte",self.clear_inventory_filter).pack(side="left")
        self.inv_status=ttk.Label(left,text="",style="Muted.TLabel");self.inv_status.pack(anchor="w",pady=4)
        self.inv_value=ttk.Label(left,text="Valore lista caricata · —",style="Metric.TLabel",wraplength=550);self.inv_value.pack(anchor="w",fill="x",pady=(0,4))
        ttk.Label(left,text="Stima: prezzo di catalogo × copie possedute",style="Muted.TLabel").pack(anchor="w")
        self.inv_tree=app.card_tree(left,("Nome","Mana","Tipo","Copie"),(210,90,160,65),"inventory",True,auto=lambda:self.online.get() and not self.inv_bulk,show_refresh=False)
        self.inv_tree._on_market_changed=self.update_inventory_value
        self.inv_tree.bind("<<TreeviewSelect>>",lambda e:self.show_inventory())
        self.inv_tree.bind("<Double-1>",lambda e:self.lot_dialog())
        app.hover.bind(self.inv_tree,lambda row:self.inventory.get(row))
        actions=app.frame(left);actions.pack(fill="x",pady=(6,0))
        app.button(actions,"Dettagli stampe / quantità",self.lot_dialog).pack(side="left")
        self.inv_all=app.button(actions,"Carica tutto",self.all_inventory,True);self.inv_all.pack(side="right",padx=4);self.inv_all.state(["disabled"])
        self.inv_more=app.button(actions,"Altri risultati",self.more_inventory);self.inv_more.pack(side="right");self.inv_more.state(["disabled"])
        ttk.Label(right,text="Aggiungi dal catalogo",style="Head.TLabel").pack(anchor="w")
        self.cat_query=tk.StringVar();row=app.frame(right);row.pack(fill="x",pady=(8,5))
        inp=ttk.Entry(row,textvariable=self.cat_query);inp.pack(side="left",fill="x",expand=True);inp.bind("<Return>",lambda e:self.search_catalog())
        app.button(row,"Cerca",self.search_catalog,True).pack(side="left",padx=5)
        options=app.frame(right);options.pack(fill="x")
        self.online=tk.BooleanVar(value=True);ttk.Checkbutton(options,text="Ricerca online Scryfall",variable=self.online).pack(side="left")
        self.cat_all=app.button(options,"Carica tutto",self.all_catalog,True);self.cat_all.pack(side="right",padx=4);self.cat_all.state(["disabled"])
        self.cat_more=app.button(options,"Altri risultati",self.more_catalog);self.cat_more.pack(side="right");self.cat_more.state(["disabled"])
        self.cat_status=ttk.Label(right,text="Es. Sol Ring, t:artifact id:c",style="Muted.TLabel");self.cat_status.pack(anchor="w",pady=4)
        self.cat_value=ttk.Label(right,text="Valore risultati · —",style="Metric.TLabel",wraplength=550);self.cat_value.pack(anchor="w",fill="x",pady=(0,4))
        self.cat_tree=app.card_tree(right,("Nome","Mana","Tipo","Possedute"),(210,90,160,80),"collection_catalog",True,auto=lambda:self.online.get() and not self.cat_bulk,show_refresh=False)
        self.cat_tree._on_market_changed=self.update_catalog_value
        self.cat_tree.bind("<<TreeviewSelect>>",lambda e:self.show_catalog())
        app.hover.bind(self.cat_tree,lambda row:self.results.get(row))
        self.cat_tree.bind("<Double-1>",lambda e:self.add_dialog())
        row=app.frame(right);row.pack(fill="x",pady=(7,0))
        app.button(row,"+ Aggiungi alla collezione",self.add_dialog,True).pack(side="left");self.refresh_btn=app.button(row,"Aggiorna dati carte",self.refresh_cards);self.refresh_btn.pack(side="left",padx=5)
        self.preview=PreviewPanel(self,app.preview_service,app.icons);self.preview.pack(fill="x",pady=(8,0))
        self.refresh_metrics()
    def refresh_metrics(self):
        names,total,lots=self.store.stats();self.metrics["text"]=f"{names:,} carte diverse · {total:,} copie · {lots:,} lotti".replace(",",".")
    def clear_inventory_filter(self):self.inv_query.set("");self.refresh_inventory()
    def update_inventory_value(self):
        self.inv_value["text"]="Valore lista caricata · Cardmarket: "+market_value_label((c,"Collezione",self.inv_counts.get(i,0)) for i,c in self.inventory.items())
    def update_catalog_value(self):
        self.cat_value["text"]="Valore risultati (una copia) · "+market_value_label((c,"Catalogo",1) for c in self.results.values())
    def page_buttons(self,which):
        bulk=getattr(self,which+"_bulk");pending=getattr(self,which+"_pending");nxt=getattr(self,which+"_next")
        more=getattr(self,which+"_more");allbtn=getattr(self,which+"_all")
        more.state(["!disabled"] if nxt is not None and not pending and not bulk else ["disabled"])
        allbtn["text"]="Interrompi" if bulk else "Carica tutto"
        allbtn.state(["!disabled"] if bulk or (nxt is not None and not pending) else ["disabled"])
    def refresh_inventory(self):
        self.refresh_metrics();self.inventory={};self.inv_counts={};self.inv_tree.delete(*self.inv_tree.get_children());self.inv_seq+=1
        self.inv_current=self.inv_query.get().strip();self.inv_next=None;self.inv_bulk=False;self.inv_pending=False;self.update_inventory_value()
        self.inventory_page(0,self.inv_seq)
    def inventory_page(self,offset,seq):
        if seq!=self.inv_seq:return
        query=self.inv_current;self.inv_pending=True;self.page_buttons("inv");self.inv_status["text"]="Caricamento delle carte possedute…"
        def work():
            items,nextpage=self.app.db.offline(query,offset,collection_only=True)
            return items,nextpage,self.store.counts()
        def done(result):
            if seq!=self.inv_seq:return
            items,self.inv_next,counts=result;self.inv_counts=counts
            for card in items:
                i=card["id"];self.inventory[i]=card
                if not self.inv_tree.exists(i):self.app.card_insert(self.inv_tree,card,iid=i,image=self.app.icons.strip(card.get("mana","")),values=(card["name"],card.get("mana",""),card.get("type",""),counts.get(i,0)))
            self.inv_pending=False
            if self.inv_next==offset:self.inv_bulk=False;self.inv_status["text"]="Paginazione non valida · riprova";self.page_buttons("inv");return
            self.update_inventory_value()
            self.inv_status["text"]=f"{len(self.inventory)} risultati caricati · ricerca locale"+(" · lista completa" if self.inv_next is None else "")
            if self.inv_bulk and self.inv_next is not None:self.inventory_page(self.inv_next,seq)
            else:self.inv_bulk=False;self.page_buttons("inv")
        def fail(e):
            if seq==self.inv_seq:self.inv_pending=False;self.inv_bulk=False;self.inv_status["text"]=str(e);self.page_buttons("inv")
        self.app.run_job("Caricamento inventario personale…",work,done,fail,scope=self.loading)
    def more_inventory(self):
        if not self.inv_pending and self.inv_next is not None:self.inventory_page(self.inv_next,self.inv_seq)
    def all_inventory(self):
        if self.inv_bulk:self.inv_bulk=False;self.page_buttons("inv");return
        if not self.inv_pending and self.inv_next is not None:self.inv_bulk=True;self.inventory_page(self.inv_next,self.inv_seq)
    def refresh_cards(self):
        if self.inv_pending or self.cat_pending:return
        cards=[*self.inventory.values(),*self.results.values()]
        if not cards:return
        # The shared refresh updates both lists without reloading or resetting pagination.
        self.app.refresh_market(self.inv_tree,True)
        self.app.refresh_market(self.cat_tree,True)
    def selected(self,tree,items):
        sel=tree.selection();return items.get(sel[0]) if sel else None
    def show_inventory(self):
        card=self.selected(self.inv_tree,self.inventory)
        if card:self.preview.show(card,f"Copie possedute: {self.store.counts().get(card['id'],0)}",sequence=[self.inventory[k] for k in self.inv_tree.get_children() if k in self.inventory])
    def show_catalog(self):
        card=self.selected(self.cat_tree,self.results)
        if card:self.preview.show(card,f"Copie possedute: {self.store.counts().get(card['id'],0)}",sequence=[self.results[k] for k in self.cat_tree.get_children() if k in self.results])
    def search_catalog(self):
        q=self.cat_query.get().strip();online=self.online.get()
        if online and not q:messagebox.showinfo("Collezione","Inserisci una query per la ricerca online.",parent=self);return
        self.cat_seq+=1;self.results={};self.cat_tree.delete(*self.cat_tree.get_children());self.cat_next=None;self.cat_current=q;self.cat_online=online;self.cat_pending=False;self.cat_bulk=False;self.update_catalog_value()
        self.catalog_page(None,self.cat_seq)
    def more_catalog(self):
        if not self.cat_pending and self.cat_next is not None:self.catalog_page(self.cat_next,self.cat_seq)
    def all_catalog(self):
        if self.cat_bulk:self.cat_bulk=False;self.page_buttons("cat");return
        if not self.cat_pending and self.cat_next is not None:self.cat_bulk=True;self.catalog_page(self.cat_next,self.cat_seq)
    def catalog_page(self,page,seq):
        if seq!=self.cat_seq:return
        q=self.cat_current;online=self.cat_online;self.cat_pending=True;self.page_buttons("cat")
        self.cat_status["text"]="Ricerca in corso…"
        def work():
            if online:
                items,nextpage=self.app.api.search(q,page);self.app.db.upsert(items);return items,nextpage
            return self.app.db.offline(q,page or 0)
        def done(result):
            if seq!=self.cat_seq:return
            items,self.cat_next=result;counts=self.store.counts()
            for card in items:
                i=card["id"]
                if i not in self.results:self.results[i]=card;self.app.card_insert(self.cat_tree,card,iid=i,image=self.app.icons.strip(card.get("mana","")),values=(card["name"],card.get("mana",""),card.get("type",""),counts.get(i,0)))
            self.cat_pending=False;self.update_catalog_value()
            self.cat_status["text"]=f"{len(self.results)} risultati caricati"+(" · lista completa" if self.cat_next is None else "")
            self.app.update_count()
            if self.cat_next is not None and self.cat_next==page:self.cat_status["text"]="Paginazione non valida · riprova";self.cat_bulk=False;self.page_buttons("cat");return
            if self.cat_bulk and self.cat_next is not None:self.catalog_page(self.cat_next,seq)
            else:self.cat_bulk=False;self.page_buttons("cat")
        def fail(e):
            if seq!=self.cat_seq:return
            self.cat_status["text"]="Ricerca non riuscita · riprova"
            self.cat_pending=False;self.cat_bulk=False;self.page_buttons("cat")
            messagebox.showerror("Collezione",str(e),parent=self)
        self.app.run_job("Ricerca Scryfall per la collezione…" if online else "Ricerca catalogo locale…",work,done,fail,scope=self.loading)
    def add_dialog(self):
        card=self.selected(self.cat_tree,self.results)
        if not card:return
        win=tk.Toplevel(self);win.title("Aggiungi alla collezione");win.transient(self.app);win.grab_set()
        f=self.app.frame(win,padding=15);f.pack(fill="both",expand=True)
        ttk.Label(f,text=card["name"],style="Head.TLabel").pack(anchor="w")
        ttk.Label(f,text=f"{card.get('set','')} · {card.get('collector','')}",style="Muted.TLabel").pack(anchor="w",pady=(3,8))
        qty=tk.StringVar(value="1");finish=tk.StringVar(value="normal");lang=tk.StringVar();condition=tk.StringVar();binder=tk.StringVar()
        for label,var,values in (("Quantità",qty,None),("Finitura",finish,("normal","foil","etched")),("Lingua",lang,None),("Condizione",condition,None),("Raccoglitore",binder,None)):
            ttk.Label(f,text=label).pack(anchor="w");w=ttk.Combobox(f,textvariable=var,values=values,state="readonly") if values else ttk.Entry(f,textvariable=var)
            w.pack(fill="x",pady=(3,8))
        def add():
            try:n=int(qty.get());assert 1<=n<=1000000
            except (ValueError,AssertionError):messagebox.showinfo("Collezione","Quantità non valida.",parent=win);return
            meta=printing_metadata(card,n);meta.update(foil=finish.get(),language=lang.get(),condition=condition.get(),binder=binder.get())
            self.store.add([(card,meta)]);win.destroy();self.collection_changed()
        self.app.button(f,"Aggiungi",add,True).pack(fill="x")
    def collection_changed(self):
        self.refresh_inventory();self.app.invalidate_search();self.app.refresh_entries()
        counts=self.store.counts()
        for i in self.results:
            if self.cat_tree.exists(i):self.cat_tree.set(i,"Possedute",counts.get(i,0))
    def lot_dialog(self):
        card=self.selected(self.inv_tree,self.inventory)
        if not card:return
        win=tk.Toplevel(self);win.title(card["name"]+" · stampe");win.geometry("1000x420");win.transient(self.app)
        f=self.app.frame(win,padding=12);f.pack(fill="both",expand=True)
        ttk.Label(f,text=card["name"],style="Head.TLabel").pack(anchor="w")
        t=self.app.tree(f,("Set","Numero","Finitura","Lingua","Condizione","Raccoglitore","Copie","Cardmarket €","Game Changer"),(80,80,85,80,100,160,70,105,105))
        configure_card_list(self.app,t,"collection_lots",False);t._required={"Set"};t._market_auto=lambda:False;self.app.card_lists.append(t)
        def reload():
            t.delete(*t.get_children())
            for ident,m,q in self.store.lots(card["id"]):
                exact=bool(m.get("printing_id") and m["printing_id"].lower()==str(card.get("printing_id","")).lower())
                from shared.card_display import printing_market
                data={**(printing_market(card) if exact else {}),**m}
                finish=str(m.get("foil","")).lower()
                price_key="price_etched_eur" if "etched" in finish else "price_foil_eur" if finish in ("foil","true","yes","1") else "price_eur"
                t.insert("","end",iid=ident,values=(m.get("set") or m.get("set_name",""),m.get("collector",""),m.get("foil",""),m.get("language",""),m.get("condition",""),m.get("binder",""),q,price_text(data.get(price_key)),game_changer_text(card)))
        def refresh_prices():
            lots=self.store.lots(card["id"])
            def work():
                keys=[{"id":m["printing_id"]} if m.get("printing_id") else {"set":m["set"].lower(),"collector_number":m["collector"]} for _,m,_ in lots if m.get("printing_id") or (m.get("set") and m.get("collector"))]
                cards=self.app.api.resolve_identifiers(keys) if keys else []
                for ident,m,q in lots:
                    match=next((c for c in cards if (m.get("printing_id") and m["printing_id"].lower()==str(c.get("printing_id","")).lower()) or (not m.get("printing_id") and m.get("set") and m.get("collector") and m["set"].lower()==str(c.get("set","")).lower() and str(m["collector"])==str(c.get("collector","")))),None)
                    if match:
                        m.update({k:match[k] for k in MARKET_KEYS if k in match})
                        from shared.card_display import printing_market
                        m.update(printing_market(match))
                        self.app.db.write("UPDATE collection_lots SET details=? WHERE lot_id=?",(json.dumps(m,ensure_ascii=False),ident))
            self.app.run_job("Aggiornamento prezzi delle stampe…",work,lambda result:reload() if win.winfo_exists() else None)
        def edit(remove=False):
            sel=t.selection()
            if not sel:return
            q=int(t.set(sel[0],"Copie"))
            n=0 if remove else simpledialog.askinteger("Quantità","Nuovo numero di copie (0 rimuove il lotto):",initialvalue=q,minvalue=0,maxvalue=1000000,parent=win)
            if n is None:return
            if n==0 and not messagebox.askyesno("Collezione","Rimuovere il lotto?",parent=win):return
            self.store.change_lot(sel[0],n);reload();self.collection_changed()
        row=self.app.frame(f);row.pack(fill="x",pady=8)
        self.app.button(row,"Opzioni visualizzazione",lambda:column_dialog(self.app,t)).pack(side="right");self.app.button(row,"Aggiorna prezzi stampe",refresh_prices).pack(side="right");self.app.button(row,"Modifica quantità",edit).pack(side="left");self.app.button(row,"Rimuovi lotto",lambda:edit(True)).pack(side="left",padx=5)
        reload()
    def export_csv(self):
        path=filedialog.asksaveasfilename(parent=self,defaultextension=".csv",initialfile="ManaBox.csv",filetypes=[("CSV","*.csv")])
        if path:self.app.run_job("Esportazione ManaBox…",lambda:Path(path).write_text(export_manabox(self.app.db),encoding="utf-8-sig"),lambda _:messagebox.showinfo("ManaBox","Collezione esportata.",parent=self))
    def import_csv(self):
        path=filedialog.askopenfilename(parent=self.app,filetypes=[("ManaBox / CSV","*.csv"),("Tutti","*.*")])
        if not path:return
        online=self.online.get()
        def work():
            parsed=load_csv(path)
            return resolve_import(self.app.db,self.app.api,parsed,online,self.app.report_progress)
        self.app.run_job("Importazione ManaBox · lettura e riconoscimento delle stampe…",work,self.import_preview,scope=self.loading)
    def import_preview(self,result):
        found,missing,unverified,errors=result
        win=tk.Toplevel(self);win.title("Verifica importazione della collezione");win.geometry("760x570");win.transient(self.app);win.grab_set()
        f=self.app.frame(win,padding=15);f.pack(fill="both",expand=True)
        ttk.Label(f,text=f"{sum(m['quantity'] for _,m in found)} copie riconosciute · {len(missing)} righe non risolte",style="Head.TLabel",wraplength=690).pack(anchor="w")
        if unverified:ttk.Label(f,text=f"{unverified} righe risolte per nome: stampa CSV conservata ma non verificata.",style="Muted.TLabel",wraplength=690).pack(anchor="w",pady=4)
        t=tk.Text(f,bg="#222f40",fg="#edf3fb",font=("Consolas",10),wrap="word",relief="flat",padx=8,pady=8)
        t.pack(fill="both",expand=True,pady=8)
        t.insert("end","RICONOSCIUTE\n"+"\n".join(f"{m['quantity']} × {c['name']} · {m.get('set','')} {m.get('collector','')} {m.get('foil','')}" for c,m in found[:1000]))
        if len(found)>1000:t.insert("end",f"\n... e altre {len(found)-1000} righe")
        t.insert("end","\n\nNON RISOLTE\n"+"\n".join(missing)+"\n"+"\n".join(errors));t.configure(state="disabled")
        mode=tk.StringVar(value="add")
        ttk.Radiobutton(f,text="Aggiungi alla collezione esistente",variable=mode,value="add").pack(anchor="w")
        ttk.Radiobutton(f,text="Sostituisci la collezione (nuovo export completo)",variable=mode,value="replace").pack(anchor="w")
        loading=LoadingBanner(f,"Pronto per importare");loading.pack(fill="x")
        def confirm():
            replace=mode.get()=="replace"
            if replace and not messagebox.askyesno("Collezione","Sostituire tutti i lotti con le sole righe riconosciute? I mazzi non saranno modificati.",parent=win):return
            b.state(["disabled"]);win.protocol("WM_DELETE_WINDOW",lambda:None)
            def done(_):
                win.destroy();self.collection_changed();self.app.update_count()
            def fail(e):
                b.state(["!disabled"]);win.protocol("WM_DELETE_WINDOW",win.destroy)
                messagebox.showerror("Collezione",str(e),parent=win)
            self.app.run_job("Salvataggio della collezione nel database…",lambda:self.store.add(found,replace),done,fail,scope=loading)
        b=self.app.button(f,"Conferma importazione",confirm,True);b.pack(fill="x",pady=6)
        if not found:b.state(["disabled"])
    def commanders(self):CommanderExplorer(self.app,self.store,self.edhrec)

class CommanderExplorer(tk.Toplevel):
    PAGE=12
    def __init__(self,app,store,edhrec):
        super().__init__(app)
        self.app=app;self.store=store;self.edhrec=edhrec;app.secondary_navigation(self);self.title("Esplora comandanti");self.geometry("1320x820");self.minsize(910,600)
        self.configure(bg="#10151e");self.candidates=[];self.cards={};self.ranks={};self.tag_data={};self.filtered=[];self.page=0;self.seq=0;self.rank_status="Classifica in attesa";self.all_loaded=False
        f=app.frame(self,padding=14);f.pack(fill="both",expand=True)
        top=app.frame(f);top.pack(fill="x")
        ttk.Label(top,text="Esplora comandanti",style="Hero.TLabel").pack(side="left")
        app.button(top,"Aggiorna classifica",lambda:self.load(True),True).pack(side="right")
        self.scope=tk.StringVar(value="Collezione")
        row=app.frame(f);row.pack(fill="x",pady=(10,6))
        cb=ttk.Combobox(row,textvariable=self.scope,values=("Collezione","Tutti i comandanti"),state="readonly",width=23);cb.pack(side="left");cb.bind("<<ComboboxSelected>>",lambda e:self.load())
        self.query=tk.StringVar();inp=ttk.Entry(row,textvariable=self.query);inp.pack(side="left",fill="x",expand=True,padx=10);inp.bind("<Return>",lambda e:self.apply_filter())
        app.button(row,"Filtra nome / tag",self.apply_filter).pack(side="left")
        self.status=ttk.Label(f,text="",style="Muted.TLabel",wraplength=1150);self.status.pack(anchor="w",pady=(0,6))
        self.loading=LoadingBanner(f,"Esplora comandanti");self.loading.pack(fill="x",pady=(0,4))
        self.tree=app.card_tree(f,("Rank","Comandante","Mana","Mazzi EDHREC","Copie","Tag più usati","Fonte tag"),(70,280,100,105,65,420,155),"commanders",True)
        self.tree.column("Comandante",stretch=True);self.tree.column("Tag più usati",stretch=True)
        self.tree.bind("<<TreeviewSelect>>",lambda e:self.detail())
        app.hover.bind(self.tree,lambda row:self.cards.get(row))
        bottom=app.frame(f);bottom.pack(fill="x",pady=(8,0))
        self.prev=app.button(bottom,"←",lambda:self.change_page(-1));self.prev.pack(side="left")
        self.page_label=ttk.Label(bottom,text="");self.page_label.pack(side="left",padx=9)
        self.next=app.button(bottom,"→",lambda:self.change_page(1));self.next.pack(side="left")
        app.button(bottom,"Apri EDHREC",self.open_edhrec).pack(side="right",padx=5)
        app.button(bottom,"Crea mazzo con questo comandante",self.create_deck,True).pack(side="right")
        self.preview=PreviewPanel(f,app.preview_service,app.icons);self.preview.pack(fill="x",pady=(7,0))
        self.load()
    def alive(self):
        try:return bool(self.winfo_exists())
        except tk.TclError:return False
    def load(self,force=False):
        self.seq+=1;seq=self.seq;scope=self.scope.get();self.status["text"]="Ricerca comandanti e classifica…"
        self.tree.delete(*self.tree.get_children());self.cards={}
        def progress(msg):self.app.report_progress(msg)
        def work():
            if scope=="Collezione":
                cards=[c for c,q in self.store.cards() if eligible_commander(c)]
                warning=""
            else:
                warning=""
                # Pull the whole commander candidate set, using official Scryfall search paging.
                try:
                    page=None
                    while True:
                        items,page=self.app.api.search("is:commander f:commander",page)
                        self.app.db.upsert(items);progress("Aggiornamento catalogo comandanti…")
                        if not page:break
                except Exception as e:warning=" · Catalogo locale parziale: "+str(e)
                rows=self.app.db.rows("SELECT data FROM cards WHERE json_extract(data,'$.legalities.commander')='legal' AND (instr(type,'Legendary')>0 OR instr(lower(oracle),'can be your commander')>0)")
                import json
                cards=[c for r in rows if eligible_commander(c:=json.loads(r["data"]))]
            if not cards:return cards,{},"Nessun comandante disponibile"+warning
            ranks,status=self.edhrec.ranking(progress,force)
            return rankings_sort(cards,ranks),ranks,status+warning
        def done(result):
            if not self.alive() or seq!=self.seq:return
            self.candidates,self.ranks,self.rank_status=result;self.tag_data={};self.page=0
            self.apply_filter();self.app.update_count()
        def fail(e):
            if self.alive() and seq==self.seq:self.status["text"]=str(e)
        self.app.run_job("Caricamento dei comandanti e classifica EDHREC…",work,done,fail,scope=self.loading)
    def apply_filter(self):
        query=norm(self.query.get())
        def matches(card):
            tags=self.tag_data.get(card["id"],([], ""))[0]
            text=card["name"]+" "+" ".join(t[0] for t in tags)+" "+" ".join(inferred_tags(card))
            return query in norm(text)
        self.filtered=[c for c in self.candidates if matches(c)];self.page=0;self.render()
    def change_page(self,delta):
        self.page=max(0,min(self.page+delta,max(0,(len(self.filtered)-1)//self.PAGE)));self.render()
    def tags_text(self,card):
        data=self.tag_data.get(card["id"])
        if not data:
            cache,_=self.edhrec.cached_tags(card,self.ranks)
            if cache:data=(cache["tags"],"EDHREC (cache)")
            else:return "In caricamento…","—"
        tags,source=data
        return "  ·  ".join(f"{n} ({q:,})" if q is not None else n for n,q in tags) or "—",source
    def render(self):
        if not self.alive():return
        self.tree.delete(*self.tree.get_children());self.cards={};counts=self.store.counts()
        page_cards=self.filtered[self.page*self.PAGE:(self.page+1)*self.PAGE]
        for c in page_cards:
            i=c["id"];self.cards[i]=c;r=self.ranks.get(norm(c["name"]),{});tag,source=self.tags_text(c)
            rank=r.get("rank") or (f"~{c['edhrec_rank']}" if c.get("edhrec_rank") else "—")
            title=c["name"]+(" [richiede coppia]" if not commander_alone(c) else "")
            self.app.card_insert(self.tree,c,iid=i,image=self.app.icons.strip(c.get("mana","")),values=(rank,title,c.get("mana",""),r.get("num_decks","—"),counts.get(i,0),tag,source))
        self.status["text"]=f"{len(self.filtered)} candidati · {self.rank_status} · ~ = rank generale Scryfall, non rank come comandante"
        maxpage=max(1,(len(self.filtered)+self.PAGE-1)//self.PAGE)
        self.page_label["text"]=f"Pagina {self.page+1}/{maxpage}";self.prev.state(["!disabled"] if self.page else ["disabled"]);self.next.state(["!disabled"] if self.page+1<maxpage else ["disabled"])
        pending=[c for c in page_cards if c["id"] not in self.tag_data]
        if pending:self.load_tags(pending)
    def load_tags(self,cards):
        ranks=dict(self.ranks);seq=self.seq
        # Avoid duplicate background jobs on rapid page changes.
        for c in cards:self.tag_data[c["id"]]=([],"Caricamento…")
        def work():
            result=[]
            for i,c in enumerate(cards,1):
                self.app.report_progress(f"Caricamento archetipi EDHREC · {i}/{len(cards)} · {c['name']}")
                tags,source=self.edhrec.tags(c,ranks);result.append((c["id"],tags,source))
            return result
        def done(result):
            if not self.alive() or self.seq!=seq:return
            for i,tags,src in result:
                self.tag_data[i]=(tags,src)
                if self.tree.exists(i):
                    tag,source=self.tags_text(self.cards[i]);self.tree.set(i,"Tag più usati",tag);self.tree.set(i,"Fonte tag",source)
        def fail(e):
            if not self.alive() or self.seq!=seq:return
            for c in cards:
                i=c["id"];self.tag_data[i]=([],"Non disponibili")
                if self.tree.exists(i):
                    self.tree.set(i,"Tag più usati","—");self.tree.set(i,"Fonte tag","Non disponibili")
        self.app.run_job("Caricamento tag dei comandanti visibili…",work,done,fail,scope=self.loading)
    def selected(self):
        sel=self.tree.selection();return self.cards.get(sel[0]) if sel else None
    def detail(self):
        card=self.selected()
        if card:
            tag,source=self.tags_text(card);self.preview.show(card,f"Tag: {tag} · {source}",sequence=[self.cards[k] for k in self.tree.get_children() if k in self.cards])
    def open_edhrec(self):
        card=self.selected()
        if card:
            import webbrowser
            from services.commander_data import slug
            s=self.ranks.get(norm(card["name"]),{}).get("slug") or slug(card["name"])
            webbrowser.open("https://edhrec.com/commanders/"+s)
    def create_deck(self):
        card=self.selected()
        if not card:return
        if not commander_alone(card):messagebox.showinfo("Comandanti","Questo candidato necessita di un comandante con Choose a Background.",parent=self);return
        data=self.app.deck_form("Nuovo mazzo Commander",card["name"],"Commander")
        if not data:return
        name,fmt=data
        if fmt!="Commander":messagebox.showinfo("Comandanti","Scegli formato Commander.",parent=self);return
        d=self.app.db.write("INSERT INTO decks(name,format) VALUES(?,?)",(name,fmt))
        self.app.db.add_many(d,[(card["id"],"Comandante",1)])
        self.app.refresh_decks(d);self.app.select_zone("Mazzo");self.app.only_collection.set(self.scope.get()=="Collezione");self.app.nav.select(self.app.editor);self.destroy()
