"""Oracle-based functional labels, independent from printing and price data."""
import re
from functools import lru_cache

# Ordered, specific functions before broader themes; all matching labels retained.
RULES={
 "Ramp":r"add (?:\{|one mana|two mana|three mana|an amount of mana|mana of)|search your library for [^.\n]*land[^.\n]*battlefield|create [^.\n]*treasure tokens?|costs? [^.\n]*less to cast|play an additional land",
 "Pescata":r"\bdraw (?:a|one|two|three|four|five|x|\d+|that many) cards?|draw cards",
 "Vantaggio carte":r"exile [^.\n]*top [^.\n]*cards?|look at [^.\n]*top [^.\n]*put [^.\n]*into your hand",
 "Spot removal":r"destroy (?:up to [^.\n]* )?target|exile (?:up to [^.\n]* )?target (?!spell|card from)|return target [^.\n]*to (?:its|their|your) owner's hand|target [^.\n]*gets? -\d+/-\d+|damage to (?:any target|target creature)|fight target",
 "Rimozione di massa":r"destroy all|exile all|return all [^.\n]*to [^.\n]*hands?|each (?:player|opponent) sacrifices?|all creatures get -",
 "Counterspell":r"counter (?:up to [^.\n]* )?target (?:spell|activated ability|triggered ability)|counter that spell",
 "Tutor":r"search your library for",
 "Protezione":r"hexproof|indestructible|shroud|protection from|\bward\b|phase out|prevent all",
 "Recursion":r"return [^.\n]*from your graveyard|cast [^.\n]*from your graveyard|flashback|escape|unearth",
 "Rianimazione":r"return [^.\n]*from (?:your|a|any) graveyard[^.\n]*battlefield|put [^.\n]*from [^.\n]*graveyard[^.\n]*battlefield",
 "TAP":r"(?<!un)\btap (?:up to |any number of |all |each |another |target |an untapped |a creature|a permanent|a land)",
 "Entra TAPpata":r"enters (?:the battlefield )?tapped",
 "Abilità TAP":r"\{t\}[^:\n]*:",
 "Abilità STAP":r"\{q\}[^:\n]*:",
 "STAP":r"(?<!doesn't )(?<!don't )(?<!can't )(?<!not )\buntap (?:up to |any number of |all |each |another |target |[a-z]+)|untaps? during",
 "Segnalini":r"put [^.\n]*counters? on|enters with [^.\n]*counters?|with [^.\n]*\+1/\+1 counters?",
 "Rimuove segnalini":r"remove [^.\n]*counters? from",
 "Proliferare":r"\bproliferate\b",
 "Pedine":r"create [^.\n]*tokens?",
 "Tesori":r"create [^.\n]*treasure tokens?",
 "Sacrificio":r"\bsacrifice (?:a|an|another|one|any|this|[a-z]+)|whenever [^.\n]*sacrifice",
 "Blink":r"exile [^.\n]*then return|exile [^.\n]*return [^.\n]*battlefield|exile [^.\n]*at the beginning of the next end step",
 "ETB":r"(?:when|whenever) [^.\n]*enters(?: the battlefield)?",
 "Landfall":r"landfall|whenever [^.\n]*land [^.\n]*enters",
 "Macina":r"\bmills?\b|put [^.\n]*top [^.\n]*library into [^.\n]*graveyard",
 "Scarto":r"\bdiscards?\b",
 "Scry":r"\bscry\b",
 "Surveil":r"\bsurveil\b",
 "Guadagno vita":r"gains? [^.\n]*life\b|lifelink",
 "Danno diretto":r"deals? [^.\n]*damage to|each opponent loses [^.\n]*life",
 "Potenziamento":r"gets? \+\d+/\+\d+|gets? \+x/\+x|creatures you control get",
 "Costo alternativo":r"without paying [^.\n]*mana cost|alternative cost",
 "Stax":r"players? can't|opponents? can't|spells [^.\n]*cost [^.\n]*more|doesn't untap|don't untap",
 "Furto":r"gain control of",
 "Turni extra":r"extra turns?",
 "Combattimento extra":r"additional combat",
 "Vittoria alternativa":r"you win the game|opponent[s]? lose the game",
 "Copia":r"copy target|create [^.\n]*copy of|becomes a copy|copy that spell",
 "Raddoppio":r"twice that many|double the number|double [^.\n]*damage",
 "Fissaggio mana":r"mana of any (?:one )?colou?r|mana in any combination of colou?rs",
 "Equipaggiamento":r"\bequip\b",
 "Aura":r"\benchant (?:creature|permanent|land|artifact|player)",
}
_TAP_COST=re.compile(RULES["Abilità TAP"])
# Activated mana abilities produce mana on resolution and do not target.
# Restrict this heuristic to land faces; ordinary mana rocks/dorks keep their tags.
_MANA_OUTPUT=re.compile(r"\badd\s+(?:[^.\n:;]*?\bmana\b|[^.\n:;]*?\{(?:[wubrgc]|[0-9]+)\})")
_BASIC_TYPES={"plains","island","swamp","mountain","forest"}

def _mana_effect(text):
    return bool(_MANA_OUTPUT.search(text)) and not re.search(r"\btarget\b",text)

def _land_face(typ):
    return "land" in typ.lower().split(" — ")[0].split()

