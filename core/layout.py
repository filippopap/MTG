"""Shared layout preferences, grouping, ordering and card metadata."""
from __future__ import annotations
import json,math
from collections import defaultdict
from shared.card_display import price_decimal, price_text, extra_values

DETAIL_VIEW="Elenco dettagliato"
COMPACT_VIEW="Elenco compatto"
VIEWS=(DETAIL_VIEW,COMPACT_VIEW,"Griglia","Griglia dettagliata")
LAYOUT_VERSION=2
GROUPS=("Nessuno","Default","Tipo","Sottotipo","Mana value","Colore","Etichetta")
SORTS=("Nome","Mana value","Prezzo","Rarità","Colore")
DIRECTIONS=("Crescente","Decrescente")
DEFAULTS=dict(view=DETAIL_VIEW,group="Default",sort="Nome",direction="Crescente")
CHOICES=dict(view=VIEWS,group=GROUPS,sort=SORTS,direction=DIRECTIONS)
TYPE_NAMES={"Creature":"Creature","Artifact":"Artefatti","Enchantment":"Incantesimi","Instant":"Istantanei","Sorcery":"Stregonerie","Planeswalker":"Planeswalker","Land":"Terre","Battle":"Battle","Kindred":"Kindred","Tribal":"Tribali"}
TYPE_PRIORITY=("Planeswalker","Battle","Creature","Sorcery","Instant","Artifact","Enchantment","Kindred","Tribal","Land")
COLOR_NAMES={"W":"Bianco","U":"Blu","B":"Nero","R":"Rosso","G":"Verde"}
RARITY={name:i for i,name in enumerate(("common","uncommon","rare","mythic","special","bonus"))}

def normalize_view(view):
    return DETAIL_VIEW if view=="Elenco" else view

def load_layout(db,key="editor"):
    try:
        rows=db.rows("SELECT value FROM meta WHERE key=?",(key+":layout",))
        data=json.loads(rows[0]["value"]) if rows else {}
    except (ValueError,TypeError):data={}
    if not isinstance(data,dict):data={}
    # In v2.3 "Griglia" was the detailed view; preserve that preference.
    if data.get("view")=="Griglia" and data.get("layout_version")!=LAYOUT_VERSION:
        data["view"]="Griglia dettagliata"
    data["view"]=normalize_view(data.get("view"))
    return {k:data.get(k) if data.get(k) in CHOICES[k] else v for k,v in DEFAULTS.items()}

def save_layout(db,prefs,key="editor"):
    db.write("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",(key+":layout",json.dumps({**prefs,"view":normalize_view(prefs["view"]),"layout_version":LAYOUT_VERSION})))

def primary_type(card):
    return card.get("type","").split(" // ")[0].partition("—")

def card_types(card):
    return [t for t in primary_type(card)[0].split() if t in TYPE_NAMES]

def card_color(card):
    # Newly resolved cards store the actual color, including explicit colorlessness.
    colors=card.get("card_colors")
    if colors is None:colors=card.get("colors","")
    return "".join(c for c in "WUBRG" if c in colors)

def color_key(card):
    colors=card_color(card)
    return (len(colors),tuple("WUBRG".index(c) for c in colors))

def color_label(card):
    colors=card_color(card)
    return "Incolore" if not colors else " · ".join(COLOR_NAMES[c] for c in colors)

def mana_value(card):
    try:
        n=float(card.get("cmc"))
        return n if math.isfinite(n) and n>=0 else None
    except (TypeError,ValueError):return None

def group_key(card,mode):
    if mode=="Nessuno":return (0,"")
    if mode=="Etichetta":
        from core.card_tags import effective
        labels=effective(card);label=labels[0] if labels else "Senza etichetta"
        return (label.casefold(),label)
    types=card_types(card)
    if mode=="Default":
        if "Land" in types:return (2,"Terre")
        if "Creature" in types:return (0,"Creature")
        return (1,"Non creature")
    if mode=="Tipo":
        # Lands take precedence; other multitype cards use the highest-priority type.
        # Unknown/legacy types stay before lands, keeping lands at the bottom.
        primary="Land" if "Land" in types else next((t for t in TYPE_PRIORITY if t in types),None)
        if primary is None:return (len(TYPE_PRIORITY)-1,"Altro")
        return (TYPE_PRIORITY.index(primary)+(1 if primary=="Land" else 0),TYPE_NAMES[primary])
    if mode=="Sottotipo":
        label=primary_type(card)[2].strip() or "Senza sottotipo"
        return (label.casefold(),label)
    if mode=="Mana value":
        n=mana_value(card)
        return (n if n is not None else math.inf,"MV "+(f"{n:g}" if n is not None else "—"))
    if mode=="Colore":return (color_key(card),color_label(card))
    return (0,"Carte")

