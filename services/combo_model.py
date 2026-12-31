"""Conservative, contextual evidence from Commander Spellbook. No network calls."""
import re,math,json
from functools import lru_cache
from collections import defaultdict
from core.collection_data import norm

def key(name):return norm(str(name).replace("’","'"))

def assess_combos(entries,remote=None):
    index={};by_id={};qty=defaultdict(int);cmd=set()
    for c,z,q in entries:
        if z not in ("Mazzo","Comandante") or q<=0:continue
        ident=c["id"];qty[ident]+=q;by_id[ident]=c
        if z=="Comandante":cmd.add(ident)
        for n in [c["name"],*c["name"].split(" // "),*(c.get("aliases") or [])]:index[key(n)]=c
    complete=[];near=[];seen=set()
    for v in [*(remote or {}).get("combos",[]),*(remote or {}).get("near_combos",[])]:
        if not v.get("uses") or v.get("templates") or (v.get("commander_legal") is False or (v.get("legalities") or {}).get("commander") is False):continue
        token=v.get("id") or tuple(sorted(key(u["name"]) for u in v["uses"]))
        if token in seen:continue
        seen.add(token);missing=[];ids=set();cost=0;pieces=0;invalid=False;used=defaultdict(int)
        for u in v["uses"]:
            c=by_id.get(u.get("oracle_id")) or index.get(key(u["name"]));n=max(1,int(u.get("quantity",1)));pieces+=n
            if u.get("must_be_commander") and (not c or c["id"] not in cmd):invalid=True;break
            if c:
                ident=c["id"];ids.add(ident);used[ident]+=n
                absent=max(0,min(n,used[ident]-qty[ident]))
                cost+=float(c.get("mv",c.get("cmc",3)) or 0)*n
            else:absent=n;cost+=3*n
            if absent:missing.append({"name":u["name"],"quantity":absent})
        if invalid:continue
        results=" ".join(v.get("results",[])).lower()
        decisive,engine,outcome=result_strength(results)
        mana=sum(int(s) if s.isdigit() else 2 if s.upper()=="X" else 1 for s in re.findall(r"\{([^}]+)\}",str(v.get("mana") or "")))
        difficulty=1+.15*bool(v.get("notable_prerequisites"))+.08*sum(bool(u.get("states")) for u in v["uses"])
        # Setup cost is not all paid in one turn; repeated mana and extra pieces still matter.
        efficiency=round(min(1,outcome*(2/max(2,pieces))**.9*(8/max(8,cost+mana))**.70/difficulty),3)
        missing_count=sum(m["quantity"] for m in missing)
        row={**v,"missing":missing,"missing_count":missing_count,"missing_percent":round(100*missing_count/max(1,pieces),2),"present_ids":sorted(ids),"efficiency":efficiency,"decisive":decisive,"pieces":pieces,"estimated_mana":round(cost+mana,1)}
        if not missing:complete.append(row)
        elif ids and missing_count<=2:near.append(row)
    complete.sort(key=lambda c:-c["efficiency"]);near.sort(key=lambda c:(c["missing_count"]/c["pieces"],c["missing_count"],-c["efficiency"]))
    # Credit distinct routes even when they share the commander or another engine.
    # Same pieces / redundant combinations with no new non-commander component
    # do not inflate the score. Remaining headroom shrinks as routes accumulate.
    seen_sets=set();used=set();score=0.;rank=0
    for c in complete:
        ids=frozenset(c["present_ids"]);components=ids-cmd or ids
        if ids in seen_sets:continue
        seen_sets.add(ids)
        novel=components-used
        if not novel:continue
        novelty=.45+.55*len(novel)/max(1,len(components))
        gain=c["efficiency"]*novelty*(.86**rank)
        score+=(1-score)*gain
        used.update(components);rank+=1
    return complete,near,score


