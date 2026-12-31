"""Cardmarket price metadata and reusable configurable card-list columns."""
from __future__ import annotations
import json,time,math,sqlite3,urllib.parse,threading
from decimal import Decimal,InvalidOperation
import tkinter as tk
from tkinter import ttk,messagebox

EXTRA_COLUMNS=("Cardmarket €","Game Changer","Foil €","Stampa","Rarità","MV")
EXTRA_WIDTHS=(110,108,90,90,90,60)
DEFAULT_HIDDEN={"Foil €","Stampa","Rarità","MV","In collezione"}
PRICE_KEYS=("price_eur","price_foil_eur","price_etched_eur")
PRICE_SCOPE="oracle_min_positive"
PRICE_MAX_AGE=7*86400
PRICE_RETRY=3600
PRICE_PATCH_KEYS=(*PRICE_KEYS,"price_scope","market_checked_at","price_attempted_at")
MARKET_KEYS=(*PRICE_KEYS,"price_scope","printing_price_eur","printing_price_foil_eur","printing_price_etched_eur","game_changer","market_checked_at","cardmarket_url")
def market_metadata(raw):
    prices=raw.get("prices") or {}
    return {"price_eur":prices.get("eur"),"price_foil_eur":prices.get("eur_foil"),"price_etched_eur":prices.get("eur_etched"),
            "game_changer":raw.get("game_changer") if type(raw.get("game_changer")) is bool else None,
            "market_checked_at":int(time.time()),"cardmarket_url":(raw.get("purchase_uris") or {}).get("cardmarket","")}
def price_decimal(value):
    try:
        n=Decimal(str(value))
        return n if n.is_finite() and n>=0 else None
    except (InvalidOperation,ValueError,TypeError):return None
def minimum_print_prices(raw_cards, minima=None):
    """Minimum strictly positive EUR price, separately for each finish and Oracle ID."""
    minima={} if minima is None else minima
    for raw in raw_cards:
        oid=raw.get("oracle_id")
        if not oid or ("games" in raw and "paper" not in raw["games"]):continue
        row=minima.setdefault(oid,{k:None for k in PRICE_KEYS})
        for key,source in zip(PRICE_KEYS,("eur","eur_foil","eur_etched")):
            value=price_decimal((raw.get("prices") or {}).get(source))
            if value is not None and value>0 and (row[key] is None or value<Decimal(row[key])):
                row[key]=str(value)
    return minima

def apply_minimum_prices(card, minima):
    # Keep the actual printing's quotes separately for collection lots.
    for key in PRICE_KEYS:
        card.setdefault("printing_"+key,card.get(key))
        card[key]=minima.get(key)
    card["price_scope"]=PRICE_SCOPE
    card["market_checked_at"]=int(time.time())
    return card

def printing_market(card):
    return {k:card.get("printing_"+k,card.get(k)) for k in PRICE_KEYS}

def price_text(value):
    n=price_decimal(value)
    return "—" if n is None else "€ "+f"{n:.2f}".replace(".",",")
def game_changer_text(card):
    flag=card.get("game_changer")
    return "Sì" if flag is True else "No" if flag is False else "—"
def extra_values(card):
    if not card:card={}
    printing=" ".join(str(card[k]) for k in ("set","collector") if card.get(k))
    cmc=card.get("cmc")
    return (price_text(card.get("price_eur")),game_changer_text(card),price_text(card.get("price_foil_eur")),printing or "—",card.get("rarity") or "—",cmc if cmc is not None else "—")
def price_eligible(card):
    return bool(card and card.get("id") and not card.get("unresolved") and not card.get("is_token") and not card.get("_partner_pair") and "Token" not in (card.get("type") or ""))

