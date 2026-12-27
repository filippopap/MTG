"""Collection inventory, ManaBox CSV parsing and Commander deck filters."""
from __future__ import annotations
import csv, io, json, re, hashlib, unicodedata
from collections import Counter
from pathlib import Path

FORMAT_KEYS={"Commander":"commander","Modern":"modern","Standard":"standard","Pioneer":"pioneer","Pauper":"pauper","Legacy":"legacy","Vintage":"vintage","Brawl":"brawl"}
def norm(s):return "".join(c for c in unicodedata.normalize("NFKD",str(s).casefold()) if not unicodedata.combining(c)).strip()
def header(s):return re.sub(r"[^a-z0-9]","",norm(s))
def type_front(card):return card.get("type","").split(" // ")[0]
def oracle(card):return card.get("oracle","").replace("’","'")
def is_legendary_creature(card):
    head=type_front(card).split(" — ")[0]
    return "Legendary" in head and "Creature" in head
def is_background(card):
    return "Legendary Enchantment" in type_front(card) and "Background" in type_front(card).split(" — ")[-1]
def eligible_commander(card):
    return card.get("legalities",{}).get("commander")=="legal" and (is_legendary_creature(card) or is_background(card) or "can be your commander" in oracle(card).lower())
def commander_alone(card):return eligible_commander(card) and not is_background(card)
def ability(card,keyword):
    kw=keyword.casefold()
    if any(str(x).casefold()==kw for x in card.get("keywords",[])):return True
    return any(re.match(r"^"+re.escape(kw)+r"(?:\s*\(|\s*$|\s*—)",line.strip().casefold()) for line in oracle(card).splitlines())
def partner_name(card):
    m=re.search(r"(?im)^Partner with\s+([^\n(]+)",oracle(card))
    return norm(m.group(1).strip()) if m else ""
def is_doctor(card):
    return is_legendary_creature(card) and type_front(card).split(" — ")[-1].strip()=="Time Lord Doctor"
def needs_commander_choice(card):
    return is_background(card) or is_doctor(card) or bool(partner_name(card)) or any(ability(card,k) for k in ("partner","friends forever","choose a background","doctor's companion"))
def compatible_pair(a,b):
    if not (eligible_commander(a) and eligible_commander(b)) or a["id"]==b["id"]:return False
    if ability(a,"partner") and ability(b,"partner") and not partner_name(a) and not partner_name(b):return True
    if partner_name(a)==norm(b["name"]) and partner_name(b)==norm(a["name"]) and partner_name(a):return True
    if ability(a,"friends forever") and ability(b,"friends forever"):return True
    if ability(a,"choose a background") and is_background(b) or ability(b,"choose a background") and is_background(a):return True
    if ability(a,"doctor's companion") and is_doctor(b) or ability(b,"doctor's companion") and is_doctor(a):return True
    return False
def identity(commanders):
    return "".join(c for c in "WUBRG" if any(c in card.get("colors","") for card in commanders))
def commander_group_valid(cards):
    return (len(cards)==1 and commander_alone(cards[0])) or (len(cards)==2 and compatible_pair(*cards))
