"""Recognize common explicit token-creation instructions and related token cards."""
import re
import urllib.parse
from core.collection_data import norm

NUMBERS={"a":1,"an":1,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,"thirteen":13}
COLOR_WORDS={"white":"W","blue":"U","black":"B","red":"R","green":"G","colorless":""}
COLOR_IT={"W":"bianco","U":"blu","B":"nero","R":"rosso","G":"verde"}
NAMES_IT={"soldier":"Soldato","human":"Umano","spirit":"Spirito","zombie":"Zombie","goblin":"Goblin","cat":"Gatto","wolf":"Lupo","bird":"Uccello","angel":"Angelo","saproling":"Saprolingio","treasure":"Tesoro","clue":"Indizio","food":"Cibo","blood":"Sangue","map":"Mappa","powerstone":"Pietra del potere"}
ARTIFACTS=("Treasure","Food","Clue","Blood","Map","Powerstone","Gold","Junk","Shard","Incubator")
ROLE_NAMES=("Royal","Sorcerer","Monster","Wicked","Young Hero","Cursed","Virtuous")
CREATION=re.compile(r"\bcreates?\s+([^.;\n]+)",re.I)
CREATURE=re.compile(r"(?P<pt>(?:\d+|[X*])/(?:\d+|[X*]))\s+(?P<desc>(?:[\w'-]+[\s,]+){1,16}?)creature tokens?\b",re.I)
ARTIFACT=re.compile(r"\b("+"|".join(ARTIFACTS)+r")\s+(?:artifact\s+)?tokens?\b",re.I)
ROLE=re.compile(r"\b("+"|".join(ROLE_NAMES)+r")\s+Role\s+(?:enchantment\s+)?tokens?\b",re.I)
def quantity(prefix):
    m=re.search(r"\b(\d+|"+ "|".join(NUMBERS)+r")\s+(?:tapped\s+(?:and\s+attacking\s+)?|attacking\s+)?$",prefix,re.I)
    if not m:return 1
    n=m[1].casefold()
    return max(1,min(100,int(n) if n.isdigit() else NUMBERS[n]))

def make_spec(name,kind,pt="",colors="",qty=1,oracle="",source="Testo della carta"):
    return dict(name=name,type=kind,pt=pt,colors=colors,qty=qty,oracle=oracle,source=source)

def token_label(spec):
    name=spec["name"];it=NAMES_IT.get(name.casefold())
    label=(it+" ("+name+")") if it and it.casefold()!=name.casefold() else name
    if spec.get("pt"):label+=" "+spec["pt"]
    if spec.get("colors"):label+=" · "+"/".join(COLOR_IT[c] for c in "WUBRG" if c in spec["colors"])
    return label

def token_specs(card):
    """Use explicit create clauses; copy effects and ambiguous cases stay manual."""
    text=card.get("oracle","");found={}
    for clause in CREATION.finditer(text):
        body=clause[1]
        # 'Whenever you create' / replacement conditions reference token creation,
        # rather than telling the player to create something.
        prefix=text[max(0,clause.start()-38):clause.start()]
        if re.search(r"\b(?:whenever you|if you|would|to)\s+$",prefix,re.I):continue
        for match in CREATURE.finditer(body):
            desc=match["desc"];words=re.findall(r"[\w'-]+",desc)
            colors="".join(c for word,c in COLOR_WORDS.items() if word in [w.casefold() for w in words])
            qualifiers={"artifact","enchantment","legendary","snow","tapped","attacking"}
            subtype=[w for w in words if w.casefold() not in set(COLOR_WORDS)|qualifiers|{"and","or","named"}]
            if not subtype:continue
            name=" ".join(subtype)
            heads=[x.title() for x in ("legendary","snow","artifact","enchantment") if x in [w.casefold() for w in words]]
            kind="Token "+" ".join(heads+["Creature"])+" — "+name
            tail=body[match.end():]
            named=re.match(r"\s+named\s+([^,]+?)(?=\s+with\b|\s+and\b|,|$)",tail,re.I)
            if named:name=named[1].strip()
            ability=re.match(r"\s+with\s+(.+?)(?=\s*,\s*(?:then|and create)|\s+and\s+(?:create|put|draw|sacrifice)|$)",tail,re.I)
            oracle=ability[1].strip() if ability else ""
            spec=make_spec(name,kind,match["pt"],colors,quantity(body[:match.start()]),oracle)
            spec["tapped"]=bool(re.search(r"\btapped\s+(?:and\s+attacking\s+)?$",body[:match.start()],re.I))
            found.setdefault((norm(name),spec["pt"],colors,kind.casefold(),oracle.casefold(),spec["tapped"]),spec)
        for match in ARTIFACT.finditer(body):
            name=match[1].title();spec=make_spec(name,"Token Artifact — "+name,qty=quantity(body[:match.start()]))
            found.setdefault((norm(name),"","","artifact",""),spec)
        for match in ROLE.finditer(body):
            name=match[1].title()+" Role";spec=make_spec(name,"Token Enchantment — Aura Role",qty=quantity(body[:match.start()]))
            found.setdefault((norm(name),"","","role",""),spec)
    return list(found.values())

def related_token_parts(raw):
    return [{"id":p["id"],"name":p.get("name",""),"type_line":p.get("type_line",""),"uri":p.get("uri","")}
            for p in (raw.get("all_parts") or []) if p.get("component")=="token" and p.get("id") and "Token" in p.get("type_line","")]

def fetch_related(card,api,progress=lambda message:None):
    """Fetch exact related token prints in one collection request; no guessed print."""
    if card.get("token_parts"):parts=card["token_parts"]
    else:
        progress("Ricerca delle pedine associate alla carta…")
        raw=api.request("https://api.scryfall.com/cards/"+urllib.parse.quote(card["printing_id"],safe="") if card.get("printing_id") else "https://api.scryfall.com/cards/named?"+urllib.parse.urlencode({"exact":card["name"]}))
        parts=related_token_parts(raw)
    ids=list(dict.fromkeys(p["id"] for p in parts if p.get("id")))
    if not ids:return []
    progress(f"Caricamento dati di {len(ids)} pedine…")
    tokens=api.resolve_identifiers([{"id":i} for i in ids])
    parsed=token_specs(card);result=[];seen=set()
    for c in tokens:
        if "Token" not in c.get("type",""):continue
        k=(norm(c["name"]),c.get("pt",""),c.get("colors",""),c.get("oracle",""))
        if k in seen:continue
        seen.add(k)
        matches=[spec for spec in parsed if norm(spec["name"])==norm(c["name"]) and spec["pt"]==c.get("pt","") and spec["colors"]==c.get("colors","")]
        qty=matches[0]["qty"] if matches else 1
        spec=make_spec(c["name"],c["type"],c.get("pt",""),c.get("colors",""),qty,c.get("oracle",""),"Pedina associata Scryfall")
        spec["metadata"]=c;spec["tapped"]=matches[0].get("tapped",False) if matches else False;result.append(spec)
    return result

def may_have_related(card):
    if card.get("token_parts"):return True
    t=card.get("oracle","").casefold()
    return ("token" in t and ("creat" in t or "copy" in t)) or bool(re.search(r"\b(investigate|amass|incubate|offspring|embalm|eternalize|fabricate|populate|mobilize|myriad|living weapon|for mirrodin)\b",t))
