"""Cache-first EDHREC public data reader. No invented popularity statistics."""
import json,re,time,threading,os,urllib.request,urllib.parse,urllib.error,unicodedata,uuid
from pathlib import Path
from core.collection_data import norm, eligible_commander, commander_alone
BASE="https://json.edhrec.com"
def slug(name):
    s=unicodedata.normalize("NFKD",name).encode("ascii","ignore").decode().lower().replace("'","")
    return re.sub(r"-+","-",re.sub(r"[^a-z0-9]+","-",s)).strip("-")
def rank_page(data):
    lists=data.get("container",{}).get("json_dict",{}).get("cardlists",[])
    page=next((x for x in lists if x.get("tag")=="past2years"),lists[0] if lists else data)
    return page.get("cardviews",[]),page.get("more")
def rankings_sort(cards,ranks):
    def key(c):
        r=ranks.get(norm(c["name"]),{})
        if r.get("num_decks") is not None:return (0,-r["num_decks"],c["name"].casefold())
        if c.get("edhrec_rank"):return (1,c["edhrec_rank"],c["name"].casefold())
        return (2,0,c["name"].casefold())
    return sorted(cards,key=key)
def tag_extract(data):
    panel=data.get("panels",{}).get("taglinks",[])
    if not isinstance(panel,list):return []
    tags=[]
    for e in panel:
        name=e.get("value") or e.get("name") or ""
        try:count=int(e.get("count",0))
        except (ValueError,TypeError):continue
        if name and count>0:tags.append((str(name),count))
    return sorted(tags,key=lambda x:(-x[1],x[0]))[:5]
def inferred_tags(card):
    """Explicitly marked suggestions, not usage counts."""
    t=card.get("oracle","").casefold()
    pairs=[("+1/+1"," +1/+1 counter"),("Landfall","landfall"),("Lands Matter","land enters"),("ETB","enters the battlefield"),("Token","token"),("Sacrifice","sacrifice"),("Reanimator","from your graveyard"),("Artifacts","artifact"),("Enchantments","enchantment"),("Spellslinger","instant or sorcery"),("Draw","draw a card"),("Lifegain","gain life"),("Discard","discard"),("Equipment","equipment"),("Counters","counter on"),("Ramp","add {"),("Combat","attacks"),("Exile","exile")]
    return [label for label,needle in pairs if needle.strip() in t][:5]

class EDHREC:
    def __init__(self,root):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.lock=threading.Lock();self.last=0;self.blocked_until=0
    def read(self,name):
        try:return json.loads((self.root/name).read_text(encoding="utf-8"))
        except (OSError,ValueError):return None
    def write(self,name,data):
        p=self.root/name;tmp=p.with_suffix("."+uuid.uuid4().hex+".tmp");tmp.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8");tmp.replace(p)
    def get(self,url):
        if os.environ.get("MTG_EDHREC_ENABLED","1")=="0":raise RuntimeError("EDHREC disabilitato dal gestore del server.")
        parsed=urllib.parse.urlsplit(url)
        if parsed.scheme!="https" or parsed.hostname!="json.edhrec.com":raise ValueError("Indirizzo EDHREC non valido.")
        with self.lock:
            if time.monotonic()<self.blocked_until:raise RuntimeError("EDHREC temporaneamente non disponibile.")
            time.sleep(max(0,0.65-(time.monotonic()-self.last)))
            self.last=time.monotonic()
            try:
                req=urllib.request.Request(url,headers={"User-Agent":"MTGDeckStudio/1.6 (desktop deck manager)","Accept":"application/json"})
                with urllib.request.urlopen(req,timeout=12) as res:return json.load(res)
            except urllib.error.HTTPError as e:
                if e.code!=404:self.blocked_until=time.monotonic()+60
                raise
            except Exception:
                self.blocked_until=time.monotonic()+60
                raise
    def ranking(self,progress=lambda msg:None,force=False):
        cached=self.read("ranking.json")
        if cached and time.time()-cached["at"]<86400 and not force:return cached["ranks"],"EDHREC · ultimi 2 anni (cache)"
        url=BASE+"/pages/commanders/year.json";ranks={};seen=set();complete=False;error=None
        for n in range(100):
            if url in seen:break
            seen.add(url);progress(f"EDHREC: classifica, pagina {n+1}")
            try:data=self.get(url)
            except Exception as e:error=str(e);break
            items,more=rank_page(data)
            if not items:
                error="Risposta classifica priva di dati.";break
            for row in items:
                name=row.get("name")
                if not name or row.get("num_decks") is None:continue
                try:count=int(row["num_decks"])
                except (ValueError,TypeError):continue
                ranks[norm(name)]={"num_decks":count,"rank":row.get("rank"),"slug":row.get("slug") or row.get("sanitized") or slug(name)}
            if not more:complete=True;break
            more=str(more)
            url=urllib.parse.urljoin(BASE+"/pages/",more)
        if complete and ranks:
            self.write("ranking.json",{"at":time.time(),"ranks":ranks});return ranks,"EDHREC · ultimi 2 anni"
        if cached and cached.get("ranks"):
            return cached["ranks"],"EDHREC · cache precedente (aggiornamento non disponibile)"
        return ranks,"EDHREC parziale" if ranks else "EDHREC non disponibile · rank generale Scryfall, se presente"
    def cached_tags(self,card,ranks):
        s=ranks.get(norm(card["name"]),{}).get("slug") or slug(card["name"])
        if not re.fullmatch(r"[a-z0-9-]+",s):s=slug(card["name"])
        row=self.read("tags_"+s+".json")
        return row,s
    def tags(self,card,ranks):
        cached,s=self.cached_tags(card,ranks)
        if cached and time.time()-cached["at"]<7*86400:return cached["tags"],"EDHREC"
        try:
            data=self.get(BASE+"/pages/commanders/"+s+".json")
            tags=tag_extract(data)
            if tags:
                self.write("tags_"+s+".json",{"at":time.time(),"tags":tags});return tags,"EDHREC"
            if cached:return cached["tags"],"EDHREC (cache)"
            return [],"Nessun tag EDHREC"
        except Exception:
            if cached:return cached["tags"],"EDHREC (cache)"
            return [(t,None) for t in inferred_tags(card)],"Stimati dal testo"
