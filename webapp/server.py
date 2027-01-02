"""Account-aware web companion sharing the desktop SQLite catalog and owner data."""
from __future__ import annotations
import re, argparse, dataclasses, getpass, hashlib, hmac, json, os, secrets, socket, threading, time, urllib.parse
from collections import defaultdict, deque, Counter, OrderedDict
import atexit,sys,shutil,tempfile
from io import BytesIO
from pathlib import Path
from flask import Flask, Request, request, g, jsonify, send_file, send_from_directory
from werkzeug.exceptions import HTTPException as WerkzeugHTTPException
from webapp.accounts import Preferences,AccountCollection,username
from webapp.deck_filters import DeckAdvancedFilter, MyDeckPreferences, match_deck
from core.deck_folders import DeckFolders
from core.deck_legality import validate_deck
from core import deck_revisions as revisions
from core.deck_math import deck_math, aggregate_deck_math
from core.mana_probability import mana_analysis
from core.mana_simulation import simulate as simulate_mana, cache_key as mana_cache_key, MAX_LIBRARY, TRIALS as MANA_TRIALS
from core.collection_data import export_manabox
from core.local_query import compile_query
from webapp.http import register, HTTPException, Query
from pydantic import BaseModel, Field
from core.catalog import DB, ROOT, Scryfall, FORMATS, ZONES, ZONE_LABELS, make_import, parse_list, norm, API
from core.collection_data import CollectionStore, context_for, candidate_error, commander_group_valid, identity, FORMAT_KEYS, parse_manabox, resolve_import, printing_metadata
from shared.card_display import market_total, price_text, enrich_cards, VisiblePriceUpdater, load_columns, save_columns, EXTRA_COLUMNS, DEFAULT_HIDDEN
from shared.card_preview import PreviewService,commander_art_url
from core.layout import group_entries, grouped_payload, load_layout, save_layout, CHOICES, normalize_view
from services.commander_data import EDHREC, rankings_sort, eligible_commander, inferred_tags
from services.card_research import research,cardtrader_link,search_cards,card_salt
from services.card_printings import printings,get_printing,set_choice,apply_printing
from shared.card_display import marketplace_links
from shared.deck_stats import deck_metrics, load_comparison, parse_edhrec, edhrec_slug_candidates, resolve_cards, suggestion_rows, SUGGEST_TYPES, comparison_rows, edhrec_views, save_edhrec_view
from practice.rehearsal import Rehearsal, FIELD, LIBRARY, HAND, FIELD_LANES, ZONES as GAME_ZONES
from practice.match import PracticeMatch, MAX_GHOSTS, PUBLIC_ZONES
from practice.persistence import SaveStore
from practice.options import load_automation, load_options, save_options
from practice.tokens import token_specs, fetch_related, may_have_related
from practice.metadata import hydrate_loyalty,resolve_token_art,apply_token_art
from services.deck_compare import random_commander,commander_search,load_typical,compare_decks,payload_typical,save_typical
from services.commander_similarity import discover_similar
from services.deck_power import Spellbook,evaluate,game_changer
from services.power_scores import PowerScores,fingerprint
from services import brackets as bracket_service
from services.auto_bracket import AutoBracket
from services.batch_spellbook import BatchSpellbook
from services.rule0 import render_rule0
from services.moxfield import fetch_deck,MAX_ROWS
from services.deck_improve import suggest as suggest_swaps,swap as improve_swap,score as local_power,simulate as simulate_swaps,protected_combo_cards,SOURCES as IMPROVE_SOURCES
from core.deck_sections import sections, section_name, rules_zone
from services.deck_cuts import excess, suggest_cuts
from core.version import VERSION
from core.android_distribution import latest as latest_android, apk_path, phone_origin, configured_phone_origin, qr_png, build_status as android_build_status
from services import bug_reports
from core.health_identity import TOKEN_ENV, CHALLENGE_HEADER, PROOF_HEADER, proof
from core.runtime import STANDARD,RASPBERRY_PI,WEB_PROFILES,data_dir,process_memory_mb,allowed_hosts as configured_hosts

ASSETS=Path(os.environ["MTG_WEB_DIST"]).resolve() if os.environ.get("MTG_WEB_DIST") else Path(__file__).resolve().parents[1]/"web_dist"
COOKIE="mtg_session"; PRACTICE_COOKIE="mtg_practice_guest"; TTL=12*3600; REMEMBER_TTL=30*24*3600; MAX_BODY=6*1024*1024
def credential(password):
    salt=secrets.token_hex(16)
    return {"salt":salt,"hash":hash_password(password,salt)}
def hash_password(password,salt):
    return hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=2**14,r=8,p=1,dklen=32).hex()
def password_ok(password,config):
    return hmac.compare_digest(hash_password(password,config["salt"]),config["hash"])

class PowerForm(BaseModel):
    provider:str
    action:str
    fingerprint:str=Field(max_length=64)
    consent:bool=False

class Login(BaseModel):
    username:str=Field("admin",max_length=32)
    password:str=Field(max_length=256)
    remember:bool=False
class ProfileForm(BaseModel):
    first_name:str=Field("",max_length=80)
    last_name:str=Field("",max_length=80)
    email:str=Field("",max_length=254)
class PasswordForm(BaseModel):
    current_password:str=Field(max_length=256)
    new_password:str=Field(min_length=12,max_length=256)
class ViewForm(BaseModel):section:str;view:str
class PracticeDisplay(BaseModel):
    zoom:int=Field(0,ge=0,le=220)
    expanded:bool=False
    battlefield_width:int=Field(0,ge=0,le=340)
class TypicalPractice(BaseModel):commanders:list[str]=Field(min_length=1,max_length=2)
class FolderForm(BaseModel):name:str=Field(min_length=1,max_length=100)
class FolderMove(BaseModel):folder_id:int|None=None
class CardTagsForm(BaseModel):
    tags:list[str]=Field(max_length=60)
class RefreshCardsForm(BaseModel):ids:list[str]=Field(max_length=250)
class DeckForm(BaseModel):name:str=Field(min_length=1,max_length=150);format:str="Commander";public:bool|None=None
class VisibilityForm(BaseModel):public:bool
class DeclaredBracketForm(BaseModel):value:int|None=Field(ge=1,le=5,strict=True)
class ComboCardsForm(BaseModel):names:list[str]=Field(min_length=1,max_length=60)
class ComboAdd(BaseModel):combo_id:str=Field(min_length=1,max_length=256);zone:str="Maybeboard"
class ImproveForm(BaseModel):source:str
class ImproveApply(ImproveForm):add_id:str;cut_id:str;revision:str=Field(max_length=64)
class SwapChoice(BaseModel):add_id:str=Field(min_length=1,max_length=128);cut_id:str=Field(min_length=1,max_length=128)
class ImproveBatch(ImproveForm):revision:str=Field(min_length=64,max_length=64);swaps:list[SwapChoice]=Field(min_length=1,max_length=15)
class ImproveBatchApply(ImproveBatch):preview_token:str=Field(min_length=64,max_length=64)
class MoxfieldForm(BaseModel):url:str=Field(max_length=1000)
class NewListForm(DeckForm):text:str=Field(min_length=1,max_length=150000)
class ArtForm(BaseModel):printing_id:str|None=None
class EntryForm(BaseModel):card_id:str=Field(min_length=1,max_length=128);zone:str="Mazzo";quantity:int=Field(ge=0,le=9999);collection_only:bool=False
class MoveForm(BaseModel):card_id:str;source:str;target:str
class BatchMoveItem(BaseModel):
    card_id:str=Field(min_length=1,max_length=128)
    source:str
    quantity:int|None=Field(default=None,ge=1,le=9999)
class BatchMoveForm(BaseModel):
    items:list[BatchMoveItem]=Field(min_length=1,max_length=500)
    target:str
    revision:str|None=None
class SectionForm(BaseModel):name:str=Field(min_length=1,max_length=40)
class BulkEditForm(BaseModel):
    text:str=Field(max_length=150000)
    revision:str=Field(min_length=64,max_length=64)
    online:bool=True

class ImportForm(BaseModel):text:str=Field(max_length=5_000_000);online:bool=True;commit:bool=False;replace:bool=False
class CollectionForm(BaseModel):card_id:str;quantity:int=Field(ge=1,le=1000000)
class LotForm(BaseModel):quantity:int=Field(ge=0,le=1000000)
class LayoutForm(BaseModel):
    view:str;group:str;sort:str;direction:str
    columns:list[str]|None=None
class EDHRECViewForm(BaseModel):
    mode:str;view:str
class EDHRECColumnsForm(BaseModel):
    mode:str;columns:list[str]=Field(max_length=30)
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
    grid_x:int|None=Field(None,ge=0,le=8190)
    grid_y:int|None=Field(None,ge=0,le=8190)
    auto_stack:bool=False
    target_uid:int=0
    name:str=Field("",max_length=150)
    kind:str=Field("Creature — Token",max_length=150)
    pt:str=Field("1/1",max_length=30)
    bottom:bool=False
    position:int=Field(1,ge=1,le=10000)
    spec:int=0
    options:dict=Field(default_factory=dict)

class GhostSlot(BaseModel):
    deck:int|None=None
    commanders:list[str]=Field(default_factory=list,max_length=2)
class GhostSetup(BaseModel):
    decks:list[int]=Field(default_factory=list,max_length=MAX_GHOSTS)
    slots:list[GhostSlot]|None=Field(None,max_length=MAX_GHOSTS)

class PracticeSaveForm(BaseModel):
    name:str=Field(min_length=1,max_length=100)
    selected:list[int]=Field(default_factory=list,max_length=100)
    faces:dict[int,int]=Field(default_factory=dict,max_length=1000)
    draft:list[GhostSlot]=Field(default_factory=list,max_length=MAX_GHOSTS)

