"""Shared Commander deck assessment. The score is a transparent local heuristic,
not an official rating. Bracket rules snapshot: Wizards, 14 December 2026."""
from collections import Counter
import hashlib,json,re,time,urllib.request,urllib.parse,uuid,threading
from core.collection_data import norm,commander_group_valid,identity,copy_limit

RULES_DATE="2026-12-14"
BRACKETS={1:"Exhibition",2:"Battlecruiser",3:"Clash",4:"High-Power",5:"Unlimited"}
GC_NAMES="""Drannith Magistrate; Enlightened Tutor; Farewell; Humility; Serra's Sanctum; Smothering Tithe; Teferi's Protection; Cyclonic Rift; Displacer Kitten; Fierce Guardianship; Force of Will; Gifts Ungiven; Intuition; Mana Drain; Mystical Tutor; Narset, Parter of Veils; Rhystic Study; Thassa's Oracle; Ad Nauseam; Bolas's Citadel; Braids, Cabal Minion; Demonic Consultation; Demonic Tutor; Entomb; Griselbrand; Imperial Seal; Necropotence; Opposition Agent; Orcish Bowmasters; Tainted Pact; Tergrid, God of Fright; Gamble; Jeska's Will; Underworld Breach; Crop Rotation; Gaea's Cradle; Natural Order; Seedborn Muse; Survival of the Fittest; Vampiric Tutor; Sylvan Primordial; Worldly Tutor; Aura Shards; Grand Arbiter Augustin IV; Notion Thief; Ancient Tomb; Chrome Mox; Field of the Dead; Gemstone Caverns; Glacial Chasm; Grim Monolith; Lion's Eye Diamond; Mana Vault; Mishra's Workshop; Mox Amber; Mox Diamond; Mox Opal; The One Ring; The Tabernacle at Pendrell Vale"""
FAST_NAMES="""Ancient Tomb; Chrome Mox; Gaea's Cradle; Gemstone Caverns; Grim Monolith; Lion's Eye Diamond; Mana Vault; Mishra's Workshop; Mox Amber; Mox Diamond; Mox Opal; Serra's Sanctum"""
GC={norm(n.strip()) for n in GC_NAMES.split(";")}
FAST={norm(n.strip()) for n in FAST_NAMES.split(";")}
def card_keys(c):return {norm(n) for n in c.get("name","").split(" // ")}|{norm(c.get("name",""))}
def game_changer(c):return bool(card_keys(c)&GC)
def land_back(c):
    types=c.get("face_types") or c.get("type","").split(" // ")
    if len(types)<2 or "Land" in types[0].split(" — ")[0] or "Land" not in types[1].split(" — ")[0]:return False
    if c.get("layout"):return c["layout"]=="modal_dfc"
    # Legacy cached cards: transform/craft cards aren't lands you can play from hand.
    front=(c.get("oracle") or "")
    return not re.search(r"\b(transform\w*|craft|meld)\b",front,re.I)

def deck_payload(entries):
    payload={"commanders":[],"main":[]}
    for c,z,q in entries:
        if z in ("Mazzo","Comandante"):
            payload["commanders" if z=="Comandante" else "main"].append({"card":c["name"],"quantity":q})
    for v in payload.values():v.sort(key=lambda i:i["card"].casefold())
    return payload

def _labels(items):
    result=[]
    for item in items or []:
        if isinstance(item,dict):
            nested=item.get("template") or item.get("card") or {}
            label=item.get("name") or (nested.get("name") if isinstance(nested,dict) else str(nested)) or item.get("id")
        else:label=item
        if label:result.append(str(label))
    return result
def parse_combos(data):
    result=data.get("results",data)
    if not isinstance(result,dict) or not isinstance(result.get("included"),list):raise ValueError("Formato risposta combo non riconosciuto.")
    combos=[];seen=set()
    for v in result["included"]:
        if not isinstance(v,dict):continue
        ident=str(v.get("id") or "")
        if ident and ident in seen:continue
        seen.add(ident)
        uses=[]
        for u in v.get("uses",[]):
            c=u.get("card") or {};name=c.get("name") if isinstance(c,dict) else str(c)
            if name:uses.append({"name":name,"quantity":u.get("quantity",1),"zones":u.get("zoneLocations") or [],"must_be_commander":bool(u.get("mustBeCommander")),"states":[u[k] for k in ("battlefieldCardState","exileCardState","libraryCardState","graveyardCardState") if u.get(k)]})
        if not uses:continue
        features=[]
        for p in v.get("produces",[]):
            f=p.get("feature") or {};name=f.get("name") if isinstance(f,dict) else str(f)
            if name:features.append(name)
        combos.append(dict(id=ident,uses=uses,results=features,templates=_labels(v.get("requires")),description=v.get("description") or "",easy_prerequisites=v.get("easyPrerequisites") or "",notable_prerequisites=v.get("notablePrerequisites") or "",prerequisites="\n".join(str(v[k]) for k in ("easyPrerequisites","notablePrerequisites") if v.get(k)),mana=v.get("manaNeeded") or "",link="https://commanderspellbook.com/combo/"+urllib.parse.quote(ident,safe="")+"/" if ident else ""))
    return combos

