"""Explainable local Commander model v2. Oracle-text heuristics, not win odds.
Themes distinguish enablers from payoffs; no remote request inside a swap search.
"""
from functools import lru_cache
from collections import Counter,defaultdict
import re,math

VERSION="4.4"
from core.mana_probability import parse_cost, probability, source_groups, source_mask, mask, COLORS
from core.mana_simulation import projected_land_coverage
from services.combo_model import assess_combos,wincons,wincon_coverage
THEMES={
 "STAP / abilità attivate":(r"\{t\}[^:\n]*:|\{q\}[^:\n]*:",r"untap (?:up to |any number of |all |each |another |target |[a-z]+)[^.\n]*(?:creature|permanent|artifact|land)|untap [^.\n]*you control|untap [^.\n]*during each other player",""),
 "TAP / inneschi":(r"(?<!un)\btap (?:target|another|an untapped|all|each) [^.\n]*(?:creature|permanent|artifact)|\{t\}[^:\n]*:",r"whenever [^.\n]*(?:becomes tapped|become tapped)|whenever you tap [^.\n]*",""),
 "Segnalini generici":(r"put [^.\n]*counters? on|enters with [^.\n]*counters?",r"proliferate|remove [^.\n]*counters? from|for each [^.\n]*counter|whenever [^.\n]*counter is put|twice that many [^.\n]*counters?",""),
 "Artefatti":(r"create [^.\n]*artifact tokens?|create [^.\n]*(?:treasure|clue|food|powerstone) tokens?|artifact enters",r"(?:whenever|for each|number of|sacrifice|affinity for|artifacts you control|artifact spells|target artifact)[^.\n]*artifacts?|artifacts? you control|artifact spells|sacrifice an artifact|affinity for artifacts", "Artifact"),
 "Pedine":(r"create [^.\n]*tokens?|populate",r"tokens? you control|whenever [^.\n]*token|for each [^.\n]*token|number of [^.\n]*tokens|double [^.\n]*tokens|populate",""),
 "Sacrificio":(r"create [^.\n]*tokens?|return [^.\n]*creature cards? from your graveyard|sacrifice (?:a|another|an|one or more) (?:creature|permanent|artifact|token)",r"whenever [^.\n]*(?:dies|sacrifice)|if [^.\n]*died|sacrifice another|sacrifice a creature:|sacrifice an artifact:",""),
 "Segnalini +1/+1":(r"(?:put|add|with|gets?) [^.\n]*\+1/\+1 counters?|proliferate",r"creatures? with [^.\n]*\+1/\+1 counters?|whenever [^.\n]*counter is put|for each [^.\n]*counter|double [^.\n]*counters|proliferate",""),
 "Terre / Landfall":(r"search your library for [^.\n]*lands?|play an additional land|put [^.\n]*land [^.\n]*onto the battlefield|return [^.\n]*land [^.\n]*battlefield",r"landfall|whenever a land [^.\n]*enters|for each land|number of lands|lands you control",""),
 "Cimitero":(r"mill [^.\n]*cards?|discard (?:a|one|two|your hand|any number of) cards?|put [^.\n]*into your graveyard|sacrifice (?:a|another) creature",r"from your graveyard|cards in your graveyard|flashback|escape|delve|retrace|threshold|whenever [^.\n]*put into your graveyard",""),
 "Istantanei e stregonerie":(r"copy (?:target|an|a) [^.\n]*(?:spell|instant|sorcery)",r"whenever you cast [^.\n]*(?:instant|sorcery|noncreature spell)|instant and sorcery spells|magecraft|spell[s]? you cast|storm","Instant|Sorcery"),
 "Incantesimi":(r"create [^.\n]*enchantment tokens?",r"enchantment[s]? you control|whenever [^.\n]*enchantment [^.\n]*(?:enters|cast)|enchantment spells|constellation|for each enchantment","Enchantment"),
 "Guadagno di vita":(r"gain [^.\n]*life|lifelink",r"whenever you gain life|if you gained life|life you gained|for each life",""),
 "Scarto avversario":(r"(?:opponent|each player|target player) [^.\n]*discards?",r"whenever [^.\n]*(?:opponent|player) [^.\n]*discards?|for each card discarded",""),
 "Pescata":(r"draw (?:a|one|two|three|four|five|x|\d+|that many) cards?|draw cards",r"whenever you draw|second card [^.\n]*turn|for each card you've drawn|if you drew",""),
 "ETB / Blink":(r"when(?:ever)? [^.\n]*enters (?:the battlefield)?|when this enters",r"exile [^.\n]*(?:creature|permanent)[^.\n]*return [^.\n]*battlefield|(?:trigger|ability) [^.\n]*(?:additional time|twice)|whenever [^.\n]*creature [^.\n]*enters",""),
 "Combattimento":(r"flying|menace|trample|unblockable|can't be blocked|haste|double strike|create [^.\n]*creature tokens?",r"whenever [^.\n]*(?:attacks|deals combat damage)|attacking creatures|additional combat|creatures you control get \+","Creature"),
 "Equipaggiamenti / Aure":(r"equip |attach [^.\n]*(?:equipment|aura)|enchant creature",r"equipped creature|enchanted creature|equipment spells|equipment you control|auras? you control|whenever [^.\n]*(?:attach|equip)|modified creatures","Equipment|Aura"),
}
TRIBES=("elf","goblin","zombie","vampire","dragon","soldier","wizard","human","merfolk","sliver","angel","demon","spirit","dinosaur","pirate","rat","squirrel","cat","dog","knight","warrior","rogue","cleric","eldrazi","artifact creature","faerie","token")
def has(pattern,text):return bool(re.search(pattern,text))
def capped(v,target):return min(1,max(0,v/target))
def dscore(v,target):return min(1, (max(0,v)/target)**.82)