def copy_limit(card,fmt):
    text=oracle(card).casefold()
    if ("Basic" in type_front(card).split(" — ")[0] and "Land" in type_front(card).split(" — ")[0]) or "a deck can have any number of cards named" in text:return 999999
    m=re.search(r"a deck can have up to (\w+) cards named",text)
    if m:
        nums={"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10}
        n=m[1];return int(n) if n.isdigit() else nums.get(n,1 if fmt=="Commander" else 4)
    if fmt in ("Commander","Brawl"):return 1
    if fmt=="Casual":return 999999
    if card.get("legalities",{}).get(FORMAT_KEYS.get(fmt,""))=="restricted":return 1
    return 4
def context_for(entries,fmt,zone,owned=None):
    cmd=[c for c,z,q in entries if z=="Comandante" for _ in range(q)]
    used=Counter()
    for c,z,q in entries:
        if z in ("Mazzo","Comandante","Sideboard","Companion"):used[c["id"]]+=q
    return {"fmt":fmt,"zone":zone,"commanders":cmd,"used":dict(used),"owned":owned,"companions":sum(q for _,z,q in entries if z=="Companion")}
def candidate_error(card,ctx,qty=1,already=0):
    fmt=ctx["fmt"];zone=ctx["zone"];cmd=ctx["commanders"];key=FORMAT_KEYS.get(fmt);legality=card.get("legalities",{}).get(key)
    if key and legality!="legal" and not (fmt=="Vintage" and legality=="restricted"):
        return "Carta non legale nel formato o legalità non disponibile."
    owned=ctx.get("owned")
    used=ctx["used"].get(card["id"],0)-already
    if owned is not None and used+qty>owned.get(card["id"],0):return "Non ci sono abbastanza copie disponibili nella collezione."
    if zone=="Companion":
        if not ability(card,"companion"):return "La carta non ha l’abilità Companion."
        if qty!=1 or ctx.get("companions",0):return "È consentito un solo Companion."
    if zone=="Comandante" and fmt=="Commander":
        if qty!=1:return "Un comandante può avere una sola copia."
        if used>0:return "Carta già presente nel mazzo."
        if len(cmd)>=2:return "Sono già presenti due comandanti."
        if not eligible_commander(card):return "La carta non può essere un comandante."
        if not cmd and not commander_alone(card):return "Prima scegli un comandante compatibile con Background."
        if cmd and not compatible_pair(cmd[0],card):return "Non può affiancare il comandante selezionato."
        return ""
    if fmt=="Commander":
        if not commander_group_valid(cmd):return "Scegli prima un comandante valido (o una coppia compatibile)."
        if not set(card.get("colors","")).issubset(set(identity(cmd))):return "Identità colore non compatibile."
    if zone!="Maybeboard" and used+qty>copy_limit(card,fmt):return "Limite di copie del formato raggiunto."
    return ""

def parse_manabox(text):
    sample=text[:8192]
    try:dialect=csv.Sniffer().sniff(sample,delimiters=",;\t")
    except csv.Error:dialect=csv.excel
    reader=csv.DictReader(io.StringIO(text.lstrip("\ufeff")),dialect=dialect)
    if not reader.fieldnames:raise ValueError("CSV privo di intestazioni.")
    keys={header(k) for k in reader.fieldnames if k}
    if not keys.intersection({"name","cardname","card","scryfallid"}):raise ValueError("Manca la colonna Name/Card name o Scryfall ID.")
    good=[];bad=[]
    for row in reader:
        v={header(k):str(x or "").strip() for k,x in row.items() if k is not None}
        def pick(*names):return next((v.get(n,"") for n in names if v.get(n,"")),"")
        name=pick("name","cardname","card")
        pid=pick("scryfallid")
        q=pick("quantity","qty","count","amount") or "1"
        try:
            qty=int(q)
            if qty<0 or qty>1000000:raise ValueError
        except ValueError:bad.append(f"Riga {reader.line_num}: quantità non valida ({q})");continue
        if not qty:continue
        if not (name or pid):bad.append(f"Riga {reader.line_num}: nome e ID mancanti");continue
        finish=pick("foil","finish") or "normal"
        finish={"true":"foil","yes":"foil","1":"foil","false":"normal","no":"normal","0":"normal","nonfoil":"normal","non-foil":"normal"}.get(finish.casefold(),finish.casefold())
        good.append({"name":name,"printing_id":pid,"set":pick("setcode","editioncode").upper(),"set_name":pick("setname","editionname"),"collector":pick("collectornumber","cardnumber","number"),"foil":finish,"language":pick("language","lang"),"condition":pick("condition"),"binder":pick("bindername","binder"),"binder_type":pick("bindertype"),"purchase_price":pick("purchaseprice"),"currency":pick("purchasepricecurrency","purchasecurrency"),"manabox_id":pick("manaboxid"),"rarity":pick("rarity"),"misprint":pick("misprint"),"altered":pick("altered"),"quantity":qty,"line":reader.line_num})
    return good,bad

def load_csv(path):
    data=Path(path).read_bytes()
    try:txt=data.decode("utf-8-sig")
    except UnicodeDecodeError:txt=data.decode("cp1252")
    return parse_manabox(txt)

from shared.card_display import MARKET_KEYS, printing_market

def printing_metadata(card,qty=1):
    return {"name":card["name"],"printing_id":card.get("printing_id",""),"set":card.get("set",""),"set_name":card.get("set_name",""),"collector":card.get("collector",""),"foil":"normal","language":card.get("lang",""),"rarity":card.get("rarity",""),"condition":"","binder":"","quantity":qty,**{k:card[k] for k in MARKET_KEYS if k in card},**printing_market(card)}

class CollectionStore:
    def __init__(self,db):
        self.db=db
        with db.connect() as c:
            c.executescript("""CREATE TABLE IF NOT EXISTS collection_lots(
                lot_id TEXT PRIMARY KEY,card_id TEXT NOT NULL REFERENCES cards(id),qty INTEGER NOT NULL CHECK(qty>0),details TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS collection_card ON collection_lots(card_id);""")
    def counts(self):
        return {r["card_id"]:r["n"] for r in self.db.rows("SELECT card_id,SUM(qty) n FROM collection_lots GROUP BY card_id")}
    def stats(self):
        row=self.db.rows("SELECT COUNT(DISTINCT card_id) n,COALESCE(SUM(qty),0) q,COUNT(*) lots FROM collection_lots")[0]
        return row["n"],row["q"],row["lots"]
    def lots(self,card_id):
        return [(r["lot_id"],json.loads(r["details"]),r["qty"]) for r in self.db.rows("SELECT * FROM collection_lots WHERE card_id=? ORDER BY lot_id",(card_id,))]
    def add(self,rows,replace=False):
        with self.db.connect() as c:
            if replace:c.execute("DELETE FROM collection_lots")
            for card,meta in rows:
                identity=[card["id"]]+[str(meta.get(x,"")).casefold() for x in ("printing_id","set","collector","foil","language","condition","binder","purchase_price","currency")]
                identity.extend(f"{k}:{str(meta[k]).casefold()}" for k in ("misprint","altered") if str(meta.get(k,"")).casefold() in ("true","yes","1"))
                ident=hashlib.sha256(json.dumps(identity,ensure_ascii=False).encode()).hexdigest()
                details={k:v for k,v in meta.items() if k not in ("quantity","line")}
                c.execute("INSERT INTO collection_lots VALUES(?,?,?,?) ON CONFLICT(lot_id) DO UPDATE SET qty=qty+excluded.qty",
                          (ident,card["id"],meta["quantity"],json.dumps(details,ensure_ascii=False)))
    def change_lot(self,lot_id,qty):
        if qty<0:raise ValueError("Quantità negativa.")
        if qty:self.db.write("UPDATE collection_lots SET qty=? WHERE lot_id=?",(qty,lot_id))
        else:self.db.write("DELETE FROM collection_lots WHERE lot_id=?",(lot_id,))
    def cards(self):
        return [(json.loads(r["data"]),r["n"]) for r in self.db.rows("SELECT c.data,SUM(l.qty) n FROM collection_lots l JOIN cards c ON c.id=l.card_id GROUP BY c.id ORDER BY c.name")]

def resolve_import(db,api,parsed,online=True,progress=lambda x:None):
    rows,bad=parsed
    by_print={};by_set={};by_name={}
    identifiers={}
    for r in rows:
        if r["printing_id"]:idn={"id":r["printing_id"]}
        elif r["set"] and r["collector"]:idn={"set":r["set"].lower(),"collector_number":r["collector"]}
        elif r["name"] and not db.find(r["name"]):idn={"name":r["name"]}
        else:continue
        identifiers[json.dumps(idn,sort_keys=True)]=idn
    errors=[]
    if online and identifiers:
        ids=list(identifiers.values())
        for i in range(0,len(ids),75):
            progress(f"Riconoscimento stampe: {min(i+75,len(ids))}/{len(ids)}")
            try:
                cards=api.resolve_identifiers(ids[i:i+75])
                # Keep the existing Oracle catalog representative, while retaining CSV printing attributes.
                updates=[]
                for c in cards:
                    old=db.find(c["name"])
                    if old and old["id"]==c["id"]:
                        old.update({k:c[k] for k in ("legalities","colors","card_colors","oracle","type","mana","cmc","edhrec_rank","keywords") if k in c})
                        if c.get("price_scope")=="oracle_min_positive":
                            old.update({k:c[k] for k in ("price_eur","price_foil_eur","price_etched_eur","price_scope","market_checked_at")})
                        updates.append(old)
                    else:updates.append(c)
                db.upsert(updates)
                for c in cards:
                    if c.get("printing_id"):by_print[c["printing_id"].lower()]=c
                    if c.get("set") and c.get("collector"):by_set[(c["set"].upper(),str(c["collector"]))]=c
                    for n in [c["name"]]+c.get("aliases",[]): 
                        if n:by_name[norm(n)]=c
            except Exception as e:
                errors.append(str(e));break
    found=[];unverified=0
    for r in rows:
        card=by_print.get(r["printing_id"].lower()) if r["printing_id"] else None
        card=card or by_set.get((r["set"],r["collector"])) or by_name.get(norm(r["name"]))
        if not card and r["name"]:card=db.find(r["name"])
        if not card:bad.append(f"Riga {r['line']}: {r['quantity']} × {r['name'] or r['printing_id']} non riconosciuta");continue
        meta=dict(r)
        if r["printing_id"].lower() in by_print or (r["set"],r["collector"]) in by_set:
            for field in ("name","printing_id","set","set_name","collector"):
                if not meta.get(field):meta[field]=card.get(field,"")
        if r["printing_id"] and r["printing_id"].lower() not in by_print or r["set"] and r["collector"] and (r["set"],r["collector"]) not in by_set:unverified+=1
        if (meta.get("printing_id") and meta["printing_id"].lower()==str(card.get("printing_id","")).lower()) or (meta.get("set") and meta.get("collector") and meta["set"].lower()==str(card.get("set","")).lower() and str(meta["collector"])==str(card.get("collector",""))):
            meta.update({k:card[k] for k in MARKET_KEYS if k in card});meta.update(printing_market(card))
        found.append((card,meta))
    return found,bad,unverified,errors

MANABOX_COLUMNS=("Binder Name","Binder Type","Name","Set code","Set name","Collector number","Foil","Rarity","Quantity","ManaBox ID","Scryfall ID","Purchase price","Misprint","Altered","Condition","Language","Purchase price currency")
def export_manabox(db,scope="owner"):
    """ManaBox CSV, one row per stored printing/lot, never substitute another printing."""
    if scope=="owner":
        rows=db.rows("SELECT l.details,l.qty,c.data FROM collection_lots l JOIN cards c ON c.id=l.card_id ORDER BY c.name,l.lot_id")
    else:
        rows=db.rows("SELECT l.details,l.qty,c.data FROM web_collection l JOIN cards c ON c.id=l.card_id WHERE owner=? ORDER BY c.name,l.lot_id",(scope,))
    out=io.StringIO(newline="");writer=csv.writer(out);writer.writerow(MANABOX_COLUMNS)
    for row in rows:
        m=json.loads(row["details"]);card=json.loads(row["data"])
        # Legacy imports may lack an exact printing. Do not invent an ID.
        same=bool(m.get("printing_id") and m["printing_id"]==card.get("printing_id"))
        writer.writerow([m.get("binder") or "Collezione",m.get("binder_type") or "binder",m.get("name") or card["name"],m.get("set") or (card.get("set","") if same else ""),m.get("set_name") or (card.get("set_name","") if same else ""),m.get("collector") or (card.get("collector","") if same else ""),m.get("foil") or "normal",m.get("rarity") or (card.get("rarity","") if same else ""),row["qty"],m.get("manabox_id",""),m.get("printing_id",""),m.get("purchase_price",""),m.get("misprint",""),m.get("altered",""),m.get("condition",""),m.get("language",""),m.get("currency","")])
    return out.getvalue()
