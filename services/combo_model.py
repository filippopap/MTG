"""Conservative, contextual evidence from Commander Spellbook. No network calls."""
import re
from collections import defaultdict
from core.collection_data import norm

def key(name):return norm(str(name).replace("’","'"))

def assess_combos(entries,remote=None):
    index={};qty=defaultdict(int);cmd=set()
    for c,z,q in entries:
        if z not in ("Mazzo","Comandante") or q<=0:continue
        ident=c["id"];qty[ident]+=q
        if z=="Comandante":cmd.add(ident)
        for n in [c["name"],*c["name"].split(" // "),*(c.get("aliases") or [])]:index[key(n)]=c
    complete=[];near=[];seen=set()
    for v in [*(remote or {}).get("combos",[]),*(remote or {}).get("near_combos",[])]:
        if not v.get("uses") or v.get("templates"):continue
        token=v.get("id") or tuple(sorted(key(u["name"]) for u in v["uses"]))
        if token in seen:continue
        seen.add(token);missing=[];ids=set();cost=0;pieces=0;invalid=False;used=defaultdict(int)
        for u in v["uses"]:
            c=index.get(key(u["name"]));n=max(1,int(u.get("quantity",1)));pieces+=n
            if u.get("must_be_commander") and (not c or c["id"] not in cmd):invalid=True;break
            if c:
                ident=c["id"];ids.add(ident);used[ident]+=n
                absent=max(0,min(n,used[ident]-qty[ident]))
                cost+=float(c.get("mv",c.get("cmc",3)) or 0)*n
            else:absent=n;cost+=3*n
            if absent:missing.append({"name":u["name"],"quantity":absent})
        if invalid:continue
        results=" ".join(v.get("results",[])).lower()
        decisive=bool(re.search(r"win the game|wins the game|opponents? lose the game|infinite (?:damage|life loss|mill|combat phases)|near-infinite (?:damage|life loss)",results))
        engine=bool(re.search(r"infinite|unbounded|lock|extra turns",results))
        mana=sum(int(s) if s.isdigit() else 2 if s.upper()=="X" else 1 for s in re.findall(r"\{([^}]+)\}",str(v.get("mana") or "")))
        difficulty=1+.12*bool(v.get("notable_prerequisites"))+.08*sum(bool(u.get("states")) for u in v["uses"])
        efficiency=round(min(1,(1 if decisive else .48 if engine else .22)*(2/max(2,pieces))**1.25*(7/max(7,cost+mana))/difficulty),3)
        missing_count=sum(m["quantity"] for m in missing)
        row={**v,"missing":missing,"missing_count":missing_count,"missing_percent":round(100*missing_count/max(1,pieces),2),"present_ids":sorted(ids),"efficiency":efficiency,"decisive":decisive,"pieces":pieces,"estimated_mana":round(cost+mana,1)}
        if not missing:complete.append(row)
        elif ids and missing_count<=2:near.append(row)
    complete.sort(key=lambda c:-c["efficiency"]);near.sort(key=lambda c:(c["missing_count"]/c["pieces"],c["missing_count"],-c["efficiency"]))
    # Related variants sharing pieces don't stack into unlimited power.
    groups=[];used=set()
    for c in complete:
        ids=set(c["present_ids"])
        if ids&used:continue
        groups.append(c["efficiency"]);used.update(ids)
    score=min(1,sum(v*(.65**i) for i,v in enumerate(groups)))
    return complete,near,score

def collection_completion(db,near,counts):
    """Return whether the viewer owns every required missing copy, via local indexes."""
    if counts is None:
        for c in near:c["collection_completable"]=None
        return near
    if not near:return near
    names=sorted({key(m["name"]) for c in near for m in c.get("missing",[])})
    exact=defaultdict(set);aliases=defaultdict(set)
    with db.connect() as con:
        for i in range(0,len(names),300):
            batch=names[i:i+300];marks=",".join("?" for _ in batch)
            for r in con.execute(f"SELECT key,id FROM cards WHERE key IN ({marks})",batch):exact[r["key"]].add(r["id"])
            for r in con.execute(f"SELECT key,card_id FROM aliases WHERE key IN ({marks})",batch):aliases[r["key"]].add(r["card_id"])
    for c in near:
        required=defaultdict(int);resolved=True
        for m in c.get("missing",[]):
            n=key(m["name"]);ids=exact.get(n) or aliases.get(n,set())
            if len(ids)!=1:resolved=False;continue
            required[next(iter(ids))]+=m["quantity"]
        c["collection_completable"]=bool(resolved and required and all(counts.get(oid,0)>=q for oid,q in required.items()))
    return near

def wincons(entries,complete):
    rows=[]
    for c,z,q in entries:
        if z not in ("Mazzo","Comandante") or q<=0:continue
        o=(c.get("oracle") or "").lower()
        for pattern,label,certainty in [
            (r"you win the game|each opponent loses the game","Vittoria alternativa","Esplicita"),
            (r"each opponent (?:loses|takes) (?:x|that much|that many|[0-9]+) (?:life|damage)|deals [^.]+ damage to each opponent","Danno / perdita di vita globale","Potenziale"),
            (r"additional combat phase|creatures you control get \+\d+/\+\d+[^.]*trample|double the power of each","Chiusura in combattimento","Potenziale"),
            (r"(?:each|target) opponent mills|each opponent puts [^.]+ library into","Macinazione avversaria","Potenziale"),
            (r"poison counters?|toxic [2-9]|infect","Veleno","Potenziale"),
            (r"take (?:an|one|two|three|\d+) extra turns?","Turni extra","Potenziale")]:
            if re.search(pattern,o):rows.append({"label":label,"cards":[c["name"]],"card_ids":[c["id"]],"certainty":certainty})
    for v in complete:
        if v["decisive"] or any("infinite" in r.lower() or "lock" in r.lower() for r in v.get("results",[])):
            rows.append({"label":" / ".join(v["results"]),"cards":[u["name"] for u in v["uses"]],"card_ids":v["present_ids"],"certainty":"Combo decisiva" if v["decisive"] else "Motore / lock (non necessariamente vittoria)","link":v.get("link")})
    return rows