def verify_legality(db,entries,remote):
    """Check all concrete participants against local Scryfall, including old caches.
    Unknown or ambiguous cards are not suggested until catalogued."""
    result=dict(remote);variants=[v for field in ("combos","near_combos") for v in remote.get(field,[])]
    ids={u["oracle_id"] for v in variants for u in v.get("uses",[]) if u.get("oracle_id")}
    names={key(u["name"]) for v in variants for u in v.get("uses",[]) if not u.get("oracle_id")}
    by_id={};exact=defaultdict(set);aliases=defaultdict(set)
    ids=sorted(ids);names=sorted(names)
    if not variants:return result
    with db.connect() as con:
        for i in range(0,len(ids),300):
            batch=ids[i:i+300];marks=",".join("?" for _ in batch)
            for r in con.execute(f"SELECT id,data FROM cards WHERE id IN ({marks})",batch):by_id[r["id"]]=json.loads(r["data"])
        for i in range(0,len(names),300):
            batch=names[i:i+300];marks=",".join("?" for _ in batch)
            for r in con.execute(f"SELECT id,key,data FROM cards WHERE key IN ({marks})",batch):
                by_id[r["id"]]=json.loads(r["data"]);exact[r["key"]].add(r["id"])
            for r in con.execute(f"SELECT a.key,c.id,c.data FROM aliases a JOIN cards c ON c.id=a.card_id WHERE a.key IN ({marks})",batch):
                by_id[r["id"]]=json.loads(r["data"]);aliases[r["key"]].add(r["id"])
    colors=set().union(*(set(c.get("colors","")) for c,z,q in entries if z=="Comandante"))
    unknown=False
    def allowed(v):
        nonlocal unknown
        if v.get("commander_legal") is False or (v.get("legalities") or {}).get("commander") is False:return False
        for u in v.get("uses",[]):
            oid=u.get("oracle_id")
            if not oid:
                matches=exact.get(key(u["name"])) or aliases.get(key(u["name"]),set())
                oid=next(iter(matches)) if len(matches)==1 else None
            c=by_id.get(oid)
            if not c or not c.get("legalities",{}).get("commander"):
                unknown=True;return False
            if c["legalities"]["commander"]!="legal" or set(c.get("colors",""))-colors:return False
        return True
    for field in ("combos","near_combos"):result[field]=[v for v in remote.get(field,[]) if allowed(v)]
    if unknown or remote.get("legality_unknown"):
        result["legality_unknown"]=True
        note="Alcune varianti non sono verificabili nel catalogo Scryfall locale e sono nascoste."
        if note not in result.get("bracket_note",""):result["bracket_note"]=(result.get("bracket_note","")+" "+note).strip()
    return result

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

@lru_cache(maxsize=16000)
def result_strength(text):
    decisive=bool(re.search(r"\bwins? the game|opponents? (?:lose|loses) the game|(?:near[- ]?)?infinite (?:combat |noncombat )?(?:damage|life ?loss|mill|combat phases?|poison counters?)|exile (?:all |each |every )?opponents?[^.]*librar",text))
    extra_turns=bool(re.search(r"infinite (?:extra )?turns|unbounded (?:extra )?turns",text))
    engine=bool(re.search(r"infinite|unbounded|lock|extra turns",text))
    # Extra turns and hard locks can establish inevitability, but do not say
    # the game is won; pure mana/draw/token loops get less weight.
    outcome=1.0 if decisive else .78 if extra_turns else .58 if engine and "lock" in text else .45 if engine else .18
    return decisive,engine,outcome