@lru_cache(maxsize=18000)
def ability_parts(oracle):
    """Split common activated/triggered forms; keep static effects as effects.
    Not a grammar for all Magic abilities: conservative fallback for complex text.
    """
    t=re.sub(r"\([^)]*\)","",oracle.lower().replace("’","'"))
    conditions=[];effects=[]
    for line in t.splitlines():
        line=line.strip()
        if not line:continue
        if re.match(r"^(?:when(?:ever)?|at the beginning of|at the end of|if)\b",line) and "," in line:
            a,b=line.split(",",1);conditions.append(a);effects.append(b)
        elif ":" in line and not re.search(r"choose (?:one|two|three)",line):
            a,b=line.split(":",1);conditions.append(a);effects.append(b)
        else:effects.append(line)
    return " ".join(conditions)," ".join(effects)

@lru_cache(maxsize=18000)
def directional_events(oracle,typ):
    conditions,effects=ability_parts(oracle);produces=set();consumes=set()
    # Count concrete actors in common Oracle wording, not generic themes.
    for event,pattern,opponent in [
        ("draw",r"\bdraws? (?:a|one|two|three|four|five|x|\d+|that many) cards?|\bdraw cards",r"(?:an|each|target) opponent [^.\n]*draws?"),
        ("life",r"\bgains? [^.\n]*life",r"(?:an|each|target) opponent [^.\n]*gains?"),
        ("discard",r"\bdiscards? [^.\n]*cards?",r"(?:an|each|target) opponent [^.\n]*discards?"),
        ("token",r"\bcreates? [^.\n]*tokens?",r"(?:an|each|target) opponent [^.\n]*creates?")]:
        if has(pattern,effects):
            produces.add(event+(":opponent" if has(opponent,effects) else ":self"))
        if has(pattern,conditions):
            consumes.add(event+(":opponent" if has(opponent,conditions) else ":self"))
    if has(r"whenever (?:an|each) opponent casts",conditions):consumes.add("cast:opponent")
    if has(r"whenever you cast [^.\n]*(?:instant|sorcery|noncreature spell)",conditions):consumes.add("cast:self")
    if "Instant" in typ.split(" // ")[0] or "Sorcery" in typ.split(" // ")[0]:produces.add("cast:self")
    if has(r"lifelink",oracle.lower()):produces.add("life:self")
    return produces,consumes

