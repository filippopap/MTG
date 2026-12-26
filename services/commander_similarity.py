"""Mechanic-based commander discovery, with explicit EDHREC similar recommendations when available."""
from collections import Counter
import json,re,time
from core.collection_data import norm,eligible_commander,commander_alone
from services.commander_data import BASE,slug
from services.compare_analytics import text

# Label, text pattern, relative specificity, searchable Oracle phrase.
RULES=(
 ("Landfall / terre",r"landfall|land[^.]{0,50}enters|play (?:an|one|two) additional land|land cards? from your graveyard",4,"landfall"),
 ("ETB",r"whenever[^.]*enters|another[^.]*enters|permanent entering|entering the battlefield|if[^.]*enters[^.]*trigger|enters under your control",3,"enters"),
 ("Blink / flicker",r"exile[^.]{0,120}(?:return|returns)[^.]{0,100}battlefield|exile[^.]*at the beginning of the next end step",5,"return it to the battlefield"),
 ("Segnalini +1/+1",r"\+1/\+1 counters?",4,"+1/+1 counter"),
 ("Proliferare",r"\bproliferate\b",5,"proliferate"),
 ("Altri segnalini",r"(?:charge|shield|stun|loyalty|experience|quest|time|oil|finality|flying|poison) counters?",4,"counter"),
 ("Pedine",r"creat(?:e|es|ing)[^.]*tokens?|tokens? you control|token[^.]{0,40}enters",4,"token"),
 ("Sacrificio",r"\bsacrific(?:e|es|ing)|whenever[^.]*dies",4,"sacrifice"),
 ("Cimitero / reanimator",r"(?:return|put|cast|play)[^.]{0,110}(?:from|in) (?:your|a|an opponent.s|that player.s) graveyard|cards? in your graveyard|\b(?:reanimate|unearth|flashback|escape|delve|dredge|threshold|delirium)\b",4,"graveyard"),
 ("Macinare",r"\bmill(?:s|ing)?\b|cards?[^.]*from[^.]*library[^.]*graveyard",4,"mill"),
 ("Artefatti",r"artifact(?:s| cards?| spells?)?[^.]{0,65}(?:enters|dies|you control|you cast|you own|from your|cost)|(?:cast|sacrifice|control|create)[^.]{0,60}artifacts?|artifact affinity|affinity for artifacts",4,"artifact"),
 ("Incantesimi",r"enchantment(?:s| cards?| spells?)?[^.]{0,65}(?:enters|dies|you control|you cast|from your|cost)|(?:cast|control|create)[^.]{0,60}enchantments?|constellation",4,"enchantment"),
 ("Spellslinger",r"instants? (?:or|and) sorcer(?:y|ies)|instant and/or sorcery|instant spells?|sorcery spells?|\b(?:magecraft|storm|prowess)\b",4,"instant or sorcery"),
 ("Copia magie / permanenti",r"copy (?:of |target |that |an? |the )|copies of",4,"copy"),
 ("Tesori",r"\btreasure tokens?\b|treasures? you control",4,"treasure"),
 ("Cibo",r"\bfood tokens?\b|foods? you control|sacrifice a food",4,"food"),
 ("Indizi / investigate",r"\b(?:investigate|clue tokens?)\b",4,"investigate"),
 ("Equipment",r"\b(?:equipment|equipped|equip)\b",4,"equipment"),
 ("Aura",r"\bauras?\b|enchanted creature",4,"aura"),
 ("Attacco / combat",r"whenever[^.]*attacks?|attacking creatures?|creatures? you control attack|additional combat phase|combat damage to",3,"attacks"),
 ("Voltron",r"(?:equipped|enchanted) creature|commander[^.]*combat damage|this creature[^.]*gets \+|attach[^.]*to this creature",3,"equipped"),
 ("Pescata / wheels",r"whenever[^.]*draws?[^.]*cards?|each player draws|draw your second|draw[^.]*then discard|discard[^.]*then draw",3,"draw"),
 ("Scarto",r"\bdiscard(?:s|ing)?\b",3,"discard"),
 ("Lifegain",r"whenever[^.]*gain[^.]*life|if you gained life|lifelink|life you gain",4,"gain life"),
 ("Drain",r"each opponent loses[^.]*life|opponent[^.]*loses[^.]*life and you gain",4,"each opponent loses"),
 ("Esilio / impulse",r"(?:cast|play)[^.]{0,90}from exile|exile the top[^.]*|cast[^.]*exiled",4,"from exile"),
 ("Poison / toxic",r"\b(?:toxic|infect|poison counters?)\b",5,"poison"),
 ("Energy",r"\{e\}|energy counters?",5,"energy"),
 ("Topdeck",r"top card of your library|look at the top|reveal the top|\b(?:scry|surveil)\b",3,"top card"),
 ("Ramp / mana",r"add \{[^}]+\}|add [^.]*mana|additional mana|costs? [^.]*less to cast",2,"add"),
 ("Stax / tasse",r"opponents?[^.]*costs? [^.]*more|players? (?:can.t|cannot)|opponents? (?:can.t|cannot)|spells?[^.]*costs? [^.]*more",4,"can't"),
 ("Creature di forza elevata",r"power (?:4|5|6|seven|greater|equal|or greater)|creatures? with power [4-9]",4,"power"),
 ("Historic / leggendarie",r"historic spells?|legendary spells?|legendary permanents?|legendary creatures? you control",4,"legendary"),
 ("Veicoli",r"\b(?:vehicles?|crew)\b",4,"vehicle"),
 ("Planeswalker",r"planeswalkers?[^.]{0,55}(?:you control|loyalty|ability)|loyalty abilities?",4,"planeswalker"),
)
TRIBES=("Angel","Assassin","Beast","Bird","Cat","Cleric","Demon","Dinosaur","Dragon","Druid","Dwarf","Eldrazi","Elemental","Elf","Faerie","Goblin","Human","Knight","Merfolk","Ninja","Pirate","Rogue","Soldier","Spirit","Sliver","Vampire","Warrior","Wizard","Zombie","Wolf","Horror","Rat","Squirrel","Saproling","Phyrexian","Samurai","Shaman","Construct","Equipment","Golem","Hydra","Insect","Fungus")
WEIGHTS={label:w for label,pat,w,phrase in RULES}
PHRASES={label:phrase for label,pat,w,phrase in RULES}
def mechanics(card):
    desc=text(card).casefold()
    out={label:w for label,pat,w,phrase in RULES if re.search(pat,desc)}
    # A creature being an Elf does not by itself make it an Elf tribal commander.
    for tribe in TRIBES:
        t=tribe.casefold()
        if re.search(r"\b"+t+r"s?\b[^.]{0,55}(?:you control|spells?|enters|dies|attacks?|cards?|gets?|have|cost)|(?:other|each|another|cast a|cast an|number of|for each)\s+(?:non)?"+t+r"s?\b",desc):
            out["Tribale · "+tribe]=5
    return out
