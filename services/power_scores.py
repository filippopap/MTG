"""Independent deck metrics and adapters for real external power ratings."""
import hashlib,json,math,os,re,time,urllib.parse,urllib.request,threading
from urllib.error import HTTPError
from core.collection_data import norm
from services.deck_power import deck_payload,land_back
from core.card_tags import effective
from core.mana_probability import mana_analysis

EDH_POWER="https://edhpowerlevel.com/"
SCRYCHECK="https://scrycheck.com/"
OTTERLY="https://otterly-mtg.com/developers"
PROVIDERS={"edhpower":"EDH Power Level","scrycheck":"ScryCheck","otterly":"Otterly MTG"}
PROVIDER_URLS={"edhpower":EDH_POWER,"scrycheck":SCRYCHECK,"otterly":OTTERLY}
PROVIDER_MAX={"edhpower":10,"scrycheck":10,"otterly":10.9}
_REMOTE_LOCK=threading.Lock()
def fingerprint(entries):
    return hashlib.sha256(json.dumps(deck_payload(entries),sort_keys=True).encode()).hexdigest()
def list_text(entries):
    p=deck_payload(entries)
    return "\n".join(["// Commander",*[f'{i["quantity"]} {i["card"]}' for i in p["commanders"]],"","// Main",*[f'{i["quantity"]} {i["card"]}' for i in p["main"]]])
def edhpower_url(entries):
    p=deck_payload(entries)
    lines=["Commander",*[f'{i["quantity"]} {i["card"]}' for i in p["commanders"]],"","Deck",*[f'{i["quantity"]} {i["card"]}' for i in p["main"]]]
    return EDH_POWER+"?"+urllib.parse.urlencode({"d":"~".join(lines)+"~Z~"})
def hypergeom(n,k,d,low,high):
    if n<d or k<0 or k>n:return None
    return sum(math.comb(k,i)*math.comb(n-k,d-i) for i in range(low,high+1) if 0<=i<=k and 0<=d-i<=n-k)/math.comb(n,d)
def consistency(entries):
    """Opening-hand/early-game readiness; not a claim about winning."""
    n=lands=modal=ramp=plays=0
    for c,z,q in entries:
        if z!="Mazzo":continue
        n+=q;head=c.get("type","").split(" // ")[0].split(" — ")[0];mv=float(c.get("cmc") or 0)
        if "Land" in head:lands+=q;continue
        if land_back(c):modal+=q
        if mv<=2 and "Ramp" in effective(c):ramp+=q
        if mv<=2:plays+=q
    a=hypergeom(n,lands,7,2,4);b=hypergeom(n,ramp,9,1,9);c=hypergeom(n,plays,9,1,9)
    # Calculate cost readiness using the complete library but only cheap spells
    # as score targets. Draw availability and mana readiness are different events.
    exact=mana_analysis(entries,turn=2,details=True)
    early_names={card.get("name") for card,z,q in entries if z=="Mazzo" and "Land" not in card.get("type","").split(" // ")[0].split(" — ")[0] and float(card.get("cmc") or 0)<=2}
    early=[row for row in exact["cards"] if row["zone"]=="Mazzo" and row["name"] in early_names and row["probability"] is not None]
    covered=sum(r["quantity"] for r in early)
    readiness=sum(r["quantity"]*r["probability"] for r in early)/covered/100 if covered and covered>=plays*.5 else None
    score=None
    if n in (98,99) and None not in (a,b,c):
        score=round(10*(.4*a+.2*b+.15*c+.25*readiness if readiness is not None else .5*a+.3*b+.2*c),1)
    return {"value":score,"opening_lands":round(a*100,1) if a is not None else None,"early_ramp":round(b*100,1) if b is not None else None,"early_play":round(c*100,1) if c is not None else None,"mana_readiness":round(readiness*100,1) if readiness is not None else None,"mana_coverage":covered,"lands":lands,"modal_lands":modal,"ramp":ramp,"plays":plays,"method":"Indice iniziale: 40% mano con 2–4 terre effettive, 20% presenza ramp MV ≤2, 15% presenza non terra MV ≤2, 25% disponibilità mana per costi economici al turno 2 (se almeno metà dei costi è valutabile; altrimenti pesi precedenti 50/30/20). MDFC opzionali separate. Non è probabilità di vittoria né di pescare e lanciare una magia congiuntamente."}

