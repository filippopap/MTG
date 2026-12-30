"""Optional Moxfield import using an integration User-Agent authorized by Moxfield.
No HTML scraping, session cookies, proxies or redirect following.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

API = "https://api2.moxfield.com/v3/decks/all/"
BOARDS = {"commanders":"Commander","mainboard":"Main","sideboard":"Sideboard","companions":"Companion","maybeboard":"Maybeboard"}
MAX_ROWS = 600
MAX_RESPONSE = 4 * 1024 * 1024
FORMATS = {"commander":"Commander","edh":"Commander","modern":"Modern","standard":"Standard","pioneer":"Pioneer","pauper":"Pauper","legacy":"Legacy","vintage":"Vintage","brawl":"Brawl","standardbrawl":"Brawl","casual":"Casual"}

def deck_id(url):
    try:
        p = urllib.parse.urlsplit(url.strip())
        match = re.fullmatch(r"/decks/([A-Za-z0-9_-]{10,64})/?",p.path)
        if p.scheme != "https" or p.netloc.lower() not in ("moxfield.com","www.moxfield.com") or not match:
            raise ValueError
        return match.group(1)
    except ValueError:
        raise ValueError("Inserisci un URL HTTPS di Moxfield: https://moxfield.com/decks/…") from None

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def parse_deck(payload):
    if not isinstance(payload,dict) or not isinstance(payload.get("name"),str) or not payload["name"].strip():
        raise ValueError("Risposta Moxfield non riconosciuta.")
    boards=payload.get("boards",payload)
    if not isinstance(boards,dict):
        raise ValueError("Zone Moxfield non riconosciute.")
    lines=[];count=0;rows=0
    for key,label in BOARDS.items():
        board=boards.get(key,{})
        if not isinstance(board,dict):raise ValueError("Zona Moxfield non valida.")
        cards=board.get("cards",{}) if "boards" in payload else board
        if not isinstance(cards,dict):raise ValueError("Lista Moxfield non valida.")
        if not cards:continue
        lines.append(label)
        for entry in cards.values():
            if not isinstance(entry,dict) or not isinstance(entry.get("card"),dict):raise ValueError("Carta Moxfield non valida.")
            name=entry["card"].get("name");qty=entry.get("quantity")
            if not isinstance(name,str) or not name.strip() or len(name)>250 or any(x in name for x in ("\r","\n","|")) or type(qty) is not int or not 1<=qty<=9999:
                raise ValueError("Nome o quantità Moxfield non validi.")
            rows+=1;count+=qty
            if rows>MAX_ROWS:raise ValueError("Lista troppo grande (massimo 600 righe).")
            lines.append(f"{qty} {name.strip()}")
        lines.append("")
    if not rows:raise ValueError("Nessuna carta nelle zone supportate.")
    raw_format=str(payload.get("format",""))
    fmt=FORMATS.get(raw_format.lower().replace(" ",""),"Casual")
    return {"name":payload["name"].strip()[:150],"format":fmt,"source_format":raw_format,"text":"\n".join(lines).strip(),"cards":count}

def fetch_deck(url,user_agent):
    ident=deck_id(url)
    if not user_agent or "\r" in user_agent or "\n" in user_agent:
        raise ValueError("Accesso Moxfield non configurato. Chiedi all'amministratore di impostare MTG_MOXFIELD_USER_AGENT autorizzato, oppure incolla l'export testuale.")
    req=urllib.request.Request(API+ident,headers={"User-Agent":user_agent,"Accept":"application/json"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=10) as response:
            data=response.read(MAX_RESPONSE+1)
    except urllib.error.HTTPError as e:
        if e.code in (401,403,404):
            raise RuntimeError("Mazzo non accessibile o API Moxfield non autorizzata. Usa un mazzo accessibile oppure l'export testuale.") from None
        raise RuntimeError("Moxfield non disponibile (HTTP %d). Riprova o incolla l'export."%e.code) from None
    except (OSError,urllib.error.URLError):
        raise RuntimeError("Connessione Moxfield non disponibile. Riprova o incolla l'export.") from None
    if len(data)>MAX_RESPONSE:raise ValueError("Risposta Moxfield troppo grande.")
    try:payload=json.loads(data)
    except (ValueError,UnicodeError):raise RuntimeError("Moxfield non ha restituito una lista JSON. Usa l'export testuale.") from None
    return parse_deck(payload)