def create_app(db:DB, config, api=None, secure=False, allowed_hosts=None,profile=STANDARD,allow_guests=True,allow_registration=True,auth_file=None,auto_bracket=True):
    api=api or Scryfall(interval=profile.request_interval,cache_limit=profile.price_cache_limit)
    if isinstance(api,Scryfall):api.price_db=db
    legacy_store=CollectionStore(db);folders=DeckFolders(db);edhrec=EDHREC(db.path.parent/"edhrec_cache")
    preview=PreviewService(db.path.parent/"preview_cache",api,workers=profile.preview_workers)
    spellbook=Spellbook(db.path.parent/"spellbook_cache",db)
    auto=AutoBracket(spellbook,enabled=auto_bracket and os.environ.get("MTG_AUTO_BRACKET","1")!="0")
    batch_spellbook=BatchSpellbook(db,spellbook)
    power_scores=PowerScores(db);saved_games=SaveStore(db)
    app=Flask(__name__,static_folder=None)
    app.config["MAX_CONTENT_LENGTH"]=MAX_BODY
    if allowed_hosts:app.config["TRUSTED_HOSTS"]=allowed_hosts
    atexit.register(preview.shutdown);atexit.register(auto.shutdown);atexit.register(batch_spellbook.shutdown)
    app.extensions["studio_auto_bracket"]=auto
    app.extensions["studio_batch_spellbook"]=batch_spellbook
    app.extensions["studio_preview"]=preview
    lock=threading.RLock();auth_lock=threading.Lock();credential_lock=threading.Lock()
    auth_file=Path(auth_file) if auth_file is not None else db.path.parent/"web_auth.json"
    owner_name=config.get("username","admin");sessions={};remembered=set();guest_prefs={};attempts=defaultdict(deque);global_attempts=deque();games={}
    # Optional owner alias configured directly in SQLite by the PC owner.
    # An unregistered name can never gain owner privileges by registering later.
    linked=db.rows("SELECT u.username FROM meta m JOIN web_users u ON u.username=m.value WHERE m.key='web_desktop_account'")
    linked_owner=linked[0]["username"] if linked else None
    app.extensions["studio_db"]=db
    revisions.init(db)
    def forget_memory(key):
        sessions.pop(key,None);remembered.discard(key);games.pop(key,None);guest_prefs.pop(key,None)
    def clean(now):
        for token,(expires,_) in list(sessions.items()):
            if expires<now:forget_memory(token)
        for ip,queue in list(attempts.items()):
            while queue and queue[0]<now-300:queue.popleft()
            if not queue:attempts.pop(ip,None)
    def session_key(request):return g.session_key
    def credential_stamp(account):
        rows=db.rows("SELECT salt,hash FROM web_users WHERE username=?",(account,)) if account!=owner_name else []
        cred=config if account==owner_name else dict(rows[0]) if rows else None
        return hashlib.sha256((cred["salt"]+":"+cred["hash"]).encode()).hexdigest() if cred else None
    def remember_device(key,account):
        now=time.time();stamp=credential_stamp(account)
        with db.connect() as con:
            con.execute("DELETE FROM web_device_sessions WHERE expires<=?",(now,))
            con.execute("INSERT INTO web_device_sessions VALUES(?,?,?,?)",(key,account,now+REMEMBER_TTL,stamp))
            # Bounds persistent tokens per account. Keep the 20 most recent.
            stale=con.execute("SELECT token_hash FROM web_device_sessions WHERE username=? ORDER BY expires DESC, token_hash LIMIT -1 OFFSET 20",(account,)).fetchall()
            for row in stale:
                con.execute("DELETE FROM web_device_sessions WHERE token_hash=?",(row[0],));forget_memory(row[0])
        remembered.add(key)
    def admit(key,account,ttl):
        if len(sessions)>=profile.sessions:
            old=min(sessions,key=lambda k:(sessions[k][1] is not None,sessions[k][0]))
            forget_memory(old)
        sessions[key]=(time.monotonic()+ttl,account)
    def new_session(account=None,remember=False):
        token=secrets.token_urlsafe(32);key=hashlib.sha256(token.encode()).hexdigest()
        remember=bool(account and remember)
        admit(key,account,REMEMBER_TTL if remember else TTL)
        if remember:remember_device(key,account)
        g.session_key=key;g.account=account;g.new_token=token;g.remember=remember
    def restore_device(key):
        rows=db.rows("SELECT username,expires,credential_stamp FROM web_device_sessions WHERE token_hash=?",(key,))
        if not rows:return False
        row=rows[0];ttl=row["expires"]-time.time();stamp=credential_stamp(row["username"])
        if ttl<=0 or not stamp or not hmac.compare_digest(stamp,row["credential_stamp"]):
            db.write("DELETE FROM web_device_sessions WHERE token_hash=?",(key,));return False
        admit(key,row["username"],ttl);remembered.add(key)
        return True
    def scope():return "owner" if g.account and g.account in (owner_name,linked_owner) else "user:"+g.account if g.account else "common"
    def administrator():return bool(g.account and g.account==owner_name)
    def save_owner():
        if g.account:return "account:"+g.account
        token=request.cookies.get(PRACTICE_COOKIE,"")
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}",token):
            token=secrets.token_urlsafe(32);g.new_practice_token=token
        return "guest:"+hashlib.sha256(token.encode()).hexdigest()
    def prefs():return Preferences(db,scope(),guest_prefs.setdefault(g.session_key,{}) if not g.account else {})
    def store():return legacy_store if scope()=="owner" else AccountCollection(db,scope())
    def require_account():
        if not g.account:raise HTTPException(403,"Accedi per modificare la collezione.")
    def claim(con,did):
        if scope()!="owner":con.execute("INSERT INTO web_deck_owner VALUES(?,?,?)",(did,scope(),g.session_key if not g.account else None))
    def publish(con,did,value=True):
        if value:con.execute("INSERT OR IGNORE INTO web_deck_public VALUES(?)",(did,))
        else:con.execute("DELETE FROM web_deck_public WHERE deck_id=?",(did,))
        con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
    def actor_name():return g.account or ("Ospite "+g.session_key[-6:])
    def revision_actor():return g.account or ("guest:"+g.session_key)
    def revision_save(con,did,action,before):
        return revisions.save(con,did,revision_actor(),action,before)
    def record(con,did,action,description,force=False):
        if force or con.execute("SELECT 1 FROM web_deck_public WHERE deck_id=? UNION SELECT 1 FROM web_deck_owner WHERE deck_id=? AND scope='common'",(did,did)).fetchone():
            actor=g.account or ("Ospite "+g.session_key[-6:])
            con.execute("INSERT INTO web_deck_history(deck_id,actor,action,description) VALUES(?,?,?,?)",(did,actor,action,description))
    @app.before_request
    def guard():
        if request.path.startswith("/api/") and request.endpoint not in ("api_health","android_latest","android_download","android_install","android_qr"):
            if request.method not in ("GET","HEAD","OPTIONS"):
                if request.headers.get("X-MTG-Request")!="1":return jsonify(detail="Richiesta non autorizzata."),403
                if request.content_length is None or request.content_length>MAX_BODY:return jsonify(detail="Richiesta troppo grande o senza lunghezza."),413
            with auth_lock:
                clean(time.monotonic())
                token=request.cookies.get(COOKIE,"");key=hashlib.sha256(token.encode()).hexdigest()
                g.new_token=None
                # Persistent sessions are revocable across processes/releases.
                if key in remembered:
                    rows=db.rows("SELECT 1 FROM web_device_sessions WHERE token_hash=? AND expires>?",(key,time.time()))
                    if not rows:forget_memory(key)
                if key in sessions or (re.fullmatch(r"[A-Za-z0-9_-]{43}",token) and restore_device(key)):
                    g.session_key=key;g.account=sessions[key][1];g.remember=key in remembered
                else:new_session()
            if request.path=="/api/register" and not allow_registration:return jsonify(detail="Registrazione disabilitata."),403
            if not allow_guests and not g.account and request.path not in ("/api/session","/api/login","/api/register","/api/bug-report"):
                return jsonify(detail="Accedi al server privato."),401
    image_activity=Counter()
    image_activity_lock=threading.Lock()
    @app.before_request
    def track_image_activity():
        if request.path.startswith("/api/") and request.path.endswith("/image") and getattr(g,"session_key",None):
            key=g.session_key
            with image_activity_lock:image_activity[key]+=1
            g.activity_image_key=key
    @app.teardown_request
    def finish_image_activity(error):
        key=getattr(g,"activity_image_key",None)
        if key:
            with image_activity_lock:
                image_activity[key]-=1
                if image_activity[key]<=0:image_activity.pop(key,None)
            g.activity_image_key=None
    @app.after_request
    def headers(response):
        path=request.path
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["X-Frame-Options"]="DENY"
        response.headers["Referrer-Policy"]="no-referrer"
        # Bootstrap and self-hosted Angular assets; Angular's dynamic styles
        # (e.g. menu geometry) require inline styles, never inline scripts.
        response.headers["Content-Security-Policy"]="default-src 'self'; img-src 'self' https://*.scryfall.io data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if (path.startswith("/api/") and not path.endswith("/image")) or request.endpoint=="index" or path in ("/studio-worker.js","/manifest.webmanifest","/life-offline-assets.json"):response.headers["Cache-Control"]="no-store"
        if secure:response.headers["Strict-Transport-Security"]="max-age=31536000"
        if path=="/healthz":response.headers["Cache-Control"]="no-store"
        if path.startswith(("/main-","/styles-","/polyfills-")) and response.status_code==200:response.headers["Cache-Control"]="public, max-age=31536000, immutable"
        if getattr(g,"new_token",None):response.set_cookie(COOKIE,g.new_token,max_age=REMEMBER_TTL if getattr(g,"remember",False) else TTL,httponly=True,secure=secure,samesite="strict",path="/")
        if getattr(g,"new_practice_token",None):response.set_cookie(PRACTICE_COOKIE,g.new_practice_token,max_age=365*24*3600,httponly=True,secure=secure,samesite="strict",path="/")
        return response
    @app.errorhandler(WerkzeugHTTPException)
    def http_error(exc):return jsonify(detail=exc.description),exc.code
    @app.errorhandler(ValueError)
    def invalid(exc):return jsonify(detail=str(exc)),400
    @app.errorhandler(RuntimeError)
    def upstream(exc):return jsonify(detail=str(exc)),502
    @app.get("/healthz")
    def health():
        try:db.rows("SELECT 1")
        except Exception:return jsonify(status="unavailable"),503
        return jsonify(status="ok")
    @app.get("/api/health")
    def api_health():
        try:
            db.rows("SELECT 1")
            index=(ASSETS/"index.html").read_text(encoding="utf-8")
            required=re.findall(r'(?:src|href)="([^"]+\.(?:js|css))"',index)
            if not required or not all((ASSETS/name.lstrip("/")).is_file() for name in required):raise RuntimeError("Asset frontend mancanti")
        except Exception:
            app.logger.exception("Health check: database o asset non disponibili")
            return jsonify(status="unavailable"),503
        response = jsonify(status="ok",version=VERSION,pid=os.getpid())
        if request.remote_addr in ("127.0.0.1", "::1"):
            identity = proof(os.environ.get(TOKEN_ENV), request.headers.get(CHALLENGE_HEADER))
            if identity:
                response.headers[PROOF_HEADER] = identity
        return response
    @app.get("/api/android/latest")
    def android_latest():
        # Public distribution metadata, never account data or signing material.
        release=latest_android(db.path.parent)
        return jsonify(available=release is not None, **(release or {}))
    def send_android_release(release):
        return send_file(apk_path(db.path.parent,release["sha256"]),mimetype="application/vnd.android.package-archive",
                         as_attachment=True,download_name="MTGDeckStudio-"+release["version"]+".apk",conditional=True)
    @app.get("/api/android/download/<digest>")
    def android_download(digest):
        release=latest_android(db.path.parent)
        if release is None or digest!=release["sha256"]:
            raise HTTPException(404,"APK non disponibile.")
        return send_android_release(release)
    @app.get("/api/android/install")
    def android_install():
        release=latest_android(db.path.parent)
        if release is None:raise HTTPException(404,"APK non disponibile.")
        return send_android_release(release)
    @app.get("/api/android/qr")
    def android_qr():
        if latest_android(db.path.parent) is None:raise HTTPException(404,"APK non disponibile.")
        # A local PC address is not usable on a phone. Prefer a configured
        # Tailscale hostname only when the current request has no usable origin.
        try:
            origin=phone_origin(("https" if secure else request.scheme)+"://"+request.host)
        except ValueError:
            origin=configured_phone_origin(db.path.parent)
        if not origin:raise HTTPException(404,"Apri il sito da un indirizzo LAN o Tailscale raggiungibile dal telefono.")
        return send_file(qr_png(origin),mimetype="image/png",max_age=0)
    report_limiter=bug_reports.ReportLimiter()
    @app.get("/api/bug-report")
    def bug_report_status():
        return jsonify(available=bug_reports.read_config(db.path.parent) is not None)
    @app.post("/api/bug-report")
    def bug_report_send():
        cfg=bug_reports.read_config(db.path.parent)
        if not cfg:return jsonify(detail="Servizio segnalazioni non configurato."),503
        if not report_limiter.acquire(request.remote_addr or "local"):
            return jsonify(detail="Troppe segnalazioni. Riprova più tardi."),429
        try:
            try:report=bug_reports.prepare_report(request.get_json(silent=True))
            except ValueError as exc:return jsonify(detail=str(exc)),400
            bug_reports.deliver(cfg,report)
        except Exception:
            # Never include SMTP addresses, credentials or message contents in a response/log.
            app.logger.warning("Invio segnalazione bug non riuscito.")
            return jsonify(detail="Invio non riuscito. Riprova più tardi."),503
        finally:report_limiter.release()
        return jsonify(sent=True)
    # Explicit Angular Router deep links. API endpoints and absent assets remain 404.
    @app.get("/")
    @app.get("/dashboard")
    @app.get("/decks/search")
    @app.get("/decks/mine")
    @app.get("/decks/admin")
    @app.get("/decks/typical")
    @app.get("/decks/<int:deck_id>/editor")
    @app.get("/collection")
    @app.get("/research")
    @app.get("/practice")
    @app.get("/life-counter")
    @app.get("/login")
    @app.get("/info")
    def index(deck_id=None):
        if not (ASSETS/"index.html").exists():return "Frontend non disponibile: avvia il supervisore dalla cartella gestione per verificare la release.",503
        return send_from_directory(ASSETS,"index.html")
    @app.get("/offline-life")
    def offline_life():
        index=ASSETS/"index.html"
        if not index.is_file():return jsonify(status="unavailable"),503
        response=send_from_directory(ASSETS,"index.html")
        response.headers["Cache-Control"]="no-store"
        response.headers["X-MTG-Offline-Shell"]=hashlib.sha256(index.read_bytes()).hexdigest()
        return response

    @app.get("/life-offline-assets.json")
    def offline_assets():
        index=ASSETS/"index.html"
        if not index.is_file():return jsonify(status="unavailable"),503
        # The Angular build fingerprints each JS/CSS file. Only static public
        # files are eligible; never include arbitrary paths or API responses.
        fingerprint=re.compile(r"^[A-Za-z0-9_-]+-[A-Za-z0-9]{8,64}\.(?:js|css)$")
        assets=sorted("/"+p.name for p in ASSETS.iterdir() if p.is_file() and fingerprint.fullmatch(p.name))
        if not assets or not any(name.startswith("/main-") for name in assets):
            return jsonify(status="unavailable"),503
        shell=hashlib.sha256(index.read_bytes()).hexdigest()
        identity=hashlib.sha256((shell+"\n"+"\n".join(assets)).encode()).hexdigest()
        return jsonify(version=VERSION,identity=identity,shell=shell,assets=assets)

    @app.get("/<path:asset>")
    def static_assets(asset):
        # Never route missing API paths or private files to the SPA.
        if asset.startswith("api/"):raise HTTPException(404,"Endpoint non trovato.")
        if asset=="manifest.webmanifest":return send_from_directory(ASSETS,asset,mimetype="application/manifest+json")
        if asset=="studio-worker.js":return send_from_directory(ASSETS,asset,mimetype="application/javascript")
        return send_from_directory(ASSETS,asset)
    @register(app,"GET","/api/session")
    def session(request:Request):
        return {"authenticated":bool(g.account),"username":g.account,"owner":scope()=="owner","administrator":administrator(),"version":VERSION,"profile":profile.name,"guests":allow_guests,"registration":allow_registration,"remembered":bool(getattr(g,"remember",False))}
    def rate_limit():
        now=time.monotonic();ip=request.remote_addr or "unknown"
        with auth_lock:
            clean(now);a=attempts[ip]
            while global_attempts and global_attempts[0]<now-60:global_attempts.popleft()
            if len(a)>=8 or len(global_attempts)>=30:raise HTTPException(429,"Troppi tentativi. Riprova tra qualche minuto.")
            a.append(now);global_attempts.append(now)
    def rotate(account,remember=False):
        with auth_lock:
            old=g.session_key
            if old in remembered:db.write("DELETE FROM web_device_sessions WHERE token_hash=?",(old,))
            forget_memory(old);new_session(account,remember)
        return session(request)
    @register(app,"POST","/api/login")
    def login(data:Login,request:Request):
        rate_limit();name=username(data.username)
        with credential_lock:
            rows=db.rows("SELECT salt,hash FROM web_users WHERE username=?",(name,))
            cred=config if name==owner_name else dict(rows[0]) if rows else None
            if not password_ok(data.password,cred or config) or not cred:raise HTTPException(401,"Nome utente o password errati.")
            return rotate(name,data.remember)
    @register(app,"PUT","/api/account/password")
    def change_password(data:PasswordForm):
        if not g.account:raise HTTPException(403,"Accedi per modificare la password.")
        rate_limit()
        if data.current_password==data.new_password:raise ValueError("Scegli una password diversa da quella attuale.")
        with credential_lock:
            name=g.account
            rows=db.rows("SELECT salt,hash FROM web_users WHERE username=?",(name,))
            previous=config if name==owner_name else dict(rows[0]) if rows else None
            if not previous or not password_ok(data.current_password,previous):raise HTTPException(403,"Password attuale errata.")
            fresh=credential(data.new_password)
            with lock,auth_lock:
                if sessions.get(g.session_key,(0,None))[1]!=name:raise HTTPException(403,"Sessione scaduta. Accedi nuovamente.")
                if name==owner_name:
                    updated={**config,**fresh}
                    fd,tmp=tempfile.mkstemp(prefix=".web-auth-",suffix=".tmp",dir=auth_file.parent)
                    try:
                        with os.fdopen(fd,"w",encoding="utf-8") as f:
                            json.dump(updated,f);f.flush();os.fsync(f.fileno())
                        os.replace(tmp,auth_file)
                    finally:
                        if os.path.exists(tmp):os.unlink(tmp)
                    config.update(fresh)
                else:
                    db.write("UPDATE web_users SET salt=?,hash=? WHERE username=?",(fresh["salt"],fresh["hash"],name))
                # Revoke all older sessions while preserving this browser's active game.
                active=games.get(g.session_key);keep=bool(getattr(g,"remember",False))
                db.write("DELETE FROM web_device_sessions WHERE username=?",(name,))
                for key,(_,account) in list(sessions.items()):
                    if account==name:forget_memory(key)
                new_session(name,keep)
                if active is not None:games[g.session_key]=active
        return {"ok":True}
    @register(app,"POST","/api/register",status=201)
    def signup(data:Login):
        import sqlite3
        rate_limit();name=username(data.username)
        if len(data.password)<12:raise ValueError("Password di almeno 12 caratteri.")
        if name==owner_name:raise ValueError("Nome utente già utilizzato.")
        cred=credential(data.password)
        try:db.write("INSERT INTO web_users VALUES(?,?,?)",(name,cred["salt"],cred["hash"]))
        except sqlite3.IntegrityError:raise ValueError("Nome utente già utilizzato.")
        db.write("INSERT OR IGNORE INTO web_profiles(username,created) VALUES(?,CURRENT_TIMESTAMP)",(name,))
        return rotate(name,data.remember)
    @register(app,"GET","/api/account/profile")
    def account_profile():
        require_account()
        rows=db.rows("SELECT first_name,last_name,email,created FROM web_profiles WHERE username=?",(g.account,))
        fields=dict(rows[0]) if rows else {"first_name":"","last_name":"","email":"","created":None}
        counts=db.rows("SELECT COUNT(*) total,COALESCE(SUM(p.deck_id IS NOT NULL),0) public FROM decks d LEFT JOIN web_deck_owner w ON w.deck_id=d.id LEFT JOIN web_deck_public p ON p.deck_id=d.id WHERE COALESCE(w.scope,'owner')=?",(scope(),))[0]
        unique,copies,lots=store().stats()
        return {**fields,"username":g.account,"role":"Amministratore" if administrator() else "Utente","decks":counts["total"],"public_decks":counts["public"],"private_decks":counts["total"]-counts["public"],"collection_unique":unique,"collection_copies":copies,"remembered":bool(getattr(g,"remember",False))}
    @register(app,"PUT","/api/account/profile")
    def edit_account_profile(data:ProfileForm):
        require_account()
        first,last,email=(data.first_name.strip(),data.last_name.strip(),data.email.strip())
        if any(ord(c)<32 for c in first+last+email):raise ValueError("Dati profilo non validi.")
        if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):raise ValueError("Indirizzo email non valido.")
        db.write("INSERT INTO web_profiles(username,first_name,last_name,email) VALUES(?,?,?,?) ON CONFLICT(username) DO UPDATE SET first_name=excluded.first_name,last_name=excluded.last_name,email=excluded.email",(g.account,first,last,email))
        return account_profile()
    @register(app,"POST","/api/logout")
    def logout(request:Request):return rotate(None)
    def deck(did,write=False):
        rows=db.rows("SELECT d.*,COALESCE(w.scope,'owner') scope,w.editor_key,p.deck_id IS NOT NULL published,(SELECT created FROM web_deck_history WHERE deck_id=d.id ORDER BY id DESC LIMIT 1) last_change FROM decks d LEFT JOIN web_deck_owner w ON w.deck_id=d.id LEFT JOIN web_deck_public p ON p.deck_id=d.id WHERE d.id=?",(did,))
        if not rows:raise HTTPException(404,"Mazzo non trovato.")
        d=dict(rows[0]);owner=d.pop("scope");key=d.pop("editor_key")
        community=owner=="common";public=bool(d.pop("published")) and not community
        personal=bool(g.account and owner==scope() and not community)
        creator=community and key==g.session_key
        editable=personal or community
        if not (personal or public or community):raise HTTPException(404,"Mazzo non trovato.")
        if write and not editable:raise HTTPException(403,"Mazzo pubblico in sola lettura. Duplicalo nei tuoi mazzi per modificarlo.")
        updated=str(d.get("updated") or "").replace(" ","T");updated=updated.rstrip("Z")+".000Z" if updated and "." not in updated else updated
        last_change=d.pop("last_change") or ""
        updated_at=max(updated,last_change) or None
        owner_label="Community" if community else (linked_owner or owner_name) if owner=="owner" else owner.removeprefix("user:")
        return {**d,"owner":owner_label,"updated_at":updated_at,"community":community,"public":public,"personal":personal,"editable":editable,"can_publish":personal,"can_manage_folder":personal or creator,"can_delete":personal or administrator(),"can_duplicate":not public or bool(g.account)}
    @register(app,"GET","/api/decks/{did}/history")
    def deck_history(did:int,before:int|None=None):
        d=deck(did)
        if not (d["public"] or d["personal"] or d["community"]):raise HTTPException(404,"Mazzo non trovato.")
        if not d["community"]:
            return {"history":[dict(r) for r in db.rows("SELECT id,actor,action,description,created FROM web_deck_history WHERE deck_id=? ORDER BY id DESC LIMIT 20",(did,))],"next_before":None}
        rows=db.rows("SELECT id,actor,action,description,created FROM web_deck_history WHERE deck_id=? AND (? IS NULL OR id<?) ORDER BY id DESC LIMIT 51",(did,before,before))
        return {"history":[dict(r) for r in rows[:50]],"next_before":rows[49]["id"] if len(rows)>50 else None}
    @register(app,"PUT","/api/decks/{did}/visibility")
    def visibility(did:int,data:VisibilityForm):
        with lock:
            d=deck(did,True)
            if not d["can_publish"]:raise HTTPException(403,"Solo il proprietario può cambiare la visibilità del mazzo.")
            if data.public!=d["public"]:
                with db.connect() as con:
                    publish(con,did,data.public)
                    record(con,did,"Visibilità","Pubblicato" if data.public else "Reso privato",True)
            return entries_payload(did)
    @register(app,"GET","/api/admin/decks")
    def admin_decks():
        if not administrator():raise HTTPException(403,"Accesso riservato all'amministratore.")
        return {"decks":[dict(r) for r in db.rows("SELECT d.id,d.name,d.format,CASE WHEN COALESCE(w.scope,'owner')='owner' THEN ? WHEN w.scope='common' THEN 'Community' ELSE substr(w.scope,6) END AS owner,CASE WHEN w.scope='common' THEN 1 ELSE 0 END AS community,CASE WHEN COALESCE(w.scope,'owner')<>'common' AND p.deck_id IS NOT NULL THEN 1 ELSE 0 END AS public,1 AS can_delete FROM decks d LEFT JOIN web_deck_owner w ON w.deck_id=d.id LEFT JOIN web_deck_public p ON p.deck_id=d.id ORDER BY d.name COLLATE NOCASE,d.id",(owner_name,))]}
    @register(app,"GET","/api/preferences")
    def get_pref(section:str):
        if section not in ("collection","ranking","search_deck","search_collection","typical_search","typical_similar","compare","practice_picker","card_research","dashboard","deck-search","my-decks"):raise ValueError("Sezione non valida.")
        rows=prefs().rows("SELECT value FROM meta WHERE key=?",("web_view:"+section,))
        return {"view":(rows[0]["value"] if section in ("dashboard","deck-search","my-decks") else normalize_view(rows[0]["value"])) if rows else None}
    @register(app,"PUT","/api/preferences")
    def set_pref(data:ViewForm):
        get_pref(data.section)
        view=data.view if data.section in ("dashboard","deck-search","my-decks") else normalize_view(data.view)
        if view not in (("Griglia","Elenco","Elenco compatto") if data.section=="my-decks" else ("Griglia","Elenco") if data.section in ("dashboard","deck-search") else CHOICES["view"]):raise ValueError("Vista non valida.")
        prefs().write("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",("web_view:"+data.section,view))
        return {"view":view}
    @register(app,"GET","/api/preferences/my-decks")
    def my_deck_preferences():
        if not g.account:raise HTTPException(403,"Accedi per salvare i filtri personali.")
        rows=prefs().rows("SELECT value FROM meta WHERE key=?",("web_my_deck_filters",))
        if rows:
            try:return MyDeckPreferences.model_validate_json(rows[0]["value"]).validated()
            except ValueError:pass
        return MyDeckPreferences().validated()
    @register(app,"PUT","/api/preferences/my-decks")
    def save_my_deck_preferences(data:MyDeckPreferences):
        if not g.account:raise HTTPException(403,"Accedi per salvare i filtri personali.")
        value=data.validated()
        prefs().write("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",("web_my_deck_filters",json.dumps(value)))
        return value
    @register(app,"GET","/api/practice/display")
    def practice_display():
        rows=prefs().rows("SELECT value FROM meta WHERE key=?",("web_practice_display",))
        return {"zoom":0,"expanded":False,"battlefield_width":0,**(json.loads(rows[0]["value"]) if rows else {})}
    @register(app,"PUT","/api/practice/display")
    def save_practice_display(data:PracticeDisplay):
        if data.zoom not in (0,90,110,130,150,170,190,220):raise ValueError("Zoom non valido.")
        if data.battlefield_width!=0 and data.battlefield_width<40:raise ValueError("Larghezza campo da 40 a 340 px.")
        value=data.model_dump();prefs().write("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",("web_practice_display",json.dumps(value)))
        return value
    def card(cid):
        rows=db.rows("SELECT data FROM cards WHERE id=?",(cid,))
        if not rows:raise HTTPException(404,"Carta non trovata.")
        return json.loads(rows[0]["data"])
    def check_zone(zone,did=None):
        if zone not in (sections(db,did) if did is not None else ZONES):raise ValueError("Zona non valida.")
    def check_fmt(fmt):
        if fmt not in FORMATS:raise ValueError("Formato non valido.")
    def priced(entries):
        total,known,n=market_total(entries)
        return {"price":price_text(total) if known else "—","amount":float(total) if known else None,"priced":known,"total":n}
    def layout_columns(key):
        columns=("#0","Q.tà","Nome","Tipo","In collezione" if key=="editor" else "Possedute",*EXTRA_COLUMNS)
        if key=="typical":columns=("Zona",*columns)
        return load_columns(prefs(),key,columns,[c for c in columns if c not in DEFAULT_HIDDEN])
    def persist_layout(data,key):
        settings=data.model_dump(exclude={"columns"})
        settings["view"]=normalize_view(settings["view"])
        if any(v not in CHOICES[k] for k,v in settings.items()):raise ValueError("Opzioni non valide.")
        if data.columns is not None:
            allowed={"#0","Q.tà","Nome","Tipo","In collezione" if key=="editor" else "Possedute",*EXTRA_COLUMNS}
            if key=="typical":allowed.add("Zona")
            if not set(data.columns)<=allowed:raise ValueError("Colonna non valida.")
            save_columns(prefs(),key,list(dict.fromkeys(["Nome",*data.columns])))
        save_layout(prefs(),settings,key)
        return settings
    def editor_ownership(card_id,counts,columns):
        return {"owned":bool(counts.get(card_id,0)) if g.account else None,"editor_entry":True,"show_collection":"In collezione" in columns}
    def deck_analysis(did,entries,fmt,remote):
        a=evaluate(entries,fmt,remote or spellbook.cached(entries,allow_stale=True))
        if a:
            from services.combo_model import collection_completion
            collection_completion(db,a["combo_evaluation"]["near"],store().counts() if g.account else None)
            a["scores"]=power_scores.output(did,entries,scope()=="owner")
            enriched=remote if remote and remote.get("status")=="ok" else spellbook.cached(entries,allow_stale=True)
            a["brackets"]=bracket_service.details(db,did,entries,fmt,enriched)
            a["bracket_auto"]=auto.status(did,entries)
        return a
    def entries_payload(did):
        d=deck(did);entries=db.deck_entries(did);owned=store().counts()
        if d["format"]=="Commander":entries=[({**c,"game_changer":game_changer(c),"art_crop":commander_art_url(c)},z,q) for c,z,q in entries]
        if d["format"]=="Commander" and d["editable"]:auto.request(did,entries)
        elif d["format"]!="Commander":auto.cancel(did)
        settings=load_layout(prefs());columns=layout_columns("editor")
        grouped={}
        zones=sections(db,did)
        for zone in zones:
            rows={c["id"]:(c,z,q) for c,z,q in entries if z==zone}
            grouped[zone]=grouped_payload(rows,settings,multi_tags=True)
        with db.connect() as con:
            undo_state=revisions.capabilities(con,did,revision_actor()) if d["editable"] else {"undo":False,"redo":False}
            revision=improvement_revision(con,did)
        return {**d,"zones":zones,"revision":revision,"excess":excess(entries,d["format"]),"undo_state":undo_state,"legality":validate_deck(entries,d["format"]),"groups":grouped,"entries":[{"card":c,"zone":z,"quantity":q,**editor_ownership(c["id"],owned,columns),"deck_id":did,"art_editable":d["editable"]} for c,z,q in entries],"metrics":deck_metrics(entries,owned),"analysis":deck_analysis(did,entries,d["format"],spellbook.cached(entries)),"value":priced([(c,z,q) for c,z,q in entries if z in ("Mazzo","Comandante")]),"layout":settings,"columns":columns}
    catalog_lock=threading.Lock();heavy_lock=threading.Lock()
    catalog_job={"running":False,"message":"Catalogo pronto","error":None}
    mana_lock=threading.Lock();mana_state_lock=threading.Lock();mana_cache=OrderedDict();mana_jobs={}
    @register(app,"GET","/api/activity")
    def activity_status():
        tasks=[]
        def add(key,label,state="running",detail="",count=1):
            tasks.append({"key":key,"label":label,"state":state,"detail":detail,"count":count})
        if catalog_job["running"]:
            add("catalog","Catalogo carte",detail=catalog_job["message"])
        bulk=spellbook.bulk.status()
        if bulk["running"]:
            add("spellbook-catalog","Catalogo Commander Spellbook",detail=f'{bulk["processed"]} varianti elaborate')
        if g.account:
            batch=batch_spellbook.status(scope())
            if batch["state"] in ("queued","preparing","running"):
                add("spellbook-batch","Analisi dei miei mazzi","queued" if batch["state"]=="queued" else "running",
                    f'{batch["processed"]}/{batch["total"]} mazzi'+(" · "+batch["current"] if batch["current"] else ""))
        for did,state in auto.activity():
            try:d=deck(did)
            except HTTPException:continue
            add(f"auto-{did}-{state}","Analisi automatica combo e bracket",state,d["name"])
        with mana_state_lock:mana_job=mana_jobs.get(g.session_key)
        if mana_job:
            try:deck(mana_job["did"])
            except HTTPException:pass
            else:add("mana-simulation","Simulazione mana",detail=f'{mana_job["done"]}/{mana_job["total"]} simulazioni')
        with image_activity_lock:images=image_activity.get(g.session_key,0)
        if images:add("images","Immagini carte",count=images)
        return {"tasks":tasks}
    @register(app,"GET","/api/server/status")
    def server_status():
        if scope()!="owner":raise HTTPException(403,"Solo amministratore.")
        rss=process_memory_mb()
        return {"profile":profile.name,"version":VERSION,"threads":profile.threads,"preview_workers":profile.preview_workers,"memory_mb":rss,"free_disk_mb":round(shutil.disk_usage(db.path.parent).free/1024**2),"database_mb":round(db.path.stat().st_size/1024**2,1),"catalog_running":catalog_job["running"],"private":not allow_guests,"android":android_build_status(db.path.parent,Path(__file__).resolve().parents[1])}
    @register(app,"GET","/api/catalog/status")
    def catalog_status():
        return {**catalog_job,"count":db.catalog_count()} if g.account else {"running":False,"message":"Catalogo online Scryfall","error":None,"count":None}
    @register(app,"POST","/api/catalog/update")
    def catalog_update():
        if scope()!="owner":raise HTTPException(403,"Solo amministratore.")
        with catalog_lock:
            if not catalog_job["running"]:
                if profile.bulk_batch and not heavy_lock.acquire(blocking=False):raise HTTPException(409,"Server impegnato in un calcolo pesante. Riprova.")
                catalog_job.update(running=True,message="Preparazione download…",error=None)
                def progress(message):catalog_job["message"]=message
                def run():
                    try:
                        if profile.bulk_batch:_,date=api.bulk_into(db,progress,profile.bulk_batch)
                        else:
                            cards,date=api.bulk(progress);db.upsert(cards,progress)
                        db.write("INSERT OR REPLACE INTO meta VALUES('bulk_updated',?)",(date,))
                        catalog_job["message"]="Catalogo aggiornato"
                    except Exception as exc:catalog_job.update(message="Aggiornamento non riuscito",error=str(exc))
                    finally:
                        catalog_job["running"]=False
                        if profile.bulk_batch:heavy_lock.release()
                threading.Thread(target=run,daemon=True).start()
        return catalog_status()
    @register(app,"GET","/api/decks")
    def decks(personal_stats:bool=False,stats_format:str="",stats_folder:str="all",stats_excluded:str=Query("",max_length=8000)):
        if stats_excluded and not re.fullmatch(r"[0-9]+(?:,[0-9]+)*",stats_excluded):raise ValueError("Esclusioni non valide.")
        excluded={int(v) for v in stats_excluded.split(",") if v}
        if stats_format:check_fmt(stats_format)
        if stats_folder not in ("all","none") and not stats_folder.isdigit():raise ValueError("Cartella non valida.")
        mapping=folders.mapping()
        rows=[];unique=set();color_counts=Counter();identities=Counter();brackets=Counter();powers=[];provisional_powers=[];analyzed_powers=[];synergies=[];saltnesses=[];power_distribution=Counter();provisional_distribution=Counter();analyzed_distribution=Counter();synergy_distribution=Counter();salt_distribution=Counter();public_count=private_count=illegal_count=0;distributions={k:Counter() for k in ("estimated","suggested","declared")};review_count=0;math_items=[];math_entries=[]
        for row in db.rows("SELECT d.id FROM decks d LEFT JOIN web_deck_owner w ON w.deck_id=d.id WHERE COALESCE(w.scope,'owner') IN (?,'common') OR EXISTS(SELECT 1 FROM web_deck_public p WHERE p.deck_id=d.id) ORDER BY d.name COLLATE NOCASE",(scope(),)):
            d=deck(row["id"])
            e=db.deck_entries(d["id"]);chosen=[(c,z,q) for c,z,q in e if z in ("Mazzo","Comandante")]
            cmd=next((c for c,z,q in e if z=="Comandante"),None)
            art=(cmd.get("images") or [None])[0] if cmd else None
            item={**dict(d),"commander_art":art,"cards":sum(q for _,_,q in chosen),"commanders":[c["name"] for c,z,q in e if z=="Comandante"],"value":priced(chosen)}
            if personal_stats and d["personal"]:
                included=d["id"] not in excluded and (not stats_format or d["format"]==stats_format) and (stats_folder=="all" or stats_folder=="none" and mapping.get(d["id"]) is None or stats_folder.isdigit() and mapping.get(d["id"])==int(stats_folder))
                cmd_cards=[c for c,z,q in chosen if z=="Comandante"]
                colors=identity(cmd_cards if cmd_cards and d["format"] in ("Commander","Brawl") else [c for c,z,q in chosen])
                item["colors"]=colors;item["color_known"]=bool(chosen)
                ident=colors or ("C" if chosen else "?")
                item["legality"]=legality=validate_deck(e,d["format"])
                math_data=deck_math(chosen);item["mana_score"]=math_data["mana"]["score"]
                if included:
                    math_items.append(math_data);math_entries.append(chosen)
                    unique.update(c["id"] for c,z,q in chosen)
                    identities[ident]+=1
                    for symbol in colors or ident:color_counts[symbol]+=1
                    public_count+=int(d["public"]);private_count+=int(not d["public"])
                    illegal_count+=int(legality["status"]=="illegal")
                remote=spellbook.cached(e,allow_stale=True) if d["format"]=="Commander" else None
                a=evaluate(e,d["format"],remote) if d["format"]=="Commander" else None
                if a:
                    item["assessment"]={"bracket":a["bracket"],"power":a["power"] if legality["status"]=="legal" else None,"combo_status":a["combo_status"],"power_provisional":a["power_provisional"],"power_status":a["power_status"],"external":{k:{"value":v.get("value"),"scale":v.get("scale")} for k,v in power_scores.load(d["id"],e).items()}}
                    b=bracket_service.details(db,d["id"],e,d["format"],remote)
                    item["assessment"]["brackets"]=b
                    item["assessment"]["synergy"]=a["synergy"] if legality["status"]=="legal" else None
                    item["assessment"]["saltness"]=a["saltness"] if legality["status"]=="legal" else None
                    item["assessment"]["bracket_auto"]=auto.status(d["id"],e)
                    if included:
                        for k in distributions:
                            value=b[k] if k=="declared" or legality["status"]=="legal" else None
                            distributions[k][str(value) if value is not None else "—"]+=1
                        review_count+=int(b["declared_stale"])
                    if included and legality["status"]=="legal":brackets[str(a["bracket"])]+=1
                    if included and item["assessment"]["power"] is not None:
                        power=item["assessment"]["power"];powers.append(power);power_distribution[str(min(10,int(power)))]+=1
                        if a["power_provisional"]:provisional_powers.append(power);provisional_distribution[str(min(10,int(power)))]+=1
                        else:analyzed_powers.append(power);analyzed_distribution[str(min(10,int(power)))]+=1
                        if a["synergy"] is not None:synergies.append(a["synergy"]);synergy_distribution[str(min(10,int(a["synergy"])))]+=1
                        if a["saltness"] is not None:saltnesses.append(a["saltness"]);salt_distribution[str(min(10,int(a["saltness"])))]+=1
                else:item["assessment"]=None
            rows.append(item)
        visible=folders.list(scope(),g.session_key);allowed={f["id"] for f in visible}
        for d in rows:d["folder_id"]=mapping.get(d["id"]) if mapping.get(d["id"]) in allowed else None
        return {"decks":rows,"folders":visible,"catalog":db.catalog_count() if g.account else None,"statistics":{"math":aggregate_deck_math(math_items,math_entries),"public":public_count,"private":private_count,"unique":len(unique),"illegal":illegal_count,"colors":dict(color_counts),"identities":dict(identities),"brackets":dict(brackets),"bracket_distributions":{k:dict(v) for k,v in distributions.items()},"bracket_review_count":review_count,"power_distribution":dict(power_distribution),"power_count":len(powers),"power_provisional_count":len(provisional_powers),"power_analyzed_count":len(analyzed_powers),"power_provisional_distribution":dict(provisional_distribution),"power_analyzed_distribution":dict(analyzed_distribution),"average_power_analyzed":round(sum(analyzed_powers)/len(analyzed_powers),2) if analyzed_powers else None,"average_power_provisional":round(sum(provisional_powers)/len(provisional_powers),2) if provisional_powers else None,"average_synergy":round(sum(synergies)/len(synergies),2) if synergies else None,"average_saltness":round(sum(saltnesses)/len(saltnesses),2) if saltnesses else None,"synergy_distribution":dict(synergy_distribution),"salt_distribution":dict(salt_distribution),"average_power":round(sum(powers)/len(powers),2) if powers else None} if g.account and personal_stats else None}
    @register(app,"POST","/api/decks/filter")
    def advanced_deck_filter(data:DeckAdvancedFilter):
        ids=[]
        for row in db.rows("SELECT d.id FROM decks d LEFT JOIN web_deck_owner w ON w.deck_id=d.id WHERE COALESCE(w.scope,'owner') IN (?,'common') OR EXISTS(SELECT 1 FROM web_deck_public p WHERE p.deck_id=d.id)",(scope(),)):
            d=deck(row["id"])
            entries=db.deck_entries(d["id"])
            def themes():
                return evaluate(entries,d["format"]).get("themes",[]) if d["format"]=="Commander" else []
            def brackets():
                return bracket_service.details(db,d["id"],entries,d["format"],spellbook.cached(entries,allow_stale=True) if data.bracketType=="suggested" else None)
            if match_deck(d,entries,data,themes,brackets):ids.append(d["id"])
        return {"ids":ids}
    @register(app,"POST","/api/folders",status=201)
    def create_folder(data:FolderForm):return {"id":folders.create(data.name,scope(),g.session_key)}
    @register(app,"PUT","/api/folders/{fid}")
    def rename_folder(fid:int,data:FolderForm):
        folders.rename(fid,data.name,scope(),g.session_key);return {"ok":True}
    @register(app,"DELETE","/api/folders/{fid}")
    def delete_folder(fid:int):
        folders.delete(fid,scope(),g.session_key);return {"ok":True}
    @register(app,"PUT","/api/decks/{did}/folder")
    def move_folder(did:int,data:FolderMove):
        with lock:
            d=deck(did)
            if not d["can_manage_folder"]:raise HTTPException(403,"Solo il proprietario può spostare il mazzo in cartella.")
            folders.move(did,data.folder_id,scope(),g.session_key)
        return {"ok":True}
    moxfield_lock=threading.Lock()
    @register(app,"POST","/api/moxfield/preview")
    def moxfield_preview(data:MoxfieldForm):
        if not moxfield_lock.acquire(blocking=False):raise HTTPException(429,"Importazione Moxfield già in corso. Riprova.")
        try:return fetch_deck(data.url,os.environ.get("MTG_MOXFIELD_USER_AGENT",""))
        finally:moxfield_lock.release()
    @register(app,"POST","/api/decks/import-list",status=201)
    def create_from_list(data:NewListForm):
        check_fmt(data.format)
        if not data.name.strip():raise ValueError("Nome obbligatorio.")
        rows,invalid=parse_list(data.text)
        if not rows or len(rows)+len(invalid)>MAX_ROWS:raise ValueError("Inserisci una lista valida (massimo 600 righe).")
        found,missing,error=make_import(db,api,data.text,True,online_only=not g.account)
        if missing or error:
            raise ValueError("Nessun mazzo creato. Correggi le carte non risolte: "+", ".join(missing)[:2000]+(" · Errore di risoluzione online." if error else ""))
        if not found:raise ValueError("Nessuna carta riconosciuta.")
        with lock,db.connect() as con:
            did=con.execute("INSERT INTO decks(name,format) VALUES(?,?)",(data.name.strip(),data.format)).lastrowid
            claim(con,did)
            if g.account and data.public:publish(con,did)
            before=revisions.snapshot(con,did)
            con.executemany("INSERT INTO entries VALUES(?,?,?,?) ON CONFLICT(deck_id,card_id,zone) DO UPDATE SET qty=qty+excluded.qty",[(did,i,z,q) for i,z,q,_ in found])
            revision_save(con,did,"Importazione iniziale",before)
            record(con,did,"Creazione",f"Importazione lista · {sum(q for _,_,q,_ in found)} carte")
        if data.format=="Commander":auto.request(did,db.deck_entries(did))
        return {"id":did}
    @register(app,"POST","/api/decks",status=201)
    def create_deck(data:DeckForm):
        check_fmt(data.format)
        if not data.name.strip():raise ValueError("Nome obbligatorio.")
        with db.connect() as con:
            did=con.execute("INSERT INTO decks(name,format) VALUES(?,?)",(data.name.strip(),data.format)).lastrowid;claim(con,did)
            if g.account and data.public:publish(con,did)
            record(con,did,"Creazione","Mazzo creato.")
        return {"id":did}
    @register(app,"GET","/api/decks/{did}")
    def get_deck(did:int):return entries_payload(did)
    @register(app,"PUT","/api/decks/{did}/bracket")
    def declare_bracket(did:int,data:DeclaredBracketForm):
        with lock:
            d=deck(did)
            if not d["personal"]:raise HTTPException(403,"Solo il proprietario può dichiarare il bracket.")
            if d["format"]!="Commander":raise ValueError("Bracket disponibile solo per Commander.")
            entries=db.deck_entries(did)
            with db.connect() as con:
                if bracket_service.save(con,did,data.value,entries,actor_name()):
                    con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
                    record(con,did,"Bracket dichiarato","Rimosso" if data.value is None else f"Bracket {data.value} confermato",True)
            return entries_payload(did)
    @register(app,"GET","/api/spellbook/catalog")
    def spellbook_catalog_status():
        require_account();return spellbook.bulk.status()
    @register(app,"POST","/api/spellbook/catalog")
    def spellbook_catalog_start():
        if not administrator():raise HTTPException(403,"Solo l’amministratore può aggiornare il catalogo condiviso.")
        return spellbook.bulk.start()
    @register(app,"GET","/api/spellbook/batch")
    def spellbook_batch_status():
        require_account();return batch_spellbook.status(scope())
    @register(app,"POST","/api/spellbook/batch")
    def spellbook_batch_start():
        require_account();return batch_spellbook.start(scope())
    @register(app,"GET","/api/decks/{did}/analysis/status")
    def bracket_status(did:int):
        d=deck(did);entries=db.deck_entries(did)
        if d["format"]!="Commander":raise ValueError("Disponibile solo per Commander.")
        status=auto.status(did,entries)
        return {**status,"fingerprint":fingerprint(entries),"analysis":deck_analysis(did,entries,d["format"],spellbook.cached(entries)) if status["state"]!="pending" else None}
    @register(app,"POST","/api/decks/{did}/analysis")
    def analyze_deck(did:int):
        d=deck(did);entries=db.deck_entries(did)
        if d["format"]!="Commander":raise ValueError("Analisi bracket disponibile per Commander.")
        return deck_analysis(did,entries,d["format"],spellbook.analyze(entries))
    @register(app,"POST","/api/decks/{did}/power")
    def score_deck(did:int,data:PowerForm):
        d=deck(did,True);entries=db.deck_entries(did)
        if d["format"]!="Commander" or data.fingerprint!=fingerprint(entries):raise ValueError("Mazzo cambiato o formato non valido.")
        if data.action!="analyze" or not data.consent:raise ValueError("È necessario confermare l'invio della lista per il calcolo diretto.")
        if scope()!="owner":raise HTTPException(403,"Calcolo esterno riservato al proprietario del server.")
        if profile.bulk_batch:
            if not heavy_lock.acquire(blocking=False):raise HTTPException(409,"Server impegnato in un aggiornamento o calcolo pesante.")
            try:power_scores.calculate(did,entries,data.provider)
            finally:heavy_lock.release()
        else:power_scores.calculate(did,entries,data.provider)
        return deck_analysis(did,entries,d["format"],spellbook.cached(entries))
    @register(app,"GET","/api/decks/{did}/rule0")
    def rule0(did:int,download:bool=False,revision:str=""):
        d=deck(did);entries=db.deck_entries(did)
        if d["format"]!="Commander":raise ValueError("Rule 0 disponibile per Commander.")
        if revision and revision!=fingerprint(entries):raise ValueError("Il mazzo è cambiato: aggiorna la scheda.")
        a=deck_analysis(did,entries,d["format"],spellbook.cached(entries))
        response=send_file(BytesIO(render_rule0(d["name"],entries,a,a["scores"])),mimetype="image/png",as_attachment=download,download_name="Rule0_"+str(did)+".png")
        response.headers["Cache-Control"]="private, no-store"
        return response
    @register(app,"GET","/api/decks/{did}/filter")
    def filter_deck(did:int,q:str=Query("",max_length=1000)):
        deck(did);pred=compile_query(q)
        return {"ids":list({c["id"] for c,z,n in db.deck_entries(did) if pred(c)})}
    @register(app,"PUT","/api/decks/{did}")
    def edit_deck(did:int,data:DeckForm):
        with lock:
            d=deck(did,True);check_fmt(data.format)
            if not data.name.strip():raise ValueError("Nome obbligatorio.")
            if data.public is not None and data.public!=d["public"] and not d["can_publish"]:raise HTTPException(403,"Solo il proprietario può cambiare la visibilità del mazzo.")
            with db.connect() as con:
                if d["name"]!=data.name.strip() or d["format"]!=data.format:
                    con.execute("UPDATE decks SET name=?,format=?,updated=CURRENT_TIMESTAMP WHERE id=?",(data.name.strip(),data.format,did))
                    if data.format!="Commander":con.execute("DELETE FROM deck_bracket_declarations WHERE deck_id=?",(did,))
                    record(con,did,"Nome / formato",f'{d["name"]} ({d["format"]}) → {data.name.strip()} ({data.format})')
                if data.public is not None and d["can_publish"] and data.public!=d["public"]:
                    publish(con,did,data.public);record(con,did,"Visibilità","Pubblicato" if data.public else "Reso privato",True)
            return entries_payload(did)
    @register(app,"DELETE","/api/decks/{did}")
    def delete_deck(did:int):
        with lock:
            if administrator():
                rows=db.rows("SELECT COALESCE(w.scope,'owner') scope FROM decks d LEFT JOIN web_deck_owner w ON w.deck_id=d.id WHERE d.id=?",(did,))
                if not rows:raise HTTPException(404,"Mazzo non trovato.")
            elif not deck(did)["can_delete"]:raise HTTPException(403,"Solo l’amministratore può eliminare mazzi Community. Gli altri mazzi possono essere rimossi dal proprietario o dall’amministratore.")
            with db.connect() as c:
                c.execute("DELETE FROM meta WHERE key=?",("deck_power:"+str(did),));c.execute("DELETE FROM decks WHERE id=?",(did,))
        auto.cancel(did)
        return {"ok":True}
    @register(app,"POST","/api/decks/{did}/duplicate")
    def duplicate(did:int):
        d=deck(did)
        if not d["can_duplicate"]:raise HTTPException(403,"Accedi per duplicare un mazzo pubblico nella tua lista privata.")
        with db.connect() as con:
            new=con.execute("INSERT INTO decks(name,format) VALUES(?,?)",(d["name"]+" (copia)",d["format"])).lastrowid
            claim(con,new)
            con.execute("INSERT INTO entries SELECT ?,card_id,zone,qty FROM entries WHERE deck_id=?",(new,did))
            con.execute("INSERT INTO deck_art SELECT ?,card_id,data FROM deck_art WHERE deck_id=?",(new,did))
            con.execute("INSERT INTO deck_sections(deck_id,name) SELECT ?,name FROM deck_sections WHERE deck_id=? ORDER BY id",(new,did))
            record(con,new,"Creazione","Duplicato da "+d["name"])
        if d["format"]=="Commander":auto.request(new,db.deck_entries(new))
        return {"id":new}
    @register(app,"PUT","/api/decks/{did}/entries")
    def set_entry(did:int,data:EntryForm):
        with lock:
            d=deck(did,True);check_zone(data.zone,did);c=card(data.card_id);e=db.deck_entries(did)
            old=next((q for x,z,q in e if x["id"]==c["id"] and z==data.zone),0)
            if data.quantity>old:
                err=candidate_error(c,context_for(e,d["format"],rules_zone(data.zone),store().counts() if data.collection_only and g.account else None),data.quantity-old)
                if err:raise ValueError(err)
            with db.connect() as con:
                con.execute("BEGIN IMMEDIATE");before=revisions.snapshot(con,did)
                if data.quantity:con.execute("INSERT INTO entries VALUES(?,?,?,?) ON CONFLICT(deck_id,card_id,zone) DO UPDATE SET qty=excluded.qty",(did,c["id"],data.zone,data.quantity))
                else:con.execute("DELETE FROM entries WHERE deck_id=? AND card_id=? AND zone=?",(did,c["id"],data.zone))
                con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
                revision_save(con,did,"Quantità",before)
                if old!=data.quantity:record(con,did,"Quantità",f'{c["name"]} · {data.zone}: {old} → {data.quantity}')
            return entries_payload(did)
    @register(app,"POST","/api/decks/{did}/move")
    def move(did:int,data:MoveForm):
        with lock:
            d=deck(did,True);check_zone(data.source,did);check_zone(data.target,did)
            if data.source==data.target:return entries_payload(did)
            c=card(data.card_id);e=db.deck_entries(did)
            qty=next((q for x,z,q in e if x["id"]==c["id"] and z==data.source),0)
            if not qty:raise ValueError("Carta assente nella zona.")
            remaining=[(x,z,q) for x,z,q in e if not (x["id"]==c["id"] and z==data.source)]
            if rules_zone(data.target)!="Maybeboard" and (data.source!="Comandante" or data.target in ("Comandante","Companion")):
                error=candidate_error(c,context_for(remaining,d["format"],rules_zone(data.target)),qty)
                if error:raise ValueError(error)
            with db.connect() as con:
                con.execute("BEGIN IMMEDIATE");before=revisions.snapshot(con,did)
                con.execute("DELETE FROM entries WHERE deck_id=? AND card_id=? AND zone=?",(did,c["id"],data.source))
                con.execute("INSERT INTO entries VALUES(?,?,?,?) ON CONFLICT(deck_id,card_id,zone) DO UPDATE SET qty=qty+excluded.qty",(did,c["id"],data.target,qty))
                con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
                revision_save(con,did,"Spostamento",before)
                record(con,did,"Spostamento",f'{qty} × {c["name"]}: {data.source} → {data.target}')
            return entries_payload(did)
    @register(app,"POST","/api/decks/{did}/sections")
    def create_section(did:int,data:SectionForm):
        with lock,db.connect() as con:
            deck(did,True);name=section_name(data.name,sections(db,did))
            con.execute("INSERT INTO deck_sections(deck_id,name) VALUES(?,?)",(did,name))
            record(con,did,"Sezione","Creata "+name)
        return entries_payload(did)

    @register(app,"POST","/api/decks/{did}/move-batch")
    def move_batch(did:int,data:BatchMoveForm):
        with lock,db.connect() as con:
            d=deck(did,True);check_zone(data.target,did)
            con.execute("BEGIN IMMEDIATE");before=revisions.snapshot(con,did)
            if data.revision and improvement_revision(con,did)!=data.revision:raise ValueError("Mazzo cambiato: aggiorna prima di spostare.")
            entries={(c["id"],z):[c,q] for c,z,q in db.deck_entries(did)}
            seen=set()
            for item in data.items:
                check_zone(item.source,did);key=(item.card_id,item.source)
                if key in seen or item.source==data.target or key not in entries:raise ValueError("Selezione non valida o carta assente.")
                seen.add(key);c,q=entries[key];qty=item.quantity if item.quantity is not None else q
                if qty>q:raise ValueError("Quantità non disponibile.")
                if qty==q:del entries[key]
                else:entries[key][1]-=qty
                remaining=[(x,z,n) for (_,z),(x,n) in entries.items()]
                if rules_zone(data.target)!="Maybeboard" and (item.source!="Comandante" or data.target in ("Comandante","Companion")):
                    error=candidate_error(c,context_for(remaining,d["format"],rules_zone(data.target)),qty)
                    if error:raise ValueError(c["name"]+": "+error)
                dest=(item.card_id,data.target)
                entries.setdefault(dest,[c,0])[1]+=qty
                if entries[dest][1]>9999:raise ValueError("Quantità eccessiva.")
            con.execute("DELETE FROM entries WHERE deck_id=?",(did,))
            con.executemany("INSERT INTO entries VALUES(?,?,?,?)",[(did,i,z,n) for (i,z),(_,n) in entries.items()])
            con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
            revision_save(con,did,"Spostamento multiplo",before)
            record(con,did,"Spostamento multiplo",f"{len(seen)} carte → {data.target}")
        return entries_payload(did)

    @register(app,"PUT","/api/decks/{did}/bulk")
    def bulk_edit(did:int,data:BulkEditForm):
        deck(did,True)
        existing=db.deck_entries(did);zones=sections(db,did)
        found,missing,error=make_import(db,api,data.text,data.online,online_only=not g.account,custom_zones=zones[len(ZONES):],existing=existing)
        if missing or error:raise ValueError("Lista non salvata. Carte non riconosciute: "+", ".join(missing[:30])+((" · "+error) if error else ""))
        totals=Counter()
        for i,z,q,_ in found:
            totals[i,z]+=q
            if totals[i,z]>9999:raise ValueError("Quantità eccessiva.")
        with lock,db.connect() as con:
            deck(did,True);con.execute("BEGIN IMMEDIATE")
            if improvement_revision(con,did)!=data.revision:raise ValueError("Mazzo cambiato: riapri Bulk edit.")
            before=revisions.snapshot(con,did)
            con.execute("DELETE FROM entries WHERE deck_id=?",(did,))
            con.executemany("INSERT INTO entries VALUES(?,?,?,?)",[(did,i,z,q) for (i,z),q in totals.items()])
            con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
            revision_save(con,did,"Bulk edit",before)
            record(con,did,"Bulk edit",f"{sum(totals.values())} carte")
        return entries_payload(did)

    @register(app,"GET","/api/decks/{did}/cuts")
    def cuts(did:int):
        with lock,db.connect() as con:
            d=deck(did);entries=db.deck_entries(did);revision=improvement_revision(con,did)
        if not improve_lock.acquire(blocking=False):raise HTTPException(429,"Un'altra analisi è in corso.")
        try:return {"excess":excess(entries,d["format"]),"revision":revision,"suggestions":suggest_cuts(entries,d["format"],spellbook.cached(entries))}
        finally:improve_lock.release()

    @register(app,"POST","/api/decks/{did}/import")
    def import_deck(did:int,data:ImportForm):
        deck(did,True);found,missing,error=make_import(db,api,data.text,data.online,online_only=not g.account,custom_zones=sections(db,did)[len(ZONES):],existing=db.deck_entries(did))
        if data.commit and not found:raise ValueError("Nessuna carta riconosciuta. Il mazzo non è stato modificato.")
        if data.commit:
            with lock,db.connect() as con:
                deck(did,True)
                con.execute("BEGIN IMMEDIATE");before=revisions.snapshot(con,did)
                if data.replace:con.execute("DELETE FROM entries WHERE deck_id=?",(did,))
                con.executemany("INSERT INTO entries VALUES(?,?,?,?) ON CONFLICT(deck_id,card_id,zone) DO UPDATE SET qty=qty+excluded.qty",[(did,i,z,q) for i,z,q,_ in found])
                con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
                revision_save(con,did,"Importazione",before)
                record(con,did,"Importazione",("Sostituzione lista" if data.replace else "Aggiunta lista")+f" · {sum(q for _,_,q,_ in found)} carte · "+", ".join(f"{q} × {name} ({z})" for _,z,q,name in found)[:3000])
        if data.commit and deck(did)["format"]=="Commander":auto.request(did,db.deck_entries(did))
        return {"recognized":[{"name":n,"zone":z,"quantity":q} for _,z,q,n in found],"missing":missing,"error":error,"committed":data.commit}
    def improvement_revision(con,did):return hashlib.sha256(revisions.encode(revisions.snapshot(con,did)).encode()).hexdigest()
    improve_lock=threading.Lock()
    @register(app,"POST","/api/decks/{did}/improve")
    def improve_deck(did:int,data:ImproveForm):
        d=deck(did,True)
        if d["format"]!="Commander" or data.source not in IMPROVE_SOURCES:raise ValueError("Disponibile per Commander e una sorgente valida.")
        if data.source=="Collezione":require_account()
        if not improve_lock.acquire(blocking=False):raise HTTPException(429,"Un'altra analisi è in corso.")
        try:
            with lock,db.connect() as con:
                revision=improvement_revision(con,did);entries=db.deck_entries(did)
            owned=store().counts() if data.source=="Collezione" else None
            if owned is not None:
                # Read only owned cards; bounded search, no full-catalog or remote scan.
                candidates=[];ids=sorted(owned)[:3000]
                for n in range(0,len(ids),300):
                    chunk=ids[n:n+300]
                    candidates.extend(json.loads(r["data"]) for r in db.rows("SELECT data FROM cards WHERE id IN ("+",".join("?" for _ in chunk)+")",chunk))
            else:candidates=[c for c,z,q in entries if z==data.source]
            # Cache-only external synergy signals, never a request per candidate.
            remote=spellbook.cached(entries,allow_stale=True)
            affinity={}
            for slug in edhrec_slug_candidates([c for c,z,q in entries if z=="Comandante"]):
                cached=edhrec.read("deckstats_"+slug+".json")
                if not cached:continue
                try:
                    parsed,_,_=parse_edhrec(cached["data"])
                    affinity={k:v["synergy"] for k,v in parsed.items() if isinstance(v.get("synergy"),(int,float)) and -100<=v["synergy"]<=100}
                except (KeyError,ValueError,TypeError,AttributeError):continue
                if affinity:break
            result=suggest_swaps(entries,candidates,data.source,owned,remote,affinity)
            settings=load_layout(prefs());counts=store().counts() if g.account else {};columns=layout_columns("editor")
            # Use exactly the editor's grouping and sorting, including added cards.
            choices={c["id"]:c for c in candidates}
            rows={c["id"]:{"card":{**c,"game_changer":game_changer(c)},"zone":z,"quantity":q,**editor_ownership(c["id"],counts,columns)} for c,z,q in entries if z=="Mazzo"}
            for r in result["suggestions"]:
                add_id,cut_id=r["add"]["id"],r["cut"]["id"]
                if add_id not in rows:
                    c=choices[add_id]
                    rows[add_id]={"card":{**c,"game_changer":game_changer(c)},"zone":"Mazzo","quantity":0,**editor_ownership(add_id,counts,columns)}
                rows[add_id].update(swap_kind="add",swap_id=add_id,swap_reason=r["add_reason"])
                rows[cut_id].update(swap_kind="cut",swap_id=add_id,swap_reason=r["cut_reason"])
            grouped=grouped_payload({i:(e["card"],"Mazzo",e["quantity"]) for i,e in rows.items()},settings)
            return {**result,"revision":revision,"source":data.source,"scanned":len(candidates),"available":len(owned) if owned is not None else len(candidates),"preview":{"rows":list(rows.values()),"groups":grouped,"layout":settings,"columns":columns}}
        finally:improve_lock.release()
    def batch_analysis(con,did,data):
        d=deck(did,True)
        if d["format"]!="Commander" or data.source not in IMPROVE_SOURCES:raise ValueError("Origine o formato non validi.")
        if data.source=="Collezione":require_account()
        if improvement_revision(con,did)!=data.revision:raise ValueError("Il mazzo è cambiato: ricalcola i suggerimenti.")
        entries=db.deck_entries(did)
        pairs=[(card(x.add_id),card(x.cut_id)) for x in data.swaps]
        protected=protected_combo_cards(entries,spellbook.cached(entries,allow_stale=True))
        if any(cut["id"] in protected for _,cut in pairs):raise ValueError("È stata rilevata una combo completa con una carta da tagliare: ricalcola le proposte.")
        candidate,summary=simulate_swaps(entries,pairs,data.source,store().counts() if data.source=="Collezione" else None,spellbook.cached(entries,allow_stale=True))
        token=hashlib.sha256(json.dumps({"revision":data.revision,"source":data.source,"pairs":[(x.add_id,x.cut_id) for x in data.swaps],"summary":summary},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        return candidate,{**summary,"preview_token":token}
    @register(app,"POST","/api/decks/{did}/improve/preview")
    def preview_improvements(did:int,data:ImproveBatch):
        with lock,db.connect() as con:
            _,summary=batch_analysis(con,did,data)
            return summary
    @register(app,"POST","/api/decks/{did}/improve/apply-batch")
    def apply_improvements(did:int,data:ImproveBatchApply):
        with lock:
            with db.connect() as con:
                con.execute("BEGIN IMMEDIATE");before=revisions.snapshot(con,did)
                original=db.deck_entries(did)
                candidate,summary=batch_analysis(con,did,data)
                if data.preview_token!=summary["preview_token"]:raise ValueError("La simulazione è cambiata: aggiorna l'anteprima.")
                if not summary["improves"]:raise ValueError("La selezione complessiva non migliora la stima locale.")
                con.execute("DELETE FROM entries WHERE deck_id=?",(did,))
                con.executemany("INSERT INTO entries VALUES(?,?,?,?)",[(did,c["id"],z,q) for c,z,q in candidate])
                con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
                revision_save(con,did,"Migliora mazzo (multiplo)",before)
                record(con,did,"Migliora mazzo (multiplo)",f'{len(data.swaps)} scambi · stima {summary["before"]["value"]} → {summary["after"]["value"]} · '+", ".join(f"{p.cut_id} → {p.add_id}" for p in data.swaps))
            spellbook.seed(candidate,spellbook.cached(original,allow_stale=True))
            return entries_payload(did)
    @register(app,"POST","/api/decks/{did}/improve/apply")
    def apply_improvement(did:int,data:ImproveApply):
        with lock:
            d=deck(did,True)
            if d["format"]!="Commander" or data.source not in IMPROVE_SOURCES:raise ValueError("Origine o formato non validi.")
            if data.source=="Collezione":require_account()
            with db.connect() as con:
                con.execute("BEGIN IMMEDIATE");before=revisions.snapshot(con,did)
                if improvement_revision(con,did)!=data.revision:raise ValueError("Il mazzo è cambiato: ricalcola i suggerimenti.")
                entries=db.deck_entries(did)
                if validate_deck(entries,"Commander")["status"]!="legal":raise ValueError("Lista non legale.")
                candidate=improve_swap(entries,card(data.add_id),card(data.cut_id),data.source,store().counts() if data.source=="Collezione" else None)
                remote=spellbook.cached(entries,allow_stale=True)
                old,new=local_power(entries,remote),local_power(candidate,remote)
                if validate_deck(candidate,"Commander")["status"]!="legal" or old is None or new is None or new<=old:raise ValueError("Lo scambio non migliora più la stima locale.")
                con.execute("DELETE FROM entries WHERE deck_id=?",(did,))
                con.executemany("INSERT INTO entries VALUES(?,?,?,?)",[(did,c["id"],z,q) for c,z,q in candidate])
                con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
                revision_save(con,did,"Migliora mazzo",before);record(con,did,"Migliora mazzo",f"{data.cut_id} → {data.add_id} · stima {old} → {new}")
            spellbook.seed(candidate,remote)
            return entries_payload(did)
    @register(app,"POST","/api/decks/{did}/undo")
    def undo_deck(did:int):
        with lock:
            deck(did,True)
            with db.connect() as con:
                con.execute("BEGIN IMMEDIATE");last=con.execute("SELECT coalesce(max(id),0) FROM deck_card_changes").fetchone()[0];action=revisions.apply(con,did,revision_actor());record(con,did,"Undo",action)
                delta=[dict(r) for r in con.execute("SELECT h.card_id,h.card_name,h.zone,h.old_qty,h.new_qty,c.data FROM deck_card_changes h JOIN cards c ON c.id=h.card_id WHERE h.deck_id=? AND h.id>? ORDER BY h.id",(did,last))]
            for row in delta:row["card"]=json.loads(row.pop("data"))
            return {**entries_payload(did),"revision_changes":delta}
    @register(app,"POST","/api/decks/{did}/redo")
    def redo_deck(did:int):
        with lock:
            deck(did,True)
            with db.connect() as con:
                con.execute("BEGIN IMMEDIATE");last=con.execute("SELECT coalesce(max(id),0) FROM deck_card_changes").fetchone()[0];action=revisions.apply(con,did,revision_actor(),True);record(con,did,"Redo",action)
                delta=[dict(r) for r in con.execute("SELECT h.card_id,h.card_name,h.zone,h.old_qty,h.new_qty,c.data FROM deck_card_changes h JOIN cards c ON c.id=h.card_id WHERE h.deck_id=? AND h.id>? ORDER BY h.id",(did,last))]
            for row in delta:row["card"]=json.loads(row.pop("data"))
            return {**entries_payload(did),"revision_changes":delta}
    @register(app,"GET","/api/decks/{did}/changes")
    def card_changes(did:int,zone:str="",before:int|None=None,kind:str=""):
        d=deck(did)
        if not (d["personal"] or d["community"]):raise HTTPException(403,"Storico dettagliato riservato al proprietario o ai mazzi Community.")
        if zone:check_zone(zone)
        if kind not in ("","add","remove"):raise ValueError("Filtro non valido.")
        rows=db.rows("SELECT id,actor,action,card_id,card_name,zone,old_qty,new_qty,created FROM deck_card_changes WHERE deck_id=? AND (?='' OR zone=?) AND (? IS NULL OR id<?) AND (?='' OR (?='add' AND new_qty>old_qty) OR (?='remove' AND new_qty<old_qty)) ORDER BY id DESC LIMIT 101",(did,zone,zone,before,before,kind,kind,kind))
        result=[]
        for row in rows[:100]:
            r=dict(row)
            if r["actor"].startswith("guest:"):r["actor"]="Ospite "+r["actor"][-6:]
            result.append(r)
        return {"changes":result,"next_before":rows[99]["id"] if len(rows)>100 else None}
    @register(app,"GET","/api/search/sets")
    def search_sets():
        rows=db.rows("SELECT DISTINCT json_extract(data,'$.set') code, json_extract(data,'$.set_name') name FROM cards WHERE json_extract(data,'$.set')<>'' ORDER BY name,code")
        return {"sets":[{"code":r["code"],"name":r["name"] or r["code"]} for r in rows]}
    @register(app,"GET","/api/search")
    def search(q:str=Query("",max_length=1000),deck_id:int|None=None,zone:str="Mazzo",owned:bool=False,online:bool=True,page:int=Query(0,ge=0,le=1000),order:str="name",direction:str="asc",advanced:bool=False,include_existing:bool=False,suggest:bool=False):
        if suggest and not q.strip():return {"cards":[],"next":None}
        if order not in ("name","edhrec","cmc","eur","released") or direction not in ("asc","desc"):raise ValueError("Ordinamento non valido.")
        check_zone(zone,deck_id);online=online or not g.account;owned=owned and bool(g.account);counts=store().counts();ctx=None;fmt=None;colors=None;present=set()
        if deck_id is not None:
            d=deck(deck_id);entries=db.deck_entries(deck_id);present={c["id"] for c,z,n in entries if n>0};ctx=context_for(entries,d["format"],rules_zone(zone),counts if owned else None);fmt=FORMAT_KEYS.get(d["format"])
            if d["format"]=="Commander" and zone!="Comandante":
                if not commander_group_valid(ctx["commanders"]):raise ValueError("Imposta prima un comandante valido.")
                colors=identity(ctx["commanders"])
        pred=lambda c:not ctx or (include_existing and c["id"] in present and (not owned or counts.get(c["id"],0)>0)) or not candidate_error(c,ctx)
        if online and not owned:
            base=(f"({q}) " if q.strip() else "")+"game:paper"
            if fmt:base+=" f:"+fmt
            if ctx and ctx["fmt"]=="Commander" and zone=="Comandante":base+=" is:commander"
            if zone=="Companion":base+=" keyword:companion"
            if colors is not None:base+=" id:"+(colors.lower() or "c")
            url=API+"/cards/search?"+urllib.parse.urlencode({"q":base,"unique":"cards","order":order,"dir":direction,"page":page+1})
            items,nxt=api.search(base,url);items=[c for c in items if pred(c)];db.upsert(items);next_page=page+1 if nxt else None
        else:
            items,nxt=db.offline(q,page*100,collection_only=owned and scope()=="owner",collection_scope=scope() if owned and scope()!="owner" else None,predicate=pred if ctx else None,legal_format=fmt,color_identity=colors,advanced=advanced,order=order,direction=direction,limit=8 if suggest else 100)
            next_page=page+1 if nxt is not None else None
        if suggest:items=items[:8];next_page=None
        return {"cards":[{"card":c,"owned":counts.get(c["id"],0) if g.account else None} for c in items],"next":next_page}
    visible_prices=VisiblePriceUpdater(db,api)
    refresh_lock=threading.Lock()
    def refresh_catalog_cards(cards):
        if not refresh_lock.acquire(blocking=False):raise ValueError("Aggiornamento dati già in corso. Riprova tra poco.")
        try:
            fresh,error=enrich_cards(db,api,cards,force=True)
            for old in cards:
                if old["id"] in fresh:preview.invalidate(old);preview.invalidate(fresh[old["id"]])
            return {"cards":list(fresh.values()),"error":error}
        finally:refresh_lock.release()
    @register(app,"POST","/api/cards/prices/visible")
    def refresh_visible_prices(data:RefreshCardsForm):
        return visible_prices.refresh(data.ids)
    @register(app,"POST","/api/cards/refresh")
    def refresh_card_data(data:RefreshCardsForm):
        cards=[card(cid) for cid in dict.fromkeys(data.ids)];return refresh_catalog_cards(cards)
    @register(app,"GET","/api/cards/{cid}/tags")
    def get_card_tags(cid:str):
        from core.card_tags import RULES
        return {"card":card(cid),"available":list(RULES),"history":[dict(r) for r in db.rows("SELECT id,actor,before_tags,after_tags,created FROM card_tag_history WHERE card_id=? ORDER BY id DESC",(cid,))]}
    @register(app,"PUT","/api/cards/{cid}/tags")
    def set_card_tags(cid:str,data:CardTagsForm):
        from core.card_tags import update
        if not g.account:raise HTTPException(403,"Accedi per modificare le etichette condivise.")
        try:update(db,cid,data.tags,g.account)
        except KeyError:raise HTTPException(404,"Carta non trovata.")
        return get_card_tags(cid)
    @register(app,"GET","/api/cards/{cid}/salt")
    def salt(cid:str):return card_salt(edhrec,card(cid))
    @register(app,"GET","/api/cards/{cid}/printings")
    def card_printings(cid:str,force:bool=False):return printings(db,api,card(cid),force)
    @register(app,"PUT","/api/decks/{did}/art/{cid}")
    def deck_art(did:int,cid:str,data:ArtForm):
        deck(did,True);base=card(cid)
        meta=get_printing(db,cid,data.printing_id) if data.printing_id else None
        if data.printing_id and not meta:raise HTTPException(400,"Stampa non presente nel catalogo della carta.")
        with db.connect() as con:
            set_choice(con,did,cid,meta)
            record(con,did,"Illustrazione",base["name"]+" · "+(meta["set"]+" "+meta["collector"] if meta else "Stampa predefinita"))
        return entries_payload(did)
    @register(app,"GET","/api/cards/{cid}/details")
    def details(cid:str):
        c=card(cid)
        res=preview.load(c)
        return {"card":c,"rulings":res.get("rules"),"warnings":res.get("warnings",[]),"markets":marketplace_links(c)}
    @register(app,"GET","/api/research/search")
    def research_search(q:str=Query("",max_length=1000),page:int=Query(0,ge=0,le=1000),order:str="edhrec",direction:str="asc"):
        cards,nxt=search_cards(db,api,q,page,order,direction);counts=store().counts() if g.account else {}
        return {"cards":[{"card":c,"owned":counts.get(c["id"],0) if g.account else None} for c in cards],"next":nxt}
    @register(app,"GET","/api/cards/{cid}/research")
    def card_research(cid:str,force:bool=False):
        return research(db,api,edhrec,card(cid),force)
    @register(app,"GET","/api/cards/{cid}/cardtrader")
    def cardtrader(cid:str):
        return {"url":cardtrader_link(edhrec,card(cid))}
    @register(app,"GET","/api/cards/{cid}/image")
    def image(cid:str,face:int=Query(0,ge=0,le=9),printing_id:str=""):
        c=card(cid)
        if printing_id and printing_id!=c.get("printing_id"):
            meta=get_printing(db,cid,printing_id)
            if not meta:raise HTTPException(404,"Stampa non trovata.")
            c=apply_printing(c,meta)
        paths=preview.load_art(c)
        if face>=len(paths) or not paths[face]:raise HTTPException(404,"Immagine non disponibile.")
        response=send_file(paths[face],mimetype="image/png");response.headers["Cache-Control"]="private, max-age=3600";return response
    def public_page(q,page,order="name",direction="asc"):
        url=API+"/cards/search?"+urllib.parse.urlencode({"q":q,"unique":"cards","order":order,"dir":direction,"page":page+1})
        return api.search(q,url)
    @register(app,"GET","/api/collection")
    def collection(q:str=Query("",max_length=1000),page:int=Query(0,ge=0,le=10000),order:str="name",direction:str="asc",advanced:bool=False):
        if order not in ("name","edhrec","cmc","eur","released") or direction not in ("asc","desc"):raise ValueError("Ordinamento non valido.")
        if not g.account:
            cards,nxt=public_page((f"({q}) " if q.strip() else "")+"game:paper",page,order,direction)
            db.upsert(cards)
            return {"cards":[{"card":c,"owned":None} for c in cards],"next":page+1 if nxt else None,"stats":[None,None,0],"guest":True,"source":"Scryfall online"}
        owned=store().counts();cards,nxt=db.offline(q,page*100,collection_only=scope()=="owner",collection_scope=scope() if scope()!="owner" else None,advanced=advanced,order=order,direction=direction)
        return {"cards":[{"card":c,"owned":owned.get(c["id"],0)} for c in cards],"next":page+1 if nxt is not None else None,"stats":store().stats(),"guest":False,"source":"Collezione personale"}
    # Public commander discoveries use a brief online-only cache, never the owner's catalogue.
    public_commanders_cache={"at":0,"cards":None}
    public_commanders_lock=threading.Lock()
    def public_commanders():
        with public_commanders_lock:
            if public_commanders_cache["cards"] is not None and time.monotonic()-public_commanders_cache["at"]<600:return public_commanders_cache["cards"]
            result={};query="game:paper is:commander legal:commander"
            for page in range(100):
                cards,nxt=public_page(query,page)
                for c in cards:
                    if eligible_commander(c):result[c["id"]]=c
                if not nxt:break
            else:raise RuntimeError("Risposta Scryfall incompleta: riprova.")
            public_commanders_cache.update(at=time.monotonic(),cards=list(result.values()))
            return public_commanders_cache["cards"]
    @register(app,"GET","/api/collection/export")
    def collection_export():
        require_account();response=send_file(BytesIO(export_manabox(db,scope()).encode("utf-8-sig")),mimetype="text/csv",as_attachment=True,download_name="collezione_manabox.csv");response.headers["Cache-Control"]="private, no-store";return response
    @register(app,"POST","/api/collection")
    def add_collection(data:CollectionForm):
        require_account();c=card(data.card_id);inventory=store();inventory.add([(c,printing_metadata(c,data.quantity))]);return {"ok":True,"owned":inventory.counts().get(c["id"],0)}
    @register(app,"GET","/api/collection/{cid}/lots")
    def lots(cid:str):
        require_account();card(cid);return [{"id":i,"details":m,"quantity":q} for i,m,q in store().lots(cid)]
    @register(app,"PUT","/api/collection/lots/{lid}")
    def lot(lid:str,data:LotForm):
        require_account();store().change_lot(lid,data.quantity);return {"ok":True}
    @register(app,"POST","/api/collection/import")
    def csv_import(data:ImportForm):
        require_account();found,missing,unverified,errors=resolve_import(db,api,parse_manabox(data.text),data.online)
        if data.commit:store().add(found,replace=data.replace)
        return {"recognized":[{"name":c["name"],"quantity":m["quantity"],"set":m.get("set")} for c,m in found],"missing":missing,"unverified":unverified,"errors":errors,"committed":data.commit}
    @register(app,"GET","/api/commanders")
    def commanders(q:str="",owned:bool=True,page:int=Query(0,ge=0,le=500)):
        owned=owned and bool(g.account);counts=store().counts();all_cards=public_commanders() if not g.account else [json.loads(r["data"]) for r in db.rows("SELECT data FROM cards WHERE instr(type,'Legendary')>0 OR instr(lower(oracle),'can be your commander')>0")]
        found=[c for c in all_cards if eligible_commander(c) and (not owned or counts.get(c["id"],0)) and norm(q) in norm(c["name"])]
        ranks,source=edhrec.ranking();ordered=rankings_sort(found,ranks);chunk=ordered[page*50:(page+1)*50]
        if not g.account:db.upsert(chunk);source="Scryfall online · "+source
        output=[]
        for c in chunk:
            cached,_=edhrec.cached_tags(c,ranks)
            tags=[f"{n} ({q})" for n,q in cached["tags"]] if cached and cached.get("tags") else inferred_tags(c)
            output.append({"card":c,"owned":counts.get(c["id"],0) if g.account else None,"rank":ranks.get(norm(c["name"]),{}),"tags":tags,"tag_source":"EDHREC (cache)" if cached and cached.get("tags") else "Stimati dal testo"})
        return {"cards":output,"source":source,"next":page+1 if len(ordered)>(page+1)*50 else None}
    @register(app,"PUT","/api/edhrec/view")
    def edhrec_view(data:EDHRECViewForm):
        return save_edhrec_view(prefs(),data.mode,data.view)
    edhrec_columns={
        "comparison":("Nome","Inclusione %","Lift ×","Sinergia %","Mazzi","Nel mazzo","Possedute","Categoria","Tipo",*EXTRA_COLUMNS),
        "suggestions":("Nome","Tipo","Inclusione %","Mazzi","Lift ×","Sinergia %","Possedute","Categoria",*EXTRA_COLUMNS)
    }
    def edh_columns(mode):
        cols=edhrec_columns[mode]
        return load_columns(prefs(),"edhrec_compare" if mode=="comparison" else "edhrec_suggestions",cols,[c for c in cols if c not in DEFAULT_HIDDEN])
    @register(app,"PUT","/api/edhrec/columns")
    def edhrec_column_settings(data:EDHRECColumnsForm):
        if data.mode not in edhrec_columns or not set(data.columns)<=set(edhrec_columns[data.mode]):raise ValueError("Colonna non valida.")
        save_columns(prefs(),"edhrec_compare" if data.mode=="comparison" else "edhrec_suggestions",list(dict.fromkeys(["Nome",*data.columns])))
        return edh_columns(data.mode)
    @register(app,"GET","/api/decks/{did}/mana-probabilities")
    def mana_probabilities(did:int,turn:int|None=Query(None,ge=1,le=12),exclude_tapped:bool=False,first_draw:bool=True):
        deck(did)
        return mana_analysis(db.deck_entries(did),turn,exclude_tapped,first_draw)
    @register(app,"GET","/api/decks/{did}/mana-simulation")
    def mana_simulation(did:int,first_draw:bool=True):
        deck(did);entries=db.deck_entries(did)
        count=sum(q for _,z,q in entries if z=="Mazzo")
        if not 1<=count<=MAX_LIBRARY:raise HTTPException(400,f"Simulazione disponibile per biblioteche da 1 a {MAX_LIBRARY} carte.")
        key=mana_cache_key(entries,first_draw)
        with mana_state_lock:
            if key in mana_cache:
                mana_cache.move_to_end(key)
                return {**mana_cache[key],"cached":True}
        if not mana_lock.acquire(blocking=False):raise HTTPException(409,"Un'altra simulazione mana è in corso. Riprova tra poco.")
        session=g.session_key
        heavy=False
        try:
            if profile.bulk_batch:
                heavy=heavy_lock.acquire(blocking=False)
                if not heavy:raise HTTPException(409,"Server impegnato in un calcolo pesante. Riprova.")
            def progress(done,total):
                with mana_state_lock:mana_jobs[session]={"did":did,"done":done,"total":total}
            progress(0,MANA_TRIALS)
            result=simulate_mana(json.loads(key[0]),first_draw,progress=progress,deadline=time.monotonic()+30)
            with mana_state_lock:
                mana_cache[key]=result
                mana_cache.move_to_end(key)
                while len(mana_cache)>16:mana_cache.popitem(last=False)
            return {**result,"cached":False}
        finally:
            with mana_state_lock:mana_jobs.pop(session,None)
            if heavy:heavy_lock.release()
            mana_lock.release()
    @register(app,"GET","/api/decks/{did}/statistics")
    def statistics(did:int,scope:str="Deck"):
        d=deck(did);entries=db.deck_entries(did)
        if scope not in ("Deck","Tutte le zone",*ZONES):raise ValueError("Zona non valida.")
        selected=[(c,z,q) for c,z,q in entries if scope=="Tutte le zone" or (scope=="Deck" and z in ("Mazzo","Comandante")) or z==scope]
        a=evaluate(entries,d["format"],spellbook.cached(entries,allow_stale=True))
        return {"metrics":deck_metrics(entries,store().counts(),scope),"value":priced(selected),"assessment":{k:a[k] for k in ("power","power_provisional","power_status","synergy","saltness","model_version","themes","salt_reasons","wincons","wincon_evaluation","combo_evaluation")} if a else None}
    @register(app,"GET","/api/decks/{did}/edhrec")
    def recommendations(did:int,force:bool=False):
        d=deck(did);e=db.deck_entries(did);cmd=[c for c,z,q in e if z=="Comandante" for _ in range(q)]
        if d["format"]!="Commander" or not commander_group_valid(cmd):raise ValueError("Imposta un comandante valido.")
        data,slug,source=load_comparison(edhrec,cmd,force=force);rows,tags,total=parse_edhrec(data);cards,error=resolve_cards(db,api,rows,e,lambda x:None,force)
        counts=store().counts();main={norm(c["name"]):q for c,z,q in e if z=="Mazzo"};suggest=suggestion_rows(rows,cards,e,d["format"])
        def payload(k,r,c):return {**r,"card":c,"owned":(counts.get(c["id"],0) if c else 0) if g.account else None,"in_deck":main.get(k,0)}
        return {"source":source,"error":error,"tags":tags,"total":total,"views":edhrec_views(prefs()),"columns":{mode:edh_columns(mode) for mode in edhrec_columns},"comparison":[payload(k,r,c) for k,r,c,q in comparison_rows(rows,cards,e)],"suggestions":[payload(k,r,c) for k,r,c in suggest]}
    @register(app,"GET","/api/decks/{did}/combo-collection")
    def combo_collection(did:int):
        from services.combo_model import assess_combos,collection_completion
        d=deck(did)
        if d["format"]!="Commander":raise ValueError("Formato non valido.")
        entries=db.deck_entries(did)
        _,near,_=assess_combos(entries,spellbook.cached(entries,allow_stale=True))
        collection_completion(db,near,store().counts() if g.account else None)
        return {"fingerprint":fingerprint(entries),"completable":{str(c["id"]):c["collection_completable"] for c in near}}
    @register(app,"POST","/api/decks/{did}/combo-cards")
    def combo_cards(did:int,data:ComboCardsForm):
        from services.combo_model import assess_combos,key
        from services.combo_cards import resolve_combo_cards
        d=deck(did)
        if d["format"]!="Commander":raise ValueError("Formato non valido.")
        entries=db.deck_entries(did)
        _,near,_=assess_combos(entries,spellbook.cached(entries,allow_stale=True))
        allowed={key(u["name"]):u["name"] for c in near for u in c["uses"]}
        if any(len(n)>256 or key(n) not in allowed for n in data.names):raise ValueError("Le carte richieste non appartengono ai suggerimenti di questo mazzo.")
        result=resolve_combo_cards(db,api,list(dict.fromkeys(allowed[key(n)] for n in data.names)))
        counts=store().counts() if g.account else {}
        result["ownership"]={n:bool(counts.get(c["id"],0)) if g.account else None for n,c in result["cards"].items()}
        return result
    @register(app,"POST","/api/decks/{did}/combo-add")
    def add_combo(did:int,data:ComboAdd):
        from services.combo_model import assess_combos
        if data.zone not in ("Mazzo","Maybeboard"):raise ValueError("Zona non valida.")
        with lock:
            d=deck(did,True)
            if d["format"]!="Commander":raise ValueError("Formato non valido.")
            entries=db.deck_entries(did);remote=spellbook.cached(entries,allow_stale=True)
            _,near,_=assess_combos(entries,remote)
            combo=next((v for v in near if v["id"]==data.combo_id),None)
            if not combo:raise ValueError("Combo non più disponibile: aggiorna l'analisi.")
            additions=[];moves=[];candidate=list(entries)
            for m in combo["missing"]:
                c=db.find(m["name"])
                if not c:
                    found=api.resolve([m["name"]]);c=next((x for x in found if norm(x["name"])==norm(m["name"]) or norm(m["name"]) in [norm(a) for a in x.get("aliases",[])]),None)
                    if c:db.upsert([c])
                if not c:raise ValueError("Carta non risolta: "+m["name"])
                n=m["quantity"]
                if data.zone=="Mazzo":
                    remaining=n
                    for src in ("Sideboard","Maybeboard"):
                        old=next((q for x,z,q in candidate if x["id"]==c["id"] and z==src),0)
                        taken=min(old,remaining)
                        if taken:
                            moves.append((c,src,old-taken));remaining-=taken
                            candidate=[(x,z,q) for x,z,q in candidate if not (x["id"]==c["id"] and z==src)]
                            if old>taken:candidate.append((c,src,old-taken))
                err=candidate_error(c,context_for(candidate,d["format"],data.zone),n)
                if err:raise ValueError(err)
                if c.get("legalities",{}).get("commander")!="legal" or not set(c.get("colors","")).issubset(set(identity([x for x,z,q in entries if z=="Comandante"]))):raise ValueError("Carta non legale per questo comandante: "+c["name"])
                existing=next((q for x,z,q in candidate if x["id"]==c["id"] and z==data.zone),0)
                if data.zone=="Maybeboard" and existing>=n:continue
                delta=n-existing if data.zone=="Maybeboard" else n
                additions.append((c,delta))
                candidate=[(x,z,q) for x,z,q in candidate if not (x["id"]==c["id"] and z==data.zone)]+[(c,data.zone,existing+delta)]
            with db.connect() as con:
                con.execute("BEGIN IMMEDIATE");before=revisions.snapshot(con,did)
                for c,src,remaining in moves:
                    if remaining:con.execute("UPDATE entries SET qty=? WHERE deck_id=? AND card_id=? AND zone=?",(remaining,did,c["id"],src))
                    else:con.execute("DELETE FROM entries WHERE deck_id=? AND card_id=? AND zone=?",(did,c["id"],src))
                for c,n in additions:con.execute("INSERT INTO entries VALUES(?,?,?,?) ON CONFLICT(deck_id,card_id,zone) DO UPDATE SET qty=qty+excluded.qty",(did,c["id"],data.zone,n))
                con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
                revision_save(con,did,"Completa combo",before)
                record(con,did,"Completa combo",", ".join(c["name"] for c,n in additions)+" → "+data.zone)
            spellbook.seed(candidate,remote)
            return entries_payload(did)
    @register(app,"GET","/api/typical/random")
    def typical_random(colors:str="any"):
        return {"card":random_commander(db,api,colors)}
    @register(app,"GET","/api/typical/commanders")
    def typical_commanders(q:str=Query("",max_length=150),online:bool=True):
        if not g.account:
            if not q.strip():return {"cards":[]}
            safe=q.replace('"','').replace(chr(92),'').replace(chr(10),' ').replace(chr(13),' ')
            rows,_=public_page('game:paper is:commander legal:commander name:"'+safe+'"',0)
            rows=[c for c in rows if eligible_commander(c)]
            rows=sorted(rows,key=lambda c:(norm(c["name"])!=norm(q),not norm(c["name"]).startswith(norm(q)),c["name"].casefold()))[:100]
            db.upsert(rows);return {"cards":rows}
        return {"cards":commander_search(db,api,q,online)}
    @register(app,"GET","/api/typical/similar")
    def typical_similar(commanders:list[str]=Query(...,max_length=2),online:bool=True):
        if not g.account:
            result=discover_similar(db,api,edhrec,[card(cid) for cid in commanders],True,candidate_cards=public_commanders())
            db.upsert([r["card"] for r in result["rows"]]);result["source"]="Scryfall online · "+result["source"];return result
        return discover_similar(db,api,edhrec,[card(cid) for cid in commanders],online)
    @register(app,"GET","/api/typical")
    def typical(commanders:list[str]=Query(...,max_length=2),force:bool=False):
        result=load_typical(edhrec,db,api,[card(cid) for cid in commanders],force=force)
        from core.card_tags import overrides_for
        patches=overrides_for(db,[c for c,z,q in result["entries"]])
        result={**result,"entries":[({**c,**patches.get(c["id"],{})},z,q) for c,z,q in result["entries"]]}
        settings=load_layout(prefs(),"typical")
        groups=[]
        for zone in (() if settings["group"]=="Nessuno" else ("Comandante","Mazzo")):
            rows={z+":"+c["id"]:(c,z,q) for c,z,q in result["entries"] if z==zone}
            for group in grouped_payload(rows,settings,multi_tags=True):
                if zone=="Comandante":group["label"]="Commander · "+group["label"]
                groups.append(group)
        if settings["group"]=="Nessuno":groups=grouped_payload({z+":"+c["id"]:(c,z,q) for c,z,q in result["entries"]},settings)
        payload=payload_typical(result,store().counts())
        if not g.account:
            for entry in payload["entries"]:entry["owned"]=None
        return {**payload,"layout":settings,"columns":layout_columns("typical"),"groups":groups}
    @register(app,"PUT","/api/typical/layout")
    def typical_layout(data:LayoutForm):
        return persist_layout(data,"typical")
    @register(app,"POST","/api/typical/save")
    def typical_save(data:TypicalSave):
        entries=[(card(e.card_id),e.zone,e.quantity) for e in data.entries]
        def claim_typical(con,did):
            claim(con,did);record(con,did,"Creazione","Mazzo tipico salvato")
        return {"id":save_typical(db,data.name,entries,claim_typical)}
    @register(app,"POST","/api/compare")
    def compare(data:CompareForm):
        def resolve(did,ids):
            if did is not None and not ids:return {**deck(did),"entries":db.deck_entries(did)}
            if did is None and ids:return load_typical(edhrec,db,api,[card(cid) for cid in ids])
            raise ValueError("Seleziona un solo mazzo per lato.")
        a=resolve(data.source_deck,data.source_commanders)
        b=resolve(data.target_deck,data.target_commanders)
        counts=store().counts()
        result=compare_decks(a["entries"],b["entries"],data.scope,counts)
        for row in result["rows"]:row["owned"]=counts.get(row["card"]["id"],0) if g.account else None
        return {**result,"name_a":a["name"],"name_b":b["name"],"source_a":a.get("source"),"source_b":b.get("source")}
    @register(app,"GET","/api/layout")
    def get_layout():return load_layout(prefs())
    @register(app,"PUT","/api/layout")
    def layout(data:LayoutForm):
        return persist_layout(data,"editor")
    @register(app,"POST","/api/decks/{did}/prices")
    def prices(did:int):
        deck(did);result=refresh_catalog_cards(list({c["id"]:c for c,z,q in db.deck_entries(did)}.values()))
        return {"deck":entries_payload(did),**result}
    @register(app,"POST","/api/decks/{did}/practice")
    def practice(did:int,request:Request):
        d=deck(did);return start_game(d,db.deck_entries(did),{"deck":did})
    @register(app,"POST","/api/practice/typical")
    def practice_typical(data:TypicalPractice):
        d=load_typical(edhrec,db,api,[card(cid) for cid in data.commanders]);return start_game(d,d["entries"],{"commanders":data.commanders})
    def start_game(d,e,source):
        if sum(q for _,z,q in e if z in ("Mazzo","Comandante"))>1000:raise ValueError("Troppe carte per la prova.")
        e,missing=hydrate_loyalty(db,api,e)
        with lock:
            game=PracticeMatch(d["name"],d.get("format","Commander"),e);game.active.loyalty_missing=missing;game.sources=[source];games[session_key(request)]=(d.get("id"),game)
            return game_state(game)
    @register(app,"POST","/api/practice/ghosts")
    def configure_ghosts(data:GhostSetup,request:Request):
        key=session_key(request)
        with lock:
            current=games.get(key)
            if not current:raise HTTPException(404,"Avvia un test mazzo.")
            game=current[1];generation=game.generation
            if game.configured or not game.opening:raise ValueError("Avversari già configurati.")
        if data.slots is not None and data.decks:raise ValueError("Usa un solo formato di configurazione.")
        slots=data.slots if data.slots is not None else [GhostSlot(deck=did) for did in data.decks]
        specs=[]
        for slot in slots:
            if slot.deck is not None and not slot.commanders:
                d=deck(slot.deck);e=db.deck_entries(slot.deck)
            elif slot.deck is None and slot.commanders:
                d=load_typical(edhrec,db,api,[card(cid) for cid in slot.commanders]);e=d["entries"]
            else:raise ValueError("Seleziona un mazzo salvato o uno/due comandanti per ogni Ghost.")
            e,_=hydrate_loyalty(db,api,e)
            specs.append((d["name"],d.get("format","Commander"),e))
        with lock:
            if not games.get(key) or games[key][1] is not game or game.generation!=generation:raise ValueError("Il tavolo è cambiato. Ripeti la configurazione.")
            game.configure(specs);game.sources=[*game.sources[:1],*[slot.model_dump(exclude_none=True) for slot in slots]]
            return game_state(game)
    def game_state(g):
        def public(i,p):
            return {"id":f"p{i}","label":g.label(i),"deck_name":p.deck_name,"life":p.player_life,"hand":len(p.zones[HAND]),"library":len(p.zones[LIBRARY]),"grave":len(p.zones["Cimitero"]),"exile":len(p.zones["Esilio"]),"commander_damage":g.received_commander_damage(i),"zones":{z:[{**dataclasses.asdict(x),"controller_index":i if z==FIELD else None} for x in p.zones[z]] for z in PUBLIC_ZONES}}
        return {"battlefields":{str(i):[{"uid":p.uid,"owner":o,"x":x,"y":y,"offset":n} for o,p,x,y,n in g.battlefield_view(i)] for i in range(len(g.players))},"configured":g.configured,"opening":g.opening,"active_label":g.active_label,"active_index":g.active_index,"players":len(g.players),"opponents":[public(i,p) for i,p in g.public_players()],"next_label":g.label((g.active_index+1)%len(g.players)),"active_commander_damage":g.received_commander_damage(g.active_index),"deck_name":g.deck_name,"deck_format":g.deck_format,"last_roll":g.last_roll,"loyalty_missing":getattr(g,"loyalty_missing",[]),"turn":g.turn,"phase":g.phase,"mulligans":g.mulligans,"bottom_due":g.bottom_due,"player_life":g.player_life,"ghost_life":g.ghost_life,"mana":g.mana,"library":len(g.zones[LIBRARY]),"land_plays":g.land_plays,"zones":{z:[{**dataclasses.asdict(p),"controller_index":g.active_index if z==FIELD else None,"token_choices":g.token_choices.get(p.uid,token_specs(p.card) if p.card.get("oracle") else [])} for p in items] for z,items in g.zones.items() if z!=LIBRARY},"log":g.log[-300:],"options":load_options(prefs()),"lanes":FIELD_LANES}
    # Persist only explicit saves: do not expose hidden cards or RNG through the API.
    @register(app,"GET","/api/practice/saves")
    def list_practice_saves():
        return {"saves":saved_games.list(save_owner()),"guest":not bool(g.account)}
    def save_practice(data,sid=None):
        owner=save_owner()
        with lock:
            current=games.get(session_key(request))
            if not current:raise HTTPException(404,"Avvia un test mazzo.")
            _,match=current
            visible={p.uid:p for z,items in match.active.zones.items() if z!=LIBRARY for p in items}
            selected=list(dict.fromkeys(uid for uid in data.selected if uid in visible))
            faces={uid:face for uid,face in data.faces.items() if uid in visible and 0<=face<max(1,len(visible[uid].card.get("images") or []))}
            draft=[slot.model_dump(exclude_none=True) for slot in data.draft] if not match.configured else []
            info=saved_games.save(owner,data.name,match,{"selected":selected,"faces":faces,"draft":draft},load_options(prefs()),sid)
            if info is None:raise HTTPException(404,"Salvataggio non trovato.")
            return info
    @register(app,"POST","/api/practice/saves",status=201)
    def create_practice_save(data:PracticeSaveForm):return save_practice(data)
    @register(app,"PUT","/api/practice/saves/{sid}")
    def update_practice_save(sid:str,data:PracticeSaveForm):return save_practice(data,sid)
    @register(app,"POST","/api/practice/saves/{sid}/resume")
    def resume_practice_save(sid:str):
        with lock:
            result=saved_games.load(save_owner(),sid)
            if result is None:raise HTTPException(404,"Salvataggio non trovato.")
            info,match,view,options=result
            # The save is an independent snapshot, even if the original deck
            # has subsequently been edited or removed from the catalog.
            save_options(prefs(),options)
            sources=[{**src,"name":match.specs[i][0],"format":match.specs[i][1]} for i,src in enumerate(match.sources) if i<len(match.specs)]
            state=game_state(match)
            games[session_key(request)]=(sources[0].get("deck") if sources else None,match)
            return {"save":info,"game":state,"sources":sources,"view":view}
    @register(app,"DELETE","/api/practice/saves/{sid}")
    def delete_practice_save(sid:str):
        if not saved_games.delete(save_owner(),sid):raise HTTPException(404,"Salvataggio non trovato.")
        return {"deleted":True}
    @register(app,"GET","/api/practice/zone")
    def practice_zone(request:Request,zone:str=Query(...,max_length=30)):
        with lock:
            current=games.get(session_key(request))
            if not current:raise HTTPException(404,"Avvia un test mazzo.")
            g=current[1];g.require_started()
            if zone not in GAME_ZONES:raise ValueError("Zona non valida.")
            return [{**dataclasses.asdict(p),"token_choices":g.token_choices.get(p.uid,token_specs(p.card) if p.card.get("oracle") else [])} for p in g.zones[zone]]
    @register(app,"GET","/api/practice/tokens")
    def associated_tokens(request:Request,uid:int):
        with lock:
            current=games.get(session_key(request))
            if not current:raise HTTPException(404,"Avvia un test mazzo.")
            _,piece=current[1].locate(uid)
            g=current[1];seat=g.active;source=dict(piece.card)
        parsed=token_specs(source)
        linked=[]
        if may_have_related(source):
            try:linked=fetch_related(source,api)
            except Exception:pass
        specs=linked+[s for s in parsed if not any(x["name"].casefold()==s["name"].casefold() and x["pt"]==s["pt"] and x["colors"]==s["colors"] for x in linked)]
        with lock:
            if games.get(session_key(request), (None,None))[1] is g:seat.token_choices[uid]=specs
        return specs
    @register(app,"GET","/api/practice/piece/{uid}/image")
    def piece_image(uid:int,request:Request,face:int=Query(0,ge=0,le=9)):
        with lock:
            current=games.get(session_key(request))
            if not current:raise HTTPException(404,"Avvia un test mazzo.")
            piece=current[1].public_piece(uid);data=dict(piece.card)
        paths=preview.load_art(data)
        if face>=len(paths) or not paths[face]:raise HTTPException(404,"Immagine non disponibile.")
        response=send_file(paths[face],mimetype="image/png");response.headers["Cache-Control"]="no-store";return response
    @register(app,"POST","/api/practice/action")
    def action(data:GameAction,request:Request):
        with lock:
            current=games.get(session_key(request))
            if not current:raise HTTPException(404,"Avvia un test mazzo.")
            did,g=current;opt=load_automation(prefs());a=data.action;n=data.number
            if (data.grid_x is None)!=(data.grid_y is None):raise ValueError("Specificare entrambe le coordinate.")
            grid=(data.grid_x,data.grid_y) if data.grid_x is not None else None
            if a=="keep":g.keep(data.selected,opt["draw_first"])
            elif a=="mulligan":g.mulligan(opt["free_mulligan"])
            elif a=="draw":g.draw(max(1,min(100,n)))
            elif a=="turn":g.next_turn(opt["auto_draw"])
            elif a=="phase":g.next_phase()
            elif a=="untap":g.untap_all()
            elif a=="play":g.play(data.uid,data.lane,grid=grid,auto_stack=data.auto_stack)
            elif a=="tap":g.toggle_tap(data.uid)
            elif a=="move":g.move(data.uid,data.target,bottom=data.bottom,field_lane=data.lane,grid=grid)
            elif a=="library_position":g.library_position(data.uid,data.position,data.bottom)
            elif a=="random_hand_library":g.random_hand_to_library(data.selected,data.bottom)
            elif a=="copy_token":g.copy_token(data.uid,n)
            elif a=="take_control":g.take_control(data.uid,grid)
            elif a=="return_control":g.return_control(data.uid)
            elif a=="change_control":g.change_control(data.uid,data.target,grid)
            elif a=="attach":g.attach_public(data.uid,data.target_uid)
            elif a=="detach":g.detach_public(data.uid)
            elif a=="group":g.group_public(data.uid,data.target_uid)
            elif a=="ungroup":g.ungroup_public(data.uid)
            elif a in ("opponent_mill","opponent_discard"):g.opponent_zone_effect(data.target,"mill" if a=="opponent_mill" else "discard",n)
            elif a=="opponent_tap":g.public_effect(data.uid,"tap")
            elif a=="opponent_counter":g.public_effect(data.uid,"counter",number=n,name=data.name)
            elif a=="opponent_move":g.public_effect(data.uid,"move",target=data.target,bottom=data.bottom)
            elif a=="counter":g.counter(data.uid,data.name,n)
            elif a=="life":g.life(data.target,n)
            elif a=="attack":g.attack(data.uid,max(0,n),target=data.target)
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
            elif a=="options":save_options(prefs(),data.options)
            elif a=="reset":g.reset();g.token_requests.clear();g.token_choices.clear()
            else:raise ValueError("Comando non valido.")
            return game_state(g)
    return app

def main(argv=None):
    if os.environ.get("MTG_WATCH_PARENT"):
        from auto_restart import guard_parent
        guard_parent()
    parser=argparse.ArgumentParser(description="MTG Deck Studio Web")
    parser.add_argument("--lan",action="store_true",help="accesso dalla rete locale (HTTP)")
    parser.add_argument("--https-proxy",action="store_true",help="solo localhost, cookie HTTPS, dietro proxy/tunnel")
    parser.add_argument("--raspberry-pi",action="store_true",help="alias di --profile server-lite")
    parser.add_argument("--profile",choices=tuple(WEB_PROFILES),default=None,help="profilo di esecuzione web/server")
    parser.add_argument("--local-http",action="store_true",help="server privato solo su localhost via HTTP, senza tunnel")
    parser.add_argument("--listen-host",choices=("127.0.0.1","0.0.0.0"),help="override esplicito, per container con porta host solo localhost")
    parser.add_argument("--port",type=int,default=8000)
    parser.add_argument("--data-dir",type=Path,default=data_dir())
    parser.add_argument("--reset-password",action="store_true")
    parser.add_argument("--init-only",action="store_true",help="inizializza le credenziali ed esci")
    parser.add_argument("--allow-guests",action="store_true",default=os.environ.get("MTG_ALLOW_GUESTS")=="1",help="abilita modalità ospite sul server Pi")
    parser.add_argument("--allow-registration",action="store_true",default=os.environ.get("MTG_ALLOW_REGISTRATION")=="1",help="abilita registrazione sul server Pi")
    parser.add_argument("--allowed-host",action="append",default=[])
    args=parser.parse_args(argv)
    if sum((args.lan,args.https_proxy,args.local_http))>1:parser.error("--lan, --https-proxy e --local-http sono alternativi.")
    if args.raspberry_pi and args.profile not in (None,"raspberry-pi","server-lite"):parser.error("--raspberry-pi equivale a server-lite.")
    if args.local_http and args.listen_host=="0.0.0.0":parser.error("--local-http richiede localhost.")
    if not 1<=args.port<=65535:parser.error("Porta non valida.")
    profile=RASPBERRY_PI if args.raspberry_pi else WEB_PROFILES[args.profile or "web-standard"]
    secure=args.https_proxy or (profile.private and not args.lan and not args.local_http)
    hosts=configured_hosts(args.allowed_host,pi=(profile.private and not args.lan) or args.local_http)
    if args.https_proxy and not hosts:parser.error("In modalità HTTPS indica almeno --allowed-host DOMINIO.")
    root=args.data_dir.expanduser().resolve();root.mkdir(parents=True,exist_ok=True)
    file=root/"web_auth.json"
    if args.reset_password or not file.exists():
        if not sys.stdin.isatty():
            parser.error("Credenziali assenti: esegui prima --init-only interattivamente.")
        print("Configura la password di accesso Web (almeno 12 caratteri).")
        while True:
            p=getpass.getpass("Password: ")
            if len(p)<12 or len(p)>256:print("Usa 12–256 caratteri.");continue
            if p!=getpass.getpass("Ripeti password: "):print("Non coincidono.");continue
            break
        tmp=file.with_suffix(".tmp")
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
        with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(credential(p),f)
        if os.name!="nt":os.chmod(tmp,0o600)
        tmp.replace(file)
    if args.init_only:
        print("Credenziali pronte.");return
    config=json.loads(file.read_text())
    host=args.listen_host or ("0.0.0.0" if args.lan else "127.0.0.1")
    if secure and host=="0.0.0.0":print("ATTENZIONE: usa solo in container con pubblicazione della porta host su 127.0.0.1.")
    print(f"MTG Deck Studio {VERSION} · profilo {profile.name} · {host}:{args.port}")
    print("Nome utente proprietario:",config.get("username","admin"),"· Accesso ospite:",not profile.private or args.allow_guests)
    if args.lan:
        try:
            addresses=sorted({x[4][0] for x in socket.getaddrinfo(socket.gethostname(),None,socket.AF_INET) if not x[4][0].startswith("127.")})
            for ip in addresses:print(f"Rete locale: http://{ip}:{args.port}")
        except OSError:pass
        print("Solo LAN fidata: HTTP non cifrato. Non aprire la porta sul router.")
    if secure:print("HTTPS: usa il dominio esatto del tunnel/proxy; nessuna porta pubblica diretta.")
    from waitress import serve
    serve(create_app(DB(root/"studio.sqlite3"),config,secure=secure,allowed_hosts=hosts or None,profile=profile,allow_guests=not profile.private or args.allow_guests,allow_registration=not profile.private or args.allow_registration,auth_file=file),host=host,port=args.port,threads=profile.threads,connection_limit=profile.connections,channel_timeout=90,max_request_body_size=MAX_BODY,expose_tracebacks=False)
if __name__=="__main__":main()
