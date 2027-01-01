"""Real Chromium regression: bulk, multi-select, sticky sections and cuts."""
import os, shutil, sys, tempfile, threading, re
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core.catalog import DB
from tests.test_collection import legal
from webapp.server import create_app,credential
from werkzeug.serving import make_server

def main():
    from playwright.sync_api import sync_playwright,expect
    with tempfile.TemporaryDirectory() as td:
        db=DB(Path(td)/"test.sqlite3")
        cmd=legal("cmd","Editor Leader","Legendary Creature — Elf","G")
        basic=legal("land","Editor Forest","Basic Land — Forest","G")
        cards=[legal(f"c{i}",f"Editor Card {i:02}","Creature — Elf","G") for i in range(35)]
        for c in [cmd,basic,*cards]:c.update(images=[],price_eur="1.25",market_checked_at=9999999999)
        db.upsert([cmd,basic,*cards])
        did=db.write("INSERT INTO decks(name,format) VALUES('Editor Test','Commander')")
        db.add_many(did,[("cmd","Comandante",1),("land","Mazzo",67),*[(f"c{i}","Mazzo",1) for i in range(32)],*[(f"c{i}","Sideboard",1) for i in range(32,35)]])
        api=Mock();api.search.return_value=([cards[0]],None);app=create_app(db,credential("correct horse battery"),api=api,auto_bracket=False)
        app.extensions["studio_preview"].load_art=Mock(return_value=[])
        app.extensions["studio_preview"].load=Mock(return_value={"rules":[],"warnings":[]})
        server=make_server("127.0.0.1",0,app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        url=f"http://127.0.0.1:{server.server_port}"
        try:
            with sync_playwright() as pw:
                options={"headless":True,"args":["--no-sandbox","--disable-dev-shm-usage"]}
                executable=os.environ.get("CHROMIUM_PATH") or shutil.which("chromium")
                if executable:options["executable_path"]=executable
                browser=pw.chromium.launch(**options)
                page=browser.new_page(viewport={"width":1440,"height":920})
                errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                page.on("dialog",lambda d:d.accept())
                page.route("**/api/decks/*/edhrec?**",lambda route:route.fulfill(json={"comparison":[],"suggestions":[],"source":"Test","total":0,"tags":[]}))
                page.goto(url+"/login")
                page.get_by_label("Password",exact=True).fill("correct horse battery")
                page.get_by_role("button",name="Accedi",exact=True).click()
                expect(page).to_have_url(url+"/dashboard")
                page.goto(url+f"/decks/{did}/editor")
                expect(page.get_by_role("heading",name="Editor Test",exact=True)).to_be_visible()
                expect(page.locator(".assessment-chip").filter(has_text="ScryCheck")).to_have_count(0)
                expect(page.get_by_role("textbox",name="Aggiungi carta")).to_be_visible()
                page.get_by_role("button",name="Ricerca avanzata",exact=True).click()
                expect(page.get_by_role("dialog",name="Ricerca avanzata carte")).to_be_visible()
                page.get_by_label("Nome carta",exact=True).fill("Editor Card 00")
                page.get_by_role("button",name="Cerca carte",exact=True).click()
                expect(page.get_by_role("dialog",name="Aggiungi carta")).to_be_visible()
                page.get_by_role("dialog",name="Aggiungi carta").get_by_role("button",name="Chiudi",exact=True).click()
                tabs=page.locator(".editor-zone-bar .zone-tabs")
                expect(page.locator(".editor-selection-toolbar")).to_have_count(0)
                expect(page.get_by_role("button",name="Selezione multipla",exact=True)).to_have_count(0)
                page.get_by_role("button",name="Strumenti",exact=True).click()
                expect(page.get_by_role("button",name="Migliora mazzo",exact=True)).to_be_enabled()
                page.get_by_role("button",name="Migliora mazzo",exact=True).click()
                expect(page.get_by_role("dialog",name="Migliora mazzo")).to_be_visible()
                expect(page.get_by_role("button",name="Analizza scambi",exact=True)).to_be_visible()
                page.get_by_role("dialog",name="Migliora mazzo").get_by_role("button",name="Chiudi",exact=True).click()
                expect(page.get_by_role("dialog",name="Strumenti",exact=True)).to_have_count(0)
                expect(page.get_by_role("button",name="Probabilità pescata",exact=True)).to_have_count(0)
                page.get_by_role("button",name="Strumenti",exact=True).click()
                page.locator(".deck-tools-panel").get_by_role("button",name="Probabilità pescata",exact=True).click()
                calculator=page.get_by_role("dialog",name="Calcolatore probabilistico di pescata")
                expect(calculator).to_be_visible()
                expect(calculator.locator("studio-draw-calculator")).to_be_visible()
                calculator.get_by_role("button",name="Chiudi",exact=True).click()
                for name in ("Power Level","Bracket","Rule 0","Suggerisci combo","Storico","EDHREC"):
                    page.get_by_role("button",name="Strumenti",exact=True).click()
                    page.locator(".deck-tools-panel").get_by_role("button",name=name,exact=True).click()
                    modal=page.get_by_role("dialog",name=name,exact=True)
                    expect(modal).to_be_visible()
                    expect(page.get_by_role("dialog")).to_have_count(1)
                    expect(modal.locator(".analysis-tabs")).to_have_count(0)
                    if name=="EDHREC":expect(modal.locator(".zone-tabs button")).to_have_count(2)
                    modal.get_by_role("button",name="Chiudi",exact=True).click()

                page.get_by_role("button",name=re.compile(r"^Sideboard 3$")).click()
                # Ctrl selection in all four shared list/grid renderings.
                view=page.locator("studio-editor select").filter(has=page.locator('option',has_text="Elenco compatto"))
                for mode,selector,selected_selector in [
                    ("Elenco dettagliato","tbody tr",".table-active"),
                    ("Elenco compatto",".compact-card-row",".compact-card-row.selected"),
                    ("Griglia",".art-button",".art-tile.selected"),
                    ("Griglia dettagliata",".art-button",".art-tile.selected")]:
                    view.select_option(mode)
                    cards_on_screen=page.locator("studio-editor studio-cards").locator(selector)
                    expect(cards_on_screen).to_have_count(3)
                    cards_on_screen.nth(0).click(modifiers=["Control"])
                    cards_on_screen.nth(1).click(modifiers=["Control"])
                    expect(page.locator("studio-editor studio-cards").locator(selected_selector)).to_have_count(2)
                    cards_on_screen.nth(1).click(modifiers=["Control"])
                    expect(page.locator("studio-editor studio-cards").locator(selected_selector)).to_have_count(1)
                    cards_on_screen.nth(0).click(modifiers=["Control"])
                    expect(page.locator("studio-editor studio-cards").locator(selected_selector)).to_have_count(0)
                # Switch to a deterministic compact view.
                page.locator("studio-editor select").filter(has=page.locator('option',has_text="Elenco compatto")).select_option("Elenco compatto")
                rows=page.locator("studio-editor .compact-card-row")
                expect(rows).to_have_count(3)
                # Single move keeps Sideboard active.
                rows.filter(has_text="Editor Card 32").get_by_role("button",name="Azioni carta").click()
                page.get_by_role("menuitem",name="Sposta in…").click()
                page.get_by_role("menuitem",name="Main",exact=True).click()
                expect(tabs.locator("button.active")).to_have_text("Sideboard 2")
                expect(rows).to_have_count(2)
                rows.filter(has_text="Editor Card 33").click(modifiers=["Control"])
                rows.filter(has_text="Editor Card 34").click(modifiers=["Control"])
                expect(page.locator("studio-editor .compact-card-row.selected")).to_have_count(2)
                rows.filter(has_text="Editor Card 33").click(button="right")
                expect(page.get_by_text("Sposta 2 carte",exact=True)).to_be_visible()
                page.get_by_role("menuitem",name="Maybeboard",exact=True).click()
                expect(tabs.locator("button.active")).to_have_text("Sideboard 0")
                page.get_by_role("button",name="+ Sezione",exact=True).click()
                page.get_by_label("Nome sezione").fill("Test futuri")
                page.get_by_role("button",name="Salva",exact=True).click()
                expect(tabs.locator("button.active")).to_have_text("Test futuri 0")
                page.get_by_role("button",name="Importa/esporta",exact=False).click()
                page.get_by_role("menuitem",name="Bulk edit",exact=True).click()
                area=page.get_by_label("Lista completa del mazzo")
                text=area.input_value()
                assert "[Test futuri]" in text
                text=text.replace("[Test futuri]","[Test futuri]\n1 Editor Card 34").replace("1 Editor Card 34\n\n[Test futuri]","\n[Test futuri]",1)
                # Remove the existing copy from Maybeboard explicitly.
                head,tail=text.split("[Test futuri]",1);head=head.replace("1 Editor Card 34\n","");text=head+"[Test futuri]"+tail
                area.fill(text)
                page.get_by_role("button",name="Salva lista completa").click()
                expect(tabs.locator("button.active")).to_have_text("Test futuri 1")
                page.reload()
                expect(tabs.get_by_role("button",name="Test futuri 1")).to_be_visible()
                tabs.get_by_role("button",name=re.compile(r"^Main ")).click()
                page.get_by_role("button",name="Taglia (1) carte",exact=True).click()
                expect(page.get_by_role("button",name="Sposta 1 nel Maybeboard")).to_be_enabled(timeout=20000)
                page.get_by_role("button",name="Sposta 1 nel Maybeboard").click()
                page.get_by_role("button",name="Strumenti",exact=True).click()
                expect(page.get_by_role("button",name="Migliora mazzo",exact=True)).to_be_enabled()
                page.get_by_role("button",name="Strumenti",exact=True).click()
                expect(page.get_by_role("button",name="Taglia (0) carte",exact=True)).to_have_count(0)
                # Fewer than 100: show the original action but keep it disabled until the deck is complete.
                page.get_by_role("button",name="Importa/esporta",exact=False).click()
                page.get_by_role("menuitem",name="Bulk edit",exact=True).click()
                area=page.get_by_label("Lista completa del mazzo")
                area.fill(area.input_value().replace("67 Editor Forest","66 Editor Forest"))
                page.get_by_role("button",name="Salva lista completa").click()
                page.get_by_role("button",name="Strumenti",exact=True).click()
                expect(page.get_by_role("button",name="Migliora mazzo",exact=True)).to_be_disabled()
                page.get_by_role("button",name="Strumenti",exact=True).click()
                # Fullscreen card details are viewport-contained and have an accessible close icon.
                page.set_viewport_size({"width":390,"height":844})
                card = page.locator("studio-editor studio-cards .art-button, studio-editor studio-cards .compact-card-row, studio-editor studio-cards tbody tr").first
                expect(card).to_be_visible()
                card.click()
                detail = page.locator(".independent-detail.detail-expanded")
                expect(detail).to_be_visible()
                close = detail.get_by_role("button", name="Chiudi dettagli")
                expect(close).to_be_visible()
                box=close.bounding_box()
                assert box and box["x"]>=0 and box["x"]+box["width"]<=391 and box["y"]>=0 and box["y"]+box["height"]<=845,box
                close.click()
                expect(detail).to_have_count(0)
                # Mobile scroll: tabs remain at viewport top.
                page.evaluate("window.scrollTo(0,document.body.scrollHeight)")
                page.wait_for_timeout(300)
                box=page.locator(".editor-zone-bar").bounding_box()
                assert box and 0<=box["y"]<=2,box
                tabs.get_by_role("button",name=re.compile(r"^Sideboard ")).click()
                expect(tabs.locator("button.active")).to_have_text("Sideboard 0")
                page.goto(url+"/collection")
                expect(page.get_by_role("heading",name="Collezione",exact=True)).to_be_visible()
                entry=page.get_by_role("textbox",name="Aggiungi carta")
                entry.fill("Editor Card 00")
                page.locator("studio-add-card-search").get_by_role("button",name="Cerca carte da aggiungere",exact=True).click()
                modal=page.get_by_role("dialog",name="Aggiungi alla collezione")
                expect(modal).to_be_visible()
                modal.get_by_role("button",name="Chiudi",exact=True).click()
                page.locator("studio-add-card-search").get_by_role("button",name="Ricerca avanzata",exact=True).click()
                expect(page.get_by_role("dialog",name="Ricerca avanzata carte")).to_be_visible()
                page.get_by_role("button",name="Cerca carte",exact=True).click()
                expect(modal).to_be_visible()
                modal.get_by_role("button",name="Chiudi",exact=True).click()
                page.get_by_role("button",name="Filtri collezione",exact=True).click()
                expect(page.get_by_role("dialog",name="Ricerca avanzata collezione")).to_be_visible()
                page.get_by_role("button",name="Cerca carte",exact=True).click()
                expect(page.get_by_role("dialog")).to_have_count(0)
                assert not errors,errors
                browser.close()
                print("Editor browser regression passed.")
        finally:
            server.shutdown()
            for k in ("studio_preview","studio_auto_bracket","studio_batch_spellbook"):app.extensions[k].shutdown()
if __name__=="__main__":main()
