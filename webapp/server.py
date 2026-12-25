"""Authenticated local web companion; uses exactly the desktop SQLite database."""
from __future__ import annotations
import argparse, dataclasses, getpass, hashlib, hmac, json, os, secrets, socket, threading, time, urllib.parse
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from core.catalog import DB, ROOT, Scryfall, FORMATS, ZONES, ZONE_LABELS, make_import, norm, API
from core.collection_data import CollectionStore, context_for, candidate_error, commander_group_valid, identity, FORMAT_KEYS, parse_manabox, resolve_import, printing_metadata
from shared.card_display import market_total, price_text, enrich_cards, load_columns, save_columns, EXTRA_COLUMNS, DEFAULT_HIDDEN
from shared.card_preview import PreviewService
from core.layout import group_entries, grouped_payload, load_layout, save_layout, CHOICES
from services.commander_data import EDHREC, rankings_sort, eligible_commander, inferred_tags
from shared.deck_stats import deck_metrics, load_comparison, parse_edhrec, resolve_cards, suggestion_rows, SUGGEST_TYPES, comparison_rows, edhrec_views, save_edhrec_view
from practice.rehearsal import Rehearsal, FIELD, LIBRARY, HAND, FIELD_LANES, ZONES as GAME_ZONES
from practice.options import load_automation, load_options, save_options
from practice.tokens import token_specs, fetch_related, may_have_related
from practice.metadata import hydrate_loyalty,resolve_token_art,apply_token_art
from services.deck_compare import commander_search,load_typical,compare_decks,payload_typical,save_typical
from services.commander_similarity import discover_similar

ASSETS=Path(__file__).resolve().parents[1]/"web"
COOKIE="mtg_session"; TTL=12*3600; MAX_BODY=6*1024*1024
def credential(password):
    salt=secrets.token_hex(16)
    return {"salt":salt,"hash":hash_password(password,salt)}
def hash_password(password,salt):
    return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=2**14,r=8,p=1,dklen=32).hex()
def password_ok(password,config):
    return hmac.compare_digest(hash_password(password,config["salt"]),config["hash"])

class Login(BaseModel):password:str=Field(max_length=256)
class DeckForm(BaseModel):name:str=Field(min_length=1,max_length=150);format:str="Commander"
class EntryForm(BaseModel):card_id:str=Field(min_length=1,max_length=128);zone:str="Mazzo";quantity:int=Field(ge=0,le=9999);collection_only:bool=False
class MoveForm(BaseModel):card_id:str;source:str;target:str
class ImportForm(BaseModel):text:str=Field(max_length=5_000_000);online:bool=True;commit:bool=False;replace:bool=False
class CollectionForm(BaseModel):card_id:str;quantity:int=Field(ge=1,le=1000000)
class LotForm(BaseModel):quantity:int=Field(ge=0,le=1000000)
class LayoutForm(BaseModel):
    view:str;group:str;sort:str;direction:str
    columns:list[str]|None=None
class EDHRECViewForm(BaseModel):
    mode:str;view:str
class CompareForm(BaseModel):
    source_deck:int|None=None
    source_commanders:list[str]=Field(default_factory=list,max_length=2)
    target_deck:int|None=None
    target_commanders:list[str]=Field(default_factory=list,max_length=2)
    scope:str="Main + Commander"
class TypicalSave(BaseModel):
    name:str=Field(min_length=1,max_length=150)
    entries:list[EntryForm]=Field(min_length=1,max_length=200)
class GameAction(BaseModel):
    action:str
    uid:int=0
    selected:list[int]=Field(default_factory=list,max_length=100)
    number:int=Field(1,ge=-1000,le=1000)
    sides:int=Field(6,ge=2,le=1000000)
    target:str=""
    lane:str|None=None
    name:str=Field("",max_length=150)
    kind:str=Field("Creature — Token",max_length=150)
    pt:str=Field("1/1",max_length=30)
    spec:int=0
    options:dict=Field(default_factory=dict)

