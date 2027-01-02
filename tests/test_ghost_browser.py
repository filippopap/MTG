"""Optional live Chromium UI smoke test (synthetic decks and local test server)."""
import os,sys,shutil,tempfile,threading
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from werkzeug.serving import make_server
from core.catalog import DB
from tests.test_practice_match import A,B,C
from webapp.server import create_app,credential

def main():
    from playwright.sync_api import sync_playwright,expect
    with tempfile.TemporaryDirectory() as t:
        db=DB(Path(t)/"test.sqlite3");db.upsert([A,B,C])
        for name,card in (("Main Deck","a"),("Ghost Deck","b")):
            did=db.write("INSERT INTO decks(name,format) VALUES(?,?)",(name,"Commander"))
            db.add_many(did,[(card,"Mazzo",30),("c","Comandante",1)])
        api=Mock();app=create_app(db,credential("correct horse battery"),auto_bracket=False,api=api)
        app.extensions["studio_preview"].load_art=Mock(return_value=[])
        server=make_server("127.0.0.1",0,app,threaded=True)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or shutil.which("chromium"),headless=True,args=["--no-sandbox"])
                errors=[]
                for width,height in ((1440,920),(390,844)):
                    page=browser.new_page(viewport={"width":width,"height":height})
                    page.on("pageerror",lambda e:errors.append(str(e)))
                    page.goto(f"http://127.0.0.1:{server.server_port}")
                    page.get_by_role("button",name="Accedi",exact=True).click()
                    page.get_by_label("Nome utente",exact=True).fill("admin");page.get_by_label("Password",exact=True).fill("correct horse battery")
                    page.get_by_role("button",name="Accedi",exact=True).click()
                    page.get_by_role("button",name="Tavolo di prova",exact=True).click()
                    page.locator(".panel.toolbar,.toolbar.panel").filter(has_text="Main Deck").get_by_role("button",name="Prova",exact=True).click()
                    expect(page.get_by_text("Configura il tavolo")).to_be_visible()
                    expect(page.locator(".hand")).to_have_count(0)
                    page.locator(".ghost-setup select").first.select_option(index=1)
                    page.locator(".ghost-setup select").nth(2).select_option(label="Ghost Deck · Commander")
                    page.get_by_role("button",name="Prepara mani iniziali").click()
                    expect(page.locator(".ghost-board")).to_contain_text("Ghost 1 · Ghost Deck")
                    expect(page.locator(".ghost-board")).to_contain_text("Mano 7")
                    page.get_by_role("button",name="Tieni mano",exact=True).click()
                    expect(page.locator(".life-widget")).to_contain_text("Ghost 1 · Ghost Deck")
                    expect(page.locator(".hand .piece-art").first).to_have_attribute("aria-label","Beta")
                    page.get_by_role("button",name="Tieni mano",exact=True).click()
                    expect(page.locator(".life-widget")).to_contain_text("Tu · Main Deck")
                    expect(page.locator(".hand .piece-art").first).to_have_attribute("aria-label","Alpha")
                    page.locator(".hand .piece-art").first.dblclick()
                    expect(page.locator(".battlefield .piece-art")).to_have_count(1)
                    art=page.locator(".battlefield .piece-art").first
                    before=art.bounding_box()
                    art.dblclick()
                    expect(page.locator(".battlefield .piece.tapped")).to_have_count(1)
                    after=art.bounding_box()
                    assert abs(before["width"]-after["height"])<2 and abs(before["height"]-after["width"])<2,(before,after)
                    page.get_by_role("button",name="Prossimo turno · Ghost 1 ▶").click()
                    expect(page.locator(".life-widget")).to_contain_text("Ghost 1 · Ghost Deck")
                    expect(page.locator(".ghost-board .ghost-card[aria-label='Alpha']")).to_have_count(1)
                    ghost=page.locator(".ghost-board .ghost-card[aria-label='Alpha']")
                    ghost.click()
                    page.get_by_role("button",name="Prendi il controllo",exact=True).click()
                    expect(page.locator(".battlefield .free-piece.foreign-owned")).to_have_count(1)
                    piece=page.locator(".battlefield .free-piece.foreign-owned").first
                    name=piece.locator(".grid-card-title")
                    art=piece.locator(".piece-art")
                    assert abs(name.bounding_box()["y"]-art.bounding_box()["y"])<6
                    page.get_by_role("button",name="Nomi: Sì",exact=True).click()
                    expect(name).to_have_count(0)
                    page.get_by_role("button",name="Nomi: No",exact=True).click()
                    expect(name).to_have_count(1)
                    expect(page.locator(".hand .piece-art").first).to_have_attribute("aria-label","Beta")
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth+1")
                    if os.environ.get("GHOST_SCREENSHOT_DIR"):
                        page.screenshot(path=str(Path(os.environ["GHOST_SCREENSHOT_DIR"])/f"ghost-{width}.png"),full_page=True)
                    page.close()
                assert not errors,errors
                browser.close()
        finally:server.shutdown();app.extensions["studio_preview"].shutdown()
    print("Ghost web UI desktop and mobile OK")
if __name__=="__main__":main()