def similar_names(data):
    names=[]
    if not isinstance(data,dict):return []
    for row in data.get("similar") or []:
        if isinstance(row,str):names.append(row)
        elif isinstance(row,dict) and isinstance(row.get("name"),str):names.append(row["name"])
    for group in data.get("container",{}).get("json_dict",{}).get("cardlists",[]):
        header=(str(group.get("header",""))+" "+str(group.get("tag",""))).casefold()
        if "similar" not in header and "related commander" not in header:continue
        for row in group.get("cardviews",[]):
            if isinstance(row,dict) and isinstance(row.get("name"),str):names.append(row["name"])
    return list(dict.fromkeys(names))
def related_names(service,commanders,online,progress):
    found=[];sources=[]
    for c in commanders:
        s=slug(c["name"]);existing=service.read("deckstats_"+s+".json");cached=service.read("similar_v2_"+s+".json") or (service.read("similar_"+s+".json") if not online else None)
        if existing and similar_names(existing.get("data")):
            found.extend(similar_names(existing["data"]));sources.append("EDHREC (cache)")
        elif cached and (not online or time.time()-cached.get("at",0)<86400):
            found.extend(cached.get("names",[]));sources.append("EDHREC (cache)")
        elif online:
            try:
                progress("EDHREC · ricerca commander simili…")
                raw=service.get(BASE+"/pages/commanders/"+s+".json");names=similar_names(raw)
                service.write("similar_v2_"+s+".json",{"at":time.time(),"names":names});found.extend(names)
                if names:sources.append("EDHREC")
            except Exception:
                if cached:found.extend(cached.get("names",[]));sources.append("EDHREC (cache precedente)")
    return list(dict.fromkeys(found)),list(dict.fromkeys(sources))
