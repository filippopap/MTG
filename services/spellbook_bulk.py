"""Atomic, indexed local Commander Spellbook snapshot; no per-deck HTTP requests."""
import gzip, io, json, sqlite3, threading, time, urllib.request, uuid
from contextlib import closing
from collections import defaultdict
from core.collection_data import norm

URL="https://json.commanderspellbook.com/variants.json.gz"
def key(name):return norm(str(name).replace("’","'"))

def variants(source):
    """Stream array or object containing a variants/results array."""
    decoder=json.JSONDecoder();buf="";pos=0;eof=False
    def fill():
        nonlocal buf,pos,eof
        more=source.read(65536);buf=buf[pos:]+more;pos=0;eof=not more
    def peek():
        nonlocal pos
        while True:
            while pos<len(buf) and buf[pos].isspace():pos+=1
            if pos<len(buf):return buf[pos]
            if eof:return ""
            fill()
    def eat(s):
        nonlocal pos
        if peek()!=s:raise ValueError("Formato catalogo Spellbook non valido.")
        pos+=1
    def value():
        nonlocal pos
        peek()
        while True:
            try:v,end=decoder.raw_decode(buf,pos);pos=end;return v
            except json.JSONDecodeError:
                if eof:raise
                fill()
    def array():
        eat("[")
        if peek()!="]":
            while True:
                row=value()
                if not isinstance(row,dict):raise ValueError("Variante non valida.")
                yield row
                if peek()=="]":break
                eat(",")
        eat("]")
    if peek()=="[":
        yield from array()
    else:
        eat("{");found=False
        while peek()!="}":
            name=value();eat(":")
            if name in ("variants","results","data") and peek()=="[":
                found=True;yield from array()
            else:value()
            if peek()=="}":break
            eat(",")
        eat("}")
        if not found:raise ValueError("Array varianti non trovato.")
    if peek():raise ValueError("Dati inattesi dopo catalogo Spellbook.")

