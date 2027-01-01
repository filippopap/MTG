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
                         "/practice", "/life-counter", "/login"):
                response = client.get(path)
                assert response.status_code == 200 and b"<app-root>" in response.data, path
            for path in ("/api/not-a-route", "/missing.js", "/decks/not-a-number/editor", "/unknown"):
                assert client.get(path).status_code == 404, path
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
                page.goto(url + "/decks/mine")
                expect(page).to_have_url(url + "/login?returnUrl=%2Fdecks%2Fmine")
                page.get_by_label("Password", exact=True).fill(password)
                page.get_by_role("button", name="Accedi", exact=True).click()
                expect(page).to_have_url(url + "/decks/mine")
                expect(page.get_by_role("heading", name="I Miei Mazzi", exact=True)).to_be_visible()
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
                # Dashboard tile, fullscreen by default, swipe, long press, damage, options and persistence.
                page.locator(".studio-nav").get_by_role("button", name="Dashboard", exact=True).click()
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
                phone.close()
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
