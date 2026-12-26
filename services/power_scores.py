"""Independent deck metrics and adapters for real external power ratings."""
from collections import Counter
import hashlib,json,math,os,re,time,urllib.parse,urllib.request
from core.collection_data import norm
from services.deck_power import deck_payload,land_back

SALT="https://www.commandersalt.com/"
EDH_POWER="https://edhpowerlevel.com/"
SCRYCHECK="https://scrycheck.com/"
PROVIDERS={"salt":"Commander Salt","edhpower":"EDH Power Level","scrycheck":"ScryCheck"}
def fingerprint(entries):
    return hashlib.sha256(json.dumps(deck_payload(entries),sort_keys=True).encode()).hexdigest()
def list_text(entries):
    p=deck_payload(entries)
    return "\n".join(["// Commander",*[f'{i["quantity"]} {i["card"]}' for i in p["commanders"]],"","// Main",*[f'{i["quantity"]} {i["card"]}' for i in p["main"]]])
def edhpower_url(entries):
    return EDH_POWER+"?"+urllib.parse.urlencode({"d":list_text(entries).replace("\n","~")+"~Z~"})
def hypergeom(n,k,d,low,high):
    if n<d or k<0 or k>n:return None
    return sum(math.comb(k,i)*math.comb(n-k,d-i) for i in range(low,high+1) if 0<=i<=k and 0<=d-i<=n-k)/math.comb(n,d)
def consistency(entries):
    """Opening-hand/early-game readiness; not a claim about winning."""
    n=lands=ramp=plays=0
    for c,z,q in entries:
        if z!="Mazzo":continue
        n+=q;head=c.get("type","").split(" // ")[0].split(" — ")[0];oracle=(c.get("oracle") or "").lower();mv=float(c.get("cmc") or 0)
        if "Land" in head or land_back(c):lands+=q
        if "Land" in head:continue
        if mv<=2 and re.search(r"add \{|search your library for [^.]*land|create [^.]*treasure token|costs? [^.]*less to cast",oracle):ramp+=q
        if mv<=2:plays+=q
    a=hypergeom(n,lands,7,2,4);b=hypergeom(n,ramp,9,1,9);c=hypergeom(n,plays,9,1,9)
    score=round(10*(.5*a+.3*b+.2*c),1) if n in (98,99) and None not in (a,b,c) else None
    return {"value":score,"opening_lands":round(a*100,1) if a is not None else None,"early_ramp":round(b*100,1) if b is not None else None,"early_play":round(c*100,1) if c is not None else None,"lands":lands,"ramp":ramp,"plays":plays,"method":"Probabilità ipergeometrica senza mulligan: 50% mano con 2–4 terre (MDFC incluse), 30% almeno un ramp MV ≤2 nelle prime 9 carte, 20% almeno una non terra MV ≤2. Indice di avvio, non probabilità di vittoria; non verifica colori o costi effettivi."}
def number(value,lo=0,hi=10):
    if isinstance(value,bool):raise ValueError("Valore numerico non valido.")
    try:v=float(value)
    except (ValueError,TypeError):raise ValueError("Punteggio non numerico.")
    if not math.isfinite(v) or not lo<=v<=hi:raise ValueError(f"Punteggio fuori intervallo ({lo}–{hi}).")
    return v
def safe_link(url,provider):
    if not url:return ""
    parsed=urllib.parse.urlsplit(url)
    allowed={"salt":{"commandersalt.com","www.commandersalt.com"},"edhpower":{"edhpowerlevel.com","www.edhpowerlevel.com"},"scrycheck":{"scrycheck.com","www.scrycheck.com"}}
    if parsed.scheme!="https" or parsed.hostname not in allowed[provider] or parsed.username or parsed.password:raise ValueError("Link del provider non valido.")
    return url
class SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        old=urllib.parse.urlsplit(req.full_url);new=urllib.parse.urlsplit(newurl)
        if new.scheme!="https" or new.netloc!=old.netloc:raise ValueError("Redirect esterno non consentito.")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def request_json(url,body=None,key=None):
    headers={"Accept":"application/json","User-Agent":"MTGDeckStudio/4.4"}
    if body is not None:headers["Content-Type"]="application/json"
    if key:headers["Authorization"]="Bearer "+key
    req=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers=headers)
    with urllib.request.build_opener(SameHostRedirect()).open(req,timeout=18) as res:return json.loads(res.read(8_000_000))
def salt_id(value):
    value=value.strip()
    if re.fullmatch(r"[a-fA-F0-9]{32}",value):return value.lower()
    safe_link(value,"salt")
    match=re.fullmatch(r"/details/deck/([a-fA-F0-9]{32})/?",urllib.parse.urlsplit(value).path)
    if not match:raise ValueError("Incolla il link di un risultato Commander Salt (details/deck/…) o il suo ID.")
    return match[1].lower()
