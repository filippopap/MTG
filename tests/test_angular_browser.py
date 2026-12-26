"""Optional end-to-end UI test: python tests/test_angular_browser.py
Requires Playwright and a Chromium executable (CHROMIUM_PATH or chromium).
Uses a temporary database and synthetic cards. No external API required.
"""
import os,sys,shutil,tempfile,threading
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from werkzeug.serving import make_server
from PIL import Image,ImageDraw
from core.catalog import DB
from services.deck_power import parse_combos
from tests.test_collection import legal
from webapp.server import create_app,credential

def main():
    from playwright.sync_api import sync_playwright,expect
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);db=DB(root/"test.sqlite3")
        cmd=legal("cmd","Test Commander","Legendary Creature — Elf","G")
        basic=legal("land","Test Forest","Basic Land — Forest","G")
        creature=legal("creature","Test Creature","Creature — Elf","G")
        extra=legal("extra","Test Suggestion","Creature — Elf","G")
        for c in (cmd,basic,creature,extra):c.update(images=[],price_eur="1.25",market_checked_at=1)
        db.upsert([cmd,basic,creature,extra])
        d=db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Test Deck","Commander"))
        db.add_many(d,[("cmd","Comandante",1),("land","Mazzo",30),("creature","Mazzo",1)])
        d2=db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Other Deck","Commander"))
        db.add_many(d2,[("cmd","Comandante",1),("land","Mazzo",30)])
        img=Image.new("RGB",(320,448),"#27454d");dr=ImageDraw.Draw(img);dr.rectangle((12,12,308,436),outline="#8fbdb0",width=4);dr.text((32,40),"TEST IMAGE",fill="white");art=root/"test.png";img.save(art)
        api=Mock();api.search.return_value=([creature],None);app=create_app(db,credential("correct horse battery"),api=api)
        preview=app.extensions["studio_preview"]
        preview.load_art=Mock(return_value=[art])
        preview.load=Mock(return_value={"rules":[{"date":"2026-01-01","text":"Test ruling"}],"warnings":[]})
        fixture={"container":{"json_dict":{"card":{"num_decks":100},"cardlists":[{"header":"Creatures","cardviews":[{"name":"Test Creature","label":"90%"},{"name":"Test Suggestion","label":"75%"}]}]}}}
        cards={"test creature":creature,"test suggestion":extra,"test forest":basic,"test commander":cmd}
        server=make_server("127.0.0.1",0,app,threaded=True);threading.Thread(target=server.serve_forever,daemon=True).start()
        url=f"http://127.0.0.1:{server.server_port}"
        try:
            with patch("services.deck_power.Spellbook.analyze",return_value={"status":"ok","combos":parse_combos({"included":[{"id":"test","uses":[{"card":{"name":"Test Creature"},"quantity":1},{"card":{"name":"Test Commander"},"quantity":1}],"description":"First step.\nRepeat.","easyPrerequisites":"Test condition.","produces":[{"feature":{"name":"Test outcome"}}]}]}),"signals":{}}),patch("webapp.server.load_comparison",return_value=(fixture,"test","cache")),patch("webapp.server.resolve_cards",return_value=(cards,None)),patch("services.commander_data.EDHREC.get",return_value={"deck":{"commander":["Test Commander"],"commander_v2":[["Test Commander",1]],"cards":{"Lands":[["Test Forest",99]]}}}),sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or shutil.which("chromium"),headless=True,args=["--no-sandbox"])
                errors=[]
                def login(page):
                    page.on("pageerror",lambda e:errors.append(str(e)))
                    page.goto(url);page.get_by_role("button",name="Accedi",exact=True).click();page.get_by_label("Password",exact=True).fill("correct horse battery");page.get_by_role("button",name="Accedi",exact=True).click();expect(page.get_by_role("heading",name="Mazzi",exact=True)).to_be_visible()
                desktop=browser.new_page(viewport={"width":1440,"height":920})
                guest=browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
                guest.goto(url);expect(guest.get_by_role("button",name="Tavolo di prova",exact=True)).to_be_visible();guest.get_by_role("button",name="Collezione",exact=True).click();expect(guest.get_by_text("Modalità ospite:",exact=False)).to_be_visible();guest.get_by_role("button",name="Tavolo di prova",exact=True).click();expect(guest.get_by_text("Scegli il mazzo da provare")).to_be_visible();guest.close()
                login(desktop)
                expect(desktop.get_by_role("heading",name="Test Deck",exact=True)).to_be_visible()
                desktop.get_by_role("heading",name="Test Deck",exact=True).click()
                expect(desktop.get_by_role("heading",name="Test Deck",exact=True)).to_be_visible()
                expect(desktop.locator(".commander-portrait")).to_have_count(1)
                desktop.get_by_role("button",name="Rinomina",exact=False).click()
                desktop.get_by_label("Nome",exact=True).fill("Renamed Deck")
                desktop.get_by_role("dialog").get_by_role("button",name="Salva",exact=True).click()
                expect(desktop.get_by_role("heading",name="Renamed Deck",exact=True)).to_be_visible()
                desktop.locator(".assessment-chip").first.click()
                expect(desktop.get_by_role("heading",name="Commander Salt",exact=True)).to_be_visible()
                expect(desktop.get_by_role("heading",name="Consistenza iniziale",exact=True)).to_be_visible()
                desktop.locator(".analysis-tabs").get_by_role("button",name="Combo",exact=False).click()
                desktop.get_by_role("button",name="Cerca combo online").click()
                expect(desktop.get_by_text("Test outcome",exact=True).first).to_be_visible()
                expect(desktop.locator(".combo-card studio-art")).to_have_count(2)
                expect(desktop.get_by_role("heading",name="Passaggi",exact=True)).to_be_visible()
                expect(desktop.get_by_text("First step.",exact=True)).to_be_visible()
                desktop.get_by_role("dialog").get_by_role("button",name="Chiudi",exact=True).click()
                desktop.get_by_role("button",name="Rinomina",exact=False).click()
                desktop.get_by_label("Nome",exact=True).fill("Test Deck")
                desktop.get_by_role("dialog").get_by_role("button",name="Salva",exact=True).click()
                expect(desktop.get_by_role("heading",name="Test Deck",exact=True)).to_be_visible()
                desktop.get_by_role("button",name="EDHREC e statistiche",exact=True).click()
                desktop.get_by_role("button",name="EDHREC · suggerimenti",exact=True).click()
                expect(desktop.get_by_text("Test Suggestion",exact=True)).to_be_visible()
                dialog=desktop.locator(".studio-dialog:visible")
                dialog.locator("select").filter(has=desktop.locator("option",has_text="Griglia dettagliata")).select_option("Griglia dettagliata")
                expect(dialog.locator(".art-caption")).to_have_count(1)
                dialog.locator(".art-button").click()
                dialog.get_by_role("button",name="+ Aggiungi al Main",exact=True).click()
                expect(dialog.get_by_text("Nessuna carta da visualizzare.")).to_be_visible()
                dialog.get_by_role("button",name="Chiudi",exact=True).click()
                desktop.get_by_role("button",name="Test mazzo",exact=True).click()
                expect(desktop.get_by_role("button",name="Tieni mano",exact=True)).to_be_visible()
                desktop.get_by_role("button",name="Tieni mano",exact=True).click()
                expect(desktop.get_by_text("Turno 1 · Principale 1",exact=False)).to_be_visible()
                piece=desktop.locator(".hand .piece-art").first
                piece.click(button="right")
                expect(desktop.get_by_role("menuitem",name="Gioca / risolvi")).to_be_visible()
                desktop.get_by_role("menuitem",name="Gioca / risolvi").click()
                expect(desktop.locator(".battle-lane.lands .piece,.battle-lane.creatures .piece")).to_have_count(1)
                desktop.locator(".pile-button").first.click(button="right")
                expect(desktop.get_by_role("menuitem",name="Macina N")).to_be_visible()
                desktop.get_by_role("menuitem",name="Macina N").click()
                expect(desktop.get_by_role("dialog")).to_be_visible()
                desktop.get_by_label("Quantità",exact=True).fill("2")
                desktop.get_by_role("dialog").get_by_role("button",name="Macina",exact=True).click()
                expect(desktop.get_by_role("dialog")).to_have_count(0)
                desktop.screenshot(path=str(root/"desktop.png"))
                desktop.get_by_role("button",name="Editor mazzo",exact=True).click()
                expect(desktop.locator(".editor-split")).to_be_visible()
                desktop.get_by_role("button",name="Compare",exact=True).click()
                compare=desktop.locator(".studio-dialog:visible")
                compare.locator("select").first.select_option(str(d2))
                compare.get_by_role("button",name="Compare",exact=True).click()
                expect(compare.get_by_role("heading",name="B · Other Deck")).to_be_visible()
                compare.get_by_role("button",name="Statistiche A / B").click()
                expect(compare.get_by_text("Riepilogo",exact=True).last).to_be_visible()
                compare.get_by_role("button",name="Chiudi",exact=True).click()
                desktop.get_by_role("button",name="Collezione",exact=True).click()
                expect(desktop.get_by_role("heading",name="Collezione",exact=True)).to_be_visible()
                desktop.get_by_role("button",name="+ Aggiungi carta",exact=True).click()
                search=desktop.locator(".studio-dialog:visible")
                search.get_by_text("Online",exact=True).click()
                search.get_by_placeholder("Sol Ring, t:creature, id:gr…").fill("Test Creature")
                search.get_by_role("button",name="Cerca",exact=True).click()
                expect(search.locator(".art-button")).to_have_count(1)
                search.locator(".art-button").click()
                search.get_by_role("button",name="+ Aggiungi",exact=True).click()
                expect(desktop.locator(".studio-toast")).to_contain_text("Carta aggiunta")
                search.get_by_role("button",name="Chiudi",exact=True).click()
                desktop.get_by_role("button",name="Mazzi tipici",exact=True).click()
                expect(desktop.get_by_role("heading",name="Mazzi tipici",exact=True)).to_be_visible()
                desktop.get_by_text("Online",exact=True).click()
                desktop.get_by_placeholder("Nome del comandante").fill("Test Commander")
                desktop.get_by_role("button",name="Cerca",exact=True).click()
                desktop.locator("studio-cards").get_by_text("Test Commander",exact=True).click()
                desktop.get_by_role("button",name="Imposta comandante",exact=True).click()
                desktop.get_by_role("button",name="Carica mazzo tipico",exact=True).click()
                expect(desktop.get_by_role("button",name="Salva nei miei mazzi",exact=True)).to_be_visible()
                expect(desktop.get_by_role("button",name="Salva nei miei mazzi",exact=True)).to_be_enabled()

                mobile=browser.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True,device_scale_factor=1)
                login(mobile);mobile.get_by_role("heading",name="Test Deck",exact=True).tap();expect(mobile.locator(".editor-split")).to_be_visible()
                mobile.locator(".assessment-chip").filter(has_text="Combo").tap()
                mobile.get_by_role("button",name="Cerca combo online").tap()
                expect(mobile.locator(".combo-card studio-art")).to_have_count(2)
                expect(mobile.get_by_role("heading",name="Prerequisiti",exact=True)).to_be_visible()
                assert mobile.evaluate("document.querySelector('.combo-layout').getBoundingClientRect().right <= innerWidth+1"),"Combo layout exceeds mobile viewport"
                mobile.get_by_role("dialog").get_by_role("button",name="Chiudi",exact=True).tap()
                mobile.get_by_role("button",name="Test mazzo",exact=True).tap()
                expect(mobile.get_by_role("button",name="Tieni mano",exact=True)).to_be_visible()
                mobile.get_by_role("button",name="Tieni mano",exact=True).tap()
                expect(mobile.get_by_text("Turno 1 · Principale 1",exact=False)).to_be_visible()
                card=mobile.locator(".hand .piece-art").first;card.scroll_into_view_if_needed();box=card.bounding_box()
                cdp=mobile.context.new_cdp_session(mobile)
                x=box["x"]+box["width"]/2;y=box["y"]+box["height"]/2
                cdp.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":x,"y":y}]})
                mobile.wait_for_timeout(650)
                cdp.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
                expect(mobile.get_by_role("menuitem",name="Gioca / risolvi")).to_be_visible()
                assert mobile.locator(".context-menu").bounding_box()["width"]>=380
                mobile.get_by_role("menuitem",name="Gioca / risolvi").tap()
                expect(mobile.locator(".battle-lane.lands .piece,.battle-lane.creatures .piece")).to_have_count(1)
                mobile.get_by_role("button",name="Estendi schermo",exact=True).tap();expect(mobile.locator(".studio-main.expanded")).to_be_visible();expect(mobile.locator(".studio-nav")).to_have_count(0)
                assert mobile.evaluate("document.querySelector('.board').getBoundingClientRect().bottom <= innerHeight+2"),"Expanded board exceeds screen"
                mobile.get_by_role("button",name="Esci da esteso",exact=True).tap()
                assert mobile.evaluate("document.documentElement.scrollWidth <= innerWidth+1"),"Layout exceeds mobile viewport"
                mobile.screenshot(path=str(root/"mobile.png"),full_page=True)
                if os.environ.get("STUDIO_TEST_SCREENSHOTS"):
                    dst=Path(os.environ["STUDIO_TEST_SCREENSHOTS"]);dst.mkdir(exist_ok=True,parents=True)
                    for name in ("desktop.png","mobile.png"):shutil.copy(root/name,dst/name)
                assert not errors,errors
                browser.close()
        finally:server.shutdown();server.server_close();preview.shutdown()
    print("Angular/Flask E2E: desktop/mobile deck analysis and combos, EDHREC, Compare, Collection, Average Deck, playtest, right click, mobile real long tap OK")
if __name__=="__main__":main()
