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
        row={**v,"missing":missing,"present_ids":sorted(ids),"efficiency":efficiency,"decisive":decisive,"pieces":pieces,"estimated_mana":round(cost+mana,1)}
        if not missing:complete.append(row)
        elif ids and sum(m["quantity"] for m in missing)<=2:near.append(row)
    complete.sort(key=lambda c:-c["efficiency"]);near.sort(key=lambda c:(sum(m["quantity"] for m in c["missing"]),-c["efficiency"]))
    # Related variants sharing pieces don't stack into unlimited power.
    groups=[];used=set()
    for c in complete:
        ids=set(c["present_ids"])
        if ids&used:continue
        groups.append(c["efficiency"]);used.update(ids)
    score=min(1,sum(v*(.65**i) for i,v in enumerate(groups)))
    return complete,near,score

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