def discover_similar(db,api,service,commanders,online=True,progress=lambda _:None,candidate_cards=None):
    if not commanders or len(commanders)>2 or any(not eligible_commander(c) for c in commanders):raise ValueError("Seleziona almeno un comandante valido.")
    ref={}
    for c in commanders:ref.update(mechanics(c))
    ids={c["id"] for c in commanders};source_colors=set(x for c in commanders for x in c.get("colors",""))
    progress("Analisi meccaniche e catalogo locale…")
    pool=candidate_cards if candidate_cards is not None else [json.loads(row["data"]) for row in db.rows("SELECT data FROM cards WHERE instr(type,'Legendary')>0 OR instr(lower(oracle),'can be your commander')>0")]
    candidates={c["id"]:c for c in pool if eligible_commander(c) and c["id"] not in ids}
    related,sources=related_names(service,commanders,online,progress)
    explicit={norm(n) for n in related}
    missing=[n for n in related if not db.find(n)] if candidate_cards is None else []
    if online and missing:
        try:
            progress("Scryfall · dati dei commander simili…")
            fetched=api.resolve_identifiers([{"name":n} for n in missing[:75]])
            if fetched:db.upsert(fetched)
            for c in fetched:
                if eligible_commander(c) and c["id"] not in ids:candidates[c["id"]]=c
        except Exception:pass
    def score(c):
        features=mechanics(c);common=set(features)&set(ref)
        numerator=sum(ref[k] for k in common)
        denominator=sum(ref.values())+sum(features.values())
        sim=round(200*numerator/denominator) if numerator and denominator else None
        return features,sorted(common,key=lambda k:(-ref[k],k)),sim
    # In a partial catalog, supplement mechanical hits with one targeted search.
    local_hits=sum(bool(score(c)[1]) for c in candidates.values())
    if candidate_cards is None and online and local_hits<30 and ref:
        phrases=list(dict.fromkeys(PHRASES.get(k,k.split(" · ")[-1]) for k in sorted(ref,key=lambda k:-ref[k])))[:3]
        if phrases:
            try:
                progress("Scryfall · altri commander con meccaniche compatibili…")
                result,_=api.search("is:commander legal:commander ("+" or ".join('o:"'+p+'"' for p in phrases)+")")
                novel=[c for c in result if eligible_commander(c) and not db.find(c["name"])]
                if novel:db.upsert(novel)
                for c in result:
                    if eligible_commander(c) and c["id"] not in ids:candidates.setdefault(c["id"],db.find(c["name"]) or c)
            except Exception:pass
    output=[]
    for c in candidates.values():
        features,common,sim=score(c);from_edhrec=norm(c["name"]) in explicit
        if not common and not from_edhrec:continue
        cs=set(c.get("colors",""));output.append({"card":c,"score":sim,"shared":common,"mechanics":sorted(features),"edhrec":from_edhrec,"same_identity":cs==source_colors,"shared_colors":bool(cs&source_colors) or (not cs and not source_colors),"standalone":commander_alone(c)})
    output.sort(key=lambda r:(-(r["score"] or 0),not r["edhrec"],not r["same_identity"],r["card"].get("edhrec_rank") or 10**9,r["card"]["name"].casefold()))
    return {"reference":[c["name"] for c in commanders],"mechanics":sorted(ref,key=lambda k:(-ref[k],k)),"rows":output[:200],"source":"Meccaniche stimate dal testo Oracle"+(" + "+", ".join(sources) if sources else ""),"total":len(output),"online":online}
