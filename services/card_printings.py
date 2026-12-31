"""Official Scryfall printing gallery and per-deck visual choices."""
import json,re,time,urllib.parse
from core.catalog import API
from shared.card_preview import preview_metadata
VISUAL_FIELDS=("printing_id","images","face_names","art_crop","set","set_name","collector","artist","released_at","lang","url","rulings_uri","flavor_text")
def illustration_key(raw):
    """Scryfall artwork identity, independent of printing/set/language.
    For a two-face artwork, require both IDs so distinct backs stay distinct.
    Without reliable IDs do not merge on artist/name (false positives)."""
    faces=raw.get("card_faces") or []
    ids=[f.get("illustration_id") for f in faces]
    # When each face has its own image, a unique front is not sufficient.
    separate=bool(faces and not (raw.get("image_uris") or {}).get("png"))
    if ids and all(ids) and (len(ids)>1 or not raw.get("illustration_id")):
        return "art:"+"/".join(str(v) for v in ids)
    if not separate and raw.get("illustration_id"):
        return "art:"+str(raw["illustration_id"])
    return "print:"+str(raw["id"])

def group_printings(items,selected_id=None):
    """One representative per illustration, all editions retained as metadata."""
    groups={}
    for p in items:
        k=p.get("illustration_key") or "print:"+p["printing_id"]
        groups.setdefault(k,[]).append(p)
    result=[]
    for k,prints in groups.items():
        # Prefer the exact current printing, then English, then newest (API order).
        representative=next((p for p in prints if p["printing_id"]==selected_id),None)
        if representative is None:representative=next((p for p in prints if p.get("lang")=="en"),prints[0])
        editions=[{field:p.get(field,"") for field in ("printing_id","set","set_name","collector","lang","artist","released_at","url")} for p in prints]
        result.append({"key":k,"representative":representative,"editions":editions,"count":len(prints)})
    return result

def gallery_response(items,card,**extra):
    return {"printings":items,"groups":group_printings(items,card.get("printing_id")),**extra}

def printing(raw):
    faces=raw.get("card_faces") or []
    meta=preview_metadata(raw)
    image_sets=[raw.get("image_uris") or {}] if (raw.get("image_uris") or {}).get("png") else [f.get("image_uris") or {} for f in faces if (f.get("image_uris") or {}).get("png")]
    thumbs=[m.get("normal") or m.get("small") or m["png"] for m in image_sets]
    return {**meta,"thumbnails":thumbs,"printing_id":raw["id"],"illustration_key":illustration_key(raw),"art_crop":(raw.get("image_uris") or (faces[0].get("image_uris") if faces else {}) or {}).get("art_crop",""),
            "set":raw.get("set","").upper(),"set_name":raw.get("set_name",""),"collector":raw.get("collector_number",""),"artist":raw.get("artist") or " / ".join(dict.fromkeys(f.get("artist","") for f in faces if f.get("artist"))),
            "released_at":raw.get("released_at",""),"lang":raw.get("lang",""),"url":raw.get("scryfall_uri",""),"flavor_text":raw.get("flavor_text") or "\n".join(f.get("flavor_text","") for f in faces if f.get("flavor_text"))}
def cached(db,oid):
    rows=db.rows("SELECT data,updated FROM card_printings WHERE card_id=?",(oid,))
    return (json.loads(rows[0]["data"]),rows[0]["updated"]) if rows else ([],0)
def printings(db,api,card,force=False):
    oid=card["id"];old,updated=cached(db,oid)
    legacy=bool(old and any("illustration_key" not in p for p in old))
    if old and not legacy and not force and time.time()-updated<7*86400:return gallery_response(old,card,cached=True,stale=False)
    if not re.fullmatch(r"[a-fA-F0-9-]{36}",oid):return gallery_response([],card,error="Identità Oracle non disponibile.")
    url=API+"/cards/search?"+urllib.parse.urlencode({"q":"oracleid:"+oid,"unique":"prints","include_multilingual":"true","include_variations":"true","include_extras":"true","order":"released","dir":"desc"})
    found={};seen=set()
    try:
        for _ in range(100):
            if not url or url in seen:raise ValueError("Paginazione stampe incompleta.")
            seen.add(url);p=urllib.parse.urlsplit(url)
            if p.scheme!="https" or p.hostname!="api.scryfall.com":raise ValueError("URL Scryfall non valido.")
            page=api.request(url)
            for raw in page.get("data",[]):
                if raw.get("oracle_id")!=oid or not raw.get("id"):continue
                meta=printing(raw)
                if meta["images"]:found[meta["printing_id"]]=meta
            if not page.get("has_more"):break
            url=page.get("next_page")
        else:raise ValueError("Paginazione stampe incompleta.")
        if not found:raise ValueError("Nessuna stampa con immagine disponibile.")
        result=list(found.values())
        db.write("INSERT OR REPLACE INTO card_printings VALUES(?,?,?)",(oid,json.dumps(result,ensure_ascii=False),time.time()))
        return gallery_response(result,card,cached=False,stale=False)
    except Exception as exc:return gallery_response(old,card,cached=bool(old),stale=bool(old),error=("Cache precedente senza identificativi delle illustrazioni: aggiorna quando online. " if legacy else "")+str(exc))
def get_printing(db,oid,pid):
    return next((p for p in cached(db,oid)[0] if p["printing_id"]==pid),None)
def apply_printing(card,meta):
    return {**card,**{k:meta[k] for k in VISUAL_FIELDS if k in meta},"_deck_art":True}
def set_choice(con,did,oid,meta):
    if not con.execute("SELECT 1 FROM entries WHERE deck_id=? AND card_id=?",(did,oid)).fetchone():raise ValueError("Carta non presente nel mazzo.")
    if meta is None:con.execute("DELETE FROM deck_art WHERE deck_id=? AND card_id=?",(did,oid))
    else:con.execute("INSERT OR REPLACE INTO deck_art VALUES(?,?,?)",(did,oid,json.dumps(meta,ensure_ascii=False)))
    con.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
