"""Shared read-only EDHREC average deck reader and quantity-aware comparison."""
from collections import Counter
import json,re,time
from core.collection_data import norm,eligible_commander,commander_group_valid
from services.commander_data import BASE
from shared.deck_stats import edhrec_slug_candidates
from shared.card_display import market_total,price_text
from services.compare_analytics import statistics,statistic_groups

ZONES=("Mazzo","Comandante","Sideboard","Companion","Maybeboard")
SCOPES={"Main + Commander":("Mazzo","Comandante"),"Tutte le zone":ZONES,"Main":("Mazzo",),"Commander":("Comandante",),"Sideboard":("Sideboard",),"Companion":("Companion",),"Maybeboard":("Maybeboard",)}
FILTERS=("Tutte","In comune","Solo A","Solo B","Quantità diverse","Zone diverse","Differenze")
def random_commander(db,api,colors="any"):
    from core.catalog import API,compact
    from core.collection_data import commander_alone
    import urllib.parse
    if colors!="any" and (colors!="C" and (not colors or any(c not in "WUBRG" for c in colors) or len(set(colors))!=len(colors))):raise ValueError("Identità colore non valida.")
    q="game:paper is:commander legal:commander"
    if colors!="any":q+=" id="+colors.lower()
    raw=api.request(API+"/cards/random?"+urllib.parse.urlencode({"q":q}))
    if not raw.get("id"):raise ValueError("Nessun comandante disponibile.")
    c=compact(raw)
    if not eligible_commander(c) or (colors!="any" and set(c.get("colors",""))!=set(colors.replace("C",""))):raise ValueError("Risultato non compatibile. Riprova.")
    db.upsert([c]);return db.find(c["name"]) or c

def commander_search(db,api,query,online=True):
    query=query.strip()
    if not query:return []
    local=[json.loads(r["data"]) for r in db.rows("SELECT data FROM cards WHERE instr(type,'Legendary')>0 OR instr(lower(oracle),'can be your commander')>0")]
    found={c["id"]:c for c in local if eligible_commander(c) and norm(query) in norm(c["name"])}
    error=""
    if online:
        safe=query.replace('"','').replace('\\','').replace('\n',' ').replace('\r',' ')
        try:
            rows,_=api.search('is:commander legal:commander name:"'+safe+'"')
            novel=[c for c in rows if eligible_commander(c) and not db.find(c["name"])]
            if novel:db.upsert(novel)
            for c in rows:
                if eligible_commander(c):found.setdefault(c["id"],db.find(c["name"]) or c)
        except Exception as e:error=str(e)
    if error and not found:raise RuntimeError("Ricerca online non disponibile: "+error)
    return sorted(found.values(),key=lambda c:(norm(c["name"])!=norm(query),not norm(c["name"]).startswith(norm(query)),c["name"].casefold()))[:100]

