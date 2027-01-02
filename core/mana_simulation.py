"""Bounded, reproducible mana development simulator (not a game engine).
Simulates ramp-only play using a fixed policy, without knowing future draws.
Virtual spell costs are tested, not cast; no opponent, mulligan or extra draws.
"""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import json
import math
import random
import re
import time

from core.mana_probability import BASIC, mask, parse_cost, land_front

TRIALS = 1000
HORIZON = 12
MAX_LIBRARY = 250
MODEL = "1.0"
ANY = mask("WUBRG")
BASIC_TYPES = tuple(BASIC)
Cost = tuple[int, tuple[int, ...]]


@dataclass(frozen=True)
class Land:
    units: tuple[int, ...]
    types: tuple[str, ...]
    basic: bool
    tapped: bool = False
    untap_rule: str = ""
    fetch: tuple[str, ...] = ()
    fetch_tapped: bool = False
    fetch_untap_four: bool = False


@dataclass(frozen=True)
class Card:
    name: str
    cost: Cost | None
    kind: str
    colors: str
    land: Land | None = None
    modal: bool = False
    units: tuple[int, ...] = ()
    sick: bool = False
    once: bool = False
    enters_tapped: bool = False
    search: tuple[str, ...] = ()
    search_count: int = 0
    search_hand: int = 0
    search_tapped: bool = False
    treasure: int = 0
    reducer: tuple[str, int] | None = None
    unsupported: bool = False
    ritual: bool = False
    alt_land: Land | None = None
    activation: Cost | None = None

    @property
    def ramp(self):
        return bool(self.units or self.search or self.treasure or self.reducer)


def clean(text):
    return re.sub(r"\([^)]*\)", "", text or "").strip().lower()


def parse_units(text, identity=0):
    """Only unconditional TAP abilities; no mana restricted to particular spells."""
    choices = []
    if re.search(r"spend this mana only|this mana can.t be spent|activate only",clean(text)):return ()
    for line in clean(text).splitlines():
        # Life totals are not simulated: ordinary painlands/Ancient Tomb
        # may generate mana while paying their printed self-damage cost.
        line=re.sub(r"\. (?:[a-z][a-z ,'’-]+ deals [1-3] damage to you|you lose [1-3] life)\.$",".",line.strip())
        m = re.fullmatch(r"\{t\}: add (.+?)\.?", line)
        if not m:
            continue
        result = m[1].rstrip(".")
        if result == "one mana of any color in your commander's color identity" and identity:
            choices.append((identity,))
        elif result in ("one mana of any color", "one mana of any one color"):
            choices.append((ANY,))
        elif re.fullmatch(r"\{[wubrgc]\}(?:\{[wubrgc]\}){0,3}", result):
            choices.append(tuple(mask(c.upper()) for c in re.findall(r"\{([wubrgc])\}", result)))
        elif re.fullmatch(r"\{[wubrgc]\}(?:(?:,| or|, or) \{[wubrgc]\})+", result):
            choices.append((mask("".join(re.findall(r"\{([wubrgc])\}", result)).upper()),))
    if not choices:
        return ()
    if all(len(x) == 1 for x in choices):
        return (sum(1 << i for i in range(6) if any(x[0] & (1 << i) for x in choices)),)
    # Multiple alternative bundles require a choice; do not combine them.
    return choices[0] if len(set(choices)) == 1 else ()


def targets(text):
    """Supported search filters: basic lands, land cards, or named basic subtypes."""
    m = re.search(r"search your library for (?:up to )?(a|an|one|two|three|1|2|3) (.+?) cards?\b(?=,|\.|\s+(?:and put|put|reveal|onto|then|into))", text)
    if not m:
        return (), 0
    quantity = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "1": 1, "2": 2, "3": 3}[m[1]]
    s = m[2].strip()
    if s == "basic land":
        return ("basic",), quantity
    if s == "land":
        return ("land",), quantity
    # Some texts repeat 'card' (Forest card or Plains card); reject ambiguity.
    types = tuple(t for t in BASIC_TYPES if re.search(r"\b" + t + r"\b", s))
    if types and not re.sub(r"\b(?:" + "|".join(BASIC_TYPES) + r"|and|or|land|card)\b|[, /]", "", s):
        return types, quantity
    return (), 0


