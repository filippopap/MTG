"""Router regression with real Flask, SQLite and Chromium; no external API required.

Run: python tests/test_angular_router_browser.py
Set CHROMIUM_PATH to an installed Chromium executable; Playwright is test-only.
"""
import os
import secrets
import shutil
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from werkzeug.serving import make_server
from core.catalog import DB
from tests.test_collection import legal
from webapp.server import create_app, credential


def main():
    from playwright.sync_api import sync_playwright, expect
    with tempfile.TemporaryDirectory() as td:
        db = DB(Path(td) / "router.sqlite3")
        commander = legal("cmd", "Router Commander", "Legendary Creature — Elf", "G")
        basic = legal("land", "Router Forest", "Basic Land — Forest", "G")
        partner = legal("partner", "Router Partner", "Legendary Creature — Elf", "G")
        for card in (commander, basic, partner):
            card.update(images=[], price_eur="1.25", market_checked_at=9999999999)
        db.upsert([commander, basic, partner])
        deck = db.write("INSERT INTO decks(name,format) VALUES(?,?)", ("Router Deck", "Commander"))
        other = db.write("INSERT INTO decks(name,format) VALUES(?,?)", ("Second Deck", "Commander"))
        db.add_many(deck, [("cmd", "Comandante", 1), ("land", "Mazzo", 30)])
        db.add_many(other, [("cmd", "Comandante", 1), ("partner", "Comandante", 1), ("land", "Mazzo", 28)])
        api = Mock()
        api.search.return_value = ([], None)
        password = secrets.token_urlsafe(24)
        app = create_app(db, credential(password), api=api, auto_bracket=False)
        app.extensions["studio_preview"].load_art = Mock(return_value=[])
        app.extensions["studio_preview"].load = Mock(return_value={"rules": [], "warnings": []})
        with app.test_client() as client:
            for path in ("/", "/dashboard", "/decks/search", "/decks/mine", "/decks/admin",
                         "/decks/typical", f"/decks/{deck}/editor", "/collection", "/research",
                         "/practice", "/life-counter", "/login", "/info"):
                response = client.get(path)
                assert response.status_code == 200 and b"<app-root>" in response.data, path
            for path in ("/api/not-a-route", "/missing.js", "/decks/not-a-number/editor", "/unknown"):
                assert client.get(path).status_code == 404, path
        # Synthetic download fixture; no real APK or build required.
        from gestione.android_release import publish, atomic_json, MARKER
        fixture=Path(td)/"test.apk";fixture.write_bytes(b"fixture")
        state=Path(td)/"active.json";sha="a"*40
        atomic_json(state,{"commit":sha});(Path(td)/MARKER).touch()
        assert publish(Path(td),fixture,sha,"4.58.0",state,"c"*64)
        atomic_json(Path(td)/"server-config.json",{"remote_host":"studio.example.ts.net"})
        server = make_server("127.0.0.1", 0, app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}"
        try:
            with patch("services.deck_power.Spellbook.analyze", return_value={"status": "ok", "combos": [], "signals": {}}), sync_playwright() as pw:
                options = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]}
                executable = os.environ.get("CHROMIUM_PATH") or shutil.which("chromium")
                if executable:
                    options["executable_path"] = executable
                browser = pw.chromium.launch(**options)
                errors = []
                page = browser.new_page(viewport={"width": 1440, "height": 920})
                page.on("pageerror", lambda e: errors.append(str(e)))
                # Info is public, and the form never needs the private recipient.
                page.route("**/api/bug-report", lambda route: route.fulfill(json={"available":True} if route.request.method=="GET" else {"sent":True}))
                page.goto(url + "/info")
                expect(page.get_by_role("heading",name="Info",exact=True)).to_be_visible()
                page.get_by_label("Titolo",exact=True).fill("Browser test")
                page.get_by_label("Descrizione",exact=True).fill("Unexpected behaviour in browser")
                page.get_by_role("button",name="Invia segnalazione",exact=True).click()
                expect(page.get_by_text("Segnalazione inviata. Grazie!")).to_be_visible()
                page.unroute("**/api/bug-report")
                page.goto(url + "/decks/mine")
                expect(page).to_have_url(url + "/login?returnUrl=%2Fdecks%2Fmine")
                page.get_by_label("Nome utente",exact=True).fill("admin");page.get_by_label("Password",exact=True).fill(password)
                page.get_by_role("button", name="Accedi", exact=True).click()
                expect(page).to_have_url(url + "/decks/mine")
                expect(page.get_by_role("heading", name="I Miei Mazzi", exact=True)).to_be_visible()
                expect(page.get_by_role("button",name="Info",exact=True)).to_have_count(1)
                expect(page.locator(".header-end").get_by_role("button",name="Info",exact=True)).to_be_visible()
                expect(page.locator(".studio-nav").get_by_role("button",name="Info",exact=True)).to_have_count(0)
                page.get_by_role("button",name="Scarica app Android",exact=True).click()
                qr=page.get_by_alt_text("QR code per scaricare l’app Android")
                expect(qr).to_be_visible()
                page.wait_for_function("() => document.querySelector('img[src=\"/api/android/qr\"]')?.naturalWidth > 0")
                expect(page.get_by_role("link",name="Scarica APK",exact=True)).to_be_visible()
                page.locator(".studio-dialog .close-dialog").click()
                # Real built PWA assets, worker registration and no persisted response cache.
                assert page.locator('link[rel="manifest"]').get_attribute("href") == "/manifest.webmanifest"
                manifest = page.request.get(url + "/manifest.webmanifest")
                assert manifest.ok and manifest.json()["display"] == "standalone"
                for size in (192, 512):
                    icon = page.request.get(url + f"/icons/icon-{size}.png")
                    assert icon.ok and icon.headers["content-type"].startswith("image/png")
                page.wait_for_function("() => !!navigator.serviceWorker.controller", timeout=15000)
                assert page.evaluate("() => navigator.serviceWorker.controller.scriptURL.endsWith('/studio-worker.js')")
                # Only the explicit offline shell and fingerprinted files may enter Cache Storage.
                page.wait_for_function("""async () => {
                  const meta=await caches.open('mtg-life-meta-v1');
                  return !!(await meta.match(location.origin+'/__mtg-life-ready'));
                }""", timeout=60000)
                assert page.evaluate("""async () => {
                  for (const key of await caches.keys()) for (const req of await (await caches.open(key)).keys())
                    if(new URL(req.url).pathname.startsWith('/api/')) return false;
                  return true;
                }""")
                expect(page.get_by_role("button", name="Installa applicazione")).to_be_visible()
                # Health/API remains fresh and reachable under worker control.
                assert page.evaluate("async () => (await (await fetch('/api/health', {cache:'no-store'})).json()).status === 'ok'")
                # Responsive shell on narrow phones and landscape/compact tablets.
                def assert_centered(window, close):
                    box = window.bounding_box()
                    x = close.bounding_box()
                    viewport = window.page.viewport_size
                    assert box and x and viewport, (box, x, viewport)
                    w, h = viewport["width"], viewport["height"]
                    assert box["x"] >= -1 and box["y"] >= -1, box
                    assert box["x"] + box["width"] <= w + 1 and box["y"] + box["height"] <= h + 1, (box, viewport)
                    assert abs(box["x"] + box["width"] / 2 - w / 2) <= 3, (box, viewport)
                    assert abs(box["y"] + box["height"] / 2 - h / 2) <= 3, (box, viewport)
                    assert x["x"] >= box["x"] and x["x"] + x["width"] <= box["x"] + box["width"] + 1, (x, box)
                    assert x["y"] >= box["y"] and x["y"] + x["height"] <= box["y"] + box["height"] + 1, (x, box)
                    assert x["width"] >= 40 and x["height"] >= 40, x
                for width, height in ((320, 640), (360, 740), (390, 844), (568, 320), (768, 1024)):
                    page.set_viewport_size({"width":width,"height":height})
                    menu_toggle=page.get_by_role("button",name="Apri menu",exact=True)
                    expect(menu_toggle).to_be_visible()
                    expect(page.locator(".header-logout")).to_be_hidden()
                    menu_toggle.click()
                    drawer=page.get_by_role("dialog",name="Menu applicazione")
                    expect(drawer).to_be_visible()
                    expect(drawer.get_by_role("button",name="Scarica app Android")).to_be_visible()
                    expect(drawer.get_by_role("button",name="Info",exact=True)).to_be_visible()
                    expect(page.get_by_role("button",name="Info",exact=True)).to_have_count(1)
                    expect(page.locator(".studio-nav").get_by_role("button",name="Info",exact=True)).to_have_count(0)
                    expect(page.locator(".header-logout")).to_be_visible()
                    assert page.evaluate("""() => {
                        const buttons = [...document.querySelectorAll('.header-end button')];
                        return document.documentElement.scrollWidth <= innerWidth+1 &&
                            buttons.every(b => {const r=b.getBoundingClientRect();return r.left>=-1 && r.right<=innerWidth+1;});
                    }"""), (width, height)
                    drawer.get_by_role("button",name="Chiudi menu",exact=True).click()
                    expect(drawer).to_be_hidden()
                    menu_toggle.click()
                    page.keyboard.press("Escape")
                    expect(drawer).to_be_hidden()
                    menu_toggle.click()
                    page.locator(".header-account").click()
                    expect(drawer).to_be_hidden()
                    dialog = page.locator(".studio-dialog:visible")
                    close = dialog.get_by_role("button", name="Chiudi", exact=True)
                    expect(dialog).to_be_visible()
                    assert_centered(dialog, close)
                    close.click()
                    expect(dialog).to_have_count(0)
                page.set_viewport_size({"width":320,"height":640})
                page.get_by_role("button", name="Importa da Moxfield", exact=True).click()
                dialog = page.locator(".studio-dialog:visible")
                close = dialog.get_by_role("button", name="Chiudi", exact=True)
                expect(dialog).to_be_visible()
                assert_centered(dialog, close)
                before = close.bounding_box()
                dialog.locator(".dialog-body").evaluate("(el) => el.scrollTop = el.scrollHeight")
                assert close.bounding_box() == before, "Header close moved while scrolling"
                close.click()
                page.get_by_role("button", name="Azioni mazzo", exact=True).first.click()
                menu = page.locator(".context-menu")
                expect(menu).to_be_visible()
                assert_centered(menu, menu.get_by_role("button", name="Chiudi menu"))
                menu.get_by_role("button", name="Chiudi menu").click()
                expect(menu).to_have_count(0)
                page.set_viewport_size({"width":1440,"height":920})
                # Login return URL, route data mode binding, and editor deep links.
                page.locator("article.deck-item").filter(has_text="Router Deck").get_by_role("button", name="Apri", exact=True).click()
                expect(page).to_have_url(url + f"/decks/{deck}/editor")
                expect(page.get_by_role("heading", name="Router Deck", exact=True)).to_be_visible()
                page.reload()
                expect(page.get_by_role("heading", name="Router Deck", exact=True)).to_be_visible()
                page.goto(url + f"/decks/{other}/editor")
                expect(page.get_by_role("heading", name="Second Deck", exact=True)).to_be_visible()
                page.goto(url + f"/decks/{deck}/editor")
                expect(page.get_by_role("heading", name="Router Deck", exact=True)).to_be_visible()
                page.get_by_role("button", name="Test mazzo", exact=True).click()
                expect(page).to_have_url(url + "/practice")
                expect(page.get_by_text("Configura il tavolo", exact=True)).to_be_visible()
                page.get_by_role("button", name="Prepara mani iniziali", exact=True).click()
                expect(page.get_by_role("button", name="Mulligan", exact=True)).to_be_visible()
                page.evaluate("window.originalPractice = document.querySelector('studio-practice')")
                hand_count = page.locator("studio-practice .hand .piece").count()
                assert hand_count > 0, hand_count
                # The hand fits without horizontal scrolling, including the expanded layout.
                hand = page.locator("studio-practice .hand")
                for width, height in [(320,640),(390,844),(568,320),(768,1024),(1440,920)]:
                    page.set_viewport_size({"width":width,"height":height})
                    assert hand.evaluate("""el => {
                        const lane=el.querySelector('.lane-cards'), box=lane.getBoundingClientRect();
                        const cards=[...lane.querySelectorAll('.piece')].map(p=>p.getBoundingClientRect());
                        return cards.every((p,i)=>p.left>=box.left-1&&p.right<=box.right+1&&(!i||p.left>cards[i-1].left))
                            && lane.scrollWidth<=lane.clientWidth+1;
                    }"""), (width, height)
                hand.locator(".piece-art").first.click(position={"x":5,"y":15})
                page.get_by_role("button", name="Dettagli e ruling", exact=True).click()
                details = page.locator(".studio-dialog:visible studio-details")
                expect(details.locator(".detail-navigation span")).to_have_text(f"1 / {hand_count}")
                if hand_count > 1:
                    details.get_by_role("button", name="Carta successiva").click()
                    expect(details.locator(".detail-navigation span")).to_have_text(f"2 / {hand_count}")
                    details.get_by_role("button", name="Carta precedente").click()
                    expect(details.locator(".detail-navigation span")).to_have_text(f"1 / {hand_count}")
                page.get_by_role("dialog").get_by_role("button", name="Chiudi", exact=True).click()
                hand.get_by_role("button", name="Sfoglia mano").click()
                expect(details.locator(".detail-navigation span")).to_have_text(f"1 / {hand_count}")
                page.get_by_role("dialog").get_by_role("button", name="Chiudi", exact=True).click()
                page.get_by_role("button", name="Collezione", exact=True).click()
                expect(page).to_have_url(url + "/collection")
                expect(page.get_by_role("heading", name="Collezione", exact=True)).to_be_visible()
                assert page.evaluate("document.querySelector('studio-practice') === window.originalPractice")
                expect(page.locator("studio-practice")).to_be_hidden()
                page.get_by_role("button", name="Indietro", exact=True).click()
                expect(page).to_have_url(url + "/practice")
                expect(page.locator("studio-practice")).to_be_visible()
                assert page.locator("studio-practice .hand .piece").count() == hand_count
                page.get_by_role("button", name="Avanti", exact=True).click()
                expect(page).to_have_url(url + "/collection")
                page.go_back()
                expect(page).to_have_url(url + "/practice")
                expect(page.locator("studio-practice")).to_be_visible()
                assert page.evaluate("document.querySelector('studio-practice') === window.originalPractice")
                assert page.locator("studio-practice .hand .piece").count() == hand_count
                for label, route in [("Dashboard", "/dashboard"), ("Ricerca mazzo", "/decks/search"),
                                     ("Ricerca carte", "/research"), ("Mazzi tipici", "/decks/typical")]:
                    page.locator(".studio-nav").get_by_role("button", name=label, exact=True).click()
                    expect(page).to_have_url(url + route)
                # Colour identity selector is a centered, dismissible popup on narrow screens.
                page.set_viewport_size({"width":320,"height":640})
                page.locator(".identity-trigger").click()
                identity = page.locator(".identity-options")
                close = identity.get_by_role("button", name="Chiudi identità colore")
                expect(identity).to_be_visible()
                assert_centered(identity, close)
                close.click()
                expect(identity).to_be_hidden()
                page.set_viewport_size({"width":1440,"height":920})
                # Dashboard tile, fullscreen by default, swipe, long press, damage, options and persistence.
                page.locator(".studio-nav").get_by_role("button", name="Dashboard", exact=True).click()
                page.get_by_role("button",name="Scarica APK (QR)",exact=True).click()
                expect(page.get_by_alt_text("QR code per scaricare l’app Android")).to_be_visible()
                expect(page.get_by_role("link",name="Scarica APK",exact=True)).to_be_visible()
                page.locator(".studio-dialog .close-dialog").click()

                page.evaluate("""localStorage.setItem('mtg-life-counter-v1',JSON.stringify({count:4,startingLife:40,players:Array.from({length:4},(_,i)=>({name:'Giocatore '+(i+1),life:40}))}))""")
                page.get_by_role("button", name="Apri Life counter").click()
                expect(page).to_have_url(url + "/life-counter")
                expect(page.locator(".life-counter.table-full")).to_be_visible()
                expect(page.locator(".studio-nav")).to_have_count(0)
                expect(page.locator(".life-seat")).to_have_count(4)
                for n in range(2, 7):
                    page.get_by_role("button", name="Opzioni", exact=True).click()
                    expect(page.get_by_label("Giocatori", exact=True)).to_have_value(str(4 if n==2 else n-1))
                    expect(page.get_by_label("Punti vita iniziali",exact=True)).to_have_value("40")
                    expect(page.get_by_label("Tipo di dado",exact=True)).to_have_value("20")
                    page.get_by_label("Giocatori", exact=True).select_option(str(n))
                    page.locator(".counter-settings .btn-primary").click()
                    expect(page.locator(".life-seat")).to_have_count(n)
                player = page.locator(".life-seat").first
                value = player.locator(".seat-value")
                player.get_by_role("button", name="Aggiungi 1 PV a Giocatore 1", exact=True).click()
                expect(value).to_have_text("41")
                minus = player.get_by_role("button", name="Sottrai 1 PV a Giocatore 1", exact=True)
                box = minus.bounding_box()
                page.mouse.move(box["x"]+box["width"]/2, box["y"]+box["height"]/2)
                page.mouse.down()
                page.wait_for_timeout(600)
                page.mouse.up()
                expect(value).to_have_text("31")
                value.click()
                page.get_by_label("Nuovo totale PV").fill("40")
                page.get_by_role("button", name="Imposta", exact=True).click()
                expect(value).to_have_text("40")
                # A swipe must not also alter life by 1 or 10.
                box = value.bounding_box()
                x, y = box["x"]+box["width"]/2, box["y"]+box["height"]/2
                page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x+65, y, steps=6); page.mouse.up()
                expect(page.get_by_role("dialog",name="Danni Commander")).to_be_visible()
                expect(value).to_have_text("40")
                page.get_by_label("Danni da aggiungere / correggere").fill("3")
                page.get_by_role("button",name="Aggiungi danno da giocatore 2 Giocatore 2",exact=True).click()
                expect(value).to_have_text("37")
                expect(page.locator(".damage-row").first.locator("b")).to_have_text("3 / 21")
                page.get_by_role("button",name="Correggi danno da giocatore 2 Giocatore 2",exact=True).click()
                expect(value).to_have_text("40")
                page.get_by_role("button",name="Aggiungi danno da giocatore 2 Giocatore 2",exact=True).click()
                page.get_by_role("button",name="Chiudi",exact=True).click()
                page.get_by_role("button",name="Opzioni",exact=True).click()
                page.get_by_role("button",name="Annulla",exact=True).click()
                expect(value).to_have_text("40")
                page.get_by_role("button",name="Giocatore 2",exact=True).click()
                page.get_by_label("I miei mazzi").select_option(str(deck))
                expect(page.locator(".life-seat").nth(1).locator(".seat-name")).to_have_text("Router Commander")
                page.get_by_label("Colore tinta unita").fill("#334455")
                assert page.locator(".life-seat").nth(1).evaluate("(e)=>e.style.getPropertyValue('--seat')")=="#334455"
                page.get_by_label("Sfondo carta",exact=True).fill("Router Forest")
                page.get_by_role("button",name="Cerca",exact=True).click()
                page.get_by_role("button",name="Usa sfondo Router Forest").click()
                expect(page.locator(".life-seat").nth(1).locator(".seat-art")).to_have_count(1)
                page.get_by_role("button",name="Giocatore 3",exact=True).click()
                page.get_by_label("I miei mazzi").select_option(str(other))
                page.get_by_role("button",name="Chiudi",exact=True).click()
                player.get_by_role("button",name="Danni Commander a Giocatore 1").click()
                expect(page.get_by_role("button",name="Aggiungi danno da giocatore 3 Router Commander",exact=True)).to_be_visible()
                expect(page.get_by_role("button",name="Aggiungi danno da giocatore 3 Router Partner",exact=True)).to_be_visible()
                page.get_by_role("button",name="Chiudi",exact=True).click()
                page.get_by_role("button",name="Opzioni",exact=True).click()
                page.get_by_role("button",name="Lancia dadi").click()
                expect(page.locator(".dice-layer.rolling")).to_have_count(6)
                expect(page.locator(".dice-layer.rolling")).to_have_count(0)
                assert page.locator(".dice-layer.winner").count()>=1
                page.get_by_role("button",name="Chiudi dadi").click()
                player.get_by_role("button",name="Danni Commander a Giocatore 1").click()
                page.get_by_label("Danni da aggiungere / correggere").fill("21")
                page.get_by_role("button",name="Aggiungi danno da giocatore 2 Router Commander",exact=True).click()
                expect(value).to_have_text("19")
                expect(player).to_have_class("life-seat eliminated")
                page.get_by_role("button",name="Chiudi",exact=True).click()
                page.get_by_role("button",name="Opzioni",exact=True).click()
                page.get_by_role("button",name="Dashboard",exact=True).click()
                page.locator(".studio-nav").get_by_role("button",name="Life counter",exact=True).click()
                expect(value).to_have_text("19")
                page.reload()
                expect(page.locator(".life-seat")).to_have_count(6)
                expect(value).to_have_text("19")
                expect(page.locator(".life-seat").nth(1).locator(".seat-name")).to_have_text("Router Commander")
                player.get_by_role("button",name="Danni Commander a Giocatore 1").click()
                expect(page.locator(".damage-row").first.locator("b")).to_have_text("21 / 21")
                page.get_by_role("button",name="Chiudi",exact=True).click()
                page.set_viewport_size({"width":390,"height":844})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.get_by_role("button",name="Opzioni",exact=True).click()
                page.get_by_role("button",name="Esci da schermo intero",exact=True).click()
                expect(page.locator(".studio-nav")).to_be_visible()
                page.set_viewport_size({"width":1440,"height":920})
                # CSS regression: same layout with spinner active and inactive.
                assert page.evaluate("""() => {
                    const bar=document.querySelector('.status-line');
                    const spinner=bar.querySelector('.status-spinner');
                    const label=bar.querySelector('.status-message > span:last-child');
                    const text=label.textContent, active=spinner.classList.contains('spinning');
                    const measure=()=>[bar.getBoundingClientRect().height,document.querySelector('main').getBoundingClientRect().top];
                    const first=measure();spinner.classList.add('spinning');label.textContent='Caricamento in corso…';
                    const second=measure();spinner.classList.toggle('spinning',active);label.textContent=text;
                    return JSON.stringify(first)===JSON.stringify(second);
                }""")
                page.route("**/api/activity", lambda route: route.fulfill(json={"tasks":[{"key":"test","label":"Analisi di prova","state":"queued","count":1}]}))
                page.get_by_role("button",name="Attività in background").click()
                expect(page.get_by_text("Analisi di prova",exact=True)).to_be_visible(timeout=12000)
                expect(page.get_by_text("In coda",exact=True)).to_be_visible()
                page.unroute("**/api/activity")
                # Account boundary: route guard protects admin and own decks.
                page.goto(url + "/decks/admin")
                expect(page.get_by_role("heading", name="Gestione mazzi (admin)", exact=True)).to_be_visible()
                page.get_by_role("button", name="Esci", exact=True).click()
                expect(page).to_have_url(url + "/dashboard")
                assert page.locator("studio-practice").count() == 0
                page.goto(url + "/decks/admin")
                expect(page).to_have_url(url + "/login?returnUrl=%2Fdecks%2Fadmin")
                # Real touch events on a separate guest phone context.
                phone=browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
                phone.goto(url+"/life-counter")
                expect(phone.locator(".life-counter.table-full")).to_be_visible()
                seat=phone.locator(".life-seat").first
                pv=seat.locator(".seat-value")
                def touch(point, end=None, hold=0):
                    cdp=phone.context.new_cdp_session(phone)
                    cdp.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":point[0],"y":point[1]}]})
                    if hold:phone.wait_for_timeout(hold)
                    if end:cdp.send("Input.dispatchTouchEvent",{"type":"touchMove","touchPoints":[{"x":end[0],"y":end[1]}]})
                    cdp.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
                    cdp.detach()
                def center(locator):
                    box=locator.bounding_box()
                    return (box["x"]+box["width"]/2,box["y"]+box["height"]/2)
                touch(center(seat.locator(".plus")),hold=650)
                expect(pv).to_have_text("50")
                x,y=center(pv);touch((x,y),(x+50,y))
                expect(phone.get_by_role("dialog",name="Danni Commander")).to_be_visible()
                expect(pv).to_have_text("50")
                phone.get_by_role("button",name="Aggiungi danno da giocatore 2 Giocatore 2",exact=True).tap()
                expect(pv).to_have_text("49")
                phone.get_by_role("button",name="Chiudi",exact=True).tap()
                expect(phone.get_by_role("dialog",name="Danni Commander")).to_have_count(0)
                phone.wait_for_timeout(150)
                touch(center(pv))
                expect(phone.get_by_role("dialog",name="Imposta punti vita")).to_be_visible()
                modal = phone.locator(".life-modal")
                close = modal.get_by_role("button", name="Chiudi", exact=True)
                assert_centered(modal,close)
                close.tap()
                phone.get_by_role("button",name="Opzioni",exact=True).tap()
                expect(modal).to_be_visible()
                assert_centered(modal,close)
                body = modal.locator(".life-modal-body")
                assert body.evaluate("(el) => el.scrollHeight > el.clientHeight"), "Long options must scroll internally"
                before = close.bounding_box()
                body.evaluate("(el) => el.scrollTop = el.scrollHeight")
                assert close.bounding_box() == before, "Life counter close moved while scrolling"
                close.tap()
                expect(modal).to_have_count(0)
                phone.close()
                # Guest/manual Partner names, legacy attribution and damage from the victim's own commander.
                manual=browser.new_page(viewport={"width":1280,"height":850})
                manual.goto(url+"/life-counter")
                victim=manual.locator(".life-seat").first
                hp=victim.locator(".seat-value")
                def open_damage():
                    victim.get_by_role("button",name="Danni Commander a "+victim.locator(".seat-name").inner_text(),exact=True).click()
                def close():
                    manual.get_by_role("button",name="Chiudi",exact=True).click()
                def amount(n):
                    manual.get_by_label("Danni da aggiungere / correggere").fill(str(n))
                def hit(seat,name,n):
                    amount(n)
                    manual.get_by_role("button",name=f"Aggiungi danno da giocatore {seat} {name}",exact=True).click()
                def set_manual(seat,first,second):
                    manual.get_by_role("button",name="Opzioni",exact=True).click()
                    manual.get_by_role("button",name=f"Giocatore {seat}",exact=True).click()
                    manual.get_by_label("Comandante 1",exact=True).fill(first)
                    manual.get_by_label("Comandante 2 (facoltativo)",exact=True).fill(second)
                    manual.get_by_role("button",name="Salva comandanti manuali",exact=True).click()
                    close()
                open_damage()
                expect(manual.get_by_role("button",name="Aggiungi danno da giocatore 1 Giocatore 1",exact=True)).to_be_visible()
                hit(2,"Giocatore 2",21)
                expect(hp).to_have_text("19")
                expect(victim).to_have_class("life-seat eliminated")
                close()
                set_manual(2,"Tevesh Test","Rograkh Test")
                expect(manual.locator(".life-seat").nth(1).locator(".seat-name")).to_have_text("Tevesh Test / Rograkh Test")
                expect(victim).to_have_class("life-seat")
                open_damage()
                expect(manual.get_by_text("Danni non attribuiti",exact=True)).to_be_visible()
                amount(11)
                manual.get_by_role("button",name="Attribuisci danno pregresso a giocatore 2 Tevesh Test",exact=True).click()
                amount(10)
                manual.get_by_role("button",name="Attribuisci danno pregresso a giocatore 2 Rograkh Test",exact=True).click()
                expect(hp).to_have_text("19")
                expect(manual.get_by_text("Danni non attribuiti",exact=True)).to_have_count(0)
                hit(2,"Rograkh Test",1)
                expect(hp).to_have_text("18")
                expect(victim).to_have_class("life-seat")
                close()
                set_manual(1,"Own Commander A","Own Commander B")
                hp.click()
                manual.get_by_label("Nuovo totale PV").fill("60")
                manual.get_by_role("button",name="Imposta",exact=True).click()
                open_damage()
                hit(1,"Own Commander A",20)
                hit(1,"Own Commander B",1)
                expect(hp).to_have_text("39")
                expect(victim).to_have_class("life-seat")
                hit(1,"Own Commander A",1)
                expect(hp).to_have_text("38")
                expect(victim).to_have_class("life-seat eliminated")
                close()
                manual.reload()
                expect(hp).to_have_text("38")
                expect(victim).to_have_class("life-seat eliminated")
                open_damage()
                expect(manual.locator(".damage-row").filter(has_text="Own Commander A").locator("b")).to_have_text("21 / 21")
                amount(1)
                manual.get_by_role("button",name="Correggi danno da giocatore 1 Own Commander A",exact=True).click()
                expect(hp).to_have_text("39")
                expect(victim).to_have_class("life-seat")
                close()
                manual.get_by_role("button",name="Opzioni",exact=True).click()
                manual.get_by_role("button",name="Annulla",exact=True).click()
                expect(hp).to_have_text("38")
                expect(victim).to_have_class("life-seat eliminated")
                manual.close()
                # Cold launch with network disabled; closing a tab does not clear
                # storage. Reopen from the PWA start URL, and then reconnect.
                offline_context=browser.new_context(viewport={"width":390,"height":844})
                local=offline_context.new_page()
                local.goto(url+"/life-counter")
                local.get_by_role("button",name="Opzioni",exact=True).click()
                expect(local.get_by_text("Life Counter pronto offline",exact=True)).to_be_visible(timeout=60000)
                local.get_by_label("Comandante 1",exact=True).fill("Offline Partner A")
                local.get_by_label("Comandante 2 (facoltativo)",exact=True).fill("Offline Partner B")
                local.get_by_role("button",name="Salva comandanti manuali",exact=True).click()
                local.get_by_role("button",name="Chiudi",exact=True).click()
                local.locator(".life-seat").first.locator(".seat-value").click()
                local.get_by_label("Nuovo totale PV").fill("32")
                local.get_by_role("button",name="Imposta",exact=True).click()
                local.close()
                offline_context.set_offline(True)
                local=offline_context.new_page()
                local.goto(url+"/")
                expect(local).to_have_url(url+"/offline-life")
                expect(local.locator(".offline-label")).to_have_text("Offline")
                expect(local.locator(".life-seat").first.locator(".seat-value")).to_have_text("32")
                expect(local.locator(".life-seat").first.locator(".seat-name")).to_have_text("Offline Partner A / Offline Partner B")
                local.locator(".life-seat").first.get_by_role("button",name="Aggiungi 1 PV a Offline Partner A / Offline Partner B").click()
                expect(local.locator(".life-seat").first.locator(".seat-value")).to_have_text("33")
                local.close()
                local=offline_context.new_page()
                local.goto(url+"/offline-life")
                expect(local.locator(".life-seat").first.locator(".seat-value")).to_have_text("33")
                offline_context.set_offline(False)
                local.goto(url+"/life-counter")
                expect(local.locator(".life-seat").first.locator(".seat-value")).to_have_text("33")
                expect(local.locator(".offline-label")).to_have_count(0)
                offline_context.close()
                assert not errors, errors
                browser.close()
                print("Router browser regression: direct routes, guards, editor ID, back/forward and persistent live practice, Life counter, activity and status bar passed.")
        finally:
            server.shutdown()
            app.extensions["studio_preview"].shutdown()
            app.extensions["studio_auto_bracket"].shutdown()
            app.extensions["studio_batch_spellbook"].shutdown()


if __name__ == "__main__":
    main()