def parse_average(data,commanders):
    """Parse only explicit list data, never derive an alleged average from rankings."""
    # Current EDHREC schema: deck.commander_v2 contains [name,quantity] pairs
    # and deck.cards maps card types to arrays of [name,quantity] pairs.
    # commander and commander_v2 are alternate representations, not additive.
    if not isinstance(data,dict):raise ValueError("Risposta EDHREC non riconosciuta.")
    body=data.get("deck")
    if isinstance(body,dict) and isinstance(body.get("cards"),dict) and any(isinstance(v,list) for v in body["cards"].values()):
        def pair(item):
            if isinstance(item,str) and item.strip():return item.strip(),1
            if isinstance(item,(list,tuple)) and len(item)==2 and isinstance(item[0],str) and item[0].strip():
                try:q=int(item[1])
                except (ValueError,TypeError):raise ValueError("Quantità carta EDHREC non valida.")
                if 1<=q<=100 and (not isinstance(item[1],float) or item[1]==q):return item[0].strip(),q
            raise ValueError("Riga carta EDHREC non riconosciuta.")
        declared=body.get("commander_v2") or body.get("commander") or body.get("commanders")
        expected={norm(c["name"]) for c in commanders}
        if declared is not None:
            if not isinstance(declared,list):raise ValueError("Formato comandante EDHREC non riconosciuto.")
            names=[pair(x) for x in declared]
            if {norm(n) for n,q in names}!=expected or any(q!=1 for n,q in names) or len(names)!=len(expected):
                raise ValueError("EDHREC ha restituito un mazzo di comandanti diversi da quelli selezionati.")
        cards=Counter();labels={}
        for group,items in body["cards"].items():
            if not isinstance(items,list):raise ValueError("Gruppo carte EDHREC non riconosciuto.")
            for item in items:
                name,q=pair(item);key=norm(name)
                if key in expected:continue
                cards[key]+=q;labels[key]=name
        if not cards:raise ValueError("EDHREC non ha restituito carte nel mazzo tipico.")
        # The source can occasionally be incomplete. Only accept partial explicit
        # lists with a matching declared commander; never pad or invent cards.
        count=sum(cards.values())+len(commanders)
        if count!=100 and (declared is None or not 1<=count<=200):
            raise ValueError(f"Lista EDHREC non riconosciuta: {count} carte.")
        return [(labels[k],q) for k,q in cards.items()]
    containers=[data,data.get("container",{}),data.get("container",{}).get("json_dict",{}),data.get("data",{})]
    candidates=[]
    for d in containers:
        if isinstance(d,dict):
            candidates.extend(d[k] for k in ("deck","decklist","deck_list","cards") if k in d)
            # Some average-deck responses contain an explicit grouped list.
            sections=d.get("cardlists",[])
            if isinstance(sections,list) and sections:
                grouped=[]
                for section in sections:
                    for item in section.get("cardviews",[]):
                        if isinstance(item,dict) and any(k in item for k in ("quantity","count","qty")):grouped.append(item)
                if grouped:candidates.append(grouped)
    def parse(value):
        if isinstance(value,dict):
            if any(k in value for k in ("main","mainboard","commander","commanders","deck","cards","creatures","lands","artifacts","enchantments","instants","sorceries","planeswalkers","battles")):
                out=[]
                for k in ("commander","commanders","main","mainboard","deck","cards","creatures","lands","artifacts","enchantments","instants","sorceries","planeswalkers","battles"):
                    if k in value:out.extend(parse(value[k]))
                return out
            if value and all(isinstance(v,int) for v in value.values()):return [(k,v) for k,v in value.items()]
            return []
        if isinstance(value,str):
            if value.lstrip().startswith(("[","{")):
                try:return parse(json.loads(value))
                except (ValueError,TypeError):pass
            value=value.splitlines()
        if not isinstance(value,list):return []
        out=[]
        for item in value:
            if isinstance(item,str):
                m=re.fullmatch(r"\s*(\d+)\s*x?\s+(.+?)\s*",item)
                if m:out.append((m[2],int(m[1])))
                elif item.strip() and not re.fullmatch(r"[#\s]*(deck|main|mainboard|commanders?|sideboard|companion|creatures?|lands?|artifacts?|enchantments?|instants?|sorceries|planeswalkers?|battles?)(?:\s*\(\d+\))?\s*:?",item,re.I) and not any(re.match(r"^\s*\d+\s+",str(v)) for v in value):out.append((item.strip(),1))
            elif isinstance(item,dict):
                name=item.get("name") or (item["card"].get("name") if isinstance(item.get("card"),dict) else item.get("card"))
                q=item.get("quantity",item.get("count",item.get("qty",1)))
                if isinstance(name,str):
                    try:out.append((name,int(q)))
                    except (ValueError,TypeError):pass
            elif isinstance(item,(list,tuple)) and len(item)==2:
                try:
                    if isinstance(item[0],str):out.append((item[0],int(item[1])))
                    else:out.append((str(item[1]),int(item[0])))
                except (ValueError,TypeError):pass
        return out
    for value in candidates:
        rows=parse(value)
        if not rows or any(q<1 or q>100 or not name.strip() for name,q in rows):continue
        quantities=Counter();names={}
        for name,q in rows:
            key=norm(name);quantities[key]+=q;names[key]=name
        # Some responses include the commander(s); some list only the 99/98.
        cmdkeys={norm(c["name"]):c for c in commanders}
        if any(quantities[k]>1 for k in cmdkeys):continue
        main=[(names[k],q) for k,q in quantities.items() if k not in cmdkeys]
        if sum(q for _,q in main)+len(commanders)!=100:continue
        return main
    raise ValueError("EDHREC non ha restituito una lista tipica completa da 100 carte per questi comandanti.")

def load_typical(service,db,api,commanders,progress=lambda _:None,force=False):
    if not commander_group_valid(commanders):raise ValueError("Seleziona un comandante o una coppia valida.")
    error="Mazzo tipico non disponibile."
    main=None
    for sl in edhrec_slug_candidates(commanders):
        file="average_"+sl+".json";cached=service.read(file)
        if cached and not force and time.time()-cached.get("at",0)<86400:
            try:main=parse_average(cached["data"],commanders);source="EDHREC · cache locale";break
            except (ValueError,KeyError):pass
        try:
            progress("EDHREC · caricamento mazzo tipico…")
            data=service.get(BASE+"/pages/average-decks/"+sl+".json")
            main=parse_average(data,commanders)
            service.write(file,{"at":time.time(),"data":data})
            source="EDHREC · Average Deck";break
        except Exception as e:
            error=str(e)
            if cached:
                try:main=parse_average(cached["data"],commanders);source="EDHREC · cache precedente";break
                except (ValueError,KeyError):pass
    if main is None:raise RuntimeError(error)
    resolved={norm(n):db.find(n) for n,q in main}
    missing=[n for n,q in main if not resolved[norm(n)]]
    if missing:
        progress(f"Scryfall · recupero dati di {len(missing)} carte…")
        try:
            fetched=api.resolve_identifiers([{"name":n} for n in missing])
            if fetched:db.upsert(fetched)
        except Exception:pass
        for n in missing:resolved[norm(n)]=db.find(n)
    unresolved=[];entries=[(c,"Comandante",1) for c in commanders]
    for name,q in main:
        c=resolved[norm(name)]
        if not c:
            unresolved.append(name)
            c={"name":name,"id":"unresolved:"+norm(name),"type":"","unresolved":True}
        entries.append((c,"Mazzo",q))
    total=sum(q for c,z,q in entries)
    warning="" if total==100 else f"EDHREC ha pubblicato {total} carte anziché 100; quantità mantenute senza correzioni."
    if warning:source+=f" · lista da {total} carte"
    return {"name":"Mazzo tipico · "+" / ".join(c["name"] for c in commanders),"format":"Commander","source":source,"warning":warning,"total":total,"slug":sl,"url":"https://edhrec.com/commanders/"+sl+"/average-deck","unresolved":unresolved,"commanders":[c["id"] for c in commanders],"entries":entries}