def classify_land(typ, oracle, name, declared=(), identity=0):
    text = clean(oracle)
    subtype = typ.lower().partition(" — ")[2].split()
    types = tuple(t for t in BASIC_TYPES if t in subtype)
    basic = "basic" in typ.lower().split(" — ")[0].split()
    units = parse_units(text,identity)
    intrinsic = mask("".join(BASIC[t] for t in types))
    if intrinsic:
        # Basic land types grant the corresponding intrinsic TAP abilities.
        if not units or len(units) == 1:
            units = (intrinsic | (units[0] if units else 0),)
    # Only use declared metadata for cards without text; restrictions in text
    # must never be treated as unconditional mana.
    if not units and not text and mask(declared):
        units = (mask(declared),)
    # Evolving Wilds / typed fetchlands / Fabled Passage: free TAP+sacrifice,
    # optional life payment, no other activation cost. No recursive fetch chains.
    fetch = ()
    fetch_tapped = False
    for line in text.splitlines():
        if ":" not in line:
            continue
        prefix, effect = line.split(":", 1)
        if not re.fullmatch(r"\{t\}, (?:pay \d+ life, )?sacrifice (?:this land|[a-z][a-z ,'-]+)", prefix):
            continue
        ts, count = targets(effect)
        if ts and count == 1 and "onto the battlefield" in effect:
            fetch = ts
            fetch_tapped = "tapped" in effect
    tapped = bool(re.search(r"enters(?: the battlefield)? tapped", text))
    rule = ""
    # Recognize common ETB conditions, otherwise retain conservative tapped.
    if re.search(r"as .+ enters(?: the battlefield)?, you may pay 2 life", text) and ("unless" in text or "if you don't" in text):
        rule = "pay_life"
    elif re.search(r"unless you control two or fewer other lands", text):
        rule = "fast"
    elif re.search(r"unless you control two or more other lands", text):
        rule = "slow"
    elif tapped and "unless you control" in text:
        condition = text.split("unless you control", 1)[1].split(".")[0]
        if all(word in ("a", "an", "or", "and", *BASIC_TYPES) for word in re.findall(r"[a-z]+", condition)):
            if "and" not in condition:
                rule = "check:" + ",".join(t for t in BASIC_TYPES if t in condition.split())
    if "doesn't untap" in text or "does not untap" in text or "return a land you control" in text or "sacrifice a land" in text:
        return Land((), types, basic)
    # Do not model other mandatory sacrifice/return conditions as free lands.
    if not fetch and re.search(r"when(?:ever)? .+?, (?:sacrifice|return) (?:this land|[a-z][a-z ,'’-]+)", text):
        return Land((), types, basic)
    return Land(units, types, basic, tapped, rule, fetch, fetch_tapped,
                bool(fetch and "four or more lands" in text and "untap that land" in text))


