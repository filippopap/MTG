"""Offline composition checks against the cached Scryfall legalities.
Maybeboard is never part of the active list. For Commander/Brawl, sideboard
is a planning area in Studio; it is not included in the active game list.
"""
from collections import Counter
from core.collection_data import (FORMAT_KEYS, commander_group_valid, identity,
    copy_limit, is_legendary_creature, type_front, ability)

def validate_deck(entries,fmt):
    key=FORMAT_KEYS.get(fmt)
    if not key:return {"status":"unchecked","issues":[],"unknown":[]}
    singleton=fmt in ("Commander","Brawl")
    main=[(c,z,q) for c,z,q in entries if z=="Mazzo"]
    commands=[(c,z,q) for c,z,q in entries if z=="Comandante"]
    companions=[(c,z,q) for c,z,q in entries if z=="Companion"]
    side=[(c,z,q) for c,z,q in entries if z=="Sideboard"]
    total=sum(q for _,_,q in main+commands)
    issues=[];unknown=[]
    active=main+commands+companions+(side if not singleton else [])
    if singleton:
        if total!=100:issues.append(f"{total}/100 carte (Main + Commander).")
        cmd_qty=sum(q for _,_,q in commands)
        commanders=[c for c,z,q in commands for _ in range(min(q,3))]
        valid=cmd_qty<=2 and commander_group_valid(commanders) if fmt=="Commander" else cmd_qty==1 and bool(commanders) and (is_legendary_creature(commanders[0]) or ("Legendary" in type_front(commanders[0]) and "Planeswalker" in type_front(commanders[0])))
        if not valid:issues.append("Comandante o coppia di comandanti non valida.")
        else:
            colors=set(identity(commanders))
            for c,z,q in active:
                if not set(c.get("colors","")).issubset(colors):issues.append(f"{c['name']}: identità colore non compatibile.")
    else:
        n=sum(q for _,_,q in main)
        if n<60:issues.append(f"{n}/60 carte minime nel Main.")
        if commands:issues.append("La zona Commander non è prevista nel formato.")
        if sum(q for _,_,q in side)>15:issues.append("Sideboard oltre 15 carte.")
    if sum(q for _,_,q in companions)>1:issues.append("Più di un Companion.")
    for c,z,q in companions:
        if not ability(c,"companion"):issues.append(f"{c['name']}: non è un Companion.")
    quantities=Counter();cards={}
    for c,z,q in active:
        quantities[c["id"]]+=q;cards[c["id"]]=c
    for cid,c in cards.items():
        name=c["name"];legality=c.get("legalities",{}).get(key)
        if legality in ("banned","not_legal","suspended") or legality=="restricted" and fmt!="Vintage":
            issues.append(f"{name}: carta non legale ({legality}).")
        elif legality not in ("legal","restricted"):unknown.append(f"{name}: legalità non disponibile.")
        if quantities[cid]>copy_limit(c,fmt):issues.append(f"{name}: {quantities[cid]} copie oltre il limite consentito.")
    return {"status":"illegal" if issues else "unknown" if unknown else "legal","issues":list(dict.fromkeys(issues)),"unknown":list(dict.fromkeys(unknown))}