def compare_decks(a,b,scope="Main + Commander",owned=None):
    if scope not in SCOPES:raise ValueError("Zona di confronto non valida.")
    allowed=tuple({z for _,z,_ in [*a,*b]}) if scope=="Tutte le zone" else SCOPES[scope]
    # Both sides keyed by oracle id if available, then matched by normalized name for unresolved rows.
    resolved={}
    for c,z,q in list(a)+list(b):
        if not c.get("unresolved") and c.get("id"):resolved[norm(c["name"])]=c["id"]
    def collect(entries):
        counts=Counter();cards={};zones={}
        for c,z,q in entries:
            if z not in allowed:continue
            key=resolved.get(norm(c["name"]),c.get("id") or norm(c["name"]))
            counts[key]+=q
            if key not in cards or cards[key].get("unresolved"):cards[key]=c
            zones.setdefault(key,Counter())[z]+=q
        return counts,cards,zones
    ac,ca,az=collect(a);bc,cb,bz=collect(b)
    rows=[]
    for key in ac.keys()|bc.keys():
        x,y=ac[key],bc[key];c=ca.get(key) or cb[key]
        if c.get("unresolved") and key in cb:c=cb[key]
        status="Solo A" if not y else "Solo B" if not x else "Quantità diverse" if x!=y else "Zone diverse" if az.get(key)!=bz.get(key) else "In comune"
        rows.append({"card":c,"a":x,"b":y,"common":min(x,y),"delta":y-x,"status":status,"zones_a":dict(az.get(key,{})),"zones_b":dict(bz.get(key,{}))})
    rows.sort(key=lambda r:r["card"]["name"].casefold())
    total_a=sum(ac.values());total_b=sum(bc.values());common=sum(r["common"] for r in rows);union=total_a+total_b-common
    def totals(entries):
        value,known,count=market_total([(c,z,q) for c,z,q in entries if z in allowed])
        return {"price":price_text(value) if known else "—","priced":known,"total":count}
    stats_a=statistics(a,allowed,owned or {});stats_b=statistics(b,allowed,owned or {})
    return {"stats_a":stats_a,"stats_b":stats_b,"statistics":statistic_groups(stats_a,stats_b),"rows":rows,"total_a":total_a,"total_b":total_b,"common":common,"only_a":total_a-common,"only_b":total_b-common,"similarity":round(common/union*100,1) if union else None,"value_a":totals(a),"value_b":totals(b)}

def payload_typical(d,owned):
    return {**d,"entries":[{"card":c,"zone":z,"quantity":q,"owned":owned.get(c["id"],0)} for c,z,q in d["entries"]]}


def save_typical(db,name,entries,claim=None):
    """Save an independent snapshot, preserving zones and quantities. Atomic on error."""
    name=name.strip()
    if not name or len(name)>150:raise ValueError("Inserisci un nome da 1 a 150 caratteri.")
    entries=list(entries)
    if not entries:raise ValueError("Nessuna carta da salvare.")
    if any(c.get("unresolved") or not c.get("id") for c,z,q in entries):
        raise ValueError("Risolvi prima tutte le carte mancanti: il mazzo non è stato salvato.")
    if any(z not in ("Mazzo","Comandante") or not isinstance(q,int) or q<1 for c,z,q in entries):
        raise ValueError("Lista non valida.")
    with db.connect() as conn:
        for c,z,q in entries:
            if not conn.execute("SELECT 1 FROM cards WHERE id=?",(c["id"],)).fetchone():
                raise ValueError("Carta assente dal catalogo: "+c["name"])
        did=conn.execute("INSERT INTO decks(name,format) VALUES(?,?)",(name,"Commander")).lastrowid
        if claim:claim(conn,did)
        conn.executemany("INSERT INTO entries VALUES(?,?,?,?) ON CONFLICT(deck_id,card_id,zone) DO UPDATE SET qty=qty+excluded.qty",
                         [(did,c["id"],z,q) for c,z,q in entries])
    return did