@lru_cache(maxsize=18000)
def _features(name,typ,oracle,mv,mana,produced,keywords,back_land):
    t=(oracle+" "+keywords).lower().replace("’","'")
    # Remove explicit reminder text; the actual ability keyword remains.
    t=re.sub(r"\([^)]*\)","",t)
    head=typ.split(" // ")[0].split(" — ")[0];land="Land" in head
    spells=not land;role={}
    ramp=has(r"add (?:\{|one mana|two mana|three mana|an amount of mana|mana of)|search your library for [^.\n]*lands?|create [^.\n]*treasure tokens?|costs? [^.\n]*less to cast|play an additional land",t)
    if ramp and spells:role["ramp"]=1.2 if mv<=2 else .8 if mv<=4 else .45
    _,effect_text=ability_parts(oracle)
    draw=has(r"\bdraw (?:a|one|two|three|four|five|x|\d+|that many) cards?|draw cards|exile [^.\n]*top [^.\n]*you may (?:play|cast)|look at [^.\n]*top [^.\n]*put [^.\n]*into your hand",effect_text)
    if draw and spells:
        role["draw"]=(1.35 if has(r"whenever|at the beginning of|\}:.*draw|each turn",t) else 1.0)* (1 if mv<=4 else .75)
    removal=has(r"counter target|destroy target|exile target|return target [^.\n]*to (?:its|their|your) owner's hand|target [^.\n]*gets? -\d+/-\d+|destroy all|exile all|each [^.\n]*sacrifices?|damage to target creature|fight target",t)
    if removal and spells:role["interaction"]=(1.25 if has(r"counter target spell|target (?:nonland )?permanent|destroy all|exile all",t) else 1.0)*(1.12 if mv<=2 else .85 if mv<=4 else .65)
    if spells and has(r"search your library for",t) and not has(r"search your library for [^.\n]*lands?",t):role["tutors"]=1.2 if mv<=2 else .9 if mv<=4 else .5
    if not land and has(r"hexproof|indestructible|shroud|protection from|ward|phase out|prevent all|counter target spell that targets",t):role["protection"]=1.0 if has(r"creatures you control|permanents you control|target creature|target permanent|you control gain|phase out",t) else .55
    if spells and has(r"return [^.\n]*from your graveyard|cast [^.\n]*from your graveyard|flashback|escape|reanimate|regenerate|return [^.\n]*to your hand from your graveyard",t):role["resilience"]=1.15 if mv<=4 else .8
    if spells and has(r"you win the game|opponent[s]? lose the game|each opponent loses|damage to each opponent|additional combat|creatures you control get \+\d+/\+\d+|double strike|double [^.\n]*damage|take an extra turn|infinite",t):role["win"]=1.35 if has(r"you win the game|opponent[s]? lose the game|each opponent loses|damage to each opponent|additional combat",t) else .85
    elif spells and ("Creature" in head) and has(r"trample|flying|menace|can't be blocked",t):role["win"]=.15
    early=spells and mv<=2 and bool(role)
    impact=1.0 if spells and has(r"without paying (?:its|their) mana cost|take an extra turn|you win the game|counter target spell",t) and (mv<=3 or "without paying" in t) else 0
    if spells and (name in ("Sol Ring","Mana Vault","Chrome Mox","Mox Diamond","Mana Crypt","Jeweled Lotus") or (ramp and mv<=1)):impact=max(impact,.85)
    # Existing snapshot of Game Changers is a modest impact signal, not a
    # substitute for role quality or synergy. Import lazily to avoid a cycle.
    from services.deck_power import game_changer
    if game_changer({"name":name}):impact=max(impact,.65)
    en=set();pay=set()
    for tag,(a,b,types) in THEMES.items():
        if tag=="ETB / Blink":
            if has(r"when this enters|when "+re.escape(name.lower())+r" enters",t):en.add(tag)
        elif has(a,t) or (types and any(x in (typ if x in ("Equipment","Aura") else head) for x in types.split("|"))):en.add(tag)
        if has(b,t):pay.add(tag)
    produced_events,needed_events=directional_events(oracle,typ)
    for event,theme in (("draw","Pescata"),("life","Guadagno di vita"),("discard","Scarto avversario")):
        actor="opponent" if event=="discard" else "self"
        if event+":"+actor not in produced_events:en.discard(theme)
        if event+":"+actor not in needed_events and event+":opponent" in needed_events:pay.discard(theme)
    # Opponent spell triggers cannot be fed by your own instant/sorcery cards.
    if "cast:opponent" in needed_events and "cast:self" not in needed_events:pay.discard("Istantanei e stregonerie")
    for event in produced_events:en.add("Evento "+event)
    for event in needed_events:pay.add("Evento "+event)
    # Creature types are enablers; only explicit plural/payoff references are demands.
    for tribe in TRIBES:
        label="Tribale: "+tribe
        if has(r"\b"+tribe+r"\b",typ.lower().split(" — ")[-1]) and "Creature" in head:en.add(label)
        if has(r"\b"+tribe+r"s? (?:you control|spells|creatures)|(?:each|another|for each|number of) [^.\n]*\b"+tribe+r"s?\b",t):pay.add(label)
    salt={}
    for label,pat,weight in [
        ("Distruzione / blocco terre",r"destroy all (?:nonbasic )?lands|sacrifice all lands|lands? [^.\n]*(?:don't|do not|can't|cannot) untap",4.0),
        ("Turni extra",r"take (?:an|one|two|three|\d+) extra turns?",2.7),
        ("Restrizioni / stax",r"players? can't cast|opponents? can't cast|can't cast more than|spells [^.\n]*cost [^.\n]*more|players? can't untap|skip (?:their|your) untap|players? can't draw",2.4),
        ("Scarto di massa",r"each opponent discards|each player discards (?:their|his or her) hand|target player discards their hand",1.3),
        ("Furto di permanenti",r"gain control of|control [^.\n]*for as long as",1.2),
        ("Contromagie",r"counter target spell",.45),
        ("Rimozioni di massa",r"destroy all creatures|exile all creatures|destroy all nonland permanents|exile all nonland permanents",.8),
        ("Veleno",r"infect|toxic [1-9]|poison counters",.7),
        ("Vittoria alternativa",r"you win the game|opponent[s]? lose the game",.8)]:
        if has(pat,t):salt[label]=weight
    p=set(produced)
    if land:
        for i,k in enumerate(("Plains","Island","Swamp","Mountain","Forest")):
            if k in typ:p.add("WUBRG"[i])
        p.update(re.findall(r"add \{([WUBRGC])\}",oracle))
        if has(r"any colou?r",t):p.update("WUBRG")
    return land,role,en,pay,salt,early,impact,p,back_land,mv

