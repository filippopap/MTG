"""Optional focused UI smoke test (Playwright + Chromium; only synthetic local data)."""
import os,sys,shutil,tempfile,threading
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright,expect
from core.catalog import DB
from tests.test_collection import legal
from webapp.server import create_app,credential

def main():
    with tempfile.TemporaryDirectory() as td:
        db=DB(Path(td)/"test.sqlite3")
        cards=[legal("cmd","Leader","Legendary Creature — Elf","G"),legal("forest","Forest","Basic Land — Forest","G"),
            legal("cut1","Weak creature","Creature","G"),legal("cut2","Other weak creature","Creature","G"),
            legal("add1","Draw spell","Instant","G","Draw two cards."),legal("add2","Other draw spell","Instant","G","Draw two cards.")]
        for c in cards:c.update(images=[],price_eur="1.25",market_checked_at=1)
        db.upsert(cards)
        did=db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Swap preview","Commander"))
        db.add_many(did,[("cmd","Comandante",1),("forest","Mazzo",97),("cut1","Mazzo",1),("cut2","Mazzo",1),("add1","Maybeboard",1),("add2","Maybeboard",1)])
        app=create_app(db,credential("correct horse battery"),api=Mock())
        auto=app.extensions["studio_auto_bracket"];auto.delay=.15
        server=make_server("127.0.0.1",0,app,threaded=True);threading.Thread(target=server.serve_forever,daemon=True).start()
        def fake_post(endpoint,payload):return {"results":{"included":[]}} if endpoint=="find-my-combos" else {"twoCardCombos":True}
        try:
            with patch.object(auto.spellbook,"post",side_effect=fake_post),sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or shutil.which("chromium"),headless=True,args=["--no-sandbox"])
                p=browser.new_page(viewport={"width":1440,"height":920})
                errors=[];p.on("pageerror",lambda e:errors.append(str(e)))
                p.goto(f"http://127.0.0.1:{server.server_port}")
                p.get_by_role("button",name="Accedi",exact=True).click()
                p.get_by_label("Nome utente",exact=True).fill("admin");p.get_by_label("Password",exact=True).fill("correct horse battery")
                p.get_by_role("button",name="Accedi",exact=True).click()
                p.get_by_role("button",name="I Miei Mazzi",exact=True).click()
                p.locator("article.deck-item").filter(has_text="Swap preview").get_by_role("button",name="Apri",exact=True).click()
                expect(p.locator(".assessment-chip").filter(has_text="Bracket")).to_contain_text("2 / 4 / —",timeout=12000)
                p.get_by_role("button",name="Migliora mazzo",exact=True).click()
                dialog=p.get_by_role("dialog")
                dialog.get_by_label("Sorgente").select_option("Maybeboard")
                dialog.get_by_role("button",name="Analizza scambi").click()
                dialog.get_by_label("Vista anteprima mazzo").select_option("Elenco compatto")
                expect(dialog.locator(".compact-card-row.swap-add")).to_have_count(2)
                expect(dialog.locator(".compact-card-row.swap-cut")).to_have_count(2)
                expect(dialog.locator(".compact-card-row").filter(has_text="Forest")).to_have_count(1)
                cut=dialog.locator(".compact-card-row.swap-cut").first
                cut.hover()
                expect(p.locator(".swap-hover-reason")).to_contain_text("stima locale")
                cut.click()
                expect(dialog.locator(".swap-explanation")).to_contain_text("stima locale")
                # On a narrow viewport the explanation remains accessible by tapping the marked row.
                p.set_viewport_size({"width":390,"height":844})
                expect(dialog.locator(".swap-explanation")).to_be_visible()
                p.set_viewport_size({"width":1440,"height":920})
                dialog.locator(".swap-explanation").get_by_role("button",name="Scarta proposta").click()
                expect(dialog.locator(".compact-card-row.swap-cut")).to_have_count(1)
                expect(dialog.locator(".compact-card-row.swap-add")).to_have_count(1)
                dialog.locator(".compact-card-row.swap-add").first.get_by_role("button",name="Seleziona scambio").click()
                confirm=dialog.get_by_role("button",name="Conferma 1 scambi")
                expect(confirm).to_be_enabled(timeout=12000)
                p.once("dialog",lambda d:d.accept())
                confirm.click()
                expect(p.get_by_role("status").filter(has_text="1 scambi applicati")).to_be_visible(timeout=12000)
                assert not errors,errors
                browser.close()
        finally:
            server.shutdown();auto.shutdown()
            if auto.thread:auto.thread.join(2)
            app.extensions["studio_preview"].shutdown()
    print("Swap preview and automatic bracket browser checks passed")

if __name__=="__main__":main()
