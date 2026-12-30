"""Bounded local Commander swap suggestions. Never claims actual win-rate gains."""
from collections import Counter
from core.deck_legality import validate_deck
from core.collection_data import identity,copy_limit,type_front
from services.deck_power import evaluate

SOURCES=("Sideboard","Maybeboard","Collezione")
MAX_CANDIDATES=40
MAX_CUTS=30
def score(entries):
    a=evaluate(entries,"Commander",None)
    return a["power"] if a else None

def rank_card(card):
    a=evaluate([(card,"Mazzo",1)],"Commander",None)
    t=a["counts"];return t["ramp"]*1.35+t["draw"]*1.25+t["interaction"]*1.1+t["tutors"]+len(a["gc"])*1.4-float(card.get("cmc") or 0)*.05

def swap(entries,add,cut,source,owned=None):
    if source not in SOURCES:raise ValueError("Origine non valida.")
    if add["id"]==cut["id"]:raise ValueError("Scegli carte differenti.")
    data={(c["id"],z):[c,q] for c,z,q in entries}
    a=(add["id"],"Mazzo");b=(cut["id"],"Mazzo")
    if b not in data:raise ValueError("Carta da tagliare non presente nel Main.")
    if source=="Collezione":
        used=sum(q for c,z,q in entries if c["id"]==add["id"] and z in ("Mazzo","Comandante","Sideboard","Companion"))
        if (owned or {}).get(add["id"],0)<=used:raise ValueError("Nessuna copia disponibile in collezione.")
    else:
        src=(add["id"],source)
        if src not in data:raise ValueError("Carta non presente nella zona selezionata.")
        data[src][1]-=1
    data[b][1]-=1
    for card,key in ((add,a),(cut,(cut["id"],"Maybeboard" if source=="Collezione" else source))):
        data.setdefault(key,[card,0])[1]+=1
    return [(v[0],z,v[1]) for (_,z),v in data.items() if v[1]>0]

def suggest(entries,candidates,source,owned=None):
    if validate_deck(entries,"Commander")["status"]!="legal":raise ValueError("Completa prima un mazzo Commander senza problemi di legalità rilevati.")
    base=score(entries)
    if base is None:raise ValueError("Power locale non calcolabile.")
    cmds=[c for c,z,q in entries if z=="Comandante"];colors=set(identity(cmds))
    current=Counter()
    for c,z,q in entries:
        if z in ("Mazzo","Comandante"):current[c["id"]]+=q
    eligible=[c for c in candidates if c.get("legalities",{}).get("commander")=="legal" and set(c.get("colors","")).issubset(colors) and current[c["id"]]<copy_limit(c,"Commander") and "Land" not in type_front(c).split(" — ")[0]]
    cuts=[c for c,z,q in entries if z=="Mazzo" and "Land" not in type_front(c).split(" — ")[0]]
    ranked=sorted(eligible,key=lambda c:(-rank_card(c),c["name"]))[:MAX_CANDIDATES]
    cuts=sorted(cuts,key=lambda c:(rank_card(c),c["name"]))[:MAX_CUTS]
    edges=[]
    for add in ranked:
        for cut in cuts:
            if add["id"]==cut["id"]:continue
            try:new=swap(entries,add,cut,source,owned)
            except ValueError:continue
            if validate_deck(new,"Commander")["status"]!="legal":continue
            value=score(new)
            if value is not None and value>base:
                edges.append((value,add,cut))
    # Prefer the largest individual gains, with distinct adds and cuts.
    # No card can participate in two simultaneous proposals, even as the opposite action.
    out=[];used=set();before=evaluate(entries,"Commander")
    for value,add,cut in sorted(edges,key=lambda r:(-r[0],r[1]["name"].casefold(),r[2]["name"].casefold(),r[1]["id"],r[2]["id"])):
        if add["id"] in used or cut["id"] in used:continue
        used.update((add["id"],cut["id"]))
        after=evaluate(swap(entries,add,cut,source,owned),"Commander")
        gains=[f"{label}: +{round(after['components'][label]-old,2):g}" for label,old in before["components"].items() if after["components"][label]>old]
        losses=[f"{label}: {round(after['components'][label]-old,2):g}" for label,old in before["components"].items() if after["components"][label]<old]
        benefit="; ".join(gains) or "aumento del punteggio complessivo"
        explanation=f"Nello scambio con {add['name']}, la stima locale migliora di {round(value-base,2):g} ({benefit})."
        if losses:explanation+=" Compromessi: "+"; ".join(losses)+"."
        cut_metrics=evaluate([(cut,"Mazzo",1)],"Commander")
        supported=[k for k,n in cut_metrics["counts"].items() if n]
        if not supported and not cut_metrics["gc"]:explanation+=" Il modello non rileva in questa carta ramp, pescata, interazione, tutor o Game Changer."
        else:explanation+=" Il taglio è proposto per il vantaggio netto dello scambio, non perché la carta sia necessariamente debole."
        out.append({"add":{"id":add["id"],"name":add["name"]},"cut":{"id":cut["id"],"name":cut["name"]},"before":base,"after":value,"delta":round(value-base,2),"cut_reason":explanation,"add_reason":f"Al posto di {cut['name']}: {benefit}. Incremento stimato +{round(value-base,2):g}."})
        if len(out)>=15:break
    return {"base":base,"suggestions":out,"tested_candidates":len(ranked),"eligible":len(eligible),"tested_cuts":len(cuts)}