def _land_labels(oracle,typ,produced_mana):
    """Return whether a real utility TAP / non-mana entrance label remains.

    Scryfall compact cards separate face text by a double newline. In ambiguous
    multiface data keep the original tags instead of removing a nonland ability.
    """
    types=typ.split(" // ")
    if not any(_land_face(face) for face in types):return None
    faces=oracle.split("\n\n") if len(types)>1 else [oracle]
    if len(faces)!=len(types):return None
    keep_tap=keep_entry=False
    for face,kind in zip(faces,types):
        if not _land_face(kind):
            keep_tap|=bool(_TAP_COST.search(face))
            keep_entry|=bool(re.search(RULES["Entra TAPpata"],face))
            continue
        mana_source=bool(_BASIC_TYPES.intersection(kind.lower().split(" — ")[-1].split()))
        if len(types)==1 and produced_mana:mana_source=True
        for line in face.splitlines():
            matches=list(_TAP_COST.finditer(line))
            for i,match in enumerate(matches):
                # Multiple distinct activations can share a line.
                end=matches[i+1].start() if i+1<len(matches) else len(line)
                effect=line[match.end():end]
                if _mana_effect(effect):mana_source=True
                else:keep_tap=True
            # A land can produce mana without tapping (e.g. sacrifice abilities).
            if not matches and ":" in line and _mana_effect(line.partition(":")[2]):
                mana_source=True
        if not mana_source and re.search(RULES["Entra TAPpata"],face):keep_entry=True
    return keep_tap,keep_entry

@lru_cache(maxsize=24000)
def _auto(oracle,typ,keywords,produced_mana=False):
    clean=re.sub(r"\([^)]*\)","",oracle.lower().replace("’","'"))
    t=clean+" "+keywords.lower()
    result=[tag for tag,pat in RULES.items() if re.search(pat,t)]
    if "Blink" in result and "Spot removal" in result and re.search(r"exile target [^.\n]*you control",t) and not re.search(r"destroy target|exile target [^.\n]*opponent controls|damage to (?:any target|target creature)",t):result.remove("Spot removal")
    if "Land" in typ.split(" // ")[0].split(" — ")[0] and "Ramp" in result:result.remove("Ramp")
    policy=_land_labels(clean,typ,produced_mana)
    if policy is not None:
        for tag,keep in zip(("Abilità TAP","Entra TAPpata"),policy):
            if not keep and tag in result:result.remove(tag)
    # A land ramp spell is generally not a general-purpose tutor.
    if "Ramp" in result and re.search(r"search your library for [^.\n]*land",t) and "Tutor" in result:result.remove("Tutor")
    return tuple(result)

def automatic(card):
    return list(_auto(card.get("oracle") or "",card.get("type") or ""," ".join(card.get("keywords") or ()),bool(card.get("produced_mana"))))

def effective(card):
    removed={s.casefold() for s in card.get("tag_removed",[])}
    return list(dict.fromkeys([s for s in automatic(card) if s.casefold() not in removed]+card.get("tag_added",[])))

def normalize(tags):
    result=[];seen=set();canonical={s.casefold():s for s in RULES}
    for t in tags:
        t=" ".join(t.split())
        if not t or len(t)>60 or any(ord(v)<32 for v in t):raise ValueError("Etichetta non valida (1–60 caratteri).")
        t=canonical.get(t.casefold(),t)
        if t.casefold() not in seen:result.append(t);seen.add(t.casefold())
    return result

def annotate(value, overrides=None):
    """Only real card-shaped objects; never walk or rewrite unrelated metadata."""
    if isinstance(value,dict):
        if "id" in value and "name" in value and "oracle" in value and "type" in value:
            if overrides is not None and value["id"] in overrides:
                value.update(overrides[value["id"]])
            value["auto_tags"]=automatic(value);value["role_tags"]=effective(value)
        for k,v in value.items():
            if k not in ("auto_tags","role_tags"):annotate(v,overrides)
    elif isinstance(value,(tuple,list)):
        for v in value:annotate(v,overrides)

def install(db):
    with db.connect() as c:c.execute("""CREATE TABLE IF NOT EXISTS card_tag_history(
        id INTEGER PRIMARY KEY AUTOINCREMENT,card_id TEXT NOT NULL,actor TEXT NOT NULL,
        before_tags TEXT NOT NULL,after_tags TEXT NOT NULL,created TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))""")

def overrides_for(db, value):
    ids=set()
    def gather(v):
        if isinstance(v,dict):
            if isinstance(v.get("id"),str) and "oracle" in v and "type" in v:ids.add(v["id"])
            for x in v.values():gather(x)
        elif isinstance(v,(list,tuple)):
            for x in v:gather(x)
    gather(value);out={}
    for i in range(0,len(ids),300):
        batch=list(sorted(ids))[i:i+300]
        for r in db.rows("SELECT id,json_extract(data,'$.tag_added') AS a,json_extract(data,'$.tag_removed') AS b FROM cards WHERE id IN ("+",".join("?" for _ in batch)+") AND (json_type(data,'$.tag_added') IS NOT NULL OR json_type(data,'$.tag_removed') IS NOT NULL)",batch):
            import json
            out[r["id"]]={"tag_added":json.loads(r["a"] or "[]"),"tag_removed":json.loads(r["b"] or "[]")}
    return out

def update(db,cid,tags,actor):
    import json
    desired=normalize(tags)
    if len(desired)>60:raise ValueError("Massimo 60 etichette per carta.")
    with db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        row=con.execute("SELECT data FROM cards WHERE id=?",(cid,)).fetchone()
        if not row:raise KeyError(cid)
        c=json.loads(row["data"]);before=effective(c);auto=automatic(c)
        c["tag_added"]=[t for t in desired if t not in auto]
        c["tag_removed"]=[t for t in auto if t not in desired]
        after=effective(c)
        if set(before)!=set(after):
            con.execute("UPDATE cards SET data=? WHERE id=?",(json.dumps(c,ensure_ascii=False),cid))
            con.execute("INSERT INTO card_tag_history(card_id,actor,before_tags,after_tags) VALUES(?,?,?,?)",(cid,actor,json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False)))
    return c