def number(value,lo=0,hi=10):
    if isinstance(value,bool):raise ValueError("Valore numerico non valido.")
    try:v=float(value)
    except (ValueError,TypeError):raise ValueError("Punteggio non numerico.")
    if not math.isfinite(v) or not lo<=v<=hi:raise ValueError(f"Punteggio fuori intervallo ({lo}–{hi}).")
    return v
def safe_link(url,provider):
    if not url:return ""
    parsed=urllib.parse.urlsplit(url)
    allowed={"edhpower":{"edhpowerlevel.com","www.edhpowerlevel.com"},"scrycheck":{"scrycheck.com","www.scrycheck.com"},"otterly":{"otterly-mtg.com","www.otterly-mtg.com"}}
    if parsed.scheme!="https" or parsed.hostname not in allowed[provider] or parsed.username or parsed.password:raise ValueError("Link del provider non valido.")
    return url
class SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        old=urllib.parse.urlsplit(req.full_url);new=urllib.parse.urlsplit(newurl)
        if new.scheme!="https" or new.netloc!=old.netloc:raise ValueError("Redirect esterno non consentito.")
        return super().redirect_request(req,fp,code,msg,headers,newurl)
def request_json(url,body=None,key=None,api_key_header="Authorization"):
    headers={"Accept":"application/json","User-Agent":"MTGDeckStudio/4.6"}
    if body is not None:headers["Content-Type"]="application/json"
    if key:headers[api_key_header]=("Bearer "+key if api_key_header=="Authorization" else key)
    req=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers=headers)
    with urllib.request.build_opener(SameHostRedirect()).open(req,timeout=18) as res:return json.loads(res.read(8_000_000))
def parse_scrycheck(raw,expected=None):
    if not isinstance(raw,dict):raise ValueError("ScryCheck: risposta non riconosciuta.")
    d=raw.get("data") or {}
    if raw.get("success") is not True:raise ValueError("ScryCheck: risposta non riuscita.")
    p=d.get("powerLevel") or {};b=d.get("bracket") or {};w=d.get("winSpeed") or {};interval=p.get("interval") or {}
    if d.get("incomplete") or d.get("importWarnings"):raise ValueError("ScryCheck segnala una lista incompleta o problemi di importazione.")
    if expected is not None:
        count=sum(i["quantity"] for i in expected["main"])
        if d.get("totalCardCount")!=count:raise ValueError(f"ScryCheck non ha riconosciuto tutte le {count} carte del Main.")
        names=lambda seq:sorted(norm(str(i).replace("’","'")) for i in seq)
        if names(d.get("commanders") or [])!=names(i["card"] for i in expected["commanders"]):raise ValueError("ScryCheck ha restituito commander differenti.")
    return {"value":number(p.get("level")),"bracket":b.get("number"),"tier":str(p.get("tier") or "")[:100],"interval":[interval.get("low"),interval.get("high")],"win_turn":w.get("typical"),"recognized":(d.get("totalCardCount")+len(d.get("commanders") or [])) if isinstance(d.get("totalCardCount"),int) else None,"version":str(d.get("scoringVersion") or "")[:100],"link":safe_link(d.get("deckUrl") or "","scrycheck"),"mode":"API ufficiale · lista diretta","details":{"Vettori":d.get("vectors"),"Temi":d.get("themes"),"Avvisi":(d.get("summary") or {}).get("warnings"),"Motivi bracket":b.get("reasoning"),"Riepilogo":d.get("summary")}}
def validated_payload(entries):
    p=deck_payload(entries)
    if sum(i["quantity"] for v in p.values() for i in v)!=100 or not 1<=len(p["commanders"])<=2 or any(i["quantity"]!=1 for i in p["commanders"]):raise ValueError("Servono 100 carte Main + Commander e uno o due comandanti.")
    if any(c.get("unresolved") or not c.get("name") for c,z,q in entries if z in ("Mazzo","Comandante")):raise ValueError("Risolvi tutte le carte prima del calcolo.")
    return p