def needs_price_refresh(card,now=None):
    if not price_eligible(card):return False
    now=time.time() if now is None else now
    def age(key):
        try:return now-float(card.get(key) or 0)
        except (ValueError,TypeError):return float("inf")
    if age("price_attempted_at")<PRICE_RETRY:return False
    if card.get("price_scope")!=PRICE_SCOPE:return True
    value=price_decimal(card.get("price_eur"))
    if value is None or value<=0:return age("market_checked_at")>=PRICE_RETRY
    return age("market_checked_at")>=PRICE_MAX_AGE

def needs_refresh(card):
    # Full manual metadata refresh remains separate from price-only background updates.
    if price_eligible(card):return card.get("price_scope")!=PRICE_SCOPE or not card.get("market_checked_at") or time.time()-card["market_checked_at"]>PRICE_MAX_AGE or not price_decimal(card.get("price_eur"))
    return not card.get("market_checked_at") or time.time()-card["market_checked_at"]>PRICE_MAX_AGE

def price_patch(card):
    return {"id":card["id"],**{k:card.get(k) for k in PRICE_PATCH_KEYS}}

class VisiblePriceUpdater:
    """Shared, bounded, price-only background refresh. Never changes the printing/art."""
    def __init__(self,db,api):
        self.db=db;self.api=api;self.lock=threading.Lock()
    def refresh(self,ids):
        ids=list(dict.fromkeys(ids))[:60]
        if not self.lock.acquire(blocking=False):return {"cards":[],"retry":True}
        try:
            if not ids:return {"cards":[]}
            rows=self.db.rows("SELECT data FROM cards WHERE id IN ("+",".join("?" for _ in ids)+")",ids)
            cards={c["id"]:c for row in rows if price_eligible(c:=json.loads(row["data"]))}
            requested=[k for k,c in cards.items() if needs_price_refresh(c)]
            if requested:
                try:prices,failed=self.api.fetch_minimum_prices(requested,refresh=True)
                except Exception:prices,failed={},set(requested)
                now=int(time.time())
                # Read latest data while holding a write transaction. Merge only the
                # catalog price fields, avoiding concurrent metadata/art changes.
                with self.db.connect() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    for k in requested:
                        row=conn.execute("SELECT data FROM cards WHERE id=?",(k,)).fetchone()
                        if not row:continue
                        latest=json.loads(row["data"])
                        latest["price_attempted_at"]=now
                        if k in prices and k not in failed:
                            checked,values=prices[k]
                            if checked>=float(latest.get("market_checked_at") or 0) or latest.get("price_scope")!=PRICE_SCOPE:
                                latest.update({key:values.get(key) for key in PRICE_KEYS})
                                latest["price_scope"]=PRICE_SCOPE
                                latest["market_checked_at"]=int(checked)
                        conn.execute("UPDATE cards SET data=? WHERE id=?",(json.dumps(latest,ensure_ascii=False),k))
                        cards[k]=latest
            return {"cards":[price_patch(c) for c in cards.values()],"requested":len(requested)}
        finally:self.lock.release()

def market_total(entries):
    value=Decimal(0);known=0;total=0
    for c,z,q in entries:
        total+=q;n=price_decimal(c.get("price_eur"))
        if n is not None:value+=n*q;known+=q
    return value,known,total
def market_value_label(entries):
    value,known,total=market_total(entries)
    return (price_text(value) if known else "—")+(" (parziale)" if known<total else "")+f" · {known:,}/{total:,} copie quotate".replace(",",".")
def sortable(value):
    try:return (0,float(str(value).replace("€","").replace("×","").replace(",",".").strip()))
    except ValueError:return (1,str(value).casefold())

