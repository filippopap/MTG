"""Shared Commander deck assessment. The score is a transparent local heuristic,
not an official rating. Bracket rules snapshot: Wizards, 14 December 2026."""
from collections import Counter
from services.power_model import measure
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
def parse_combos(data,section="included"):
    result=data.get("results",data)
    if not isinstance(result,dict) or not isinstance(result.get(section),list):raise ValueError("Formato risposta combo non riconosciuto.")
    combos=[];seen=set()
    for v in result[section]:
        if not isinstance(v,dict):continue
        if isinstance(v.get("variant"),dict):v=v["variant"]
        if (v.get("legalities") or {}).get("commander") is False:continue
        ident=str(v.get("id") or "")
        if ident and ident in seen:continue
        seen.add(ident)
        uses=[]
        for u in v.get("uses",[]):
            c=u.get("card") or {};name=c.get("name") if isinstance(c,dict) else str(c)
            if name:uses.append({"name":name,"oracle_id":c.get("oracleId") or c.get("oracle_id") if isinstance(c,dict) else None,"quantity":u.get("quantity",1),"zones":u.get("zoneLocations") or [],"must_be_commander":bool(u.get("mustBeCommander")),"states":[u[k] for k in ("battlefieldCardState","exileCardState","libraryCardState","graveyardCardState") if u.get(k)]})
        if not uses:continue
        features=[]
        for p in v.get("produces",[]):
            f=p.get("feature") or {};name=f.get("name") if isinstance(f,dict) else str(f)
            if name:features.append(name)
        combos.append(dict(id=ident,commander_legal=(v.get("legalities") or {}).get("commander"),bracket=v.get("bracket") if type(v.get("bracket")) is int and 1<=v["bracket"]<=5 else None,uses=uses,results=features,templates=_labels(v.get("requires")),description=v.get("description") or "",easy_prerequisites=v.get("easyPrerequisites") or "",notable_prerequisites=v.get("notablePrerequisites") or "",prerequisites="\n".join(str(v[k]) for k in ("easyPrerequisites","notablePrerequisites") if v.get(k)),mana=v.get("manaNeeded") or "",link="https://commanderspellbook.com/combo/"+urllib.parse.quote(ident,safe="")+"/" if ident else ""))
    return combos

ZONE_LABELS={"B":"Campo di battaglia","H":"Mano","G":"Cimitero","E":"Esilio","L":"Biblioteca","C":"Zona di comando","S":"Pila"}
def text_lines(value):
    return [re.sub(r"^\s*(?:[-•]\s+|\d+[.)]\s+)","",line).strip() for line in str(value or "").splitlines() if line.strip()]
def combo_display(combos,entries):
    """Resolve participant names to the actual deck printing, retain legacy cache compatibility."""
    index={};ids=set()
    for card,z,q in entries:
        if z not in ("Mazzo","Comandante"):continue
        ids.add(card["id"])
        for name in [card["name"],*card.get("aliases",[]),*card["name"].split(" // ")]:
            if name:index.setdefault(norm(name.replace("’","'")),card["id"])
    result=[]
    for combo in combos:
        c=dict(combo);c["templates"]=c.get("templates") or [];c["results"]=c.get("results") or [];c["steps"]=text_lines(c.get("description"))
        c["prerequisite_lines"]=text_lines(c.get("prerequisites"))
        c["uses"]=[{**u,"quantity":u.get("quantity",1),"card_id":u.get("oracle_id") if u.get("oracle_id") in ids else index.get(norm(u["name"].replace("’","'"))),"zone_labels":[ZONE_LABELS.get(z,z) for z in u.get("zones",[])],"states":u.get("states",[])} for u in c["uses"]]
        result.append(c)
    return result

