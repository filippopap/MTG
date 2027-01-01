"""Card discovery using EDHREC recommendations and actual Scryfall printings."""
import re, time, urllib.parse
from core.catalog import API
from core.collection_data import norm
from services.commander_data import BASE, slug

LANGS={"en":"Inglese","it":"Italiano","fr":"Francese","de":"Tedesco","es":"Spagnolo","pt":"Portoghese","ja":"Giapponese","ko":"Coreano","ru":"Russo","zhs":"Cinese semplificato","zht":"Cinese tradizionale","he":"Ebraico","la":"Latino","grc":"Greco antico","ar":"Arabo","sa":"Sanscrito","ph":"Phyrexiano","qya":"Quenya"}

def parse_card_page(data):
    container=data.get("container",{}).get("json_dict",{})
    card=container.get("card") or {}
    commanders=[];seen=set()
    for section in sorted(container.get("cardlists",[]),key=lambda s:0 if s.get("tag")=="topcommanders" else 1):
        if section.get("tag") not in ("topcommanders","newcommanders"):continue
        for row in section.get("cardviews",[]):
            name=row.get("name")
            if not name or norm(name) in seen:continue
            seen.add(norm(name));n=row.get("num_decks");p=row.get("potential_decks")
            commanders.append({"name":name,"num":n,"pct":round(100*n/p,1) if isinstance(n,(int,float)) and isinstance(p,(int,float)) and p>0 else None,"group":section.get("header",""),"slug":row.get("slug")})
    similar=[{"name":r if isinstance(r,str) else r.get("name")} for r in data.get("similar",[]) if isinstance(r,(str,dict))]
    return {"commanders":commanders,"similar":[r for r in similar if r["name"]],"stats":{k:card.get(k) for k in ("num_decks","potential_decks","salt")},"name":card.get("name"),"cardtrader_id":((card.get("prices") or {}).get("cardtrader") or {}).get("slug")}

def card_page(edhrec,card):
    name=card["name"];variants=list(dict.fromkeys([slug(name),slug(name.split(" // ")[0])]))
    for variant in variants:
        try:
            raw=edhrec.get(BASE+"/pages/cards/"+variant+".json");data=parse_card_page(raw)
            if data.get("name") and norm(data["name"]) in {norm(name),norm(name.split(" // ")[0])}:return {**data,"page_slug":variant}
        except Exception:continue
    raise ValueError("Carta EDHREC non disponibile o non corrispondente.")

def localized_names(api,card):
    oid=card.get("id","")
    if not re.fullmatch(r"[a-fA-F0-9-]{36}",oid):return []
    url=API+"/cards/search?"+urllib.parse.urlencode({"q":"oracleid:"+oid,"unique":"prints","include_multilingual":"true","include_variations":"true"})
    found={};seen=set()
    for _ in range(100):
        if not url or url in seen:break
        seen.add(url);p=urllib.parse.urlsplit(url)
        if p.scheme!="https" or p.hostname!="api.scryfall.com":raise ValueError("Pagina Scryfall non valida.")
        data=api.request(url)
        for raw in data.get("data",[]):
            if raw.get("oracle_id")!=oid:continue
            lang=raw.get("lang","en")
            faces=raw.get("card_faces") or []
            name=raw.get("printed_name") or (" // ".join(f.get("printed_name") or f.get("name","") for f in faces) if faces and any(f.get("printed_name") for f in faces) else None)
            if name or lang=="en":found.setdefault(lang,set()).add(name or raw.get("name",card["name"]))
        if not data.get("has_more"):break
        url=data.get("next_page")
    else:raise ValueError("Ricerca delle stampe incompleta.")
    return [{"code":k,"language":LANGS.get(k,k),"names":sorted(v)} for k,v in sorted(found.items(),key=lambda x:(x[0]!="en",x[0]!="it",LANGS.get(x[0],x[0])))]