def classify(c,identity=0):
    typ = c.get("type") or ""
    faces = c.get("face_types") or typ.split(" // ")
    front = faces[0].split(" — ")[0]
    oracle = c.get("oracle") or ""
    face_oracles = c.get("face_oracles") or []
    # Legacy data has a double-newline face separator, potentially ambiguous.
    # Last block is safe as a conservative fallback for simple land backs.
    first = face_oracles[0] if face_oracles else (oracle.split("\n\n")[0] if len(faces)>1 else oracle)
    raw = (c.get("mana") or "").split(" // ")[0]
    cost = parse_cost(raw)
    name = c.get("name") or ""
    kind = front
    colors = c.get("card_colors") if c.get("card_colors") is not None else c.get("colors") or ""
    modal = c.get("layout") == "modal_dfc" and len(faces) > 1 and "Land" in faces[1].split(" — ")[0].split() and not land_front(c)
    if land_front(c):
        land = classify_land(faces[0], first, name, c.get("produced_mana") or (),identity)
        alt=None
        if c.get("layout")=="modal_dfc" and len(faces)>1 and "Land" in faces[1].split(" — ")[0].split():
            back=face_oracles[1] if len(face_oracles)>1 else oracle.split("\n\n")[-1] if "\n\n" in oracle else ""
            alt=classify_land(faces[1],back,name,identity=identity)
        return Card(name, None, kind, colors, land=land,
                    unsupported=not bool(land.units or land.fetch or alt and (alt.units or alt.fetch)),alt_land=alt)
    if modal:
        back = face_oracles[1] if len(face_oracles)>1 else oracle.split("\n\n")[-1] if "\n\n" in oracle else ""
        land = classify_land(faces[1], back, name,identity=identity)
    else:
        land = None
    text = clean(first)
    permanent = any(t in front.split() for t in ("Artifact", "Creature", "Enchantment", "Planeswalker"))
    units = parse_units(text,identity) if permanent and cost is not None else ()
    activation=None
    if permanent and not units and cost is not None and not re.search(r"activate only|spend this mana only",text):
        for line in text.splitlines():
            match=re.fullmatch(r"((?:\{[0-9wubrgc/]+\})+), \{t\}: (add .+)",line.strip())
            if not match:
                match=re.fullmatch(r"\{t\}, ((?:\{[0-9wubrgc/]+\})+): (add .+)",line.strip())
            if match:
                payment_cost=parse_cost(match[1]);output=parse_units("{t}: "+match[2],identity)
                if payment_cost is not None and len(output)>payment_cost[0]+len(payment_cost[1]):
                    units=output;activation=payment_cost;break
    ritual=False
    sacrificial=bool(re.search(r"(?m)^(?:\{t\}, )?sacrifice (?:this artifact|this creature|this permanent|lotus petal): add ",text))
    if permanent and sacrificial and cost is not None:
        units=parse_units(re.sub(r"(?m)^(?:\{t\}, )?sacrifice (?:this artifact|this creature|this permanent|lotus petal): add ","{t}: add ",text),identity)
    if not permanent and set(front.split()) & {"Instant","Sorcery"} and cost is not None:
        units=parse_units("{t}: "+text,identity)
        ritual=bool(units)
    # Extra conditions (ETB sacrifice, upkeep payment, mandatory discard)
    # make a source unsupported rather than fictitiously free.
    if re.search(r"as an additional cost|when .+ enters[^.]*, (?:sacrifice|discard)|if you (?:don't|do not)", text):
        units = ()
    once = sacrificial or ritual or "doesn't untap" in text or "does not untap" in text
    enters_tapped = bool(re.search(r"enters(?: the battlefield)? tapped", text))
    search=(); count=0; hand=0; search_tapped=False
    treasure=0
    # Simple spell effects and unconditional ETB triggers only.
    for line in text.splitlines():
        spell = bool(set(front.split()) & {"Sorcery", "Instant"})
        etb = bool(re.match(r"when .+ enters(?: the battlefield)?,", line))
        if not (spell or etb) or re.search(r"\bif\b|for each|unless|may pay|choose one|target opponent|sacrifice", line):
            continue
        ts, n = targets(line)
        if ts and ("onto the battlefield" in line or "into your hand" in line):
            search, count = ts, n
            both = "into your hand" in line and "onto the battlefield" in line
            if both and not (n==2 and re.search(r"one (?:of (?:those|them) )?onto the battlefield",line)):
                search=();count=0;continue
            hand = 1 if both else n if "into your hand" in line else 0
            search_tapped = "onto the battlefield tapped" in line
        m=re.search(r"\bcreate (a|one|two|three|1|2|3) treasure tokens?\b",line)
        if m:
            treasure={"a":1,"one":1,"two":2,"three":3,"1":1,"2":2,"3":3}[m[1]]
    reducer=None
    if permanent:
        m=re.search(r"(?m)^(artifact|creature|instant|sorcery|enchantment|[wubrg]|white|blue|black|red|green|colorless) spells you cast cost \{([1-3])\} less to cast\.$",text)
        if m:reducer=(m[1],int(m[2]))
    if cost is None or re.search(r"as an additional cost|when .+ enters[^.]*, (?:sacrifice|discard)|if you (?:don't|do not)",text):
        units=();search=();count=0;hand=0;treasure=0;reducer=None;ritual=False;activation=None
    unsupported = bool(re.search(r"\badd \{|mana of any|treasure|search your library|less to cast", text) and not (units or search or treasure or reducer))
    return Card(name,cost,kind,colors,land,modal,units,"Creature" in front.split(),once,enters_tapped,search,count,hand,search_tapped,treasure,reducer,unsupported,ritual,activation=activation)


def matches(land, filters):
    return bool(land and ("land" in filters or "basic" in filters and land.basic or set(land.types).intersection(filters)))