class Spellbook:
    def __init__(self,path,db=None):
        from services.spellbook_bulk import BulkCatalog
        self.path=path;self.db=db;self.lock=threading.Lock();self.bulk=BulkCatalog(path.parent/"spellbook.sqlite3")
    def key(self,entries):return hashlib.sha256(json.dumps(deck_payload(entries),sort_keys=True).encode()).hexdigest()
    def cached(self,entries,allow_stale=False):
        try:
            d=json.loads((self.path/(self.key(entries)+".json")).read_text(encoding="utf-8"))
            snapshot=self.bulk.snapshot();revision=d["data"].get("catalog_revision")
            stale=(revision!=snapshot["revision"]) if snapshot else bool(revision) or time.time()-d["at"]>=86400
            stale=stale or d["data"].get("legality_version")!=2
            if allow_stale:return {**self.verify(entries,d["data"]),"cached_at":d["at"],"cache_stale":stale}
            if not stale and "near_combos" in d["data"]:return {**self.verify(entries,d["data"]),"cached_at":d["at"],"cache_stale":False}
        except (OSError,ValueError,KeyError,TypeError):pass
        if allow_stale:
            try:return self.verify(entries,json.loads((self.path/(self.key(entries)+".seed.json")).read_text(encoding="utf-8")))
            except (OSError,ValueError):pass
        return None
    def seed(self,entries,remote):
        if not remote:return
        try:
            self.path.mkdir(parents=True,exist_ok=True)
            data={"status":"pending","combos":[],"near_combos":[*remote.get("combos",[]),*remote.get("near_combos",[])],"signals":{}}
            file=self.path/(self.key(entries)+".seed.json");file.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")
        except OSError:pass
    def post(self,endpoint,payload):
        req=urllib.request.Request("https://backend.commanderspellbook.com/"+endpoint,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json","Accept":"application/json","User-Agent":"MTGDeckStudio/4.44"},method="POST")
        with urllib.request.urlopen(req,timeout=15) as res:return json.loads(res.read(12_000_000))
    def analyze(self,entries):
        with self.lock:return self._analyze(entries)
    def _analyze(self,entries):
        cached=self.cached(entries)
        if cached and "near_combos" in cached:return cached
        payload=deck_payload(entries)
        if not payload["commanders"] or not payload["main"]:return {"status":"unavailable","error":"Seleziona un comandante e aggiungi carte."}
        if self.bulk.snapshot():
            try:return self._save(entries,self.bulk.analyze(entries))
            except Exception as exc:return {"status":"unavailable","error":"Catalogo locale Spellbook: "+str(exc)}
        try:
            raw=self.post("find-my-combos",payload)
            combos=parse_combos(raw)
            result_data=raw.get("results",raw)
            near=[]
            for section in ("almostIncluded","almost_included"):
                if isinstance(result_data.get(section),list):near.extend(parse_combos(raw,section))
        except Exception as exc:return {"status":"unavailable","error":"Commander Spellbook non disponibile: "+str(exc)}
        result={"status":"ok","combos":combos,"near_combos":near,"signals":{}}
        try:
            raw=self.post("estimate-bracket",payload)
            if isinstance(raw,dict):
                result["signals"]={k:bool(raw.get(k)) for k in ("massLandDenialCards","massLandDenialTemplates","massLandDenialCombos","extraTurnCards","extraTurnTemplates","extraTurnsCombos","lockCombos","twoCardCombos")}
        except Exception:result["bracket_note"]="Segnali avanzati Spellbook non disponibili; valutazione locale."
        return self._save(entries,result)
    def verify(self,entries,result):
        from services.combo_model import verify_legality
        return verify_legality(self.db,entries,result) if self.db is not None else result
    def _save(self,entries,result):
        result={**result,"legality_version":2}
        at=time.time()
        try:
            self.path.mkdir(parents=True,exist_ok=True)
            file=self.path/(self.key(entries)+".json");tmp=file.with_suffix("."+uuid.uuid4().hex+".tmp");tmp.write_text(json.dumps({"at":at,"data":result},ensure_ascii=False),encoding="utf-8");tmp.replace(file)
        except OSError:pass
        return {**self.verify(entries,result),"cached_at":at,"cache_stale":False}

def power_is_provisional(remote):
    remote=remote or {}
    return remote.get("status")!="ok" or bool(remote.get("cache_stale")) or bool(remote.get("legality_legacy")) or bool(remote.get("legality_unknown")) or not isinstance(remote.get("combos"),list)

def evaluate(entries,fmt,remote=None):
    if fmt!="Commander":return None
    chosen=[(c,z,q) for c,z,q in entries if z in ("Mazzo","Comandante")]
    commanders=[c for c,z,q in chosen if z=="Comandante" for _ in range(min(q,3))]
    count=sum(q for _,_,q in chosen)
    quantities=Counter()
    for c,z,q in chosen:quantities[c["id"]]+=q
    gc=[];fast=[];extra=[];denial=[];banned=[]
    for c,z,q in chosen:
        keys=card_keys(c);name=c["name"];oracle=(c.get("oracle") or "").lower();head=c.get("type","").split(" // ")[0].split(" — ")[0]
        if keys&GC:gc.extend([name]*q)
        if keys&FAST:fast.extend([name]*q)
        if c.get("legalities",{}).get("commander") in ("banned","not_legal"):banned.append(name)
        if re.search(r"take (?:an|one|two|three|\d+) extra turns?",oracle):extra.append(name)
        if re.search(r"destroy all lands|destroy all nonbasic lands|each player sacrifices (?:all|their) lands|lands? (?:don't|do not|can't|cannot) untap",oracle):denial.append(name)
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
    complete=count==100 and commander_group_valid(commanders)
    illegal_identity=[c["name"] for c,z,q in chosen if commander_group_valid(commanders) and not set(c.get("colors","")).issubset(set(identity(commanders)))]
    excess=[c["name"] for c,z,q in chosen if quantities[c["id"]]>copy_limit(c,"Commander")]
    legal=not (banned or illegal_identity or excess)
    warnings=[]
    if not complete:warnings.append("Lista incompleta o gruppo comandante non valido (100 carte incluso/i comandante/i richieste).")
    if illegal_identity:warnings.append("Identità colore non compatibile: "+", ".join(illegal_identity))
    if excess:warnings.append("Limite copie superato: "+", ".join(dict.fromkeys(excess)))
    if banned:warnings.append("Carte non legali: "+", ".join(banned))
    model=measure(entries,remote)
    model["combo_evaluation"]["near"]=combo_display(model["combo_evaluation"]["near"],entries)
    valid=complete and legal
    provisional=power_is_provisional(remote)
    power_status=("Aggiorna catalogo Spellbook" if remote.get("legality_legacy") else "Legalità combo non verificata completamente" if remote.get("legality_unknown") else "Analisi combo non recente" if remote.get("cache_stale") else "Analisi combo non disponibile" if remote.get("status")=="unavailable" else "Combo non ancora analizzate") if provisional else ("Combo analizzate · catalogo SQLite" if remote.get("catalog_revision") else "Combo analizzate per questa lista")
    return dict(power=model["value"] if valid else None,power_provisional=provisional,power_status=power_status,synergy=model["synergy"] if chosen else None,saltness=model["saltness"] if chosen else None,
                model_version=model["model_version"],combo_evaluation=model["combo_evaluation"],wincons=model["wincons"],wincon_evaluation=model["wincon_evaluation"],themes=model["themes"],salt_reasons=model["salt_reasons"],mana=model["mana"],score_factors=model["score_factors"],
                warnings=warnings,components=model["components"],counts=model["counts"],complete=complete,bracket=n,bracket_name=BRACKETS[n],
                reasons=reasons or ["Nessun segnale superiore rilevato localmente"],gc=gc,fast=fast,extra_turns=extra,mass_land_denial=denial,banned=banned,
                combos=combo_display(combos,entries),combo_status=remote.get("status","pending"),error=remote.get("error"),bracket_note=remote.get("bracket_note"),date=RULES_DATE,
                method="Modello locale MTG Deck Studio 4.4 (1–10), basato su cinque pilastri: flusso di carte, interazione, velocità, condizioni di vittoria e mana. Integra sinergia, affidabilità degli effetti, copertura marginale del mana (fetch con bersagli compatibili e MDFC ponderate), disponibilità in curva solo terre, bilanciamento e curva non lineare. I sotto-score sono su 10 e non additivi. La velocità è graduata mediante ramp, accelerazione iniziale, curva, disponibilità del mana e combo efficienti. Il mana veloce aggiunge un bonus limitato, non determina un tetto. La preparazione competitiva combina accesso alle carte, velocità, interazione economica e chiusure efficienti. Chiusure autonome e combo sono vie complementari: contano effetti reali, supporto alle ultimate, qualità e ridondanza delle linee distinte, con rendimenti decrescenti. Le combo Spellbook pesano pezzi, mana, risultati e prerequisiti. La fascia alta usa una compressione graduata per evitare la saturazione a 10; non sono probabilità di vittoria. La simulazione mana effettivo è separata e non altera direttamente il Power. Saltness indipendente.")