def research(db,api,edhrec,card,force=False):
    key="cardresearch_"+slug(card["name"])+".json"
    cached=edhrec.read(key);warnings=[];data=None
    if cached and not force and time.time()-cached["at"]<86400:data=cached["data"];source="EDHREC · cache"
    else:
        try:
            data=card_page(edhrec,card)
            edhrec.write(key,{"at":time.time(),"data":data});source="EDHREC · online"
        except Exception:
            data=cached["data"] if cached else {"commanders":[],"similar":[],"stats":{}}
            source="EDHREC · cache precedente" if cached else "EDHREC non disponibile"
            warnings.append("Raccomandazioni EDHREC non aggiornabili.")
    names=list(dict.fromkeys(r["name"] for r in data["commanders"]+data["similar"]))
    cards={norm(n):c for n in names if (c:=db.find(n))}
    # EDHREC encodes partner pairs with the same separator as some MDFCs.
    # Resolve exact full names first, then individual commander names.
    parts=list(dict.fromkeys(p for r in data["commanders"] for p in r["name"].split(" // ") if " // " in r["name"]))
    cards.update({norm(n):c for n in parts if (c:=db.find(n))})
    missing=[n for n in dict.fromkeys(names+parts) if norm(n) not in cards]
    if missing:
        try:
            resolved=api.resolve(missing);db.upsert(resolved)
            cards.update({norm(c["name"]):c for c in resolved})
        except Exception:warnings.append("Alcune carte suggerite non sono state risolte.")
    def rows(items,partners=False):
        result=[]
        for r in items:
            c=cards.get(norm(r["name"]))
            pair=[cards.get(norm(x)) for x in r["name"].split(" // ")] if partners and not c and " // " in r["name"] else []
            if len(pair)>1 and all(pair):
                c={**pair[0],"_partner_pair":True,"price_eur":None,"mana":"","name":r["name"],"colors":"".join(k for k in "WUBRG" if any(k in x.get("colors","") for x in pair))}
                result.append({**r,"card":c,"partners":pair,"key":r["name"]});continue
            result.append({**r,"card":c or {"name":r["name"],"unresolved":True},"key":r["name"]})
        return result
    lkey="languages_"+str(card["id"])+".json" if re.fullmatch(r"[a-fA-F0-9-]{36}",str(card["id"])) else None
    lc=edhrec.read(lkey) if lkey else None
    if lc and not force and time.time()-lc["at"]<7*86400:languages=lc["data"]
    else:
        try:
            languages=localized_names(api,card)
            if lkey and languages:edhrec.write(lkey,{"at":time.time(),"data":languages})
        except Exception:
            languages=lc["data"] if lc else [];warnings.append("Nomi multilingue non aggiornabili.")
    commanders=rows(data["commanders"],True);similar=rows(data["similar"])
    missing_count=sum(bool(r["card"].get("unresolved")) for r in commanders+similar)
    if missing_count:warnings.append(f"{missing_count} carte suggerite non risolte nel catalogo Scryfall.")
    return {"commanders":commanders,"similar":similar,"stats":data["stats"],"languages":languages,"source":source,"warnings":warnings,"url":"https://edhrec.com/cards/"+(data.get("page_slug") or slug(card["name"]))}

def cardtrader_link(edhrec,card):
    key="cardresearch_"+slug(card["name"])+".json"
    cached=edhrec.read(key)
    data=cached.get("data",{}) if cached else {}
    if not data.get("cardtrader_id"):
        try:data=card_page(edhrec,card)
        except Exception as exc:raise ValueError("CardTrader: collegamento EDHREC non disponibile.") from exc
        edhrec.write(key,{"at":time.time(),"data":data})
    ident=str(data.get("cardtrader_id") or "")
    if not ident.isdigit():raise ValueError("CardTrader: collegamento per questa carta non disponibile.")
    return "https://www.cardtrader.com/en/cards/"+ident

def search_cards(db,api,q,page=0,order="edhrec",direction="asc"):
    if order not in ("name","edhrec","cmc","eur","released") or direction not in ("asc","desc"):raise ValueError("Ordinamento non valido.")
    query=(f"({q.strip()}) " if q.strip() else "")+"game:paper"
    url=API+"/cards/search?"+urllib.parse.urlencode({"q":query,"unique":"cards","order":order,"dir":direction,"page":page+1})
    cards,nxt=api.search(query,url)
    result=[];fresh=[]
    for c in cards:
        old=db.find(c["name"])
        if old:result.append(old)
        else:fresh.append(c);result.append(c)
    if fresh:db.upsert(fresh)
    return result,page+1 if nxt else None


def card_salt(edhrec,card):
    """EDHREC's community rating, distinct from our heuristic deck saltness."""
    name=card["name"];key="cardresearch_"+slug(name)+".json"
    cached=edhrec.read(key)
    data=cached.get("data",{}) if cached else {}
    if not cached or time.time()-cached.get("at",0)>7*86400:
        try:
            data=card_page(edhrec,card)
            edhrec.write(key,{"at":time.time(),"data":data})
            cached={"at":time.time(),"data":data}
        except Exception:pass
    salt=data.get("stats",{}).get("salt")
    if not isinstance(salt,(int,float)) or not 0<=salt<=4:salt=None
    from services.power_model import features
    reasons=features(card)[4]
    return {"salt":salt,"source":"EDHREC","stale":bool(cached and time.time()-cached.get("at",0)>7*86400),"local_weight":round(sum(reasons.values()),2),"local_reasons":list(reasons)}
