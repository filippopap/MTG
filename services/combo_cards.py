"""Resolve visible combo participants without scanning printing prices."""
from core.catalog import API,compact
from services.combo_model import key
from shared.card_display import PRICE_KEYS

def resolve_combo_cards(db,api,names):
    names=list(dict.fromkeys(names));cards={};unresolved=[]
    for name in names:
        card=db.find(name)
        if card:cards[name]=card
        else:unresolved.append(name)
    error=None
    # Scryfall collection: a single request for up to 75 identifiers.
    for i in range(0,len(unresolved),75):
        group=unresolved[i:i+75]
        try:
            raw=api.request(API+"/cards/collection",{"identifiers":[{"name":n} for n in group]})
            found=[compact(c) for c in raw.get("data",[]) if c.get("id") and c.get("name")]
            index={}
            for c in found:
                # A single printing is not a verified minimum across reprints.
                for field in PRICE_KEYS:
                    c["printing_"+field]=c.get(field);c[field]=None
                c["market_checked_at"]=0
                for alias in [c["name"],*c["name"].split(" // "),*(c.get("aliases") or [])]:
                    if alias:index[key(alias)]=c
            matched={n:index[key(n)] for n in group if key(n) in index}
            if matched:db.upsert(list({c["id"]:c for c in matched.values()}.values()))
            for n,c in matched.items():cards[n]=c
        except Exception:
            error="Impossibile recuperare alcune immagini da Scryfall. Riprova."
    return {"cards":cards,"unresolved":[n for n in names if n not in cards],"error":error}
