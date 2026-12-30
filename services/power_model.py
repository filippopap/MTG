"""Explainable local Commander model v2. Oracle-text heuristics, not win odds.
Themes distinguish enablers from payoffs; no remote request inside a swap search.
"""
from functools import lru_cache
from collections import Counter,defaultdict
import re,math

VERSION="2.1"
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
def _features(name,typ,oracle,mv,mana,produced,keywords,back_land):
    t=(oracle+" "+keywords).lower().replace("’","'")
    # Remove explicit reminder text; the actual ability keyword remains.
    t=re.sub(r"\([^)]*\)","",t)
    head=typ.split(" // ")[0].split(" — ")[0];land="Land" in head
    spells=not land;role={}
    ramp=has(r"add (?:\{|one mana|two mana|three mana|an amount of mana|mana of)|search your library for [^.\n]*lands?|create [^.\n]*treasure tokens?|costs? [^.\n]*less to cast|play an additional land",t)
    if ramp and spells:role["ramp"]=1.2 if mv<=2 else .8 if mv<=4 else .45
    draw=has(r"\bdraw (?:a|one|two|three|four|five|x|\d+|that many) cards?|draw cards|exile [^.\n]*top [^.\n]*you may (?:play|cast)|look at [^.\n]*top [^.\n]*put [^.\n]*into your hand",t)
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

def measure(entries):
    """Same deterministic raw model for analysis and previews, independent of external combos."""
    chosen=[(c,z,q,features(c)) for c,z,q in entries if z in ("Mazzo","Comandante") and q>0]
    role=Counter();counts=Counter();en=Counter();pay=Counter();main_en=Counter();main_pay=Counter()
    salt=Counter();sources=Counter();commander_en=set();commander_pay=set()
    spells=lands=early=impact=mv_sum=known_sources=0;colors=set()
    for c,z,q,f in chosen:
        land,roles,a,b,s,early_card,high,p,back,mv=f
        weight=q*(2.5 if z=="Comandante" else 1)
        if z=="Comandante":commander_en.update(a);commander_pay.update(b);colors.update(c.get("colors") or "")
        if land and z=="Mazzo":
            lands+=q;impact+=q*high
            if p:known_sources+=q
            for color in p:sources[color]+=q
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
    themes.sort(key=lambda t:(-t["strength"],-int(t["commander"]),t["name"]))
    avg=mv_sum/max(1,spells);target=max(31,min(39,35+(avg-3)*1.3-min(4,role["ramp"]*.23)))
    land_fit=max(0,1-abs(lands-target)/max(target,18))
    color_fit=sum(capped(sources[k],max(3,lands*.22)) for k in colors)/len(colors) if colors and known_sources>=lands*.5 and lands>0 else 1
    curve=(.55*capped(early,12)+.45*max(0,min(1,(5.5-avg)/3.2))) if spells else 0
    parts={"Base":1.0,"Mana":1.2*land_fit*(.65+.35*color_fit),"Ramp":dscore(role["ramp"],9),
           "Pescata":dscore(role["draw"],10),"Interazione":dscore(role["interaction"],10),"Tutor":.5*dscore(role["tutors"],4),
           "Protezione":.5*dscore(role["protection"],5),"Resilienza":.5*dscore(role["resilience"],5),"Chiusura":.8*dscore(role["win"],6),
           "Sinergia":1.7*synergy/10,"Efficienza":.5*curve,"Impatto":.3*dscore(impact,5)}
    parts={k:round(v,3) for k,v in parts.items()}
    value=round(min(10,max(1,sum(parts.values()))),2)
    saltness=round(10*(1-math.exp(-sum(salt.values())/14)),2)
    return {"value":value,"components":parts,"counts":{k:counts[k] for k in ("ramp","draw","interaction","tutors","protection","resilience","win")},
            "synergy":synergy,"saltness":saltness,"themes":themes[:12],"affinity":affinity,"salt_reasons":[{"label":k,"weight":round(v,2)} for k,v in salt.most_common()],
            "model_version":VERSION,"mana":{"lands":round(lands,1),"target":round(target,1),"color_coverage":round(color_fit*100,1) if known_sources>=lands*.5 and known_sources else None}}
