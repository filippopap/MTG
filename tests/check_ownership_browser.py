"""Optional Chromium check for the editor collection indicator across all four views."""
import os,sys,shutil,tempfile,threading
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
        cards=[legal("cmd","Test Commander","Legendary Creature","G"),legal("bridge","Test Bridge","Artifact Land","G"),legal("elf","Test Elf","Creature","G")]
        db.upsert(cards)
        d=db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Ownership Deck","Commander"))
        db.add_many(d,[("cmd","Comandante",1),("bridge","Mazzo",1),("elf","Mazzo",1)])
        api=Mock();app=create_app(db,credential("correct horse battery"),auto_bracket=False,api=api)
        server=make_server("127.0.0.1",0,app,threaded=True);threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or shutil.which("chromium"),headless=True,args=["--no-sandbox"])
                page=browser.new_page(viewport={"width":1440,"height":920})
                page.goto(f"http://127.0.0.1:{server.server_port}")
                page.get_by_role("button",name="Accedi",exact=True).click()
                page.get_by_label("Nome utente",exact=True).fill("admin");page.get_by_label("Password",exact=True).fill("correct horse battery")
                page.get_by_role("button",name="Accedi",exact=True).click()
                expect(page.get_by_role("heading",name="Dashboard",exact=True)).to_be_visible()
                assert page.request.post(f"http://127.0.0.1:{server.server_port}/api/collection",headers={"X-MTG-Request":"1"},data={"card_id":"bridge","quantity":20}).ok
                page.get_by_role("button",name="I Miei Mazzi",exact=True).click()
                page.get_by_role("heading",name="Ownership Deck",exact=True).click()
                expect(page.locator(".editor-split")).to_be_visible()
                expect(page.locator("studio-cards .ownership-check")).to_have_count(0)
                for view in ("Elenco dettagliato","Elenco compatto","Griglia","Griglia dettagliata"):
                    page.get_by_role("button",name="Opzioni visualizzazione").click()
                    dialog=page.locator(".studio-dialog:visible")
                    dialog.get_by_label("Vista",exact=True).select_option(view)
                    dialog.get_by_label("Suddivisione",exact=True).select_option("Tipo")
                    dialog.get_by_label("In collezione",exact=True).check()
                    dialog.get_by_role("button",name="Salva",exact=True).click()
                    expect(page.locator("studio-cards .ownership-check.owned")).to_have_count(1)
                    expect(page.locator("studio-cards .ownership-check:not(.owned)")).to_have_count(1)
                    expect(page.locator(".group-head").filter(has_text="Terre")).to_have_count(1)
                    expect(page.locator(".group-head").filter(has_text="Artefatti")).to_have_count(0)
                page.get_by_role("button",name="Opzioni visualizzazione").click()
                dialog=page.locator(".studio-dialog:visible")
                dialog.get_by_label("In collezione",exact=True).uncheck()
                dialog.get_by_role("button",name="Salva",exact=True).click()
                expect(page.locator("studio-cards .ownership-check")).to_have_count(0)
                browser.close()
        finally:server.shutdown();app.extensions["studio_preview"].shutdown()

if __name__=="__main__":main()
