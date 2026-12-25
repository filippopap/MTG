"""Quantity-weighted, shared comparison analytics. Unknown data is never zero-filled."""
from collections import Counter
import math,re
from shared.card_display import market_total,price_decimal
from core.collection_data import norm

COLOR_NAMES={"W":"Bianco","U":"Blu","B":"Nero","R":"Rosso","G":"Verde","C":"Incolore"}
TYPE_ORDER=(("Planeswalker","Planeswalker"),("Battle","Battaglie"),("Creature","Creature"),("Sorcery","Stregonerie"),("Instant","Istantanei"),("Artifact","Artefatti"),("Enchantment","Incantesimi"),("Land","Terre"))
ZONE_NAMES={"Mazzo":"Main","Comandante":"Commander","Sideboard":"Sideboard","Companion":"Companion","Maybeboard":"Maybeboard"}
# Non-exclusive textual indicators, not an automatic judge or deck strategy classifier.
ROLE_PATTERNS={
 "Ramp / produzione mana":r"add (?:\{[^}]+\}|(?:one|two|three|an amount of|x) mana)|search your library for[^.]*land[^.]*put[^.]*battlefield|costs? [^.]*less to cast|create[^.]*treasure",
 "Pescata":r"\b(?:draws?|drawing) (?:a|one|two|three|four|five|x|that many|[0-9]+) cards?\b",
 "Selezione carte":r"\b(?:scry|surveil|connive|discover|cascade)\b|look at the top",
 "Tutor":r"search your library",
 "Rimozione mirata":r"(?:destroy|exile|return)[^.]{0,80}target[^.]{0,100}(?:creature|permanent|artifact|enchantment|planeswalker|land)|deals?[^.]*damage to (?:any target|target creature)",
 "Rimozione globale":r"(?:destroy|exile|return|sacrifice) all (?:other )?(?:creatures|nonland permanents|permanents|artifacts|enchantments)|each creature gets -|deals?[^.]*damage to each creature",
 "Counterspell":r"counter target[^.]*spell",
 "Recupero dal cimitero":r"(?:return|put|cast|play)[^.]{0,110}(?:from|in) (?:your|a|an opponent.s|that player.s) graveyard",
 "Protezione":r"hexproof|indestructible|protection from|phase out|ward",
 "Creazione pedine":r"creat(?:e|es|ing)[^.]*tokens?",
 "Sacrificio":r"\bsacrific(?:e|es|ing)",
 "Segnalini +1/+1":r"\+1/\+1 counters?",
 "Terre / Landfall":r"landfall|land[^.]{0,45}enters|play (?:an|one|two) additional land",
 "Guadagno vita":r"gains?[^.]{0,45}life|lifelink",
 "Scarto":r"\bdiscard(?:s|ing)?\b",
 "Danno diretto":r"deals?[^.]{0,100}damage to (?:any target|each opponent|target player|target opponent)",
 "Macinare":r"\bmill(?:s|ing)?\b",
 "Accelerazione / copie spell":r"copy (?:target|that|an?)[^.]*spell|\b(?:storm|magecraft)\b",
}
def text(card):return (card.get("oracle") or "")+" "+ " ".join(card.get("keywords") or [])
def heads(card):return (card.get("type") or "").split(" // ")[0].split(" — ")[0].split()
def actual_colors(value):
    return "".join(x for x in "WUBRG" if x in (value or "")) or "C"
def finite(value):
    try:
        n=float(value);return n if math.isfinite(n) and n>=0 else None
    except (ValueError,TypeError):return None