def enters_tapped(land, board, forced=False):
    if forced:
        return True
    if not land.tapped:
        return False
    rule=land.untap_rule
    if rule=="pay_life":return False
    if rule=="fast":return len(board)>2
    if rule=="slow":return len(board)<2
    if rule.startswith("check:"):
        required=set(rule[6:].split(","))
        return not any(required.intersection(x.types) for x in board)
    return True


@lru_cache(maxsize=32768)
def payment(units, cost):
    """Return indices of mana units assigned to distinct symbols and generic."""
    generic,pips=cost
    if len(units)<generic+len(pips):return None
    # Bipartite augmenting paths find an exact matching in polynomial time.
    # Prefer less flexible units, but allow reassignment when needed.
    pips=sorted(pips,key=lambda p:sum(bool(u&p) for u in units))
    order=sorted(range(len(units)),key=lambda i:(units[i].bit_count(),i))
    matched=[-1]*len(units)
    def assign(pip,seen):
        for i in order:
            if i in seen or not units[i]&pips[pip]:continue
            seen.add(i)
            if matched[i]<0 or assign(matched[i],seen):
                matched[i]=pip
                return True
        return False
    for i in range(len(pips)):
        if not assign(i,set()):return None
    used=tuple(i for i in order if matched[i]>=0)
    return used+tuple(i for i in order if matched[i]<0)[:generic]


def reduction(cost, kind, colors, reducers):
    if cost is None:return None
    col={"white":"W","blue":"U","black":"B","red":"R","green":"G","w":"W","u":"U","b":"B","r":"R","g":"G"}
    amount=sum(n for t,n in reducers if t.capitalize() in kind.split()
               or t in col and col[t] in colors or t=="colorless" and not colors)
    return (max(0,cost[0]-amount),cost[1])


def wilson(success, n):
    if not n:return None
    p=success/n; z=1.96; d=1+z*z/n
    center=(p+z*z/(2*n))/d
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [round(100*max(0,center-half),2),round(100*min(1,center+half),2)]


def virtual_key(c):
    return c.cost,c.kind,c.colors