class BulkCatalog:
    def __init__(self,path):
        self.path=path;self.guard=threading.Lock();self.job={"running":False,"processed":0,"error":None}
        self._snapshot=None;self._checked=0
    def connect(self):
        con=sqlite3.connect(self.path,timeout=60)
        return con
    def snapshot(self):
        # Avoid repeated filesystem/SQLite queries in dashboard loops.
        now=time.monotonic()
        if now-self._checked<2:return self._snapshot
        self._checked=now
        try:
            if not self.path.is_file():self._snapshot=None;return None
            with closing(self.connect()) as con, con:
                row=con.execute("SELECT revision,updated,count FROM snapshot").fetchone()
            self._snapshot={**dict(zip(("revision","updated","count"),row)),"needs_refresh":not row[0].startswith("v2-")} if row else None
        except sqlite3.Error:self._snapshot=None
        return self._snapshot
    def status(self):
        return {**self.job,"catalog":self.snapshot()}
    def start(self):
        with self.guard:
            if not self.job["running"]:
                self.job={"running":True,"processed":0,"error":None}
                threading.Thread(target=self._download,daemon=True,name="mtg-spellbook-bulk").start()
        return self.status()
    def _download(self):
        try:
            req=urllib.request.Request(URL,headers={"User-Agent":"MTGDeckStudio/4.44","Accept":"application/gzip, application/json"})
            with urllib.request.urlopen(req,timeout=120) as res, io.BufferedReader(res) as binary:
                if binary.peek(2)[:2]==b"\x1f\x8b":
                    with gzip.GzipFile(fileobj=binary) as gz,io.TextIOWrapper(gz,encoding="utf-8-sig") as src:self.import_rows(variants(src))
                else:
                    with io.TextIOWrapper(binary,encoding="utf-8-sig") as src:self.import_rows(variants(src))
        except Exception as exc:self.job["error"]=str(exc)
        finally:self.job["running"]=False
    def import_rows(self,rows):
        from services.deck_power import parse_combos
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(self.connect()) as con, con:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript("""CREATE TABLE IF NOT EXISTS snapshot(revision TEXT,updated REAL,count INTEGER);
            CREATE TABLE IF NOT EXISTS variants(id TEXT PRIMARY KEY,data TEXT,pieces INTEGER,identity TEXT);
            CREATE TABLE IF NOT EXISTS uses(name TEXT,variant TEXT,quantity INTEGER,PRIMARY KEY(name,variant));
            CREATE INDEX IF NOT EXISTS uses_variant ON uses(variant);""")
            con.execute("BEGIN IMMEDIATE")
            con.execute("DELETE FROM uses");con.execute("DELETE FROM variants");con.execute("DELETE FROM snapshot")
            count=0;total=0
            for raw in rows:
                total+=1
                if raw.get("status") not in (None,"OK","E"):continue
                parsed=parse_combos({"included":[raw]})
                if not parsed:continue
                v=parsed[0]
                if not v["id"]:raise ValueError("Variante senza identificativo.")
                # Template variants are persisted, but cannot be proven from concrete names.
                quantities=defaultdict(int)
                for u in v["uses"]:quantities["oracle:"+u["oracle_id"] if u.get("oracle_id") else key(u["name"])]+=max(1,int(u["quantity"]))
                identity=raw.get("identity") or ""
                if isinstance(identity,list):identity="".join(identity)
                con.execute("INSERT OR REPLACE INTO variants VALUES(?,?,?,?)",(v["id"],json.dumps(v,ensure_ascii=False),sum(quantities.values()),str(identity)))
                con.execute("DELETE FROM uses WHERE variant=?",(v["id"],))
                con.executemany("INSERT INTO uses VALUES(?,?,?)",[(n,v["id"],q) for n,q in quantities.items()])
                count+=1
                if total%1000==0:self.job["processed"]=total
            if not count:raise ValueError("Catalogo Spellbook vuoto o incompatibile.")
            count=con.execute("SELECT count(*) FROM variants").fetchone()[0]
            revision="v2-"+uuid.uuid4().hex;updated=time.time()
            con.execute("INSERT INTO snapshot VALUES(?,?,?)",(revision,updated,count))
        try:
            with closing(self.connect()) as con, con:con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        except sqlite3.Error:pass
        self.job["processed"]=total;self._checked=0
        return self.snapshot()
    def analyze(self,entries):
        from services.combo_model import assess_combos
        counts=defaultdict(int);colors=set()
        for c,z,q in entries:
            if z not in ("Mazzo","Comandante"):continue
            if z=="Comandante":colors.update(c.get("colors",""))
            counts["oracle:"+c["id"]]+=q
            for n in {key(x) for x in [c["name"],*c["name"].split(" // "),*(c.get("aliases") or [])] if x}:counts[n]+=q
        with closing(self.connect()) as con, con:
            con.execute("BEGIN")
            row=con.execute("SELECT revision,updated,count FROM snapshot").fetchone()
            if not row:raise ValueError("Catalogo locale non disponibile.")
            con.execute("CREATE TEMP TABLE deck_names(name TEXT PRIMARY KEY,qty INTEGER)")
            con.executemany("INSERT INTO deck_names VALUES(?,?)",counts.items())
            candidates=con.execute("""SELECT v.data,v.identity FROM (SELECT u.variant,SUM(min(u.quantity,d.qty)) matched
                FROM deck_names d CROSS JOIN uses u ON u.name=d.name GROUP BY u.variant) m
                JOIN variants v ON v.id=m.variant WHERE v.pieces-m.matched<=2""")
            matches=[]
            # Validate quantities, commanders and templates with the same shared matcher.
            for data,identity in candidates:
                if identity and set(identity)<=set("WUBRGC") and set(identity)-set("C")-colors:continue
                matches.append(json.loads(data))
            complete,near,_=assess_combos(entries,{"combos":matches})
            by_id={v["id"]:v for v in matches}
            complete=[by_id[v["id"]] for v in complete];near=[by_id[v["id"]] for v in near]
        return {"status":"ok","combos":complete,"near_combos":near,"signals":{},"source":"SQLite · Commander Spellbook","catalog_revision":row[0],"legality_legacy":not row[0].startswith("v2-"),"catalog_updated":row[1],"bracket_note":("Aggiorna il catalogo Spellbook per recuperare legalità e bracket delle varianti. " if not row[0].startswith("v2-") else "")+"Analisi locale di varianti con carte concrete; template generici e segnali avanzati API esclusi."}