def features(c):
    try:mv=max(0,float(c.get("cmc") or 0))
    except (ValueError,TypeError):mv=0
    if not math.isfinite(mv):mv=0
    typ=c.get("type") or "";faces=c.get("face_types") or typ.split(" // ")
    back=c.get("layout")=="modal_dfc" and len(faces)>1 and "Land" in faces[1] and "Land" not in faces[0]
    f=_features(c.get("name") or "",typ,c.get("oracle") or "",mv,c.get("mana") or "",tuple(c.get("produced_mana") or ()), " ".join(c.get("keywords") or ()),back)
    from core.card_tags import effective,automatic
    if not c.get("tag_added") and not c.get("tag_removed"):return f
    land,roles,en,pay,salt,early,impact,p,back_land,mv=f
    roles=dict(roles);en=set(en);pay=set(pay)
    auto=set(automatic(c));tags=set(effective(c));added=tags-auto;removed=auto-tags
    mapping={"ramp":{"Ramp"},"draw":{"Pescata","Vantaggio carte"},"interaction":{"Spot removal","Rimozione di massa","Counterspell"},"tutors":{"Tutor"},"protection":{"Protezione"},"resilience":{"Recursion","Rianimazione"},"win":{"Vittoria alternativa","Danno diretto","Combattimento extra"}}
    if not land:
        for role,labels in mapping.items():
            if labels&added:roles.setdefault(role,1.0 if mv<=4 else .65)
            if labels&removed and not labels&tags:roles.pop(role,None)
    directional={"Abilità TAP":(en,"STAP / abilità attivate"),"Abilità STAP":(en,"STAP / abilità attivate"),"STAP":(pay,"STAP / abilità attivate"),"TAP":(en,"TAP / inneschi"),"Segnalini":(en,"Segnalini generici"),"Proliferare":(pay,"Segnalini generici"),"Rimuove segnalini":(pay,"Segnalini generici"),"Pedine":(en,"Pedine"),"Blink":(pay,"ETB / Blink"),"ETB":(en,"ETB / Blink")}
    for label,(target,theme) in directional.items():
        if label in added:target.add(theme)
        if label in removed and not any(l in tags and t is target and th==theme for l,(t,th) in directional.items()):target.discard(theme)
    return land,roles,en,pay,salt,bool(not land and mv<=2 and roles),impact,p,back_land,mv

