"""Read the actual EDH Power Level calculator output, not a recreated formula."""
import json,os,re,urllib.parse
from collections import Counter
from core.collection_data import norm

API="https://getcards-4zjvieuafa-uc.a.run.app"
SITE="https://edhpowerlevel.com"
def canonical(name):
    return norm(urllib.parse.unquote(str(name)).split(" // ")[0].replace("’","'"))
def payload_match(raw,expected):
    def counts(p):
        return Counter((zone,canonical(v["card"]),int(v["quantity"])) for zone in ("main","commanders") for v in p.get(zone,[]))
    try:return counts(raw)==counts(expected)
    except (TypeError,KeyError,ValueError,AttributeError):return False
def validate_response(raw,expected):
    data=raw.get("data") if isinstance(raw,dict) else None
    if not isinstance(data,list):return False
    known={canonical(c.get(k,"")) for c in data if isinstance(c,dict) for k in ("name","flavor_name") if c.get(k)}
    return all(canonical(v["card"]) in known for zone in ("main","commanders") for v in expected[zone])
def analyze(url,payload):
    try:from playwright.sync_api import sync_playwright
    except ImportError as exc:raise ValueError("Installa il componente EDH Power Level: gestione/InstallaEDHPower.bat (desktop) o gestione/InstallaEDHPowerServerWindows.bat (server Windows) oppure gestione/raspberry/install-edhpower.sh sul Raspberry Pi.") from exc
    from services.power_scores import number
    with sync_playwright() as pw:
        opts={"headless":True}
        if os.environ.get("EDHPOWER_CHROMIUM_PATH"):opts["executable_path"]=os.environ["EDHPOWER_CHROMIUM_PATH"]
        if os.environ.get("HTTPS_PROXY"):opts["proxy"]={"server":os.environ["HTTPS_PROXY"]}
        try:browser=pw.chromium.launch(**opts)
        except Exception as exc:raise ValueError("Chromium non disponibile. Consulta la guida di installazione EDH Power Level per il tuo sistema.") from exc
        try:
            page=browser.new_page()
            page.route("**/*",lambda route:route.continue_() if route.request.resource_type not in ("image","font","media") and (route.request.url.startswith(SITE+"/") or route.request.url.startswith(API+"/") or route.request.url==API) else route.abort())
            with page.expect_response(lambda r:r.url.rstrip("/")==API and r.request.method=="GET",timeout=30000) as response:
                page.goto(url,wait_until="domcontentloaded",timeout=20000)
            res=response.value
            if not res.ok:raise ValueError(f"EDH Power Level: HTTP {res.status}.")
            try:sent=json.loads(res.request.headers.get("combo-list",""))
            except ValueError:raise ValueError("EDH Power Level: formato della richiesta cambiato.")
            if not payload_match(sent,payload):raise ValueError("EDH Power Level ha interpretato diversamente la lista o i commander: risultato rifiutato.")
            if not validate_response(res.json(),payload):raise ValueError("EDH Power Level non ha restituito tutte le carte: risultato rifiutato.")
            score=page.locator(".res-power-level .text-total")
            score.wait_for(state="visible",timeout=20000)
            if page.locator(".area-input .form-group.error").count():raise ValueError("EDH Power Level segnala carte non riconosciute.")
            value=number(score.inner_text().strip().replace(",","."))
            synopsis=page.locator(".results-dash").inner_text()[:2500]
            return {"value":value,"link":url,"mode":"Calcolatore originale · browser in background","recognized":100,"details":{"Riepilogo":synopsis}}
        except ValueError:raise
        except Exception as exc:raise ValueError("EDH Power Level non raggiungibile oppure pagina modificata. Nessun punteggio salvato.") from exc
        finally:browser.close()
