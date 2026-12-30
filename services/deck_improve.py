"""Bounded local Commander swap suggestions. Never claims actual win-rate gains."""
from collections import Counter
from core.deck_legality import validate_deck
from core.collection_data import identity,copy_limit,type_front,norm
from services.deck_power import evaluate
from services.power_model import measure

SOURCES=("Sideboard","Maybeboard","Collezione")
MAX_CANDIDATES=40
MAX_CUTS=30
def score(entries,remote=None):
    a=evaluate(entries,"Commander",remote)
    return a["power"] if a else None

def adjusted(entries,card,delta):
    """Marginal ranking only; no legality assumption for 99/101-card snapshots."""
    data={(c["id"],z):[c,q] for c,z,q in entries}
    key=(card["id"],"Mazzo")
    data.setdefault(key,[card,0])[1]+=delta
    return [(v[0],z,v[1]) for (_,z),v in data.items() if v[1]>0]

def snapshot_scores(entries,remote=None):
    a=measure(entries,remote)
    return {k:a[k] for k in ("value","synergy","saltness","components","themes","model_version")}

def simulate(entries,pairs,source,owned=None,remote=None):
    if not 1<=len(pairs)<=15:raise ValueError("Seleziona da 1 a 15 scambi.")
    used=set();result=entries
    if validate_deck(entries,"Commander")["status"]!="legal":raise ValueError("Mazzo iniziale non legale.")
    for add,cut in pairs:
        if add["id"] in used or cut["id"] in used or add["id"]==cut["id"]:raise ValueError("Ogni carta può partecipare a un solo scambio.")
        if "Land" in type_front(add).split(" — ")[0] or "Land" in type_front(cut).split(" — ")[0]:raise ValueError("Le terre sono escluse dagli scambi.")
        used.update((add["id"],cut["id"]))
        result=swap(result,add,cut,source,owned)
    if validate_deck(result,"Commander")["status"]!="legal":raise ValueError("La combinazione non è legale.")
    before,after=snapshot_scores(entries,remote),snapshot_scores(result,remote)
    return result,{"before":before,"after":after,"delta":round(after["value"]-before["value"],2),"improves":after["value"]>before["value"],"count":len(pairs)}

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

def protected_combo_cards(entries,remote):
    """Preserve cards in complete, explicit cached combos; skip template guesses."""
    index={}
    for c,z,q in entries:
        if z in ("Mazzo","Comandante"):
            for name in [c["name"],*(c.get("aliases") or []),*c["name"].split(" // ")]:
                if name:index[norm(name.replace("’","'"))]=c["id"]
    protected=set()
    for combo in (remote or {}).get("combos",[]):
        if combo.get("templates"):continue
        names=[norm(u["name"].replace("’","'")) for u in combo.get("uses",[]) if u.get("name")]
        if len(names)>=2 and all(n in index for n in names):protected.update(index[n] for n in names)
    return protected