def main_text(p):return "\n".join(f'{i["quantity"]} {i["card"]}' for i in p["main"])
def parse_otterly(raw):
    if not isinstance(raw,dict) or raw.get("success") is not True:raise ValueError("Otterly: risposta non riuscita.")
    p=raw.get("power_level") or {}
    return {"value":number(p.get("rating"),1,10.9),"bracket":p.get("powerBracket"),"tier":p.get("label"),"win_turn":p.get("turnClock"),"link":OTTERLY,"mode":"API ufficiale · lista diretta","details":{"Categorie":p.get("categories"),"Penalità":p.get("penalties"),"Piani vittoria":p.get("winPaths"),"Consistenza":p.get("consistency")}}
def browser_ready():
    try:
        import importlib.util
        return importlib.util.find_spec("playwright") is not None
    except (ImportError,ValueError):return False
def calculate_edhpower(entries):
    # The public endpoint delivers card data, not a finished rating. Execute the
    # published calculator, in an isolated browser, using its public deck URL.
    from services.edhpower_browser import analyze
    return analyze(edhpower_url(entries),validated_payload(entries))

class PowerScores:
    def __init__(self,db):self.db=db
    def load(self,did,entries):
        rows=self.db.rows("SELECT value FROM meta WHERE key=?",("deck_power:"+str(did),))
        try:
            d=json.loads(rows[0]["value"])
            return {k:v for k,v in d["results"].items() if k in PROVIDERS and v.get("direct") is True} if d.get("fingerprint")==fingerprint(entries) else {}
        except (IndexError,ValueError,KeyError,TypeError):return {}
    def output(self,did,entries,allow_external=True):
        return {"fingerprint":fingerprint(entries),"consistency":consistency(entries),"external":self.load(did,entries),"ready":{"edhpower":bool(allow_external and browser_ready()),"scrycheck":bool(allow_external and os.environ.get("SCRYCHECK_API_KEY")),"otterly":bool(allow_external and os.environ.get("OTTERLY_API_KEY"))},"allowed":allow_external,"list_text":list_text(entries)}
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
            results={k:v for k,v in old.get("results",{}).items() if k in PROVIDERS and v.get("direct") is True} if old.get("fingerprint")==fingerprint(entries) else {}
            results[provider]={**result,"direct":True,"scale":PROVIDER_MAX[provider],"at":int(time.time())}
            con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",("deck_power:"+str(did),json.dumps({"fingerprint":fingerprint(entries),"results":results},ensure_ascii=False)))
        return results[provider]
    def calculate(self,did,entries,provider):
        if provider not in PROVIDERS:raise ValueError("Scorer non disponibile per l'analisi diretta.")
        p=validated_payload(entries)
        if not _REMOTE_LOCK.acquire(blocking=False):raise ValueError("Un'altra valutazione è già in corso. Riprova tra poco.")
        try:
            if provider=="scrycheck":result=self.fetch_scrycheck(p)
            elif provider=="otterly":result=self.fetch_otterly(p)
            else:result=calculate_edhpower(entries)
            return self.save(did,entries,provider,result)
        finally:_REMOTE_LOCK.release()
    def fetch_scrycheck(self,p):
        key=os.environ.get("SCRYCHECK_API_KEY")
        if not key:raise ValueError("Configura SCRYCHECK_API_KEY sul server.")
        body={"commanders":[i["card"] for i in p["commanders"]],"deckList":main_text(p)}
        try:raw=request_json(SCRYCHECK+"api/v1/analyze",body,key)
        except HTTPError as exc:raise ValueError(f"ScryCheck: HTTP {exc.code} (controlla chiave e quota).") from exc
        except Exception as exc:raise ValueError("ScryCheck non raggiungibile.") from exc
        return parse_scrycheck(raw,p)
    def fetch_otterly(self,p):
        key=os.environ.get("OTTERLY_API_KEY")
        if not key:raise ValueError("Configura OTTERLY_API_KEY sul server.")
        # The public documentation only specifies a single commander string;
        # don't silently send a partner list in an unverified encoding.
        if len(p["commanders"])!=1:raise ValueError("Otterly: formato per commander multipli non documentato. Usa ScryCheck o EDH Power Level.")
        body={"action":"power_level","main":main_text(p),"commanders":p["commanders"][0]["card"]}
        try:raw=request_json("https://api.otterly-mtg.com/?action=power_level",body,key,"x-api-key")
        except HTTPError as exc:raise ValueError(f"Otterly MTG: HTTP {exc.code} (controlla chiave e quota).") from exc
        except Exception as exc:raise ValueError("Otterly MTG non raggiungibile.") from exc
        return parse_otterly(raw)