ZONE_LABELS={"B":"Campo di battaglia","H":"Mano","G":"Cimitero","E":"Esilio","L":"Biblioteca","C":"Zona di comando","S":"Pila"}
def text_lines(value):
    return [re.sub(r"^\s*(?:[-•]\s+|\d+[.)]\s+)","",line).strip() for line in str(value or "").splitlines() if line.strip()]
def combo_display(combos,entries):
    """Resolve participant names to the actual deck printing, retain legacy cache compatibility."""
    index={}
    for card,z,q in entries:
        if z not in ("Mazzo","Comandante"):continue
        for name in [card["name"],*card.get("aliases",[]),*card["name"].split(" // ")]:
            if name:index.setdefault(norm(name.replace("’","'")),card["id"])
    result=[]
    for combo in combos:
        c=dict(combo);c["steps"]=text_lines(c.get("description"))
        c["prerequisite_lines"]=text_lines(c.get("prerequisites"))
        c["uses"]=[{**u,"card_id":index.get(norm(u["name"].replace("’","'"))),"zone_labels":[ZONE_LABELS.get(z,z) for z in u.get("zones",[])],"states":u.get("states",[])} for u in c["uses"]]
        result.append(c)
    return result

class Spellbook:
    def __init__(self,path):self.path=path;self.lock=threading.Lock()
    def key(self,entries):return hashlib.sha256(json.dumps(deck_payload(entries),sort_keys=True).encode()).hexdigest()
    def cached(self,entries,allow_stale=False):
        try:
            d=json.loads((self.path/(self.key(entries)+".json")).read_text(encoding="utf-8"))
            stale=time.time()-d["at"]>=86400
            if allow_stale:return {**d["data"],"cached_at":d["at"],"cache_stale":stale}
            if not stale:return {**d["data"],"cached_at":d["at"],"cache_stale":False}
        except (OSError,ValueError,KeyError,TypeError):pass
        return None
    def post(self,endpoint,payload):
        req=urllib.request.Request("https://backend.commanderspellbook.com/"+endpoint,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json","Accept":"application/json","User-Agent":"MTGDeckStudio/4.4"},method="POST")
        with urllib.request.urlopen(req,timeout=15) as res:return json.loads(res.read(12_000_000))
    def analyze(self,entries):
        with self.lock:return self._analyze(entries)
    def _analyze(self,entries):
        cached=self.cached(entries)
        if cached:return cached
        payload=deck_payload(entries)
        if not payload["commanders"] or not payload["main"]:return {"status":"unavailable","error":"Seleziona un comandante e aggiungi carte."}
        try:
            raw=self.post("find-my-combos",payload)
            combos=parse_combos(raw)
        except Exception as exc:return {"status":"unavailable","error":"Commander Spellbook non disponibile: "+str(exc)}
        result={"status":"ok","combos":combos,"signals":{}}
        try:
            raw=self.post("estimate-bracket",payload)
            if isinstance(raw,dict):
                result["signals"]={k:bool(raw.get(k)) for k in ("massLandDenialCards","massLandDenialTemplates","massLandDenialCombos","extraTurnCards","extraTurnTemplates","extraTurnsCombos","lockCombos","twoCardCombos")}
        except Exception:result["bracket_note"]="Segnali avanzati Spellbook non disponibili; valutazione locale."
        at=time.time()
        try:
            self.path.mkdir(parents=True,exist_ok=True)
            file=self.path/(self.key(entries)+".json");tmp=file.with_suffix("."+uuid.uuid4().hex+".tmp");tmp.write_text(json.dumps({"at":at,"data":result},ensure_ascii=False),encoding="utf-8");tmp.replace(file)
        except OSError:pass
        return {**result,"cached_at":at,"cache_stale":False}

def evaluate(entries,fmt,remote=None):
    if fmt!="Commander":return None
    chosen=[(c,z,q) for c,z,q in entries if z in ("Mazzo","Comandante")]
    commanders=[c for c,z,q in chosen if z=="Comandante" for _ in range(min(q,3))]
    count=sum(q for _,_,q in chosen)
    quantities=Counter()
    for c,z,q in chosen:quantities[c["id"]]+=q
    tally=Counter();gc=[];fast=[];extra=[];denial=[];banned=[];mv=0;nonland=0
    for c,z,q in chosen:
        keys=card_keys(c);name=c["name"];oracle=(c.get("oracle") or "").lower();head=c.get("type","").split(" // ")[0].split(" — ")[0]
        if keys&GC:gc.extend([name]*q)
        if keys&FAST:fast.extend([name]*q)
        if c.get("legalities",{}).get("commander") in ("banned","not_legal"):banned.append(name)
        if re.search(r"take (?:an|one|two|three|\d+) extra turns?",oracle):extra.append(name)
        if re.search(r"destroy all lands|destroy all nonbasic lands|each player sacrifices (?:all|their) lands|lands? (?:don't|do not|can't|cannot) untap",oracle):denial.append(name)
        if "Land" in head:continue
        nonland+=q;mv+=q*float(c.get("cmc") or 0)
        if re.search(r"add \{|search your library for (?:up to [^,]+ )?(?:a |an |two |any number of )?(?:basic |snow )?land|create [^.]*treasure token|costs? [^.]*less to cast",oracle):tally["ramp"]+=q
        if re.search(r"\bdraw (?:a|one|two|three|four|five|x|\d+) cards?\b",oracle):tally["draw"]+=q
        if re.search(r"counter target|destroy target|exile target|return target [^.]*to (?:its|their) owner's hand|destroy all|exile all",oracle):tally["interaction"]+=q
        if re.search(r"search your library for",oracle) and not re.search(r"search your library for [^.]*\bland cards?\b",oracle):tally["tutors"]+=q
    remote=remote or {};combos=remote.get("combos",[]);signals=remote.get("signals",{})
    pairs=[v for v in combos if sum(int(u.get("quantity",1)) for u in v["uses"])==2 and not v.get("templates")]
    n=2;reasons=[]
    if gc:n=3;reasons.append(f"{len(gc)} Game Changer")
    if len(gc)>3 or fast or pairs or signals.get("twoCardCombos") or len(extra)>1 or signals.get("extraTurnsCombos"):
        n=4
        if fast:reasons.append(f"{len(fast)} mana veloce permanente")
        if pairs or signals.get("twoCardCombos"):reasons.append("Combo a due carte rilevate (verificare intento)")
        if len(extra)>1 or signals.get("extraTurnsCombos"):reasons.append("Possibili turni extra multipli")
    if len(gc)>6 or len(fast)>3 or denial or any(signals.get(k) for k in ("massLandDenialCards","massLandDenialTemplates","massLandDenialCombos")):
        n=5
        if denial or any(signals.get(k) for k in ("massLandDenialCards","massLandDenialTemplates","massLandDenialCombos")):reasons.append("Possibile mass land denial")
    avg=mv/max(1,nonland)
    complete=count==100 and commander_group_valid(commanders)
    illegal_identity=[c["name"] for c,z,q in chosen if commander_group_valid(commanders) and not set(c.get("colors","")).issubset(set(identity(commanders)))]
    excess=[c["name"] for c,z,q in chosen if quantities[c["id"]]>copy_limit(c,"Commander")]
    legal=not (banned or illegal_identity or excess)
    warnings=[]
    if not complete:warnings.append("Lista incompleta o gruppo comandante non valido (100 carte incluso/i comandante/i richieste).")
    if illegal_identity:warnings.append("Identità colore non compatibile: "+", ".join(illegal_identity))
    if excess:warnings.append("Limite copie superato: "+", ".join(dict.fromkeys(excess)))
    if banned:warnings.append("Carte non legali: "+", ".join(banned))
    parts={"Base":2,"Ramp":round(min(tally["ramp"]/10,1)*1.35,2),"Pescata":round(min(tally["draw"]/10,1)*1.25,2),"Interazione":round(min(tally["interaction"]/10,1)*1.1,2),"Tutor":round(min(tally["tutors"]/6,1)*1.0,2),"Curva":round(max(0,min((5-avg)/3,1))*.8,2),"Game Changer":round(min(len(gc)/6,1)*1.4,2),"Combo":round(min(len(pairs)/3,1)*1.1,2)}
    return dict(power=round(min(10,sum(parts.values())),1) if complete and legal else None,warnings=warnings,components=parts,counts={k:tally[k] for k in ("ramp","draw","interaction","tutors")},complete=complete,bracket=n,bracket_name=BRACKETS[n],reasons=reasons or ["Nessun segnale superiore rilevato localmente"],gc=gc,fast=fast,extra_turns=extra,mass_land_denial=denial,banned=banned,combos=combo_display(combos,entries),combo_status=remote.get("status","pending"),error=remote.get("error"),bracket_note=remote.get("bracket_note"),date=RULES_DATE,method="Stima 1–10 locale: ramp, pescata, interazione, tutor, curva, Game Changer e combo note. Non è un punteggio ufficiale. Il bracket è un'indicazione prudenziale basata sui segnali rilevati, non una certificazione: intenzione, velocità e piano di gioco richiedono verifica; Exhibition è una scelta tematica.")
