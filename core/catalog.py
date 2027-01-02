"""SQLite repository, common settings, Scryfall client and list imports."""
from __future__ import annotations
import gzip,io,itertools,json,os,re,sqlite3,time,threading,urllib.request,urllib.parse,urllib.error
from pathlib import Path
from core.collection_data import norm, FORMAT_KEYS
from practice.tokens import related_token_parts
from shared.card_display import market_metadata, minimum_print_prices, apply_minimum_prices, PRICE_KEYS, PRICE_SCOPE, PRICE_MAX_AGE, PRICE_RETRY, needs_price_refresh
from shared.card_preview import preview_metadata

APP = "MTG Deck Studio"
from core.runtime import data_dir
ROOT = data_dir()
API = "https://api.scryfall.com"
ZONES = ("Mazzo", "Sideboard", "Comandante", "Companion", "Maybeboard")
ZONE_LABELS = {"Mazzo":"Main","Sideboard":"Sideboard","Comandante":"Commander","Companion":"Companion","Maybeboard":"Maybeboard"}
FORMATS = ("Commander", "Modern", "Standard", "Pioneer", "Pauper", "Legacy", "Vintage", "Brawl", "Casual")
def compact(c):
    faces = c.get("card_faces") or []
    return dict(id=c.get("oracle_id") or c["id"], name=c["name"],
                type=c.get("type_line", ""), layout=c.get("layout",""), face_types=[f.get("type_line","") for f in faces], face_oracles=[f.get("oracle_text","") for f in faces], art_crop=(c.get("image_uris") or (faces[0].get("image_uris") if faces else {}) or {}).get("art_crop",""), loyalty=c.get("loyalty",faces[0].get("loyalty") if faces else None), card_colors="".join(c.get("colors") if c.get("colors") is not None else (faces[0].get("colors",c.get("color_identity",[])) if faces else c.get("color_identity",[]))), mana=(" // ".join(f.get("mana_cost") or "" for f in faces) if c.get("layout") in ("modal_dfc","transform") and len(faces)>1 else c.get("mana_cost") or " // ".join(f.get("mana_cost") or "" for f in faces)),
                produced_mana=c.get("produced_mana"), cmc=c.get("cmc",0), colors="".join(c.get("colors",[]) if "Token" in c.get("type_line","") else c.get("color_identity",[])),
                oracle=c.get("oracle_text") or "\n\n".join(f.get("oracle_text","") for f in faces),
                rarity=c.get("rarity",""), artist=c.get("artist") or " / ".join(dict.fromkeys(f.get("artist","") for f in faces if f.get("artist"))), released_at=c.get("released_at",""), lang=c.get("lang",""), flavor_text=c.get("flavor_text") or "\n".join(f.get("flavor_text","") for f in faces if f.get("flavor_text")), set=c.get("set","").upper(),
                url=c.get("scryfall_uri",""), legalities=c.get("legalities",{}),
                aliases=[f.get("name","") for f in faces]+[c.get("printed_name","")], printing_id=c.get("id",""), collector=c.get("collector_number",""), set_name=c.get("set_name",""), edhrec_rank=c.get("edhrec_rank"), keywords=c.get("keywords",[]), pt=(str(c["power"])+"/"+str(c["toughness"])) if "power" in c and "toughness" in c else "", token_parts=related_token_parts(c), **preview_metadata(c), **market_metadata(c))

class ManagedConnection(sqlite3.Connection):
    """Keep SQLite transaction semantics, then release the file handle promptly."""
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