@lru_cache(maxsize=18000)
def win_profiles(oracle,typ,mv,pt):
    """Recognize actual closing effects, not all planeswalkers or generic tokens."""
    t=re.sub(r"\([^)]*\)","",oracle.lower().replace("’","'"));head=typ.split(" // ")[0].split(" — ")[0]
    profiles=[]
    for line in t.splitlines():
        # Conditional and loyalty-based effects remain potential, with a cost penalty.
        conditional=bool(re.search(r"\bif\b|unless|at the beginning of your upkeep",line))
        loyalty=re.match(r"^\s*[-−–](\d+|x)\s*:",line)
        ultimate=bool("Planeswalker" in head and loyalty and (loyalty.group(1)=="x" or int(loyalty.group(1))>=5))
        found=[]
        if re.search(r"\byou win the game\b|\b(?:each opponent|target (?:player|opponent)|that player|those players|opponents?)\b[^.\n]{0,135}\b(?:lose|loses) the game",line):
            found.append(("Vittoria alternativa","Esplicita",.98 if not conditional else .82))
        if re.search(r"each opponent[^.\n]{0,50}(?:loses|takes) (?:x|that much|that many|[0-9]+|half|twice)|deals? [^.\n]*damage to (?:each|all) opponent|damage [^.\n]*each opponent",line):
            found.append(("Danno / perdita di vita globale","Potenziale",.75 if re.search(r"\bx\b|half|twice|that much|that many",line) else .58))
        elif re.search(r"deals? (?:x|that much|[5-9]|[1-9]\d+) damage to (?:any target|target (?:player|opponent)|that player)|target (?:player|opponent) loses (?:x|half|[5-9]|[1-9]\d+) life",line):
            found.append(("Danno / perdita di vita mirata","Potenziale",.48))
        if re.search(r"(?:each|target) (?:opponent|player) mills?|(?:each|target) opponent puts [^.\n]*library into|exile all cards from (?:target|each) (?:player|opponent)'s library|exile (?:target|each) (?:player|opponent)'s library",line):
            found.append(("Macinazione / esaurimento grimorio","Potenziale",.86 if "exile" in line else .42))
        if re.search(r"(?:get|gets|give|put|has fewer than nine)[^.\n]*poison counters?|\binfect\b|\btoxic [1-9]",line):
            found.append(("Veleno","Potenziale",.78 if "nine poison counters" in line or "10 poison counters" in line else .44))
        if re.search(r"take (?:an|one|two|three|\d+) extra turns?|take an extra turn",line):
            found.append(("Turni extra","Potenziale",.52))
        if re.search(r"additional combat phase|creatures you control get \+(?:x|\d+)/\+(?:x|\d+)|double the power of (?:each|target)|double strike|double [^.\n]*damage|deals? double [^.\n]*damage|twice that much damage",line):
            found.append(("Chiusura in combattimento","Potenziale",.30 if re.search(r"creatures you control get \+1/\+1|\bdouble strike\b",line) and not re.search(r"additional combat|double the power|twice that much damage",line) else .61))
        if re.search(r"create (?:x|that many|twice that many|[5-9]|[1-9]\d+) [^.\n]*?(?:creature )?tokens?",line) and not re.search(r"treasure|clue|food|powerstone|blood tokens?",line):
            found.append(("Produzione massiccia di pedine","Potenziale",.53))
        for label,certainty,quality in found:
            cost=.84+.16*min(1,3/max(1,mv))
            # High loyalty is vulnerable; contextual support applied below.
            quality*=cost*(.66 if ultimate else 1)
            profiles.append((label,certainty,quality,ultimate))
    # A sizable evasive attacker is a backup threat, not a proven win.
    if "Creature" in head and re.search(r"\bflying\b|\btrample\b|\bmenace\b|can't be blocked",t):
        try:power=int(str(pt).split("/")[0])
        except (ValueError,TypeError):power=0
        if power>=6:profiles.append(("Minaccia da combattimento","Potenziale",.34,False))
    best={}
    for p in profiles:
        if p[0] not in best or p[2]>best[p[0]][2]:best[p[0]]=p
    return tuple(best.values())

def wincons(entries,complete):
    active=[(c,z,q) for c,z,q in entries if z in ("Mazzo","Comandante") and q>0]
    # Proliferate, loyalty acceleration and extra activations shorten ultimate setup.
    support=sum(q for c,z,q in active if re.search(r"\bproliferate\b|loyalty abilities? [^.\n]* (?:twice|additional time)|activate [^.\n]*loyalty abilities? [^.\n]*(?:twice|additional time)|(?:twice|additional) [^.\n]*loyalty counters?|(?:double|twice) [^.\n]*counters?|(?:copy|copies) [^.\n]*planeswalker",str(c.get("oracle") or "").lower()))
    rows=[]
    for c,z,q in active:
        typ=c.get("type") or ""
        if "Land" in typ.split(" // ")[0].split(" — ")[0]:continue
        try:mv=float(c.get("cmc") or 0)
        except (ValueError,TypeError):mv=0
        for label,certainty,quality,ultimate in win_profiles(c.get("oracle") or "",typ,mv,c.get("pt") or ""):
            if ultimate:quality*=1+min(.40,support*.065)
            if z=="Comandante":quality*=1.08
            rows.append({"label":label,"cards":[c["name"]],"card_ids":[c["id"]],"certainty":certainty,"quality":round(min(1,quality),3),"loyalty_ultimate":ultimate})
    for v in complete:
        decisive,engine,_=result_strength(" ".join(v.get("results",[])).lower())
        if decisive or engine:
            rows.append({"label":" / ".join(v["results"]),"cards":[u["name"] for u in v["uses"]],"card_ids":v["present_ids"],"certainty":"Combo decisiva" if decisive else "Motore / lock (non necessariamente vittoria)","quality":v["efficiency"],"link":v.get("link")})
    return rows

def wincon_coverage(wins):
    """Alternative effects on the same card are not independent routes."""
    strengths={}
    for w in wins:
        if w["certainty"] not in ("Esplicita","Potenziale"):continue
        for cid in w["card_ids"]:strengths[cid]=max(strengths.get(cid,0),w.get("quality",0))
    return 1-math.exp(-sum(strengths.values())/2.0),len(strengths)
