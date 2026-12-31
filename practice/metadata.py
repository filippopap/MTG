"""Shared tabletop metadata upgrades: printed loyalty and token artwork."""
from __future__ import annotations
import json,re
from practice.tokens import fetch_related,NAMES_IT
from core.collection_data import norm

def printed_loyalty(card):
    head=card.get("type","").split(" // ")[0].split(" — ")[0]
    if "Planeswalker" not in head.split():return None
    raw=card.get("loyalty")
    if raw is None:return None
    s=str(raw).strip()
    return int(s) if re.fullmatch(r"[0-9]+",s) else None

def is_planeswalker(card):
    return "Planeswalker" in card.get("type","").split(" // ")[0].split(" — ")[0].split()

def loyalty_missing(card):
    return is_planeswalker(card) and "loyalty" not in card

def hydrate_loyalty(db,api,entries,progress=lambda _:None):
    """Fetch old planeswalker metadata once, matching the original printing if known."""
    missing={c["id"]:c for c,z,q in entries if loyalty_missing(c)}
    if not missing:return entries,[c["name"] for c,z,q in entries if is_planeswalker(c) and printed_loyalty(c) is None]
    progress("Caricamento loyalty originale dei planeswalker…")
    missing={k:db.find(c["name"]) or c if c.get("_deck_art") else c for k,c in missing.items()}
    ids=[{"id":c["printing_id"]} if c.get("printing_id") else {"name":c["name"]} for c in missing.values()]
    try:resolved=api.resolve_identifiers(ids)
    except Exception:resolved=[]
    updates={}
    for c in (resolved if isinstance(resolved,(list,tuple)) else []):
        old=missing.get(c.get("id"))
        if old is None or "loyalty" not in c:continue
        if old.get("printing_id") and c.get("printing_id")!=old["printing_id"]:continue
        latest=db.find(old["name"]) or old
        # The catalog may have been refreshed during the lookup.
        if latest.get("printing_id") and c.get("printing_id")!=latest["printing_id"]:continue
        newer={**latest,"loyalty":c["loyalty"]};updates[old["id"]]=newer
    if updates:db.upsert(updates.values())
    result=[({**c,"loyalty":updates[c["id"]]["loyalty"]} if c.get("_deck_art") and c["id"] in updates else updates.get(c["id"],c),z,q) for c,z,q in entries]
    return result,list(dict.fromkeys(c["name"] for c,z,q in result if is_planeswalker(c) and printed_loyalty(c) is None))

def token_name(name):
    key=norm(name)
    return next((english.title() for english,it in NAMES_IT.items() if norm(it)==key),name.strip())

def token_rules(text):
    # Oracle often inserts reminder text inside an ability, and uses
    # "this creature" where the creating card says "this token".
    text=re.sub(r"\([^)]*\)"," ",norm(text).replace("’","'").replace("‘","'"))
    text=re.sub(r"\bthis (?:token|creature|permanent)\b","this object",text)
    text=re.sub(r"\band\b"," ",text)
    return " ".join(re.sub(r"[^\w']+"," ",text).split())

def token_matches(spec,card):
    if "Token" not in card.get("type",""):return False
    if norm(token_name(spec["name"]))!=norm(card.get("name","")):return False
    requested=spec.get("pt","").strip()
    if "Creature" in card.get("type","") and requested and not any(x in requested.upper() for x in ("X","*")) and requested!=card.get("pt",""):return False
    if "colors" in spec and set(spec["colors"])!=set(card.get("colors","")):return False
    types=("Creature","Artifact","Enchantment","Land","Planeswalker","Battle")
    a={t for t in types if t in spec.get("type","").split(" — ")[0].split()}
    b={t for t in types if t in card.get("type","").split(" — ")[0].split()}
    if a and a!=b:return False
    # Explicit ability must appear on the exact token; prefer matching rules text.
    rule=token_rules(spec.get("oracle",""))
    if rule and rule not in token_rules(card.get("oracle","")):return False
    return bool(card.get("images") and card.get("id"))

def resolve_token_art(service,spec,source=None):
    """Prefer Scryfall linked prints, then exact-name token search; cache positives only."""
    exact=spec.get("metadata") or {}
    if exact.get("images") and exact.get("id"):return exact
    src=source or {}
    search_spec={k:spec[k] for k in ("name","pt","type","colors","oracle") if k in spec}
    key=json.dumps([src.get("printing_id") or src.get("id"),search_spec],sort_keys=True,ensure_ascii=False)
    path=service.cachepath("token_art",key,".json")
    cached=service.read_json(path)
    if cached and token_matches(spec,cached):return cached
    found=[]
    if src.get("id") or src.get("name"):
        try:found=[s["metadata"] for s in fetch_related(src,service.api) if s.get("metadata")]
        except Exception:pass
    matching=next((c for c in found if token_matches(spec,c)),None)
    if matching is None:
        # Fixed endpoint with encoded parameters; no client-supplied URL.
        name=token_name(spec["name"]).replace('"',"").replace("\n"," ").replace("\r"," ")
        try:
            cards,next_page=service.api.search('t:token include:extras !"'+name+'"')
            matching=next((c for c in cards if token_matches(spec,c)),None)
            for _ in range(3):
                if matching or not next_page:break
                cards,next_page=service.api.search("",next_page)
                matching=next((c for c in cards if token_matches(spec,c)),None)
        except Exception:pass
    if matching:
        service.write_json(path,matching)
    return matching

def apply_token_art(piece,metadata):
    """Keep the live token's chosen name/PT, tapped state and counters."""
    if not metadata:return False
    for key in ("id","printing_id","images","rulings_uri","face_names","url","set","collector"):
        if key in metadata:piece.card[key]=metadata[key]
    if not piece.card.get("oracle"):piece.card["oracle"]=metadata.get("oracle","")
    if not piece.card.get("colors"):piece.card["colors"]=metadata.get("colors","")
    piece.card["id"]=metadata.get("printing_id") or metadata.get("id")
    piece.card["is_token"]=True
    return bool(piece.card.get("images"))