class DB:
    def __init__(self, path, audit_desktop=False):
        self.path=path
        self.audit_desktop=False
        path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
            CREATE TABLE IF NOT EXISTS decks(id INTEGER PRIMARY KEY, name TEXT NOT NULL, format TEXT NOT NULL, updated TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS deck_bracket_declarations(deck_id INTEGER PRIMARY KEY REFERENCES decks(id) ON DELETE CASCADE,value INTEGER NOT NULL CHECK(value BETWEEN 1 AND 5),fingerprint TEXT NOT NULL,actor TEXT NOT NULL,updated TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
            CREATE TABLE IF NOT EXISTS cards(id TEXT PRIMARY KEY, name TEXT NOT NULL, key TEXT NOT NULL, type TEXT, oracle TEXT, colors TEXT, cmc REAL, rarity TEXT, data TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS card_key ON cards(key);
            CREATE TABLE IF NOT EXISTS aliases(key TEXT, card_id TEXT REFERENCES cards(id), PRIMARY KEY(key,card_id));
            CREATE TABLE IF NOT EXISTS entries(deck_id INTEGER REFERENCES decks(id) ON DELETE CASCADE, card_id TEXT REFERENCES cards(id), zone TEXT, qty INTEGER CHECK(qty>0), PRIMARY KEY(deck_id,card_id,zone));
            CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE IF NOT EXISTS deck_sections(id INTEGER PRIMARY KEY,deck_id INTEGER NOT NULL REFERENCES decks(id) ON DELETE CASCADE,name TEXT NOT NULL COLLATE NOCASE,UNIQUE(deck_id,name));
            CREATE TABLE IF NOT EXISTS card_printings(card_id TEXT PRIMARY KEY REFERENCES cards(id) ON DELETE CASCADE,data TEXT NOT NULL,updated REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS deck_art(deck_id INTEGER REFERENCES decks(id) ON DELETE CASCADE,card_id TEXT REFERENCES cards(id) ON DELETE CASCADE,data TEXT NOT NULL,PRIMARY KEY(deck_id,card_id));
            CREATE TABLE IF NOT EXISTS web_users(username TEXT PRIMARY KEY,salt TEXT NOT NULL,hash TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS web_device_sessions(token_hash TEXT PRIMARY KEY, username TEXT NOT NULL, expires REAL NOT NULL, credential_stamp TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS web_device_sessions_user ON web_device_sessions(username,expires);
            CREATE TABLE IF NOT EXISTS web_profiles(username TEXT PRIMARY KEY, first_name TEXT NOT NULL DEFAULT '', last_name TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', created TEXT);

            CREATE TABLE IF NOT EXISTS web_deck_owner(deck_id INTEGER PRIMARY KEY REFERENCES decks(id) ON DELETE CASCADE,scope TEXT NOT NULL,editor_key TEXT);
            CREATE TABLE IF NOT EXISTS web_deck_public(deck_id INTEGER PRIMARY KEY REFERENCES decks(id) ON DELETE CASCADE);
            CREATE TABLE IF NOT EXISTS web_deck_history(id INTEGER PRIMARY KEY,deck_id INTEGER NOT NULL REFERENCES decks(id) ON DELETE CASCADE,actor TEXT NOT NULL,action TEXT NOT NULL,description TEXT NOT NULL,created TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
            CREATE INDEX IF NOT EXISTS web_deck_history_deck ON web_deck_history(deck_id,id DESC);
            DROP TRIGGER IF EXISTS web_deck_history_limit;
            CREATE TRIGGER IF NOT EXISTS web_deck_history_limit_personal AFTER INSERT ON web_deck_history
            WHEN NOT EXISTS(SELECT 1 FROM web_deck_owner WHERE deck_id=NEW.deck_id AND scope='common') BEGIN
                DELETE FROM web_deck_history WHERE deck_id=NEW.deck_id AND id NOT IN (SELECT id FROM web_deck_history WHERE deck_id=NEW.deck_id ORDER BY id DESC LIMIT 20);
            END;
            CREATE TABLE IF NOT EXISTS web_collection(owner TEXT,lot_id TEXT,card_id TEXT REFERENCES cards(id),qty INTEGER CHECK(qty>0),details TEXT,PRIMARY KEY(owner,lot_id));
            CREATE INDEX IF NOT EXISTS web_collection_card ON web_collection(owner,card_id);
            CREATE TABLE IF NOT EXISTS practice_saves(id TEXT PRIMARY KEY,owner TEXT NOT NULL,name TEXT NOT NULL,created TEXT NOT NULL,updated TEXT NOT NULL,summary TEXT NOT NULL,snapshot TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS practice_saves_owner ON practice_saves(owner,updated);
            """)
            # A pre-4.11 quote concerns only one printing. Keep it as exact-print
            # metadata but exclude it from the new Oracle-wide catalog valuations.
            if not c.execute("SELECT 1 FROM meta WHERE key='price_minimum_migration'").fetchone():
                c.execute("""UPDATE cards SET data=json_set(data,
                    '$.printing_price_eur',json_extract(data,'$.price_eur'),
                    '$.printing_price_foil_eur',json_extract(data,'$.price_foil_eur'),
                    '$.printing_price_etched_eur',json_extract(data,'$.price_etched_eur'),
                    '$.price_eur',NULL,'$.price_foil_eur',NULL,'$.price_etched_eur',NULL,
                    '$.price_scope','legacy_print')
                    WHERE json_extract(data,'$.price_scope') IS NULL
                    AND coalesce(json_extract(data,'$.printing_id'),'')!=''
                    AND json_extract(data,'$.market_checked_at') IS NOT NULL""")
                c.execute("INSERT OR IGNORE INTO meta(key,value) VALUES('price_minimum_migration','1')")
        from core.card_tags import install
        install(self)
        self.audit_desktop=audit_desktop
    def connect(self):
        c=sqlite3.connect(self.path,timeout=60,factory=ManagedConnection)
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        if self.audit_desktop:
            # Connection-local triggers: existing SQLite tools and web connections
            # remain unaffected. The desktop has no individual login.
            c.executescript("""
            CREATE TEMP TRIGGER desktop_public_name AFTER UPDATE OF name,format ON main.decks
            WHEN (OLD.name<>NEW.name OR OLD.format<>NEW.format) AND EXISTS(SELECT 1 FROM web_deck_public WHERE deck_id=NEW.id)
            BEGIN INSERT INTO web_deck_history(deck_id,actor,action,description) VALUES(NEW.id,'Desktop (proprietario)','Nome / formato',OLD.name||' ('||OLD.format||') → '||NEW.name||' ('||NEW.format||')'); END;
            CREATE TEMP TRIGGER desktop_public_add AFTER INSERT ON main.entries
            WHEN EXISTS(SELECT 1 FROM web_deck_public WHERE deck_id=NEW.deck_id)
            BEGIN INSERT INTO web_deck_history(deck_id,actor,action,description) VALUES(NEW.deck_id,'Desktop (proprietario)','Quantità',(SELECT name FROM cards WHERE id=NEW.card_id)||' · '||NEW.zone||': 0 → '||NEW.qty); END;
            CREATE TEMP TRIGGER desktop_public_qty AFTER UPDATE OF qty ON main.entries
            WHEN OLD.qty<>NEW.qty AND EXISTS(SELECT 1 FROM web_deck_public WHERE deck_id=NEW.deck_id)
            BEGIN INSERT INTO web_deck_history(deck_id,actor,action,description) VALUES(NEW.deck_id,'Desktop (proprietario)','Quantità',(SELECT name FROM cards WHERE id=NEW.card_id)||' · '||NEW.zone||': '||OLD.qty||' → '||NEW.qty); END;
            CREATE TEMP TRIGGER desktop_public_remove AFTER DELETE ON main.entries
            WHEN EXISTS(SELECT 1 FROM web_deck_public WHERE deck_id=OLD.deck_id) AND EXISTS(SELECT 1 FROM decks WHERE id=OLD.deck_id)
            BEGIN INSERT INTO web_deck_history(deck_id,actor,action,description) VALUES(OLD.deck_id,'Desktop (proprietario)','Quantità',(SELECT name FROM cards WHERE id=OLD.card_id)||' · '||OLD.zone||': '||OLD.qty||' → 0'); END;
            """)
        return c
    def rows(self,sql,args=()):
        with self.connect() as c:return c.execute(sql,args).fetchall()
    def write(self,sql,args=()):
        with self.connect() as c:return c.execute(sql,args).lastrowid
    def upsert(self,cards, progress=None):
        with self.connect() as c:
            for i, card in enumerate(cards):
                if card.get("price_scope")!=PRICE_SCOPE and "printing_price_eur" in card:
                    previous=c.execute("SELECT data FROM cards WHERE id=?",(card["id"],)).fetchone()
                    if previous:
                        old=json.loads(previous["data"])
                        if old.get("price_scope")==PRICE_SCOPE:
                            card.update({k:old.get(k) for k in (*PRICE_KEYS,"price_scope","market_checked_at")})
                previous=c.execute("SELECT data FROM cards WHERE id=?",(card["id"],)).fetchone()
                if previous:
                    old=json.loads(previous["data"])
                    for key in ("tag_added","tag_removed"):
                        if key in old:card[key]=old[key]
                data=json.dumps(card,ensure_ascii=False)
                c.execute("""INSERT INTO cards VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,key=excluded.key,type=excluded.type,oracle=excluded.oracle,colors=excluded.colors,cmc=excluded.cmc,rarity=excluded.rarity,data=excluded.data""",
                    (card["id"],card["name"],norm(card["name"]),card["type"],card["oracle"],card["colors"],card["cmc"],card["rarity"],data))
                c.executemany("INSERT OR IGNORE INTO aliases VALUES(?,?)",[(norm(a),card["id"]) for a in [card["name"]]+card["aliases"] if a])
                if progress and i%5000==0:progress(f"Indicizzazione: {i:,} carte")
    def find(self,name):
        rows=self.rows("SELECT data FROM cards WHERE key=?",(norm(name),))
        if not rows:rows=self.rows("SELECT c.data FROM aliases a JOIN cards c ON c.id=a.card_id WHERE a.key=?",(norm(name),))
        return json.loads(rows[0]["data"]) if len(rows)==1 else None
    def catalog_count(self):return self.rows("SELECT COUNT(*) AS n FROM cards")[0]["n"]
    def offline(self,q,offset=0,collection_only=False,predicate=None,legal_format=None,color_identity=None,collection_scope=None,advanced=False,order="name",direction="asc",limit=100):
        # A deliberately limited local syntax; full syntax is delegated to Scryfall.
        tokens=[] if advanced else re.findall(r'(?:[^\s"]|"[^"]*")+',q)
        if advanced:
            from core.local_query import compile_query
            match=compile_query(q,allow_commander=True);original=predicate
            predicate=lambda card:match(card) and (not original or original(card))
        sorts={"name":"name COLLATE NOCASE","edhrec":"CAST(json_extract(data,'$.edhrec_rank') AS REAL)","cmc":"cmc","eur":"CAST(json_extract(data,'$.price_eur') AS REAL)","released":"json_extract(data,'$.released_at')"}
        if order not in sorts or direction not in ("asc","desc"):raise ValueError("Ordinamento non valido.")
        sort=sorts[order]; ordering=f"{sort} IS NULL, {sort} {direction.upper()}, name COLLATE NOCASE, id"
        clauses=[]; args=[]; tag_checks=[]
        for t in tokens:
            neg=t.startswith("-")
            if neg:t=t[1:]
            m=re.fullmatch(r'(cmc|mv)(:|<=|>=|=|<|>)(\d+(?:\.\d+)?)',t,re.I)
            if m:
                clause=f"cmc {m[2].replace(':','=')} ?"; val=[float(m[3])]
            else:
                field,sep,value=t.partition(":")
                if sep:
                    value=value.strip('"')
                    column={"t":"type","type":"type","o":"oracle","oracle":"oracle","r":"rarity","rarity":"rarity","name":"key"}.get(field.lower())
                    if field.lower() in ("tag","label","etichetta"):
                        tag_checks.append((value.casefold(),neg));continue
                    if field.lower() in ("id","ci","identity"):
                        colors=value.upper()
                        if not colors or any(c not in "WUBRGC" for c in colors) or ("C" in colors and len(colors)>1):raise ValueError("Identità colore non valida.")
                        forbidden=[c for c in "WUBRG" if c not in colors]
                        clause=" AND ".join("instr(colors,?)=0" for _ in forbidden) or "1"; val=forbidden
                    elif field.lower() in ("f","format","legal"):
                        if value.lower() not in set(FORMAT_KEYS.values()):raise ValueError("Formato locale non supportato.")
                        clause="json_extract(data,?) IN ('legal','restricted')";val=["$.legalities."+value.lower()]
                    elif field.lower()=="is" and value.lower()=="commander":
                        clause="(instr(type,'Legendary')>0 AND (instr(type,'Creature')>0 OR instr(type,'Background')>0)) OR instr(lower(oracle),'can be your commander')>0";val=[]
                    elif column:
                        clause=f"instr(lower({column}),?)>0"; val=[norm(value) if column=="key" else value.lower()]
                    else:raise ValueError(f"Operatore locale non supportato: {field}. Usa la ricerca online.")
                else:
                    if t.upper() in ("OR","AND") or any(x in t for x in "()"):raise ValueError("Sintassi avanzata: usa la ricerca online.")
                    clause="instr(key,?)>0"; val=[norm(t.strip('"'))]
            clauses.append(("NOT (" if neg else "(")+clause+")"); args+=val
        if collection_only:clauses.append("EXISTS (SELECT 1 FROM collection_lots l WHERE l.card_id=cards.id)")
        if collection_scope is not None:
            clauses.append("EXISTS (SELECT 1 FROM web_collection l WHERE l.card_id=cards.id AND l.owner=?)");args.append(collection_scope)
        if legal_format:
            clauses.append("json_extract(data,?) IN ('legal','restricted')");args.append("$.legalities."+legal_format)
        if color_identity is not None:
            for c in "WUBRG":
                if c not in color_identity:clauses.append("instr(colors,?)=0");args.append(c)
        where=" AND ".join(clauses) or "1"
        if tag_checks:
            from core.card_tags import effective
            base=predicate
            def predicate(card):
                labels={t.casefold() for t in effective(card)}
                return (not base or base(card)) and all((tag in labels)!=neg for tag,neg in tag_checks)
        if predicate:
            # Stop after the requested page instead of decoding every matching card.
            cards=[];skipped=0
            with self.connect() as conn:
                for r in conn.execute(f"SELECT data FROM cards WHERE {where} ORDER BY {ordering}",args):
                    card=json.loads(r["data"])
                    if not predicate(card):continue
                    if skipped<offset:skipped+=1;continue
                    cards.append(card)
                    if len(cards)>limit:break
            return cards[:limit],offset+limit if len(cards)>limit else None
        rows=self.rows(f"SELECT data FROM cards WHERE {where} ORDER BY {ordering} LIMIT ? OFFSET ?",(*args,limit+1,offset))
        return [json.loads(r["data"]) for r in rows[:limit]],offset+limit if len(rows)>limit else None
    def add_many(self,deck,entries):
        with self.connect() as c:
            c.executemany("""INSERT INTO entries VALUES(?,?,?,?) ON CONFLICT(deck_id,card_id,zone) DO UPDATE SET qty=qty+excluded.qty""",[(deck,card,zone,qty) for card,zone,qty in entries])
            c.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(deck,))
    def deck_entries(self,deck):
        from services.card_printings import apply_printing
        return [(apply_printing(json.loads(r["data"]),json.loads(r["art"])) if r["art"] else json.loads(r["data"]),r["zone"],r["qty"]) for r in self.rows("SELECT c.data,e.zone,e.qty,a.data art FROM entries e JOIN cards c ON c.id=e.card_id LEFT JOIN deck_art a ON a.deck_id=e.deck_id AND a.card_id=e.card_id WHERE e.deck_id=? ORDER BY CASE e.zone WHEN 'Comandante' THEN 0 WHEN 'Mazzo' THEN 1 ELSE 2 END,c.name",(deck,))]
    def move(self,deck,card,source,target,qty):
        if source==target:return
        with self.connect() as c:
            c.execute("DELETE FROM entries WHERE deck_id=? AND card_id=? AND zone=?",(deck,card,source))
            c.execute("INSERT INTO entries VALUES(?,?,?,?) ON CONFLICT(deck_id,card_id,zone) DO UPDATE SET qty=qty+excluded.qty",(deck,card,target,qty))

class Scryfall:
    def __init__(self,interval=.12,cache_limit=0):self.lock=threading.Lock();self.last=0;self.price_cache={};self.price_db=None;self.interval=interval;self.cache_limit=cache_limit;self.blocked_until=0;self.price_guard=threading.RLock()
    def request(self,url,body=None):
        headers={"User-Agent":"MTGDeckStudio/1.0 (desktop deck manager)","Accept":"application/json;q=0.9,*/*;q=0.8"}
        if body is not None:headers["Content-Type"]="application/json"
        req=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        if urllib.parse.urlsplit(url).hostname=="api.scryfall.com":
            with self.lock:
                if time.monotonic()<self.blocked_until:raise RuntimeError("Scryfall: richieste sospese dopo limite API. Riprova più tardi.")
                time.sleep(max(0,self.interval-(time.monotonic()-self.last)))
                self.last=time.monotonic()
                return self._get(req)
        return self._get(req)
    def _get(self,req):
        try:
            with urllib.request.urlopen(req,timeout=90) as r:return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code==404:return {"data":[]}
            if e.code==429:
                try:delay=max(60,int(e.headers.get("Retry-After","60")))
                except (TypeError,ValueError,AttributeError):delay=60
                self.blocked_until=time.monotonic()+delay
            raise RuntimeError(f"Scryfall: errore HTTP {e.code}. Riprova più tardi.") from e
        except urllib.error.URLError as e:raise RuntimeError(f"Connessione a Scryfall non riuscita: {e.reason}") from e
    def fetch_minimum_prices(self, ids, refresh=False):
        with self.price_guard:return self._fetch_minimum_prices(ids,refresh)
    def _fetch_minimum_prices(self, ids, refresh=False):
        ids=list(dict.fromkeys(ids))
        now=time.time();failed=set()
        # A normal search can reuse verified quotes persisted by previous sessions.
        # Explicit refreshes and visible stale-card refreshes bypass this cache.
        if not refresh and self.price_db and ids:
            for start in range(0,len(ids),300):
                batch=ids[start:start+300]
                rows=self.price_db.rows("SELECT data FROM cards WHERE id IN ("+",".join("?" for _ in batch)+")",batch)
                for row in rows:
                    card=json.loads(row["data"]);oid=card["id"];checked=card.get("market_checked_at") or 0
                    if card.get("price_scope")==PRICE_SCOPE and not needs_price_refresh(card,now) and checked>self.price_cache.get(oid,(0,{}))[0]:
                        self.price_cache[oid]=(checked,{k:card.get(k) for k in PRICE_KEYS})
        missing=[oid for oid in ids if refresh or oid not in self.price_cache or now-self.price_cache[oid][0]>(PRICE_MAX_AGE if self.price_cache[oid][1].get("price_eur") else PRICE_RETRY)]
        for i in range(0,len(missing),20):
            batch=missing[i:i+20]
            query="game:paper ("+" or ".join("oracleid:"+oid for oid in batch)+")"
            url=API+"/cards/search?"+urllib.parse.urlencode({"q":query,"unique":"prints","include_extras":"true","include_variations":"true"})
            minima={}
            try:
                while url:
                    page=self.request(url)
                    minimum_print_prices(page.get("data",[]),minima)
                    if page.get("has_more") and not page.get("next_page"):raise RuntimeError("Pagina ristampe mancante")
                    url=page.get("next_page") if page.get("has_more") else None
                for oid in batch:
                    if now>=self.price_cache.get(oid,(0,{}))[0]:self.price_cache[oid]=(now,minima.get(oid,{}))
            except RuntimeError:
                # A failed/incomplete scan is not a verified minimum. Keep cached
                # minima if available; otherwise expose an unknown catalog price.
                failed.update(batch)
        result={oid:self.price_cache[oid] for oid in ids if oid in self.price_cache}
        if self.cache_limit and len(self.price_cache)>self.cache_limit:
            # Keep recent entries; persistent SQLite remains the source of truth.
            for oid in sorted(self.price_cache,key=lambda k:self.price_cache[k][0])[:len(self.price_cache)-self.cache_limit]:self.price_cache.pop(oid,None)
        return result,failed
    def _priced_cards(self, raw, refresh=False):
        cards=[compact(c) for c in raw]
        ids=list(dict.fromkeys(c["oracle_id"] for c in raw if c.get("oracle_id")))
        prices,failed=self.fetch_minimum_prices(ids,refresh)
        for card in cards:
            cached=prices.get(card["id"])
            if cached:
                apply_minimum_prices(card,cached[1]);card["market_checked_at"]=int(cached[0])
            elif card["id"] in ids:
                for key in PRICE_KEYS:
                    card["printing_"+key]=card.get(key);card[key]=None
            if card["id"] in failed:card["price_refresh_failed"]=True;card["price_attempted_at"]=int(time.time())
        return cards
    def search(self,q,next_url=None):
        result=self.request(next_url or API+"/cards/search?"+urllib.parse.urlencode({"q":q,"unique":"cards","order":"name"}))
        return self._priced_cards(result.get("data",[])),result.get("next_page") if result.get("has_more") else None
    def resolve(self,names):
        # Collection endpoint: max 75 identifiers per request.
        found=[]
        for i in range(0,len(names),75):
            result=self.request(API+"/cards/collection",{"identifiers":[{"name":n} for n in names[i:i+75]]})
            found.extend(self._priced_cards(result.get("data",[])))
        return found
    def resolve_identifiers(self,identifiers):
        found=[]
        for i in range(0,len(identifiers),75):
            result=self.request(API+"/cards/collection",{"identifiers":identifiers[i:i+75]})
            found.extend(self._priced_cards(result.get("data",[]),refresh=True))
        return found
    def _bulk_print_rows(self,url):
        """Read gzip or plain bulk files, accepting JSONL and legacy JSON arrays."""
        req=urllib.request.Request(url,headers={"User-Agent":"MTGDeckStudio/4.44 (desktop deck manager)","Accept":"application/jsonl, application/x-ndjson, application/json, */*;q=0.8"})
        with urllib.request.urlopen(req,timeout=90) as response:
            with io.BufferedReader(response) as binary:
                # Detect gzip from bytes, not filename: CDN/header formats can vary.
                if binary.peek(2)[:2]==b"\x1f\x8b":
                    with gzip.GzipFile(fileobj=binary,mode="rb") as decoded:
                        with io.TextIOWrapper(decoded,encoding="utf-8-sig") as source:
                            yield from iter_bulk_rows(source)
                else:
                    with io.TextIOWrapper(binary,encoding="utf-8-sig") as source:
                        yield from iter_bulk_rows(source)
    @staticmethod
    def _bulk_uri(item):
        url=item.get("jsonl_download_uri") or item.get("download_uri")
        if not isinstance(url,str) or not url:raise RuntimeError("Scryfall: download bulk non disponibile per "+str(item.get("type","catalogo")))
        return url
    def bulk_into(self,db,progress,batch_size=250):
        """Stream both bulk datasets, keeping only minima and a small write batch."""
        progress("Lettura del catalogo Scryfall…")
        meta=self.request(API+"/bulk-data")
        item=next(x for x in meta["data"] if x["type"]=="oracle_cards")
        prints=next(x for x in meta["data"] if x["type"]=="default_cards")
        progress("Confronto prezzi ristampe in streaming…")
        minima=minimum_print_prices(self._bulk_print_rows(self._bulk_uri(prints)))
        progress("Indicizzazione a blocchi del catalogo Oracle…")
        batch=[];count=0
        for raw in self._bulk_print_rows(self._bulk_uri(item)):
            batch.append(apply_minimum_prices(compact(raw),minima.get(raw.get("oracle_id"),{})))
            if len(batch)>=batch_size:
                db.upsert(batch);count+=len(batch);batch.clear()
                progress(f"Carte elaborate: {count:,}")
        if batch:db.upsert(batch);count+=len(batch)
        if not count:raise RuntimeError("Catalogo Oracle vuoto.")
        return count,item["updated_at"]
    def bulk(self,progress):
        progress("Lettura del catalogo Scryfall…")
        meta=self.request(API+"/bulk-data")
        item=next(x for x in meta["data"] if x["type"]=="oracle_cards")
        prints=next(x for x in meta["data"] if x["type"]=="default_cards")
        progress("Download e confronto dei prezzi di tutte le ristampe…")
        minima=minimum_print_prices(self._bulk_print_rows(self._bulk_uri(prints)))
        now=time.time();self.price_cache.update({oid:(now,values) for oid,values in minima.items()})
        progress("Download del catalogo completo (può richiedere alcuni minuti)…")
        raw=self._bulk_print_rows(self._bulk_uri(item))
        cards=[apply_minimum_prices(compact(c),minima.get(c.get("oracle_id"),{})) for c in raw]
        if not cards:raise RuntimeError("Catalogo Oracle vuoto.")
        return cards,item["updated_at"]

def iter_bulk_rows(source):
    """Sniff the first non-space character without materializing a long JSON line."""
    first=source.read(1)
    while first and first.isspace():first=source.read(1)
    if first=="[":yield from iter_json_rows(source,initial=first);return
    if first!="{":raise ValueError("Catalogo bulk: formato JSON/JSONL non valido.")
    for line in itertools.chain([first+source.readline()],source):
        if not line.strip():continue
        row=json.loads(line)
        if not isinstance(row,dict):raise ValueError("Catalogo JSONL: carta non valida.")
        yield row

def iter_json_rows(source, chunk_size=65536,initial=""):
    """Stream a large top-level JSON array; retain only a partial card in memory."""
    decoder=json.JSONDecoder();buffer=initial;pos=0;eof=False
    def fill():
        nonlocal buffer,pos,eof
        more=source.read(chunk_size)
        buffer=buffer[pos:]+more;pos=0;eof=not more
    def peek():
        nonlocal pos
        while True:
            while pos<len(buffer) and buffer[pos].isspace():pos+=1
            if pos<len(buffer):return buffer[pos]
            if eof:return ""
            fill()
    if peek()!="[":raise ValueError("Catalogo ristampe: array JSON non valido.")
    pos+=1
    if peek()=="]":
        pos+=1
        if peek():raise ValueError("Catalogo bulk: dati dopo array JSON.")
        return
    while True:
        peek()
        while True:
            try:row,end=decoder.raw_decode(buffer,pos);pos=end;break
            except json.JSONDecodeError:
                if eof:raise
                fill()
        if not isinstance(row,dict):raise ValueError("Catalogo ristampe: carta non valida.")
        yield row
        sep=peek();pos+=1
        if sep=="]":
            if peek():raise ValueError("Catalogo bulk: dati dopo array JSON.")
            return
        if sep!=",":raise ValueError("Catalogo ristampe: array JSON incompleto.")
        if peek()=="]":raise ValueError("Catalogo ristampe: virgola finale non valida.")

def parse_list(text, custom_zones=()):
    """Supports plain lists, Arena, Forge and common section headings."""
    rows=[]; invalid=[]; zone="Mazzo"
    headings={"deck":"Mazzo","main":"Mazzo","mainboard":"Mazzo","mazzo":"Mazzo","commander":"Comandante","commanders":"Comandante","comandante":"Comandante","sideboard":"Sideboard","maybeboard":"Maybeboard","considering":"Maybeboard","companion":"Companion"}
    custom={z.casefold():z for z in custom_zones}
    for raw in text.splitlines():
        s=raw.strip().lstrip("\ufeff")
        if not s:continue
        h=s.strip("[]:#/ ").lower()
        if h in headings:zone=headings[h];continue
        if s.startswith("[") and s.endswith("]") and h in custom:zone=custom[h];continue
        if s.startswith(("#","//",";")):continue
        z=zone
        if s.upper().startswith("SB:"):z="Sideboard";s=s[3:].strip()
        m=re.match(r"^(\d+)\s*[xX]?\s+(.+)$",s)
        qty=int(m[1]) if m else 1
        name=m[2] if m else s
        name=name.split("|")[0].strip()
        name=re.sub(r"\s+\([A-Za-z0-9]{2,8}\)\s+\S+(?:\s+\*F\*)?$","",name).strip()
        name=re.sub(r"\s+\[([A-Za-z0-9]{2,8})\]\s*$","",name).strip()
        if not name or qty<1 or qty>9999:invalid.append(raw);continue
        rows.append((qty,name,z))
    return rows,invalid

def make_import(db,api,text,online,online_only=False,custom_zones=(),existing=()):
    rows,invalid=parse_list(text,custom_zones)
    known={norm(c["name"]):c for c,_,_ in existing}
    if online_only:
        # Guest imports never resolve missing names against the personal cache.
        fetched=api.resolve(list(dict.fromkeys(name for _,name,_ in rows if norm(name) not in known))) if any(norm(name) not in known for _,name,_ in rows) else []
        db.upsert(fetched)
        by_name=dict(known)
        for c in fetched:
            for n in [c["name"],*c.get("aliases",[])]:
                if n:by_name[norm(n)]=c
        return ([(by_name[norm(n)]["id"],z,q,by_name[norm(n)]["name"]) for q,n,z in rows if norm(n) in by_name],
                [*invalid,*[f"{q} {n} [{z}]" for q,n,z in rows if norm(n) not in by_name]],None)
    missing=list(dict.fromkeys(name for _,name,_ in rows if norm(name) not in known and not db.find(name)))
    error=None
    if missing and online:
        try:db.upsert(api.resolve(missing))
        except Exception as e:error=str(e)
    resolved=[]; unresolved=list(invalid)
    for qty,name,zone in rows:
        card=known.get(norm(name)) or db.find(name)
        if card:resolved.append((card["id"],zone,qty,card["name"]))
        else:unresolved.append(f"{qty} {name} [{zone}]")
    return resolved,unresolved,error