# Local, documented adaptation of CommanderSalt's five-pillar methodology.
# No tournament calibration / external service requests in the inner loop.
@lru_cache(maxsize=16384)
def at_least(population,sources,draws,needed):
    """Exact marginal hypergeometric probability, not a joint cast simulation."""
    n=max(0,int(population));k=min(n,max(0,int(sources)));d=min(n,max(0,int(draws)));r=max(0,int(needed))
    if r==0:return 1.
    if r>min(k,d) or not n:return 0.
    lo=max(r,d-(n-k));hi=min(d,k)
    return sum(math.comb(k,i)*math.comb(n-k,d-i) for i in range(lo,hi+1))/math.comb(n,d)

@lru_cache(maxsize=16000)
def card_signals(name,typ,oracle,mana,mv):
    t=re.sub(r"\([^)]*\)","",oracle.lower().replace("’","'"));head=typ.split(" // ")[0].split(" — ")[0]
    # Only unambiguous single-color pips; hybrid/Phyrexian alternatives aren't both required.
    pips=Counter(re.findall(r"\{([WUBRGC])\}",mana.split(" // ")[0]))
    tapped=1. if re.search(r"enters(?: the battlefield)? tapped",t) else 0.
    if tapped and re.search(r"unless|may pay|if you",t):tapped=.45
    # Extra activation mana on a tap ability reduces the benefit, not mana in its effect.
    costs=[sum(int(x) if x.isdigit() else 1 for x in re.findall(r"\{([^}]+)\}",cost) if x not in ("t","q","x")) for cost in re.findall(r"(?m)^([^:\n]+):",t) if "{t}" in cost or "{q}" in cost]
    activation=min(costs) if costs else 0
    fast_names={"Sol Ring","Mana Vault","Chrome Mox","Mox Diamond","Mox Amber","Mox Opal","Lion's Eye Diamond","Grim Monolith","Lotus Petal","Dark Ritual","Cabal Ritual","Ancient Tomb","Gemstone Caverns","Mana Crypt","Jeweled Lotus"}
    fast=1 if name in fast_names else 0
    if not fast and "Creature" not in head and mv<=1 and re.search(r"add (?:\{[wubrgc]\}){2,}",t):fast=1
    stax=bool(re.search(r"(?:players?|opponents?) can't (?:cast|draw|untap|activate)|spells [^.\n]*cost [^.\n]*more|unless [^.\n]*pay",t))
    self_only=bool(re.search(r"(?:destroy|exile) target [^.\n]*you control",t)) and not bool(re.search(r"counter target spell|opponent controls|destroy all|exile all|damage to any target",t))
    limited=bool(re.search(r"flip a coin|roll a d20|at random",t))
    opponent_trigger=bool(re.search(r"whenever (?:an|each) opponent",t))
    tutor_specific=bool(re.search(r"search your library for a card named",t))
    return pips,tapped,activation,fast,stax,self_only,limited,opponent_trigger,tutor_specific