def trial(library, keys, demand, rng, first_draw, use_ramp):
    """One shuffled trajectory; virtual costs checked at all payable moments."""
    deck=list(library);rng.shuffle(deck)
    hand=deck[:7];deck=deck[7:]
    board=[]  # lands on battlefield, including those with no supported mana
    # [units, ready turn, reusable, consumed, land, activation cost]
    sources=[]
    pending_fetch=[]
    reducers=[]
    ever=set(); generic_ever=set()
    achieved=[]; generic=[]; flood=[]; activated=Counter()
    def source_score(land):
        # Greedy land selection with known colors; never reads upcoming draws.
        available=0
        for s in sources:
            if not s[3]:
                for u in s[0]:available|=u
        value=sum(w*(1 if not available&b else .18) for b,w in demand.items() if any(u&b for u in land.units))
        return 2*len(land.units)+value+(.1 if not land.tapped else 0)
    def fetch_index(filters):
        options=[(source_score(c.land),i) for i,c in enumerate(deck) if c.land and not c.modal and not c.land.fetch and matches(c.land,filters) and c.land.units]
        # Ties by stable card name, not position in shuffled library (no foresight).
        return max(options,key=lambda x:(x[0],deck[x[1]].name))[1] if options else None
    def activate_fetch(land,t):
        idx=fetch_index(land.fetch)
        if idx is None:return False
        chosen=deck.pop(idx)
        board.remove(land)
        forced=land.fetch_tapped and not (land.fetch_untap_four and len(board)+1>=4)
        put_land(chosen.land,t,forced)
        # Fabled Passage explicitly untaps the fetched land even if its own
        # entry condition would have tapped it.
        if land.fetch_untap_four and len(board)>=4 and chosen.land.units:
            sources[-1][1]=t
        activated["fetch"]+=1
        return True
    def put_land(land,t,forced=False):
        was_tapped=enters_tapped(land,board,forced)
        board.append(land)
        if land.fetch:
            if not was_tapped and activate_fetch(land,t):return
            # A tapped fetch can be activated in later turns. A failed search is
            # not sacrificed (the policy leaves it in play).
            pending_fetch.append((land,t+int(was_tapped)))
            return
        if land.units:sources.append([land.units,t+int(was_tapped),True,False,True,None])
    for t in range(1,HORIZON+1):
        if (t>1 or first_draw) and deck:hand.append(deck.pop(0))
        for land,ready in pending_fetch[:]:
            if ready<=t and activate_fetch(land,t):pending_fetch.remove((land,ready))
        choices=[]
        for i,c in enumerate(hand):
            if not c.land or c.modal and not use_ramp:continue
            for face,l in enumerate(x for x in (c.land,c.alt_land) if x is not None):
                if l.fetch:
                    target=fetch_index(l.fetch)
                    val=source_score(deck[target].land) if target is not None else -1
                    if l.fetch_tapped and not (l.fetch_untap_four and len(board)+1>=4):val-=.8
                else:
                    val=source_score(l)
                if enters_tapped(l,board):val-=.8
                # Prefer real lands over an otherwise equivalent MDFC.
                choices.append((val-(.1 if c.modal else 0),-i,-face,i,l))
        if choices:
            *_,i,l=max(choices,key=lambda x:x[:3]);c=hand.pop(i);put_land(l,t)
            if c.modal:activated["mdfc"]+=1
        # A pool entry references its source. Unspent extra units of a tapped
        # multi-mana source float only within this turn.
        pool=[(u,i) for i,s in enumerate(sources) if s[1]<=t and not s[3] and s[5] is None for u in s[0]]
        activated_filters=set()
        def record():
            units=tuple(sorted(u for u,_ in pool))
            for key in keys:
                if key in ever:continue
                effective=reduction(*key,reducers)
                if len(units)>=effective[0]+len(effective[1]):
                    generic_ever.add(key)
                    if payment(units,effective) is not None:ever.add(key)
        def activate_filters():
            # A signet must consume its input and tap before producing output.
            # Test virtual costs before and after each conversion.
            nonlocal pool
            for _ in range(len(sources)):
                pool.sort(key=lambda x:(x[0],x[1]));units=tuple(u for u,_ in pool)
                changed=False
                for sid,source in enumerate(sources):
                    if source[5] is None or source[1]>t or source[3] or sid in activated_filters:continue
                    pay=payment(units,source[5])
                    if pay is None:continue
                    for j in pay:
                        used_sid=pool[j][1]
                        if not sources[used_sid][2]:sources[used_sid][3]=True
                    pool=[v for j,v in enumerate(pool) if j not in pay]
                    pool.extend((u,sid) for u in source[0])
                    activated_filters.add(sid)
                    if not source[2]:source[3]=True
                    activated["filter"]+=1
                    record()
                    changed=True
                    break
                if not changed:break
        record()
        if use_ramp:
            activate_filters()
            # At most 20 actions/turn: finite hand, no loops or recasting.
            for _ in range(20):
                pool.sort(key=lambda x:(x[0],x[1]));units=tuple(u for u,_ in pool)
                options=[]
                for i,c in enumerate(hand):
                    if not c.ramp or c.cost is None:continue
                    pay=payment(units,reduction(*virtual_key(c),reducers))
                    if pay is None:continue
                    # Prefer lasting battlefield mana, then cheap investment.
                    gain=len(c.units)-(c.activation[0]+len(c.activation[1]) if c.activation else 0)+(c.search_count-c.search_hand)+c.search_hand*.2+c.treasure*.35+bool(c.reducer)*.75
                    if gain:options.append((gain-.12*len(pay),-len(pay),-i,i,pay))
                if not options:break
                _,_,_,i,pay=max(options)
                c=hand.pop(i)
                for j in pay:
                    sid=pool[j][1]
                    if not sources[sid][2]:sources[sid][3]=True
                pool=[v for j,v in enumerate(pool) if j not in pay]
                if c.units:
                    ready=t+int(c.sick or c.enters_tapped)
                    sources.append([c.units,ready,not c.once,c.ritual,False,c.activation])
                    if ready==t and c.activation is None:pool.extend((u,len(sources)-1) for u in c.units)
                    activated["ritual" if c.ritual else "dork" if c.sick else "rock"]+=1
                if c.search:
                    for index in range(c.search_count):
                        idx=fetch_index(c.search)
                        if idx is None:break
                        selected=deck.pop(idx)
                        if index>=c.search_count-c.search_hand:hand.append(selected)
                        else:
                            old=len(sources);put_land(selected.land,t,c.search_tapped)
                            for j in range(old,len(sources)):
                                if sources[j][1]<=t:pool.extend((u,j) for u in sources[j][0])
                        activated["land_search"]+=1
                for _ in range(c.treasure):
                    sources.append([(ANY,),t,False,False,False,None]);pool.append((ANY,len(sources)-1))
                    activated["treasure"]+=1
                if c.reducer:reducers.append(c.reducer);activated["reducer"]+=1
                record()
                activate_filters()
        achieved.append(frozenset(ever));generic.append(frozenset(generic_ever))
        flood.append(sum(bool(c.land and not c.modal) for c in hand)>=2)
    return achieved,generic,flood,activated


