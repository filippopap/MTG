"""Exact land-only payment probabilities with distinct sources, no replacement.

Every included land produces one mana from its declared alternatives. No ramp,
fetch sequencing, extra land drops, cost reductions or conditional mana rules.
Unsupported costs and excessively complex state spaces are explicitly unavailable.
"""
from collections import Counter
from functools import lru_cache
from math import comb
import re

COLORS="WUBRGC"
BASIC=dict(zip(("plains","island","swamp","mountain","forest"),COLORS))
MAX_TURN=12
MAX_PIPS=8
MAX_STATES=60000

def land_front(c):
    return "Land" in (c.get("type") or "").split(" // ")[0].split(" — ")[0].split()

def mask(colors):
    return sum(1<<i for i,c in enumerate(COLORS) if c in colors)

def source_mask(c):
    if not land_front(c):return 0
    typ=(c.get("type") or "").split(" // ")[0].partition(" — ")[2].lower().split()
    colors=set(c.get("produced_mana") or ())
    colors.update(BASIC[t] for t in typ if t in BASIC)
    # Legacy cached cards without metadata: infer simple mana-producing TAP effects.
    if not colors:
        oracle=re.sub(r"\([^)]*\)","",(c.get("oracle") or "").upper()).split("\n\n")[0]
        for line in oracle.splitlines():
            if re.match(r"^\{T\}:\s*ADD\b",line):
                colors.update(re.findall(r"\{([WUBRGC])\}",line))
                if re.search(r"MANA OF ANY (?:ONE )?COLOU?R",line):colors.update("WUBRG")
    return mask(colors)

def source_groups(entries, exclude_tapped=False):
    counts=Counter()
    for c,z,q in entries:
        if z!="Mazzo" or q<=0 or not land_front(c):continue
        if exclude_tapped and re.search(r"enters(?: the battlefield)? tapped",re.sub(r"\([^)]*\)","",c.get("oracle") or ""),re.I):continue
        m=source_mask(c)
        if m:counts[m]+=q
    return tuple(sorted(counts.items()))

def parse_cost(mana):
    """Fixed generic + colored/colorless/hybrid one-mana pips; first face only."""
    s=(mana or "").split(" // ")[0].strip().upper()
    if not s:return None
    symbols=re.findall(r"\{([^}]+)\}",s)
    if "".join("{"+x+"}" for x in symbols)!=s:return None
    generic=0;pips=[]
    for symbol in symbols:
        if symbol.isdigit():generic+=int(symbol)
        elif symbol in COLORS and len(symbol)==1:pips.append(mask(symbol))
        elif re.fullmatch(r"[WUBRGC]/[WUBRGC]",symbol):pips.append(mask(symbol.split("/")))
        else:return None
    if len(pips)>MAX_PIPS or generic+len(pips)>MAX_TURN:return None
    return generic,tuple(sorted(pips))

@lru_cache(maxsize=256)
def _pip_filters(pips):
    # Bit i of a reachability integer represents the subset encoded by i.
    return tuple(sum(1<<s for s in range(1<<len(pips)) if not s&(1<<i)) for i in range(len(pips)))

@lru_cache(maxsize=8192)
def _advance(pips, reach, source):
    out=reach
    for i,allowed in enumerate(pips):
        if source&allowed:out|=(reach&_pip_filters(pips)[i])<<(1<<i)
    return out

@lru_cache(maxsize=8192)
def probability(population, groups, cost, turn, draws):
    """Percent exact; return None only for unsupported/invalid/too-complex cases."""
    if cost is None or population<=0 or not 1<=turn<=MAX_TURN:return None
    generic,pips=cost;required=generic+len(pips)
    if required>turn:return 0.
    if not required:return 100.
    draws=min(draws,population)
    if required>draws:return 0.
    land_count=sum(q for _,q in groups)
    if land_count>population:return None
    if required>land_count:return 0.
    denom=comb(population,draws)
    if not pips:
        return 100*sum(comb(land_count,k)*comb(population-land_count,draws-k)
            for k in range(required,min(land_count,draws)+1) if draws-k<=population-land_count)/denom
    # Merge sources equivalent for the tested cost, but keep nonmatching lands
    # as payment for generic symbols. Land count is a separate constraint.
    union=0
    for p in pips:union|=p
    merged=Counter()
    for source,q in groups:merged[source&union]+=q
    full=1<<((1<<len(pips))-1)
    dp={(0,1):1}
    for source,count in sorted(merged.items()):
        nxt=Counter()
        for (used,reach),weight in dp.items():
            state=reach
            for k in range(min(count,draws-used)+1):
                # Once the full colored cost is payable, all other matching states
                # are equivalent; keep only the absorbing success marker.
                if state&full:state=full
                nxt[(used+k,state)]+=weight*comb(count,k)
                if len(nxt)>MAX_STATES:return None
                if state!=full:state=_advance(pips,state,source)
        dp=nxt
    rest=population-land_count
    favorable=sum(w*comb(rest,draws-used) for (used,reach),w in dp.items()
                  if used>=required and reach&full and 0<=draws-used<=rest)
    return 100*favorable/denom

def mana_analysis(entries,turn=None,exclude_tapped=False,first_draw=True,details=True):
    """Quantity-weighted Main score and per-cost/card rows; Commander separately."""
    n=sum(q for c,z,q in entries if z=="Mazzo" and q>0)
    groups=source_groups(entries,exclude_tapped)
    rows=[];weighted=0.;covered=total=0;commanders=[]
    for c,z,q in entries:
        if z not in ("Mazzo","Comandante") or q<=0 or land_front(c):continue
        raw=(c.get("mana") or "").split(" // ")[0]
        cost=parse_cost(raw)
        natural=max(1,cost[0]+len(cost[1])) if cost is not None else None
        t=turn if turn is not None else natural
        draws=7+t-(not first_draw) if t else 0
        pct=probability(n,groups,cost,t,draws) if t else None
        if z=="Mazzo":
            total+=q
            if pct is not None:weighted+=q*pct;covered+=q
        else:commanders.append(pct)
        if details:rows.append(dict(name=c.get("name",""),cost=raw,quantity=q,zone=z,turn=t,
                            probability=round(pct,2) if pct is not None else None))
    # No score when nothing is supported; coverage is reported separately.
    score=round(weighted/covered,2) if covered else None
    return dict(library=n,usable_lands=sum(q for _,q in groups),score=score,covered=covered,total=total,
                commander_probability=round(min(p for p in commanders if p is not None),2)
                if commanders and all(p is not None for p in commanders) else None,
                cards=sorted(rows,key=lambda x:(x["probability"] is None,x["probability"] or 0,x["name"])),
                turn=turn,exclude_tapped=exclude_tapped,first_draw=first_draw)