def role_quality(roles,mv,signals):
    _,_,activation,_,stax,self_only,limited,opponent_trigger,tutor_specific=signals
    result=dict(roles)
    if self_only:result.pop("interaction",None)
    if stax:result["interaction"]=max(result.get("interaction",0),.7)
    for k,v in list(result.items()):
        # Existing role detector already weights MV, add a smoother cost/reliability adjustment.
        factor=.88**max(0,mv-2)
        if activation and k in ("ramp","draw","interaction","tutors"):factor*=.88**activation
        if limited:factor*=.65
        if opponent_trigger and k=="draw":factor*=1.14
        if tutor_specific and k=="tutors":factor*=.35
        result[k]=v*factor
    return result

def mana_chance(pop,lands,sources,known,pips,mv,turn):
    draws=min(pop,7+turn)
    # Land-only availability of required mana. Marginals for colors are combined as
    # a bottleneck index, not an exact joint probability (dual lands can overlap).
    base=at_least(pop,lands,draws,mv)
    if known and pips:
        base=min([base]+[at_least(pop,sources.get(color,0),draws,n) for color,n in pips.items()])
    return base

def scale_power(raw):
    # A monotonic, mild S-curve with fixed endpoints on our own 1–10 scale.
    def sigmoid(x):return 1/(1+math.exp(-5*(x-.53)))
    return 1+9*(sigmoid(max(0,min(1,raw)))-sigmoid(0))/(sigmoid(1)-sigmoid(0))