def front(name):return norm(name.split(" // ")[0].replace("’","'"))
def parse_salt(raw,entries,ident):
    if not isinstance(raw,dict):raise ValueError("Commander Salt: risposta non riconosciuta.")
    # Best-effort read-only import of an existing result; endpoint isn't documented by provider.
    cards=raw.get("cards")
    if not isinstance(cards,dict):raise ValueError("Commander Salt: formato delle carte non riconosciuto.")
    actual=Counter();expected=Counter()
    for c in cards.values():
        if not isinstance(c,dict) or c.get("isFrontFace") is False:continue
        if not c.get("name"):raise ValueError("Commander Salt: carta senza nome.")
        actual[(front(c["name"]),bool(c.get("isCommander")))]+=int(c.get("count") or 1)
    for c,z,q in entries:
        if z in ("Mazzo","Comandante"):expected[(front(c["name"]),z=="Comandante")]+=q
    if actual!=expected:raise ValueError("Il risultato Commander Salt non corrisponde alla lista attuale (carte, copie o commander differenti).")
    details=raw.get("details") or {};ratings=(details.get("powerLevel") or {}).get("ratings") or {};brackets=details.get("brackets") or {}
    score=number(ratings.get("overall",raw.get("powerLevelRating")))
    # Salt is deliberately independent of power; import only explicit scalar known from result.
    salt=raw.get("saltRating")
    if isinstance(salt,(int,float)) and not isinstance(salt,bool):
        try:salt=number(salt,0,100000)
        except ValueError:salt=None
    else:salt=None
    return {"value":score,"salt":salt,"bracket":str(brackets.get("displayBracket") or "")[:100],"link":SALT+"details/deck/"+ident,"mode":"importato · lista verificata"}
def parse_scrycheck(raw):
    if not isinstance(raw,dict):raise ValueError("ScryCheck: risposta non riconosciuta.")
    d=raw.get("data") or {}
    if raw.get("success") is not True:raise ValueError("ScryCheck: risposta non riuscita.")
    p=d.get("powerLevel") or {};b=d.get("bracket") or {};w=d.get("winSpeed") or {};interval=p.get("interval") or {}
    return {"value":number(p.get("level")),"bracket":b.get("number"),"tier":str(p.get("tier") or "")[:100],"interval":[interval.get("low"),interval.get("high")],"win_turn":w.get("typical"),"incomplete":bool(d.get("incomplete")),"recognized":d.get("totalCardCount"),"version":str(d.get("scoringVersion") or "")[:100],"link":safe_link(d.get("deckUrl") or "","scrycheck"),"mode":"API ufficiale"}
class PowerScores:
    def __init__(self,db):self.db=db
    def load(self,did,entries):
        rows=self.db.rows("SELECT value FROM meta WHERE key=?",("deck_power:"+str(did),))
        try:
            d=json.loads(rows[0]["value"])
            return d["results"] if d.get("fingerprint")==fingerprint(entries) else {}
        except (IndexError,ValueError,KeyError,TypeError):return {}
    def output(self,did,entries,allow_scrycheck=True):
        return {"fingerprint":fingerprint(entries),"consistency":consistency(entries),"external":self.load(did,entries),"scrycheck_ready":bool(allow_scrycheck and os.environ.get("SCRYCHECK_API_KEY")),"edhpower_url":edhpower_url(entries),"list_text":list_text(entries)}
    def save(self,did,entries,provider,result):
        if provider not in PROVIDERS:raise ValueError("Scorer non valido.")
        # Atomic read-modify-write for distinct providers in the same deck.
        with self.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current=[(json.loads(r["data"]),r["zone"],r["qty"]) for r in con.execute("SELECT c.data,e.zone,e.qty FROM entries e JOIN cards c ON c.id=e.card_id WHERE e.deck_id=?",(did,))]
            if not con.execute("SELECT 1 FROM decks WHERE id=?",(did,)).fetchone() or fingerprint(current)!=fingerprint(entries):raise ValueError("Il mazzo è cambiato durante l'analisi. Ripeti sul mazzo aggiornato.")
            row=con.execute("SELECT value FROM meta WHERE key=?",("deck_power:"+str(did),)).fetchone()
            try:old=json.loads(row["value"]) if row else {}
            except (ValueError,TypeError):old={}
            results=old.get("results",{}) if old.get("fingerprint")==fingerprint(entries) else {}
            results[provider]={**result,"at":int(time.time())}
            con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",("deck_power:"+str(did),json.dumps({"fingerprint":fingerprint(entries),"results":results},ensure_ascii=False)))
        return results[provider]
    def manual(self,did,entries,provider,value,link="",salt=None,bracket=""):
        if provider not in PROVIDERS:raise ValueError("Scorer non valido.")
        return self.save(did,entries,provider,{"value":number(value,1,10),"link":safe_link(link,provider),"salt":number(salt,0,100000) if salt is not None else None,"bracket":str(bracket)[:100],"mode":"inserito manualmente · lista non verificata"})
    def from_salt(self,did,entries,link):
        ident=salt_id(link)
        try:raw=request_json("https://api.commandersalt.com/decks?"+urllib.parse.urlencode({"id":ident}))
        except Exception as exc:raise ValueError("Import Commander Salt non disponibile. Inserisci il punteggio manualmente.") from exc
        return self.save(did,entries,"salt",parse_salt(raw,entries,ident))
    def from_scrycheck(self,did,entries):
        key=os.environ.get("SCRYCHECK_API_KEY")
        if not key:raise ValueError("Configura SCRYCHECK_API_KEY sul server.")
        p=deck_payload(entries)
        if sum(i["quantity"] for v in p.values() for i in v)!=100 or not p["commanders"]:raise ValueError("Servono 100 carte incluso/i comandante/i.")
        body={"commanders":[i["card"] for i in p["commanders"]],"deckList":"\n".join(f'{i["quantity"]} {i["card"]}' for i in p["main"])}
        try:raw=request_json(SCRYCHECK+"api/v1/analyze",body,key)
        except Exception as exc:raise ValueError("ScryCheck non disponibile o chiave/quota non valida.") from exc
        return self.save(did,entries,"scrycheck",parse_scrycheck(raw))