def enrich_cards(db,api,cards,progress=lambda msg:None,force=False):
    """Update a representative printing without replacing it by another edition."""
    requests={};by_id={}
    for c in cards:
        if not c.get("name"):continue
        if c.get("_deck_art"):c=db.find(c["name"]) or c
        if not force and not needs_refresh(c):continue
        ident={"id":c["printing_id"]} if c.get("printing_id") else {"name":c["name"]}
        requests[json.dumps(ident,sort_keys=True)]=ident
        if c.get("id"):by_id[c["id"]]=c
    ids=list(requests.values());updated={};error=""
    for start in range(0,len(ids),75):
        progress(f"Cardmarket / Scryfall · {min(start+75,len(ids))}/{len(ids)} carte")
        try:fresh=api.resolve_identifiers(ids[start:start+75])
        except Exception as e:error=str(e);break
        merged=[]
        for c in fresh:
            if c.get("price_refresh_failed"):error="Prezzi di alcune ristampe non verificabili; minimi precedenti conservati se disponibili."
            old=db.find(c["name"]) or by_id.get(c["id"])
            if old and old.get("printing_id") and old.get("printing_id")!=c.get("printing_id"):
                # Preserve the selected printing, but Oracle-wide minima are valid for it too.
                if force:error="Alcune stampe non sono state aggiornate; dati precedenti conservati."
                copy=dict(old)
                if c.get("game_changer") is not None:copy["game_changer"]=c["game_changer"]
                if c.get("price_scope")==PRICE_SCOPE:copy.update({k:c[k] for k in (*PRICE_KEYS,"price_scope","market_checked_at")})
            elif old:
                copy=dict(old);copy.update({k:c[k] for k in (*MARKET_KEYS,"legalities","colors","card_colors","oracle","type","keywords","loyalty","produced_mana","mana","cmc","rarity","edhrec_rank","layout","face_types","pt","token_parts","artist","released_at","flavor_text") if k in c})
                if old.get("price_scope")==PRICE_SCOPE and c.get("price_scope")!=PRICE_SCOPE:
                    copy.update({k:old.get(k) for k in (*PRICE_KEYS,"price_scope","market_checked_at")})
                if force:
                    # Refresh real image/ruling references for the SAME printing.
                    copy.update({k:c[k] for k in ("images","art_crop","rulings_uri","face_names","url","printing_id","set","collector","set_name","lang") if c.get(k)})
                    copy["catalog_revision"]=time.time_ns()
                # Fill metadata missing from older databases, keeping existing art.
                for k,v in c.items():
                    if k not in copy or (k not in PRICE_KEYS and copy[k] in (None,"")):copy[k]=v
            else:copy=c
            updated[copy["id"]]=copy;merged.append(copy)
        if merged:db.upsert(merged)
    if force and len(updated)<len(by_id) and not error:error=f"{len(by_id)-len(updated)} carte non aggiornate."
    return updated,error

def load_columns(db,key,columns,defaults):
    try:
        row=db.rows("SELECT value FROM meta WHERE key=?",("columns:"+key,))
        data=json.loads(row[0]["value"]) if row else defaults
        if not isinstance(data,list):data=defaults
    except (ValueError,TypeError,sqlite3.Error):data=defaults
    return [c for c in columns if c in data]
def save_columns(db,key,visible):
    db.write("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",("columns:"+key,json.dumps(visible)))
def apply_columns(tree,visible):
    tree.configure(show="tree headings" if "#0" in visible else "headings",
                   displaycolumns=[c for c in tree["columns"] if c in visible and not (c=="Mana" and tree._has_mana)])
def configure_card_list(app,tree,key,has_mana):
    tree._has_mana=has_mana;tree._column_key=key;tree._card_rows={};tree._refresh_timer=None
    cols=list(tree["columns"])
    if has_mana:cols=["#0"]+[c for c in cols if c!="Mana"]
    tree._all_columns=cols;tree._required={c for c in cols if c in ("Nome","Comandante","Set")}
    tree._defaults=[c for c in cols if c not in DEFAULT_HIDDEN]
    visible=load_columns(app.db,key,cols,tree._defaults)
    apply_columns(tree,list(set(visible)|tree._required))