def suggest(entries,candidates,source,owned=None,remote=None,community=None):
    if validate_deck(entries,"Commander")["status"]!="legal":raise ValueError("Completa prima un mazzo Commander senza problemi di legalità rilevati.")
    before=measure(entries,remote);base=before["value"]
    if base is None:raise ValueError("Power locale non calcolabile.")
    cmds=[c for c,z,q in entries if z=="Comandante"];colors=set(identity(cmds))
    current=Counter()
    for c,z,q in entries:
        if z in ("Mazzo","Comandante"):current[c["id"]]+=q
    eligible=[c for c in candidates if c.get("legalities",{}).get("commander")=="legal" and set(c.get("colors","")).issubset(colors) and current[c["id"]]<copy_limit(c,"Commander") and "Land" not in type_front(c).split(" — ")[0]]
    protected=protected_combo_cards(entries,remote);community=community or {}
    cuts=[c for c,z,q in entries if z=="Mazzo" and "Land" not in type_front(c).split(" — ")[0] and c["id"] not in protected]
    def empirical(c):return community.get(norm(c["name"]),0)
    # Rank by the marginal change to the actual deck (including themes, commander
    # and all other model factors); evaluate each shortlisted full swap again.
    ranked=sorted(eligible,key=lambda c:(-measure(adjusted(entries,c,1),remote)["value"],-empirical(c),c["name"]))[:MAX_CANDIDATES]
    cuts=sorted(cuts,key=lambda c:(-measure(adjusted(entries,c,-1),remote)["value"],empirical(c),c["name"]))[:MAX_CUTS]
    edges=[]
    for add in ranked:
        for cut in cuts:
            if add["id"]==cut["id"]:continue
            try:new=swap(entries,add,cut,source,owned)
            except ValueError:continue
            if validate_deck(new,"Commander")["status"]!="legal":continue
            value=measure(new,remote)["value"]
            if value is not None and value>base:
                edges.append((value,add,cut))
    # Prefer the largest individual gains, with distinct adds and cuts.
    # No card can participate in two simultaneous proposals, even as the opposite action.
    out=[];used=set()
    for value,add,cut in sorted(edges,key=lambda r:(-r[0],-(empirical(r[1])-empirical(r[2])),r[1]["name"].casefold(),r[2]["name"].casefold(),r[1]["id"],r[2]["id"])):
        if add["id"] in used or cut["id"] in used:continue
        used.update((add["id"],cut["id"]))
        after=measure(swap(entries,add,cut,source,owned),remote)
        gains=[f"{label}: +{round(after['components'][label]-old,2):g}" for label,old in before["components"].items() if after["components"][label]>old]
        losses=[f"{label}: {round(after['components'][label]-old,2):g}" for label,old in before["components"].items() if after["components"][label]<old]
        benefit="; ".join(gains) or "aumento del punteggio complessivo"
        explanation=f"Nello scambio con {add['name']}, la stima locale migliora di {round(value-base,2):g} ({benefit})."
        new_combos={str(c["id"]):c for c in after["combo_evaluation"]["complete"]}
        old_ids={str(c["id"]) for c in before["combo_evaluation"]["complete"]}
        for k in new_combos.keys()-old_ids:
            c=new_combos[k];explanation+=" Completa combo: "+" + ".join(u["name"] for u in c["uses"])+" ("+", ".join(c["results"])+")."
        if losses:explanation+=" Compromessi: "+"; ".join(losses)+"."
        old_fit=before["affinity"].get(cut["id"],0);new_fit=after["affinity"].get(add["id"],0)
        if new_fit>old_fit:explanation+=f" Affinità con le altre carte/comandante: {old_fit*100:.0f}% → {new_fit*100:.0f}%."
        old_themes={t["name"]:t["strength"] for t in before["themes"]}
        improved=[t["name"] for t in after["themes"] if t["strength"]>old_themes.get(t["name"],0)]
        if improved:explanation+=" Temi rafforzati: "+", ".join(improved[:4])+"."
        add_edh=community.get(norm(add["name"]));cut_edh=community.get(norm(cut["name"]))
        if add_edh is not None or cut_edh is not None:
            explanation+=" EDHREC (cache comandante, sinergia %): "+(f"{cut_edh:+.1f}%" if cut_edh is not None else "n/d")+" → "+(f"{add_edh:+.1f}%" if add_edh is not None else "n/d")+"."
        explanation+=" Vantaggio stimato, non prova che la carta tagliata sia debole."
        out.append({"add":{"id":add["id"],"name":add["name"]},"cut":{"id":cut["id"],"name":cut["name"]},"before":base,"after":value,"delta":round(value-base,2),"cut_reason":explanation,"add_reason":f"Al posto di {cut['name']}: {benefit}. Incremento stimato +{round(value-base,2):g}.","synergy_before":before["synergy"],"synergy_after":after["synergy"]})
        if len(out)>=15:break
    return {"base":base,"baseline":snapshot_scores(entries,remote),"suggestions":out,"tested_candidates":len(ranked),"eligible":len(eligible),"tested_cuts":len(cuts),"protected_combo_cards":len({c["id"] for c,z,q in entries if z=="Mazzo" and c["id"] in protected}),"edhrec_affinity_available":bool(community)}