def simulate(entries,first_draw=True,trials=TRIALS,progress=None,deadline=None):
    if not 1<=trials<=5000:raise ValueError("Numero simulazioni non valido.")
    n=sum(q for _,z,q in entries if z=="Mazzo" and q>0)
    if not 1<=n<=MAX_LIBRARY:raise ValueError(f"Simulazione disponibile per biblioteche da 1 a {MAX_LIBRARY} carte.")
    # Canonical ordering makes equal compositions independent of DB order.
    entries=json.loads(cache_key(entries,first_draw)[0])
    identity=mask("".join(c.get("colors") or "" for c,z,q in entries if z=="Comandante"))
    cards=[(classify(c,identity),z,q) for c,z,q in entries if z in ("Mazzo","Comandante") and q>0]
    library=tuple(c for c,z,q in cards if z=="Mazzo" for _ in range(q))
    rows=[(c,z,q) for c,z,q in cards if c.cost is not None and (not c.land or c.modal)]
    keys=tuple(dict.fromkeys(virtual_key(c) for c,z,q in rows))
    demand=Counter()
    for c,z,q in rows:
        for p in c.cost[1]:
            for i in range(6):
                if p&(1<<i):demand[1<<i]+=q/p.bit_count()
    if demand:
        total=sum(demand.values());demand={k:v/total*4 for k,v in demand.items()}
    counters=[Counter() for _ in range(HORIZON)]; totals=[Counter() for _ in range(HORIZON)]
    land_only=[Counter() for _ in range(HORIZON)]; floods=[0]*HORIZON;used=Counter()
    rng=random.Random(469)
    for i in range(trials):
        if deadline is not None and time.monotonic()>=deadline:raise ValueError("Simulazione troppo complessa per il limite di tempo del server.")
        seed=rng.getrandbits(64)
        yes,any_mana,flood,active=trial(library,keys,demand,random.Random(seed),first_draw,True)
        # Paired baseline: identical shuffle; same decision policy, no ramp/MDFC.
        bare,_,_,_=trial(library,keys,demand,random.Random(seed),first_draw,False)
        for t in range(HORIZON):
            counters[t].update(yes[t]);totals[t].update(any_mana[t]);land_only[t].update(bare[t]);floods[t]+=flood[t]
        used.update(active)
        if progress and ((i+1)%25==0 or i+1==trials):progress(i+1,trials)
    pct=lambda count:round(100*count/trials,2)
    result=[];weighted=bare_weight=mana_screw=color_screw=covered=0
    cmd=[]
    for c,z,q in rows:
        k=virtual_key(c);t=max(1,c.cost[0]+len(c.cost[1]));idx=t-1
        hits=[co[k] for co in counters];bare=[co[k] for co in land_only]
        enough=totals[idx][k]; hit=hits[idx]
        result.append(dict(name=c.name,zone=z,quantity=q,turn=t,probability=pct(hit),baseline=pct(bare[idx]),
            interval=wilson(hit,trials),mana_screw=pct(trials-enough),color_screw=pct(enough-hit),
            turns=[pct(v) for v in hits],baseline_turns=[pct(v) for v in bare],
            intervals=[wilson(v,trials) for v in hits],
            mana_screw_turns=[pct(trials-v[k]) for v in totals],
            color_screw_turns=[pct(v[k]-hits[i]) for i,v in enumerate(totals)]))
        if z=="Mazzo":
            covered+=q;weighted+=q*hit;bare_weight+=q*bare[idx];mana_screw+=q*(trials-enough);color_screw+=q*(enough-hit)
        else:
            prev=0;weighted_turn=0
            for turn,num in enumerate(hits,1):
                weighted_turn+=turn*(num-prev);prev=num
            cmd.append(dict(name=c.name,turns=[pct(x) for x in hits],baseline_turns=[pct(x) for x in bare],
                mean_turn=round(weighted_turn/prev,2) if prev else None,by_horizon=pct(prev)))
    avg=lambda x:round(100*x/(covered*trials),2) if covered else None
    total=sum(q for c,z,q in cards if z=="Mazzo" and (not c.land or c.modal))
    recognized=Counter()
    unsupported=[]
    for c,z,q in cards:
        if z!="Mazzo":continue
        if c.modal:recognized["mdfc"]+=q
        if c.alt_land:recognized["mdfc_land"]+=q
        if c.land and c.land.fetch:recognized["fetch"]+=q
        if c.units:recognized["filter" if c.activation else "ritual" if c.ritual else "dork" if c.sick else "rock"]+=q
        if c.search:recognized["land_search"]+=q
        if c.treasure:recognized["treasure"]+=q
        if c.reducer:recognized["reducer"]+=q
        if c.unsupported:unsupported.append(c.name)
    return dict(model=MODEL,trials=trials,horizon=HORIZON,first_draw=first_draw,score=avg(weighted),
        paired_baseline=avg(bare_weight),benefit=avg(weighted-bare_weight),mana_screw=avg(mana_screw),
        color_screw=avg(color_screw),covered=covered,total=total,commanders=cmd,
        flood=[pct(n) for n in floods],recognized=dict(recognized),unsupported=sorted(set(unsupported)),
        activations={k:round(v/trials,2) for k,v in used.items()},
        cards=sorted(result,key=lambda r:(r["probability"],r["name"])))


