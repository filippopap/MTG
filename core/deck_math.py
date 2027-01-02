"""Deterministic deck composition and exact random-draw analytics."""
from collections import Counter
from math import comb, sqrt
from core.mana_probability import mana_analysis, source_mask, mask

COLORS="WUBRGC"
BASIC={"plains":"W","island":"U","swamp":"B","mountain":"R","forest":"G"}
ROLES={"ramp":{"Ramp"},"draw":{"Pescata","Vantaggio carte"},"interaction":{"Counterspell","Spot removal","Rimozione di massa"}}

def _front(card):
    return card.get("type","").split(" // ")[0].split(" — ")[0].split()

def distribution(population, successes, draws):
    """Hypergeometric PMF, without replacement, expressed as percentages."""
    if not population:return []
    draws=min(draws,population)
    denominator=comb(population,draws)
    return [100*comb(successes,k)*comb(population-successes,draws-k)/denominator
            if k<=successes and draws-k<=population-successes else 0
            for k in range(draws+1)]

def at_least(population, successes, draws, minimum=1):
    if not population:return None
    return round(sum(distribution(population,successes,draws)[minimum:]),2)

def deck_math(entries):
    """Only supplied cards; commanders and other non-library zones excluded."""
    from core.card_tags import effective
    from services.deck_power import land_back
    main=[(c,q) for c,z,q in entries if z=="Mazzo" and q>0]
    n=sum(q for c,q in main)
    lands=modal=unknown=0
    sources=Counter({c:0 for c in COLORS})
    roles=Counter({r:0 for r in ROLES})
    mana=Counter()
    for c,q in main:
        front=_front(c)
        if "Land" in front:
            lands+=q
            source=source_mask(c)
            if not source:unknown+=q
            for color in COLORS:
                if source&mask(color):sources[color]+=q
        else:
            if land_back(c):modal+=q
            mana[max(0,float(c.get("cmc") or 0))]+=q
        tags=set(effective(c))
        for role,labels in ROLES.items():
            if labels&tags:roles[role]+=q
    m=sum(mana.values())
    mean=sum(v*q for v,q in mana.items())/m if m else None
    # Weighted order statistics without expanding copies into a long list.
    def kth(index):
        for value,count in sorted(mana.items()):
            if index<count:return value
            index-=count
        return 0
    med=(kth((m-1)//2)+kth(m//2))/2 if m else None
    deviation=sqrt(sum((v-mean)**2*q for v,q in mana.items())/m) if m else None
    rounds=lambda v:round(v,2) if v is not None else None
    opening=distribution(n,lands,7)
    return dict(mana=mana_analysis(entries,details=False),library=n,lands=lands,modal_lands=modal,unknown_land_sources=unknown,
        land_share=round(100*lands/n,2) if n else None,expected_opening_lands=round(min(7,n)*lands/n,2) if n else None,
        opening_lands=[round(p,2) for p in opening],opening_2_4=round(sum(opening[2:5]),2) if opening else None,
        land_at_least_3_by_9=at_least(n,lands,9,3),land_at_least_4_by_10=at_least(n,lands,10,4),
        mean_mv=rounds(mean),median_mv=rounds(med),mv_sd=rounds(deviation),
        low_mv_share=round(100*sum(q for v,q in mana.items() if v<=2)/m,2) if m else None,
        sources=dict(sources),source_opening={c:at_least(n,sources[c],7) for c in COLORS},
        roles=dict(roles),role_opening={r:at_least(n,roles[r],7) for r in ROLES})

def aggregate_deck_math(items, entries):
    """Equal-weight per-deck averages and card prevalence across selected decks."""
    keys=("land_share","expected_opening_lands","opening_2_4","land_at_least_3_by_9","land_at_least_4_by_10","mean_mv","median_mv","mv_sd","low_mv_share")
    averages={}
    for key in keys:
        values=[x[key] for x in items if x[key] is not None]
        averages[key]=round(sum(values)/len(values),2) if values else None
    scores=[x["mana"]["score"] for x in items if x["mana"]["score"] is not None]
    averages["mana_score"]=round(sum(scores)/len(scores),2) if scores else None
    prevalence=Counter(); names={}
    for deck in entries:
        found=set()
        for c,z,q in deck:
            if z not in ("Mazzo","Comandante") or q<=0 or "Basic" in _front(c) and "Land" in _front(c):continue
            found.add(c["id"]);names[c["id"]]=c["name"]
        prevalence.update(found)
    ranked=sorted(prevalence,key=lambda k:(-prevalence[k],names[k].casefold(),k))[:12]
    return dict(mana_scored=len(scores),decks=len(items),nonempty=sum(x["library"]>0 for x in items),averages=averages,
        common_cards=[{"name":names[k],"decks":prevalence[k],"percent":round(100*prevalence[k]/len(items),2)} for k in ranked])