def weighted_median(values):
    count=sum(values.values())
    if not count:return None
    positions=((count-1)//2,count//2);out=[];seen=0
    for value,qty in sorted(values.items()):
        for p in positions:
            if seen<=p<seen+qty:out.append(value)
        seen+=qty
    return sum(out)/2
def opening_land_probs(entries):
    main=[(c,q) for c,z,q in entries if z=="Mazzo"]
    if not main:return None
    if any(c.get("unresolved") or not c.get("type") for c,q in main):return None
    total=sum(q for c,q in main);lands=sum(q for c,q in main if "Land" in heads(c))
    if total<7:return None
    den=math.comb(total,7);counts={}
    for k in range(8):
        counts[k]=(math.comb(lands,k)*math.comb(total-lands,7-k)/den*100 if k<=lands and 7-k<=total-lands else 0)
    return {"0":counts[0],"1":counts[1],"2":counts[2],"3":counts[3],"4+":sum(counts[k] for k in range(4,8)),"2–4":sum(counts[k] for k in range(2,5))}
def mana_sources(card):
    """Known production or conservative inference from an explicit ability/basic subtype."""
    known=card.get("produced_mana")
    if known is not None:return set(known)&set("WUBRGC"),True
    h=heads(card);desc=(card.get("oracle") or "").casefold()
    colors=set()
    if "Land" in h:
        sub=(card.get("type") or "").split(" — ")[-1].split()
        for land,col in (("Plains","W"),("Island","U"),("Swamp","B"),("Mountain","R"),("Forest","G")):
            if land in sub:colors.add(col)
    for match in re.finditer(r"\badd\s+((?:\{[wubrgc]\}(?:\s*(?:,|or|and)\s*)?)+)",desc):
        colors.update(re.findall(r"\{([wubrgc])\}",match[1]))
    # Normalize after parsing, not by using identity as a proxy for mana production.
    colors={v.upper() for v in colors}
    if re.search(r"\badd [^.]{0,80}mana of any color",desc):colors.update("WUBRG")
    return colors,bool(colors)

def statistics(entries,allowed,owned):
    entries=list(entries);chosen=[(c,z,q) for c,z,q in entries if z in allowed and q>0]
    counters={k:Counter() for k in ("types","all_types","curve","colors","color_combinations","identity","pips","rarities","zones","roles","source_mana","subtypes")}
    m=counters;quant=Counter();mv=Counter();mv_all=Counter()
    total=sum(q for c,z,q in chosen);resolved=lands=nonland=basic=legendary=gc=gc_unknown=source_known=source_count=color_known=identity_known=oracle_known=mana_known=unresolved=0
    price_sum=market_total(chosen)
    for c,z,q in chosen:
        key=c.get("id") or norm(c.get("name",""));quant[key]+=q;m["zones"][z]+=q
        if c.get("unresolved") or not c.get("type"):
            unresolved+=q;m["types"]["Non risolte"]+=q;continue
        resolved+=q;h=heads(c);island="Land" in h
        land_type=(c.get("type") or "").split(" // ")[0]
        if island:
            lands+=q
            if "Basic" in h:basic+=q
        else:nonland+=q
        if "Legendary" in h:legendary+=q
        kind="Terre" if island else next((label for t,label in TYPE_ORDER if t in h),"Altro")
        m["types"][kind]+=q
        for t,label in TYPE_ORDER:
            if t in h:m["all_types"][label]+=q
        if " — " in land_type:
            for sub in land_type.split(" — ",1)[1].split():m["subtypes"][sub]+=q
        v=finite(c.get("cmc"))
        if v is not None:
            mv_all[v]+=q
            if not island:mv[v]+=q;m["curve"][str(min(7,int(v))) if v<7 else "7+"]+=q
        if c.get("card_colors") is not None:
            cc=actual_colors(c["card_colors"]);color_known+=q;m["color_combinations"][cc]+=q
            for x in cc:m["colors"][x]+=q
        if c.get("colors") is not None:
            ci=actual_colors(c["colors"]);identity_known+=q
            for x in ci:m["identity"][x]+=q
        if "mana" in c and c["mana"] is not None:
            mana_known+=q
            for symbol in re.findall(r"\{([^}]+)\}",c["mana"].split(" // ")[0]):
                for x in set(symbol.split("/")) & set("WUBRGC"):m["pips"][x]+=q
                if symbol=="X":m["pips"]["X"]+=q
        m["rarities"][c.get("rarity") or "Non nota"]+=q
        if c.get("game_changer") is True:gc+=q
        elif c.get("game_changer") is not False:gc_unknown+=q
        if "oracle" in c and c["oracle"] is not None:
            oracle_known+=q
            desc=text(c).casefold()
            for role,pattern in ROLE_PATTERNS.items():
                if re.search(pattern,desc):m["roles"][role]+=q
        mana_produced,identified=mana_sources(c)
        if identified:
            source_known+=q
            if mana_produced:source_count+=q
            for x in mana_produced:m["source_mana"][x]+=q
    known_mv=sum(mv.values());known_all=sum(mv_all.values())
    covered=sum(min(q,owned.get(k,0)) for k,q in quant.items())
    cmd=[c["name"] for c,z,q in entries if z=="Comandante" and q]
    cmd_color="".join(x for x in "WUBRG" if any(x in (c.get("colors") or "") for c,z,q in entries if z=="Comandante"))
    return {**{k:dict(v) for k,v in m.items()},"total":total,"resolved":resolved,"unresolved":unresolved,
        "distinct":len(quant),"duplicates":total-len(quant),"lands":lands,"nonland":nonland,"basic":basic,"nonbasic":lands-basic,"legendary":legendary,
        "avg":sum(v*q for v,q in mv.items())/known_mv if known_mv else None,"median":weighted_median(mv),"mv_known":known_mv,"mv_all_known":known_all,
        "avg_all":sum(v*q for v,q in mv_all.items())/known_all if known_all else None,"mv_sum":sum(v*q for v,q in mv.items()) if known_mv else None,
        "land_pct":lands/total*100 if total else None,"covered":covered,"missing":total-covered,"coverage":covered/total*100 if total else None,
        "game_changers":gc,"game_changer_unknown":gc_unknown+unresolved,"color_known":color_known,"identity_known":identity_known,"mana_known":mana_known,"oracle_known":oracle_known,
        "source_known":source_known,"source_count":source_count,"price":float(price_sum[0]) if price_sum[1] else None,"priced":price_sum[1],
        "commanders":" / ".join(cmd) or "—","commander_identity":cmd_color or ("C" if cmd else "—"),"opening":opening_land_probs(chosen) if "Mazzo" in allowed else None}
def statistic_groups(a,b):
    groups=[]
    def group(title,rows,note=""):
        result=[]
        for label,x,y,unit in rows:
            delta=y-x if isinstance(x,(int,float)) and isinstance(y,(int,float)) else None
            result.append({"label":label,"a":x,"b":y,"delta":delta,"unit":unit})
        groups.append({"label":title,"note":note,"rows":result})
    def scalars(title,items,note=""):group(title,[(label,a.get(k),b.get(k),u) for label,k,u in items],note)
    def distribution(title,key,labels,note="",available=None):
        def val(s,k):
            if available and not s.get(available):return None
            return s[key].get(k,0)
        group(title,[(label,val(a,k),val(b,k),"") for k,label in labels],note)
    scalars("Riepilogo",[( "Comandanti","commanders",""),("Identità comandante","commander_identity",""),("Carte","total",""),("Carte distinte","distinct",""),("Copie oltre la prima","duplicates",""),("Terre","lands",""),("Terre %","land_pct","%"),("Terre base","basic",""),("Terre non base","nonbasic",""),("Non terre","nonland",""),("Leggendarie","legendary",""),("Metadati disponibili","resolved",""),("Carte non risolte","unresolved","")],"Le statistiche riguardano la zona selezionata; l'identità dei comandanti è riferita alla lista completa.")
    scalars("Mana value",[( "MVM (non terre)","avg","mv"),("Mediana (non terre)","median","mv"),("MVM inclusivo delle terre","avg_all","mv"),("Somma MV non terre","mv_sum","mv"),("Non terre con MV noto","mv_known",""),("Carte con MV noto","mv_all_known","")],"MVM pesato per quantità; le carte senza MV noto sono escluse. X segue il mana value registrato da Scryfall.")
    distribution("Curva di mana (non terre)","curve",[(str(i),str(i)) for i in range(7)]+[("7+","7+")],"Copie per mana value; i valori da 7 in su sono aggregati.","mv_known")
    types=[(l,l) for t,l in TYPE_ORDER]+[("Altro","Altro"),("Non risolte","Non risolte")]
    distribution("Tipi principali","types",types,"Una sola categoria per carta; precedenza terre e poi tipi dell'editor.")
    distribution("Tipi multipli","all_types",types[:-2],"Non esclusivo: una creatura artefatto figura in entrambe le categorie.","resolved")
    distribution("Colori effettivi","colors",list(COLOR_NAMES.items()),"Non esclusivo, le multicolore contano in ciascun colore. Non equivale all'identità.","color_known")
    combos=sorted(set(a["color_combinations"])|set(b["color_combinations"]),key=lambda x:(len(x),x))
    distribution("Combinazioni colore","color_combinations",[(k," / ".join(COLOR_NAMES[x] for x in k)) for k in combos],"Categorie esclusive; colori effettivi della carta.","color_known")
    distribution("Identità di colore delle carte","identity",list(COLOR_NAMES.items()),"Non esclusivo; include i colori presenti nell'identità.","identity_known")
    distribution("Simboli di mana (costo)","pips",list(COLOR_NAMES.items())+[("X","X")],"Prima faccia; simboli ibridi contati per ciascuna alternativa, Phyrexian incluso nel suo colore.","mana_known")
    distribution("Fonti di mana per colore","source_mana",list(COLOR_NAMES.items()),"Scryfall quando disponibile; altrimenti sottotipi delle terre e produzione esplicita nel testo. Conteggio indicativo, almeno le fonti individuate; non simula le condizioni.","source_known")
    scalars("Copertura dati mana e colori",[( "Carte con dati colore","color_known",""),("Carte con identità nota","identity_known",""),("Carte con costo noto","mana_known",""),("Carte con produzione nota o inferita","source_known",""),("Fonti di mana individuate","source_count","")])
    distribution("Funzioni indicative","roles",[(x,x) for x in ROLE_PATTERNS],"Stima non esclusiva basata sul testo Oracle/keyword, non una classificazione certa di strategia.","oracle_known")
    subs=sorted(set(a["subtypes"])|set(b["subtypes"]),key=lambda k:(-max(a["subtypes"].get(k,0),b["subtypes"].get(k,0)),k))[:25]
    distribution("Sottotipi più presenti","subtypes",[(k,k) for k in subs],"Primi 25 sottotipi per frequenza combinata; i sottotipi multipli sono conteggiati separatamente.","resolved")
    distribution("Rarità","rarities",[(k,l) for k,l in (("common","Comuni"),("uncommon","Non comuni"),("rare","Rare"),("mythic","Mitiche"),("special","Speciali"),("bonus","Bonus"),("Non nota","Non nota"))],"Solo carte risolte.","resolved")
    distribution("Zone","zones",list(ZONE_NAMES.items()),"Zone comprese nel filtro di confronto.")
    scalars("Collezione e valore",[( "Copie possedute","covered",""),("Copie mancanti","missing",""),("Copertura collezione","coverage","%"),("Valore carte quotate","price","€"),("Copie quotate","priced",""),("Game Changer noti","game_changers",""),("Game Changer senza dato","game_changer_unknown","")],"Prezzi Cardmarket del catalogo, solo copie quotate; i Game Changer sconosciuti non sono classificati come No.")
    group("Mano iniziale: probabilità terre",[(k+" terre",a["opening"].get(k) if a["opening"] else None,b["opening"].get(k) if b["opening"] else None,"%") for k in ("0","1","2","3","4+","2–4")],"7 carte casuali dal Main, senza mulligan; esclusi i comandanti. Richiede Main completo con tipologia nota.")
    return groups