def measure(entries,remote=None):
    """Same deterministic raw model for analysis and previews, with optional contextual combo evidence."""
    chosen=[(c,z,q,features(c)) for c,z,q in entries if z in ("Mazzo","Comandante") and q>0]
    role=Counter();counts=Counter();en=Counter();pay=Counter();main_en=Counter();main_pay=Counter()
    salt=Counter();sources=Counter();commander_en=set();commander_pay=set()
    spells=lands=early=impact=mv_sum=known_sources=0;colors=set()
    tapped=fast_mana=main_count=efficient_tutors=cheap_interaction=early_ramp=0;costs=Counter();commander_costs=[];demand=Counter()
    for c,z,q,f in chosen:
        land,roles,a,b,s,early_card,high,p,back,mv=f
        signals=card_signals(c.get("name") or "",c.get("type") or "",c.get("oracle") or "",c.get("mana") or "",mv)
        pips,tapcost,_,fast,*_=signals
        if z=="Mazzo":
            oracle=(c.get("oracle") or "").lower()
            if mv<=2 and re.search(r"search your library for (?:a|any) card\b",oracle) and not land:efficient_tutors+=q
            if mv<=2 and (roles.get("interaction") or roles.get("protection")):cheap_interaction+=q
            main_count+=q;fast_mana+=fast*q
            if land:tapped+=tapcost*q
            else:
                costs[(min(12,max(0,int(mv))),tuple(sorted(pips.items())),parse_cost(c.get("mana")))]+=q
                for color,n in pips.items():demand[color]+=n*q
        elif z=="Comandante" and not land:
            commander_costs.append((min(12,max(0,int(mv))),pips,parse_cost(c.get("mana"))))
            for color,n in pips.items():demand[color]+=n*q
        if not land:
            raw_roles=role_quality(roles,mv,signals)
            # Honor deliberate role removal; stax is a separate interaction function.
            if "Stax" in c.get("tag_removed",[]) and not roles.get("interaction"):raw_roles.pop("interaction",None)
            roles=raw_roles
            if z=="Mazzo" and mv<=2:early_ramp+=q*roles.get("ramp",0)
        weight=q*(2.5 if z=="Comandante" else 1)
        if z=="Comandante":commander_en.update(a);commander_pay.update(b);colors.update(c.get("colors") or "")
        if land and z=="Mazzo":
            lands+=q;impact+=q*high
            actual=source_mask(c)
            if actual:known_sources+=q
            for color in COLORS:
                if actual&mask(color):sources[color]+=q
        if not land:
            if z=="Mazzo":spells+=q;mv_sum+=q*mv;early+=q*early_card;impact+=q*high;lands+=q*.65 if back else 0
            for k,v in roles.items():role[k]+=v*q*(1.15 if z=="Comandante" else 1);counts[k]+=q
            for tag in a:en[tag]+=weight
            for tag in b:pay[tag]+=weight
            if z=="Mazzo":
                for tag in a:main_en[tag]+=q
                for tag in b:main_pay[tag]+=q
        for k,v in s.items():salt[k]+=q*v
    # Compare enablers to distinct payoffs, not just shared words or self-matches.
    total_affinity=commander_affinity=0;affinity={}
    for c,z,q,f in chosen:
        if z!="Mazzo" or f[0]:continue
        a,b=f[2],f[3]
        links=[capped(pay[t]-(q if t in b else 0),3.0) for t in a]+[capped(en[t]-(q if t in a else 0),5.0) for t in b]
        matched=max(links,default=0)
        cmd_links=(a&commander_pay)|(b&commander_en)
        affinity[c["id"]]=round(max(matched,.85 if cmd_links else 0),3)
        total_affinity+=q*matched;commander_affinity+=q*bool(cmd_links)
    # No self-fulfilling matches: score each enabler / payoff only with another card.
    cohesion=total_affinity/max(1,spells)
    cmd_active=bool(commander_pay or (commander_en & set(main_pay)))
    if cmd_active:
        cmd_fit=commander_affinity/max(1,spells)
        synergy=10*(.7*cohesion+.3*cmd_fit)
    else:synergy=10*cohesion
    synergy=round(min(10,synergy),2)
    themes=[{"name":t,"enablers":int(main_en[t]),"payoffs":int(main_pay[t]),"commander":t in commander_en or t in commander_pay,
             "strength":round(min(en[t],pay[t]),2)} for t in set(en)|set(pay) if en[t]>0 and pay[t]>0 and main_en[t]+main_pay[t]>=2]
    themes=[t for t in themes if not t["name"].startswith("Evento ")]
    themes.sort(key=lambda t:(-t["strength"],-int(t["commander"]),t["name"]))
    avg=mv_sum/max(1,spells);target=max(32,min(42,36+(avg-3)*1.8-min(3,role["ramp"]*.18)))
    land_fit=max(0,1-abs(lands-target)/max(target,18))
    known=bool(lands and known_sources>=lands*.5)
    projected,extra_known=projected_land_coverage(entries)
    coverage_sources=sources+projected
    coverage_known=bool(lands and known_sources+extra_known>=lands*.5)
    need_total=sum(demand.values());available_total=sum(coverage_sources.get(k,0) for k in demand)
    if coverage_known and need_total and available_total:
        color_fit=sum(min(demand[k]/need_total,coverage_sources.get(k,0)/available_total) for k in demand)
        # Absolute coverage matters too; proportional mix alone can overrate too few sources.
        color_fit*=sum(demand[k]*capped(coverage_sources.get(k,0),max(3,lands*.32)) for k in demand)/need_total
    elif coverage_known and need_total:color_fit=0.
    else:color_fit=1.
    land_count=round(lands)
    groups=source_groups(entries)
    def availability(mv,pips,cost,delay=0):
        t=max(1,(cost[0]+len(cost[1]) if cost is not None else mv)+delay)
        # Exact fixed costs when production metadata is sufficiently complete.
        exact=probability(main_count,groups,cost,t,7+t) if known and cost is not None else None
        return exact/100 if exact is not None else mana_chance(main_count,land_count,sources,known,pips,mv,min(9 if delay else 8,t))
    ontime=sum(q*availability(mv,dict(pips),cost) for (mv,pips,cost),q in costs.items())/max(1,spells) if main_count else 0.
    commander_availability=min((availability(mv,pips,cost,1) for mv,pips,cost in commander_costs),default=None)
    land_quality=max(0.,1-max(0,tapped-4)*.025)
    curve=(.55*capped(early,12)+.45*max(0,min(1,(5.5-avg)/3.2))) if spells else 0
    flow=.72*dscore(role["draw"],10)+.20*dscore(role["tutors"],4)+.08*dscore(role["resilience"],5)
    interaction=.82*dscore(role["interaction"],10)+.18*dscore(role["protection"],5)
    complete,near,combo_score=assess_combos(entries,remote)
    wins=wincons(entries,complete)
    standalone,route_count=wincon_coverage(wins)
    access=max(capped(efficient_tutors,6),.65*capped(role["draw"],14))
    # Standalone and combo closure are complementary routes, not mandatory
    # fixed quotas. A strong noncombo strategy can score well on its own.
    closure=1-(1-standalone)*(1-combo_score)
    finish=closure*(.84+.16*access)
    wincon_evaluation={"standalone":round(standalone*10,3),"combo":round(combo_score*10,3),"access":round(access*10,3),"coverage":round(closure*10,3),"routes":route_count,"score":round(finish*10,3)}
    decisive=max((c["efficiency"] for c in complete if c["decisive"]),default=0)
    # Ordinary early development and reliable casting contribute even without named accelerators.
    fast_bonus=.08*capped(fast_mana,6)
    speed=.30*dscore(role["ramp"],9)+.18*dscore(early_ramp,7)+.22*curve+.17*ontime+.05*decisive+fast_bonus
    mana=.38*land_fit+.27*ontime+.23*color_fit+.12*land_quality
    pillars={"Flusso di carte":flow,"Interazione":interaction,"Velocità":speed,"Condizioni di vittoria":finish,"Mana":mana}
    weights={"Flusso di carte":.16,"Interazione":.16,"Velocità":.18,"Condizioni di vittoria":.19,"Mana":.16}
    raw=sum(pillars[k]*weights[k] for k in weights)+.15*synergy/10
    # Weakest pillars constrain extreme scores; a list cannot max out merely by ramping.
    balance=.90+.10*min(pillars.values())
    commander_factor=1 if commander_availability is None else .85+.15*min(1,commander_availability/.5)
    raw*=balance*commander_factor
    # Graduated competitive readiness: no mandatory fast-mana gate or threshold.
    disruption=capped(cheap_interaction,12)
    plan=max(decisive,.70*standalone,.78*combo_score)
    competitive=(.28*access+.23*speed+.22*disruption+.27*plan)*(.65+.35*min(access,disruption,plan))
    uncapped=1+6.2*raw**1.65+5.0*competitive**2
    # Smooth top-end only; avoid flattening efficient decks at exactly 10.
    scaled=uncapped if uncapped<=8 else 8+2*(1-math.exp(-(uncapped-8)/2))
    value=round(max(1,min(10,scaled)),2)
    # The parts are normalized sub-scores (0–10), not additive power points.
    parts={k:round(v*10,3) for k,v in pillars.items()}
    parts["Sinergia"]=synergy
    saltness=round(10*(1-math.exp(-sum(salt.values())/14)),2)
    return {"value":value,"combo_evaluation":{"score":round(combo_score*10,2),"complete":complete,"near":near},"wincons":wins,"wincon_evaluation":wincon_evaluation,"components":parts,"counts":{k:counts[k] for k in ("ramp","draw","interaction","tutors","protection","resilience","win")},
            "synergy":synergy,"saltness":saltness,"themes":themes[:12],"affinity":affinity,"salt_reasons":[{"label":k,"weight":round(v,2)} for k,v in salt.most_common()],
            "model_version":VERSION,"pillars":parts,"score_factors":{"balance":round(balance,3),"commander_factor":round(commander_factor,3),"effective_speed":round(speed*10,2),"early_ramp":round(early_ramp,2),"fast_mana_contribution":round(fast_bonus*10,2),"uncapped":round(uncapped,2),"fast_mana":fast_mana,"competitive_readiness":round(competitive*100,1),"efficient_tutors":efficient_tutors,"cheap_interaction":cheap_interaction},"mana":{"lands":round(lands,1),"target":round(target,1),"color_coverage":round(color_fit*100,1) if coverage_known else None,"projected_sources":{k:round(v,2) for k,v in projected.items() if v>0},"on_time":round(100*ontime,1),"commander_availability":round(100*commander_availability,1) if commander_availability is not None else None,"land_quality":round(land_quality*100,1),"tapped_lands":round(tapped,1)}}