def column_dialog(app,tree,layout_key=None,on_change=None):
    win=tk.Toplevel(tree);win.title("Opzioni visualizzazione");win.transient(tree.winfo_toplevel());win.resizable(False,False);win.grab_set()
    f=app.frame(win,padding=16);f.pack(fill="both",expand=True)
    editor_vars={}
    layout_key=layout_key or ("editor" if tree._column_key=="editor" else None)
    if layout_key:
        from shared.editor_view import CHOICES,DEFAULTS,load_layout
        ttk.Label(f,text="Layout mazzo",style="Head.TLabel").pack(anchor="w",pady=(0,8))
        for key,label in (("view","Vista"),("group","Suddivisione"),("sort","Ordinamento nel gruppo"),("direction","Direzione")):
            r=app.frame(f);r.pack(fill="x",pady=2)
            ttk.Label(r,text=label).pack(side="left")
            v=tk.StringVar(win,value=load_layout(app.db,layout_key)[key]);editor_vars[key]=v
            ttk.Combobox(r,textvariable=v,values=CHOICES[key],state="readonly",width=21).pack(side="right",padx=(14,0))
        ttk.Separator(f).pack(fill="x",pady=8)
    ttk.Label(f,text="Informazioni da mostrare",style="Head.TLabel").pack(anchor="w",pady=(0,8))
    if editor_vars:ttk.Label(f,text="Elenco compatto mostra quantità, nome, mana, indicatore di collezione (o quantità nei mazzi tipici) e prezzo.",style="Muted.TLabel",wraplength=390).pack(anchor="w",pady=(0,5))
    current=set(tree["displaycolumns"])
    if str(tree["show"]).find("tree")>=0:current.add("#0")
    vars={}
    for col in tree._all_columns:
        v=tk.BooleanVar(win,value=col in current);vars[col]=v
        cb=ttk.Checkbutton(f,text="Costo mana (icone)" if col=="#0" else col,variable=v);cb.pack(anchor="w",pady=2)
        if col in tree._required:cb.state(["disabled"])
    ttk.Label(f,text="— = dato non disponibile · prezzo minimo tra le ristampe (non foil)",style="Muted.TLabel",wraplength=390).pack(anchor="w",pady=8)
    def save():
        visible=[c for c,v in vars.items() if v.get() or c in tree._required]
        try:
            save_columns(app.db,tree._column_key,visible)
            if editor_vars:
                from shared.editor_view import save_layout
                layout={k:v.get() for k,v in editor_vars.items()}
                save_layout(app.db,layout,layout_key)
                if layout_key=="editor":app.editor_layout=layout
        except Exception as e:messagebox.showerror("Opzioni",str(e),parent=win);return
        for other in app.card_lists:
            if other.winfo_exists() and other._column_key==tree._column_key:apply_columns(other,visible)
        win.destroy()
        callback=on_change or getattr(tree,"_on_columns_changed",None)
        if callback:callback()
        elif editor_vars:app.refresh_entries()
    def defaults():
        for c,v in vars.items():v.set(c in tree._defaults)
        if editor_vars:
            for k,v in editor_vars.items():v.set(DEFAULTS[k])
    row=app.frame(f);row.pack(fill="x")
    app.button(row,"Predefinite",defaults).pack(side="left")
    app.button(row,"Salva",save,True).pack(side="right",padx=3)
    app.button(row,"Annulla",win.destroy).pack(side="right")

def marketplace_links(card):
    def safe(url,host):
        p=urllib.parse.urlsplit(url or "")
        return url if p.scheme=="https" and p.hostname in (host,"www."+host) and not p.username and not p.password else ""
    return {"cardmarket":safe(card.get("cardmarket_url"),"cardmarket.com") or "https://www.cardmarket.com/en/Magic/Products/Search?"+urllib.parse.urlencode({"searchString":card.get("name","")}),
            "cardtrader":safe(card.get("cardtrader_url"),"cardtrader.com")}