def create_app(db:DB, config, api=None, secure=False, allowed_hosts=None):
    api=api or Scryfall();store=CollectionStore(db);edhrec=EDHREC(db.path.parent/"edhrec_cache")
    preview=PreviewService(db.path.parent/"preview_cache",api)
    @asynccontextmanager
    async def lifespan(app):
        yield
        preview.shutdown()
    app=FastAPI(title="MTG Deck Studio Web",docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
    if allowed_hosts:
        from starlette.middleware.trustedhost import TrustedHostMiddleware
        app.add_middleware(TrustedHostMiddleware,allowed_hosts=allowed_hosts)
    lock=threading.RLock();auth_lock=threading.Lock()
    sessions={};attempts=defaultdict(deque);global_attempts=deque();games={}
    app.state.db=db
    def clean(now):
        for token,(expires,_) in list(sessions.items()):
            if expires<now:sessions.pop(token,None);games.pop(token,None)
        for ip,queue in list(attempts.items()):
            while queue and queue[0]<now-300:queue.popleft()
            if not queue:attempts.pop(ip,None)
    def session_key(request):
        token=request.cookies.get(COOKIE,"")
        return hashlib.sha256(token.encode()).hexdigest() if token else ""
    @app.middleware("http")
    async def guard(request,call_next):
        path=request.url.path
        if path.startswith("/api/"):
            if request.method not in ("GET","HEAD","OPTIONS"):
                if request.headers.get("X-MTG-Request")!="1":
                    return JSONResponse({"detail":"Richiesta non autorizzata."},403)
                length=request.headers.get("content-length")
                if not length or not length.isdigit() or int(length)>MAX_BODY:
                    return JSONResponse({"detail":"Richiesta troppo grande o senza lunghezza."},413)
            if path not in ("/api/login","/api/session"):
                with auth_lock:
                    clean(time.monotonic())
                    if session_key(request) not in sessions:return JSONResponse({"detail":"Accedi per continuare."},401)
        response=await call_next(request)
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["X-Frame-Options"]="DENY"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["Content-Security-Policy"]="default-src 'self'; img-src 'self' https://*.scryfall.io data:; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        if (path.startswith("/api/") and not path.endswith("/image")) or path=="/":response.headers["Cache-Control"]="no-store"
        if secure:response.headers["Strict-Transport-Security"]="max-age=31536000"
        return response
    @app.exception_handler(RequestValidationError)
    def invalid_body(request,exc):return JSONResponse({"detail":"Dati della richiesta non validi."},422)
    @app.exception_handler(ValueError)
    def invalid(request,exc):return JSONResponse({"detail":str(exc)},400)
    @app.exception_handler(RuntimeError)
    def upstream(request,exc):return JSONResponse({"detail":str(exc)},502)
    @app.get("/")
    def index():return FileResponse(ASSETS/"index.html")
    app.mount("/static",StaticFiles(directory=ASSETS),name="static")
    @app.get("/api/session")
    def session(request:Request):
        with auth_lock:
            clean(time.monotonic());return {"authenticated":session_key(request) in sessions}
    @app.post("/api/login")
    def login(data:Login,request:Request):
        now=time.monotonic();ip=request.client.host if request.client else "unknown"
        with auth_lock:
            clean(now);a=attempts[ip]
            while global_attempts and global_attempts[0]<now-60:global_attempts.popleft()
            if len(a)>=8 or len(global_attempts)>=30:raise HTTPException(429,"Troppi tentativi. Riprova tra qualche minuto.")
            a.append(now);global_attempts.append(now)
        if not password_ok(data.password,config):raise HTTPException(401,"Password errata.")
        token=secrets.token_urlsafe(32);key=hashlib.sha256(token.encode()).hexdigest()
        with auth_lock:
            attempts.pop(ip,None)
            if len(sessions)>=64:
                oldest=min(sessions,key=lambda k:sessions[k][0]);sessions.pop(oldest,None);games.pop(oldest,None)
            sessions[key]=(now+TTL,now)
        response=JSONResponse({"ok":True})
        response.set_cookie(COOKIE,token,max_age=TTL,httponly=True,secure=secure,samesite="strict",path="/")
        return response
    @app.post("/api/logout")
    def logout(request:Request):
        with auth_lock:
            key=session_key(request);sessions.pop(key,None);games.pop(key,None)
        r=JSONResponse({"ok":True});r.delete_cookie(COOKIE,path="/",secure=secure,httponly=True,samesite="strict");return r
    def deck(did):
        rows=db.rows("SELECT * FROM decks WHERE id=?",(did,))
        if not rows:raise HTTPException(404,"Mazzo non trovato.")
        return dict(rows[0])
    def card(cid):
        rows=db.rows("SELECT data FROM cards WHERE id=?",(cid,))
        if not rows:raise HTTPException(404,"Carta non trovata.")
        return json.loads(rows[0]["data"])
    def check_zone(zone):
        if zone not in ZONES:raise ValueError("Zona non valida.")
    def check_fmt(fmt):
        if fmt not in FORMATS:raise ValueError("Formato non valido.")
    def priced(entries):
        total,known,n=market_total(entries)
        return {"price":price_text(total) if known else "—","priced":known,"total":n}
    def layout_columns(key):
        columns=("#0","Q.tà","Nome","Tipo","Possedute",*EXTRA_COLUMNS)
        if key=="typical":columns=("Zona",*columns)
        return load_columns(db,key,columns,[c for c in columns if c not in DEFAULT_HIDDEN])
    def persist_layout(data,key):
        prefs=data.model_dump(exclude={"columns"})
        if any(v not in CHOICES[k] for k,v in prefs.items()):raise ValueError("Opzioni non valide.")
        if data.columns is not None:
            allowed={"#0","Q.tà","Nome","Tipo","Possedute",*EXTRA_COLUMNS}
            if key=="typical":allowed.add("Zona")
            if not set(data.columns)<=allowed:raise ValueError("Colonna non valida.")
            save_columns(db,key,list(dict.fromkeys(["Nome",*data.columns])))
        save_layout(db,prefs,key)
        return prefs
    def entries_payload(did):
        d=deck(did);entries=db.deck_entries(did);owned=store.counts()
        prefs=load_layout(db)
        grouped={}
        for zone in ZONES:
            rows={c["id"]:(c,z,q) for c,z,q in entries if z==zone}
            grouped[zone]=grouped_payload(rows,prefs)
        return {**d,"groups":grouped,"entries":[{"card":c,"zone":z,"quantity":q,"owned":owned.get(c["id"],0)} for c,z,q in entries],"metrics":deck_metrics(entries,owned),"value":priced([(c,z,q) for c,z,q in entries if z in ("Mazzo","Comandante")]),"layout":load_layout(db),"columns":layout_columns("editor")}
    @app.get("/api/decks")
    def decks():
        rows=[]
        for d in db.rows("SELECT * FROM decks ORDER BY name COLLATE NOCASE"):
            e=db.deck_entries(d["id"]);chosen=[(c,z,q) for c,z,q in e if z in ("Mazzo","Comandante")]
            rows.append({**dict(d),"cards":sum(q for _,_,q in chosen),"commanders":[c["name"] for c,z,q in e if z=="Comandante"],"value":priced(chosen)})
        return {"decks":rows,"catalog":db.catalog_count()}
    @app.post("/api/decks",status_code=201)
    def create_deck(data:DeckForm):
        check_fmt(data.format)
        if not data.name.strip():raise ValueError("Nome obbligatorio.")
        return {"id":db.write("INSERT INTO decks(name,format) VALUES(?,?)",(data.name.strip(),data.format))}
    @app.get("/api/decks/{did}")
    def get_deck(did:int):return entries_payload(did)
    @app.put("/api/decks/{did}")
    def edit_deck(did:int,data:DeckForm):
        deck(did);check_fmt(data.format)
        if not data.name.strip():raise ValueError("Nome obbligatorio.")
        db.write("UPDATE decks SET name=?,format=?,updated=CURRENT_TIMESTAMP WHERE id=?",(data.name.strip(),data.format,did));return entries_payload(did)
    @app.delete("/api/decks/{did}")
    def delete_deck(did:int):
        deck(did);db.write("DELETE FROM decks WHERE id=?",(did,));return {"ok":True}
    @app.post("/api/decks/{did}/duplicate")
    def duplicate(did:int):
        d=deck(did)
        with db.connect() as con:
            new=con.execute("INSERT INTO decks(name,format) VALUES(?,?)",(d["name"]+" (copia)",d["format"])).lastrowid
            con.execute("INSERT INTO entries SELECT ?,card_id,zone,qty FROM entries WHERE deck_id=?",(new,did))
        return {"id":new}
    @app.put("/api/decks/{did}/entries")
    def set_entry(did:int,data:EntryForm):
        with lock:
            d=deck(did);check_zone(data.zone);c=card(data.card_id);e=db.deck_entries(did)
            old=next((q for x,z,q in e if x["id"]==c["id"] and z==data.zone),0)
            if data.quantity>old:
                err=candidate_error(c,context_for(e,d["format"],data.zone,store.counts() if data.collection_only else None),data.quantity-old)
                if err:raise ValueError(err)
            with db.connect() as con:
                if data.quantity:con.execute("INSERT INTO entries VALUES(?,?,?,?) ON CONFLICT(deck_id,card_id,zone) DO UPDATE SET qty=excluded.qty",(did,c["id"],data.zone,data.quantity))
                else:con.execute("DELETE FROM entries WHERE deck_id=? AND card_id=? AND zone=?",(did,c["id"],data.zone))
                con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
            return entries_payload(did)
    @app.post("/api/decks/{did}/move")
    def move(did:int,data:MoveForm):
        with lock:
            d=deck(did);check_zone(data.source);check_zone(data.target)
            if data.source==data.target:return entries_payload(did)
            c=card(data.card_id);e=db.deck_entries(did)
            qty=next((q for x,z,q in e if x["id"]==c["id"] and z==data.source),0)
            if not qty:raise ValueError("Carta assente nella zona.")
            remaining=[(x,z,q) for x,z,q in e if not (x["id"]==c["id"] and z==data.source)]
            if data.source!="Comandante" or data.target in ("Comandante","Companion"):
                error=candidate_error(c,context_for(remaining,d["format"],data.target),qty)
                if error:raise ValueError(error)
            db.move(did,c["id"],data.source,data.target,qty);return entries_payload(did)
    @app.post("/api/decks/{did}/import")
    def import_deck(did:int,data:ImportForm):
        deck(did);found,missing,error=make_import(db,api,data.text,data.online)
        if data.commit:
            with lock,db.connect() as con:
                if data.replace:con.execute("DELETE FROM entries WHERE deck_id=?",(did,))
                con.executemany("INSERT INTO entries VALUES(?,?,?,?) ON CONFLICT(deck_id,card_id,zone) DO UPDATE SET qty=qty+excluded.qty",[(did,i,z,q) for i,z,q,_ in found])
                con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
        return {"recognized":[{"name":n,"zone":z,"quantity":q} for _,z,q,n in found],"missing":missing,"error":error,"committed":data.commit}
    @app.get("/api/search")
    def search(q:str=Query("",max_length=300),deck_id:int|None=None,zone:str="Mazzo",owned:bool=False,online:bool=True,page:int=Query(0,ge=0,le=1000)):
        check_zone(zone);counts=store.counts();ctx=None;fmt=None;colors=None
        if deck_id is not None:
            d=deck(deck_id);ctx=context_for(db.deck_entries(deck_id),d["format"],zone,counts if owned else None);fmt=FORMAT_KEYS.get(d["format"])
            if d["format"]=="Commander" and zone!="Comandante":
                if not commander_group_valid(ctx["commanders"]):raise ValueError("Imposta prima un comandante valido.")
                colors=identity(ctx["commanders"])
        pred=lambda c:not ctx or not candidate_error(c,ctx)
        if online and not owned:
            base=f"({q})" if q.strip() else "game:paper"
            if fmt:base+=" f:"+fmt
            if ctx and ctx["fmt"]=="Commander" and zone=="Comandante":base+=" is:commander"
            if zone=="Companion":base+=" keyword:companion"
            if colors is not None:base+=" id:"+(colors.lower() or "c")
            url=API+"/cards/search?"+urllib.parse.urlencode({"q":base,"unique":"cards","order":"name","page":page+1})
            items,nxt=api.search(base,url);db.upsert(items);items=[c for c in items if pred(c)];next_page=page+1 if nxt else None
        else:
            items,nxt=db.offline(q,page*100,collection_only=owned,predicate=pred if ctx else None,legal_format=fmt,color_identity=colors)
            next_page=page+1 if nxt is not None else None
        return {"cards":[{"card":c,"owned":counts.get(c["id"],0)} for c in items],"next":next_page}
    @app.get("/api/cards/{cid}/details")
    def details(cid:str):
        c=card(cid)
        res=preview.load(c)
        return {"card":c,"rulings":res.get("rules"),"warnings":res.get("warnings",[])}
    @app.get("/api/cards/{cid}/image")
    def image(cid:str,face:int=Query(0,ge=0,le=9)):
        c=card(cid);paths=preview.load_art(c)
        if face>=len(paths) or not paths[face]:raise HTTPException(404,"Immagine non disponibile.")
        return FileResponse(paths[face],media_type="image/png",headers={"Cache-Control":"private, max-age=3600"})
    @app.get("/api/collection")
    def collection(q:str="",page:int=Query(0,ge=0,le=10000)):
        owned=store.counts();cards,nxt=db.offline(q,page*100,collection_only=True)
        return {"cards":[{"card":c,"owned":owned.get(c["id"],0)} for c in cards],"next":page+1 if nxt is not None else None,"stats":store.stats()}
    @app.post("/api/collection")
    def add_collection(data:CollectionForm):
        c=card(data.card_id);store.add([(c,printing_metadata(c,data.quantity))]);return {"ok":True}
    @app.get("/api/collection/{cid}/lots")
    def lots(cid:str):
        card(cid);return [{"id":i,"details":m,"quantity":q} for i,m,q in store.lots(cid)]
    @app.put("/api/collection/lots/{lid}")
    def lot(lid:str,data:LotForm):
        store.change_lot(lid,data.quantity);return {"ok":True}
    @app.post("/api/collection/import")
    def csv_import(data:ImportForm):
        found,missing,unverified,errors=resolve_import(db,api,parse_manabox(data.text),data.online)
        if data.commit:store.add(found,replace=data.replace)
        return {"recognized":[{"name":c["name"],"quantity":m["quantity"],"set":m.get("set")} for c,m in found],"missing":missing,"unverified":unverified,"errors":errors,"committed":data.commit}
    @app.get("/api/commanders")
    def commanders(q:str="",owned:bool=True,page:int=Query(0,ge=0,le=500)):
        counts=store.counts();all_cards=[json.loads(r["data"]) for r in db.rows("SELECT data FROM cards WHERE instr(type,'Legendary')>0 OR instr(lower(oracle),'can be your commander')>0")]
        found=[c for c in all_cards if eligible_commander(c) and (not owned or counts.get(c["id"],0)) and norm(q) in norm(c["name"])]
        ranks,source=edhrec.ranking();ordered=rankings_sort(found,ranks);chunk=ordered[page*50:(page+1)*50]
        output=[]
        for c in chunk:
            cached,_=edhrec.cached_tags(c,ranks)
            tags=[f"{n} ({q})" for n,q in cached["tags"]] if cached and cached.get("tags") else inferred_tags(c)
            output.append({"card":c,"owned":counts.get(c["id"],0),"rank":ranks.get(norm(c["name"]),{}),"tags":tags,"tag_source":"EDHREC (cache)" if cached and cached.get("tags") else "Stimati dal testo"})
        return {"cards":output,"source":source,"next":page+1 if len(ordered)>(page+1)*50 else None}
    @app.put("/api/edhrec/view")
    def edhrec_view(data:EDHRECViewForm):
        return save_edhrec_view(db,data.mode,data.view)
    @app.get("/api/decks/{did}/edhrec")
    def recommendations(did:int,force:bool=False):
        d=deck(did);e=db.deck_entries(did);cmd=[c for c,z,q in e if z=="Comandante" for _ in range(q)]
        if d["format"]!="Commander" or not commander_group_valid(cmd):raise ValueError("Imposta un comandante valido.")
        data,slug,source=load_comparison(edhrec,cmd,force=force);rows,tags,total=parse_edhrec(data);cards,error=resolve_cards(db,api,rows,e,lambda x:None,force)
        counts=store.counts();main={norm(c["name"]):q for c,z,q in e if z=="Mazzo"};suggest=suggestion_rows(rows,cards,e,d["format"])
        def payload(k,r,c):return {**r,"card":c,"owned":counts.get(c["id"],0) if c else 0,"in_deck":main.get(k,0)}
        return {"source":source,"error":error,"tags":tags,"total":total,"views":edhrec_views(db),"comparison":[payload(k,r,c) for k,r,c,q in comparison_rows(rows,cards,e)],"suggestions":[payload(k,r,c) for k,r,c in suggest]}
    @app.get("/api/typical/commanders")
    def typical_commanders(q:str=Query("",max_length=150),online:bool=True):
        return {"cards":commander_search(db,api,q,online)}
    @app.get("/api/typical/similar")
    def typical_similar(commanders:list[str]=Query(...,max_length=2),online:bool=True):
        return discover_similar(db,api,edhrec,[card(cid) for cid in commanders],online)
    @app.get("/api/typical")
    def typical(commanders:list[str]=Query(...,max_length=2),force:bool=False):
        result=load_typical(edhrec,db,api,[card(cid) for cid in commanders],force=force)
        prefs=load_layout(db,"typical")
        groups=[]
        for zone in ("Comandante","Mazzo"):
            rows={z+":"+c["id"]:(c,z,q) for c,z,q in result["entries"] if z==zone}
            for group in grouped_payload(rows,prefs):
                if zone=="Comandante":group["label"]="Commander · "+group["label"]
                groups.append(group)
        return {**payload_typical(result,store.counts()),"layout":prefs,"columns":layout_columns("typical"),"groups":groups}
    @app.put("/api/typical/layout")
    def typical_layout(data:LayoutForm):
        return persist_layout(data,"typical")
    @app.post("/api/typical/save")
    def typical_save(data:TypicalSave):
        entries=[(card(e.card_id),e.zone,e.quantity) for e in data.entries]
        return {"id":save_typical(db,data.name,entries)}
    @app.post("/api/compare")
    def compare(data:CompareForm):
        def resolve(did,ids):
            if did is not None and not ids:return {**deck(did),"entries":db.deck_entries(did)}
            if did is None and ids:return load_typical(edhrec,db,api,[card(cid) for cid in ids])
            raise ValueError("Seleziona un solo mazzo per lato.")
        a=resolve(data.source_deck,data.source_commanders)
        b=resolve(data.target_deck,data.target_commanders)
        counts=store.counts()
        result=compare_decks(a["entries"],b["entries"],data.scope,counts)
        for row in result["rows"]:row["owned"]=counts.get(row["card"]["id"],0)
        return {**result,"name_a":a["name"],"name_b":b["name"],"source_a":a.get("source"),"source_b":b.get("source")}
    @app.get("/api/layout")
    def get_layout():return load_layout(db)
    @app.put("/api/layout")
    def layout(data:LayoutForm):
        return persist_layout(data,"editor")
    @app.post("/api/decks/{did}/prices")
    def prices(did:int):
        deck(did);_,error=enrich_cards(db,api,[c for c,z,q in db.deck_entries(did)],force=True)
        return {"deck":entries_payload(did),"error":error}
    @app.post("/api/decks/{did}/practice")
    def practice(did:int,request:Request):
        d=deck(did);e=db.deck_entries(did)
        if sum(q for _,z,q in e if z in ("Mazzo","Comandante"))>1000:raise ValueError("Troppe carte per la prova.")
        e,missing=hydrate_loyalty(db,api,e)
        with lock:
            game=Rehearsal(e,d["format"]);game.loyalty_missing=missing;game.token_requests={};game.token_choices={};games[session_key(request)]=(did,game)
            return game_state(game)
    def game_state(g):
        return {"last_roll":g.last_roll,"loyalty_missing":getattr(g,"loyalty_missing",[]),"turn":g.turn,"phase":g.phase,"mulligans":g.mulligans,"bottom_due":g.bottom_due,"player_life":g.player_life,"ghost_life":g.ghost_life,"mana":g.mana,"library":len(g.zones[LIBRARY]),"zones":{z:[dataclasses.asdict(p) for p in items] for z,items in g.zones.items() if z!=LIBRARY},"log":g.log[-30:],"options":load_options(db),"lanes":FIELD_LANES}
    @app.get("/api/practice/tokens")
    def associated_tokens(request:Request,uid:int):
        with lock:
            current=games.get(session_key(request))
            if not current:raise HTTPException(404,"Avvia un test mazzo.")
            _,piece=current[1].locate(uid)
            g=current[1];source=dict(piece.card)
        parsed=token_specs(source)
        linked=[]
        if may_have_related(source):
            try:linked=fetch_related(source,api)
            except Exception:pass
        specs=linked+[s for s in parsed if not any(x["name"].casefold()==s["name"].casefold() and x["pt"]==s["pt"] and x["colors"]==s["colors"] for x in linked)]
        with lock:
            if games.get(session_key(request), (None,None))[1] is g:g.token_choices[uid]=specs
        return specs
    @app.get("/api/practice/piece/{uid}/image")
    def piece_image(uid:int,request:Request):
        with lock:
            current=games.get(session_key(request))
            if not current:raise HTTPException(404,"Avvia un test mazzo.")
            _,piece=current[1].locate(uid);data=dict(piece.card)
        paths=preview.load_art(data)
        if not paths or not paths[0]:raise HTTPException(404,"Immagine non disponibile.")
        return FileResponse(paths[0],media_type="image/png",headers={"Cache-Control":"no-store"})
    @app.post("/api/practice/action")
    def action(data:GameAction,request:Request):
        with lock:
            current=games.get(session_key(request))
            if not current:raise HTTPException(404,"Avvia un test mazzo.")
            did,g=current;opt=load_automation(db);a=data.action;n=data.number
            if a=="keep":g.keep(data.selected,opt["draw_first"])
            elif a=="mulligan":g.mulligan(opt["free_mulligan"])
            elif a=="draw":g.draw(max(1,min(100,n)))
            elif a=="turn":g.next_turn(opt["auto_draw"])
            elif a=="phase":g.next_phase()
            elif a=="untap":g.untap_all()
            elif a=="play":g.play(data.uid,data.lane)
            elif a=="tap":g.toggle_tap(data.uid)
            elif a=="move":g.move(data.uid,data.target,field_lane=data.lane)
            elif a=="counter":g.counter(data.uid,data.name,n)
            elif a=="life":g.life(data.target,n)
            elif a=="attack":g.attack(data.uid,max(0,n))
            elif a=="shuffle":g.shuffle()
            elif a=="mill":g.mill(max(1,n))
            elif a=="discard_random":g.discard_random()
            elif a=="roll":g.roll(data.sides)
            elif a=="mana":
                g.require_started()
                if data.target not in g.mana:raise ValueError("Colore non valido.")
                g.mana[data.target]=max(0,g.mana[data.target]+n)
            elif a=="token" or a=="related_token":
                g.require_started()
                if len(g.zones[FIELD])+max(1,min(100,n))>1000:raise ValueError("Limite pedine raggiunto.")
                source={}
                if a=="related_token":
                    _,piece=g.locate(data.uid);source=piece.card;specs=g.token_choices.get(data.uid,token_specs(source))
                    if not 0<=data.spec<len(specs):raise ValueError("Pedina non disponibile.")
                    spec=specs[data.spec];pt=data.pt if data.pt!="1/1" else spec["pt"]
                    details={**spec,"token_tapped":spec.get("tapped",False)}
                else:
                    spec=dict(name=data.name,type=data.kind,pt=data.pt);pt=data.pt;details={}
                pieces=g.token(spec["name"],spec["type"],pt,max(1,min(100,n)),details)
                metadata=resolve_token_art(preview,spec,source)
                for p in pieces:
                    p.card["art_status"]="ready" if apply_token_art(p,metadata) else "unavailable"
                    g.token_requests[p.uid]=(spec,source)
            elif a=="retry_token":
                _,p=g.locate(data.uid)
                if p.token and p.uid in g.token_requests:
                    spec,source=g.token_requests[p.uid];metadata=resolve_token_art(preview,spec,source)
                    if apply_token_art(p,metadata):p.card["art_status"]="ready"
                    else:p.card["art_status"]="unavailable"
            elif a=="options":save_options(db,data.options)
            elif a=="reset":g.reset();g.token_requests.clear();g.token_choices.clear()
            else:raise ValueError("Comando non valido.")
            return game_state(g)
    return app

def main():
    parser=argparse.ArgumentParser(description="MTG Deck Studio Web")
    parser.add_argument("--lan",action="store_true",help="accesso dalla rete locale (HTTP)")
    parser.add_argument("--https-proxy",action="store_true",help="solo localhost, cookie HTTPS, dietro proxy/tunnel")
    parser.add_argument("--port",type=int,default=8000)
    parser.add_argument("--reset-password",action="store_true")
    parser.add_argument("--allowed-host",action="append",default=[])
    args=parser.parse_args()
    if args.lan and args.https_proxy:parser.error("--lan e --https-proxy sono alternativi.")
    if args.https_proxy and not args.allowed_host:parser.error("In modalità HTTPS indica almeno --allowed-host DOMINIO.")
    ROOT.mkdir(parents=True,exist_ok=True)
    file=ROOT/"web_auth.json"
    if args.reset_password or not file.exists():
        print("Configura la password di accesso Web (almeno 12 caratteri).")
        while True:
            p=getpass.getpass("Password: ")
            if len(p)<12 or len(p)>256:print("Usa 12–256 caratteri.");continue
            if p!=getpass.getpass("Ripeti password: "):print("Non coincidono.");continue
            break
        tmp=file.with_suffix(".tmp")
        with open(tmp,"w",encoding="utf-8") as f:json.dump(credential(p),f)
        if os.name!="nt":os.chmod(tmp,0o600)
        tmp.replace(file)
    config=json.loads(file.read_text())
    host="0.0.0.0" if args.lan else "127.0.0.1"
    print(f"Accesso sul PC: http://127.0.0.1:{args.port}")
    if args.lan:
        try:
            addresses=sorted({x[4][0] for x in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET) if not x[4][0].startswith("127.")})
            for ip in addresses:print(f"Rete locale: http://{ip}:{args.port}")
        except OSError:pass
        print("Solo LAN fidata: HTTP non cifrato. Non aprire la porta sul router.")
    if args.https_proxy:print("Modalità HTTPS: usa il dominio del reverse proxy/tunnel; nessuna porta pubblica diretta.")
    import uvicorn
    uvicorn.run(create_app(DB(ROOT/"studio.sqlite3"),config,secure=args.https_proxy,allowed_hosts=args.allowed_host or None),host=host,port=args.port,proxy_headers=False,workers=1)
if __name__=="__main__":main()
