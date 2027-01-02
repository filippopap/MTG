"""Focused Chromium regression for combo suggestions and identity UI; synthetic cards and no upstream calls."""
import os,sys,shutil,tempfile,threading,json,time
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from werkzeug.serving import make_server
from PIL import Image
from core.catalog import DB
from services.deck_power import Spellbook
from tests.test_collection import legal
from webapp.server import create_app,credential

def main():
    from playwright.sync_api import sync_playwright,expect
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);db=DB(root/"test.sqlite3")
        cmd=legal("cmd","Test Commander","Legendary Creature — Elf","G")
        basic=legal("land","Test Forest","Basic Land — Forest","G")
        missing=legal("missing","Missing Piece","Artifact","");other=legal("other","Other Missing Piece","Artifact","")
        db.upsert([cmd,basic,missing,other]);did=db.write("INSERT INTO decks(name,format) VALUES(?,?)",("Test Deck","Commander"))
        db.add_many(did,[("cmd","Comandante",1),("land","Mazzo",99)])
        sb=Spellbook(root/"spellbook_cache");sb.path.mkdir()
        variant={"id":"near","uses":[{"name":"Test Commander","quantity":1},{"name":"Missing Piece","quantity":1}],"results":["Win the game"],"description":"First step.\nRepeat.","prerequisites":"Test condition."}
        four={**variant,"id":"four","uses":[{"name":"Test Commander","quantity":1},{"name":"Test Forest","quantity":2},{"name":"Other Missing Piece","quantity":1}]}
        two_missing={**variant,"id":"two-missing","uses":[{"name":"Test Commander","quantity":1},{"name":"Missing Piece","quantity":1},{"name":"Other Missing Piece","quantity":1}]}
        remote={"status":"ok","combos":[],"near_combos":[variant,four,two_missing],"signals":{}}
        (sb.path/(sb.key(db.deck_entries(did))+".json")).write_text(json.dumps({"at":time.time(),"data":remote}))
        fake={"id":"print","oracle_id":"missing","name":"Missing Piece","type_line":"Artifact","color_identity":[],"legalities":{"commander":"legal"},"prices":{"eur":"2.00"}}
        api=Mock();api.request.return_value={"data":[fake]}
        app=create_app(db,credential("correct horse battery"),auto_bracket=False,api=api)
        art=root/"image.png";Image.new("RGB",(240,336),"#476578").save(art)
        preview=app.extensions["studio_preview"];preview.load_art=Mock(return_value=[art]);preview.load=Mock(return_value={"rules":[],"warnings":[]})
        server=make_server("127.0.0.1",0,app,threaded=True);threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or shutil.which("chromium"),headless=True,args=["--no-sandbox"])
                for width,height in [(1440,920),(390,844)]:
                    page=browser.new_page(viewport={"width":width,"height":height},is_mobile=width<500,has_touch=width<500)
                    errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                    page.goto(f"http://127.0.0.1:{server.server_port}")
                    page.get_by_role("button",name="Accedi",exact=True).click();page.get_by_label("Nome utente",exact=True).fill("admin");page.get_by_label("Password",exact=True).fill("correct horse battery");page.get_by_role("button",name="Accedi",exact=True).click()
                    assert page.request.post(f"http://127.0.0.1:{server.server_port}/api/collection",headers={"X-MTG-Request":"1"},data={"card_id":"missing","quantity":1}).ok
                    page.get_by_role("button",name="Mazzi tipici",exact=True).click()
                    page.locator(".identity-trigger").click()
                    expect(page.locator(".identity-option")).to_have_count(33)
                    expect(page.locator(".identity-option").filter(has_text="Rakdos").locator(".mana-pip")).to_have_count(2)
                    page.locator(".identity-option").filter(has_text="Rakdos").click()
                    expect(page.locator(".identity-trigger")).to_contain_text("Rakdos")
                    expect(page.locator(".identity-trigger .mana-pip")).to_have_count(2)
                    page.locator(".identity-trigger").click();box=page.locator(".identity-options").bounding_box()
                    assert box["x"]>=0 and box["x"]+box["width"]<=width+1,box
                    page.locator(".identity-trigger").press("Escape")
                    page.get_by_role("button",name="I Miei Mazzi",exact=True).click()
                    page.get_by_role("heading",name="Test Deck",exact=True).click()
                    expect(page.locator(".power-assessment-group .assessment-chip")).to_have_count(4)
                    page.locator(".power-assessment-group .assessment-chip").first.click()
                    page.locator(".score-compact").first.get_by_role("button",name="Dettagli").click()
                    expect(page.locator('.score-expanded a[href*="commandersalt"]')).to_have_count(0)
                    page.locator(".analysis-tabs").get_by_role("button",name="Suggerisci combo").click()
                    expect(page.locator(".combo-panel")).to_have_count(3)
                    expect(page.locator(".combo-missing-stat").first).to_contain_text("25%")
                    expect(page.locator(".combo-missing-stat").nth(1)).to_contain_text("50%")
                    expect(page.locator(".combo-missing-stat").last).to_contain_text("66")
                    expect(page.locator(".combo-panel").first.locator(".combo-ownership")).to_contain_text("Non in collezione")
                    missing_filter=page.get_by_role("combobox",name="Carte mancanti")
                    missing_filter.select_option(label="2")
                    expect(page.locator(".combo-panel")).to_have_count(1)
                    expect(page.locator(".combo-missing-stat")).to_contain_text("2/3")
                    only=page.get_by_role("checkbox",name="Solo combo completabili con la mia collezione")
                    only.check()
                    expect(page.locator(".combo-panel")).to_have_count(0)
                    missing_filter.select_option(label="1")
                    expect(page.locator(".combo-panel")).to_have_count(1)
                    expect(page.locator(".combo-ownership")).to_contain_text("✓ In collezione")
                    only.uncheck()
                    missing_filter.select_option(label="Tutte")
                    size=page.get_by_role("combobox",name="Carte coinvolte")
                    size.select_option(label="4 carte")
                    expect(page.locator(".combo-panel")).to_have_count(1)
                    expect(page.locator(".combo-missing-stat")).to_contain_text("25%")
                    size.select_option(label="2 carte")
                    expect(page.locator(".combo-panel")).to_have_count(1)
                    expect(page.locator(".combo-ownership")).to_contain_text("✓ In collezione")
                    expect(page.locator(".combo-card.is-present")).to_have_count(1)
                    expect(page.locator(".combo-card.is-missing")).to_have_count(1)
                    expect(page.locator(".combo-card.is-present img")).to_be_visible()
                    expect(page.locator(".combo-card.is-missing img")).to_be_visible()
                    expect(page.get_by_text("First step.",exact=True)).to_be_visible()
                    expect(page.get_by_text("Test condition.",exact=True)).to_be_visible()
                    assert not errors,errors
                    page.close()
                browser.close()
        finally:server.shutdown();preview.shutdown()
    print("Combo artwork, coloured status, grouped score summary, named mana picker: desktop and mobile OK")
if __name__=="__main__":main()