# Only game-relevant fields in key: prices/images/metadata do not invalidate.
_FIELDS=("name","type","face_types","face_oracles","layout","mana","oracle","card_colors","colors","produced_mana")
def cache_key(entries,first_draw):
    rows=[({k:c.get(k) for k in _FIELDS},z,q) for c,z,q in entries if z in ("Mazzo","Comandante") and q>0]
    return json.dumps(sorted(rows,key=lambda r:(r[1],r[0].get("name") or "",json.dumps(r[0],sort_keys=True))),sort_keys=True),bool(first_draw)


@lru_cache(maxsize=16384)
def _land_profile(payload,identity):
    return classify(json.loads(payload),identity)


def projected_land_coverage(entries):
    """Conservative marginal *heuristic*, only for Power's color coverage.
    Independent fetches cannot all promise the same scarce target. MDFC
    land/spell backs keep the existing 0.65 weighting. No change to exact DP.
    """
    identity=mask("".join(c.get("colors") or "" for c,z,q in entries if z=="Comandante"))
    lands=[]
    for c,z,q in entries:
        if z!="Mazzo" or q<=0:continue
        if not land_front(c) and c.get("layout")!="modal_dfc":continue
        profile=_land_profile(json.dumps({k:c.get(k) for k in _FIELDS},sort_keys=True),identity)
        if profile.land:lands.append((profile,q))
    targets_available=[(c.land,q) for c,q in lands if not c.modal and not c.land.fetch and c.land.units]
    fetches=[(c.land,q) for c,q in lands if c.land.fetch and not c.land.units and not c.modal]
    extra=Counter();known=0.
    eligible=[(l,q) for l,q in targets_available if any(matches(l,f.fetch) for f,_ in fetches)]
    count=sum(q for f,q in fetches if any(matches(l,f.fetch) for l,_ in eligible))
    known+=min(count,sum(q for _,q in eligible))*.8
    for color in "WUBRGC":
        bit=mask(color)
        sources=[(l,q) for l,q in eligible if any(u&bit for u in l.units)]
        possible=sum(q for f,q in fetches if any(matches(l,f.fetch) for l,_ in sources))
        extra[color]+=min(possible,sum(q for _,q in sources))*.8
    for c,q in lands:
        if c.modal and c.land.units:
            known+=q*.65
            for color in "WUBRGC":
                if any(u&mask(color) for u in c.land.units):extra[color]+=q*.65
        elif c.alt_land and c.alt_land.units:
            for color in "WUBRGC":
                bit=mask(color)
                if any(u&bit for u in c.alt_land.units) and not any(u&bit for u in c.land.units):extra[color]+=q*.65
    return extra,known