def sort_value(card,mode):
    if mode=="Mana value":return mana_value(card)
    if mode=="Prezzo":return price_decimal(card.get("price_eur"))
    if mode=="Rarità":return RARITY.get(str(card.get("rarity","")).lower())
    if mode=="Colore":return color_key(card)
    return card.get("name","").casefold()

def group_entries(entries,mode,sort,direction="Crescente",multi_tags=False):
    """Each entry is represented once; multitype cards use the highest-priority type."""
    groups=defaultdict(list)
    for k,(card,zone,qty) in entries.items():
        if mode=="Etichetta" and multi_tags:
            from core.card_tags import effective
            labels=effective(card) or ["Senza etichetta"]
            for label in labels:groups[(label.casefold(),label)].append((k,card,qty))
        else:groups[group_key(card,mode)].append((k,card,qty))
    result=[]
    for (_,label),rows in sorted(groups.items(),key=lambda g:g[0]):
        rows.sort(key=lambda r:r[1].get("name","").casefold())
        known=[r for r in rows if sort_value(r[1],sort) is not None]
        unknown=[r for r in rows if sort_value(r[1],sort) is None]
        known.sort(key=lambda r:sort_value(r[1],sort),reverse=direction=="Decrescente")
        result.append((label,known+unknown))
    return result

def grouped_payload(entries,prefs,multi_tags=False):
    return [{"label":label,"ids":[k for k,c,q in group],"quantity":sum(q for k,c,q in group)}
            for label,group in group_entries(entries,prefs["group"],prefs["sort"],prefs["direction"],multi_tags)]

def tile_lines(card,qty,owned,visible):
    lines=[]
    if "Q.tà" in visible:lines.append(f"{qty}× nel mazzo")
    if "Possedute" in visible:lines.append(f"Possedute: {owned}")
    if "In collezione" in visible:lines.append("✓" if owned else "○")
    if "Cardmarket €" in visible:lines.append(price_text(card.get("price_eur")))
    if "Tipo" in visible:lines.append(card.get("type") or "—")
    for col,value in zip(("Cardmarket €","Game Changer","Foil €","Stampa","Rarità","MV"),extra_values(card)):
        if col!="Cardmarket €" and col in visible:lines.append(f"{col}: {value}")
    return lines

def tile_height(image_height,metadata_lines,mana_height,detailed):
    return image_height+48+metadata_lines*17+mana_height if detailed else image_height+8



def compact_columns(groups, columns):
    """Distribute ordered groups vertically; split only exceptionally long groups."""
    columns=max(1,columns)
    groups=[(label,list(rows)) for label,rows in groups if rows]
    target=max(1,math.ceil(sum(len(rows)+2 for _,rows in groups)/columns))
    result=[[]];used=0
    for label,rows in groups:
        while rows:
            if len(result)==columns:
                result[-1].append((label,rows));break
            if used and used+len(rows)+2>target and len(rows)+2<=target:
                result.append([]);used=0;continue
            capacity=target-used-2
            if capacity<=0 and used:
                result.append([]);used=0;continue
            take=min(len(rows),max(1,capacity))
            result[-1].append((label,rows[:take]));used+=take+2
            rows=rows[take:]
            if rows:
                label=label+" (continua)" if label and not label.endswith(" (continua)") else label
                result.append([]);used=0
    return result

def compact_summary(rows, show_price=True):
    from shared.card_display import market_total
    total,known,qty=market_total((c,"",q) for _,c,q in rows)
    return str(qty)+(f" · {price_text(total) if known else '—'}"+(" (parz.)" if 0<known<qty else "") if show_price else "")
