"""Saved automation preferences for the manual rehearsal board."""
import json
import sqlite3

DEFAULT_AUTOMATION={"draw_first":True,"auto_draw":True,"free_mulligan":False}
META_KEY="practice_automation"

def normalize_automation(value):
    if not isinstance(value,dict):value={}
    return {k:value.get(k,default) if type(value.get(k,default)) is bool else default
            for k,default in DEFAULT_AUTOMATION.items()}

def load_automation(db):
    try:
        row=db.rows("SELECT value FROM meta WHERE key=?",(META_KEY,))
        return normalize_automation(json.loads(row[0]["value"])) if row else dict(DEFAULT_AUTOMATION)
    except (ValueError,TypeError,sqlite3.Error):
        return dict(DEFAULT_AUTOMATION)

def save_automation(db,settings):
    value=normalize_automation(settings)
    db.write("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",(META_KEY,json.dumps(value)))
    return value

# Visibility is independent from automation, but both clients use the same
# SQLite settings and the same migration defaults.
DEFAULT_DISPLAY={"show_mana":False,"show_actions":False,"show_card_names":True,"ctrl_persistent":False}
DISPLAY_META_KEY="practice_display"

def normalize_display(value):
    if not isinstance(value,dict):value={}
    return {k:value.get(k,default) if type(value.get(k,default)) is bool else default
            for k,default in DEFAULT_DISPLAY.items()}

def load_display(db):
    try:
        row=db.rows("SELECT value FROM meta WHERE key=?",(DISPLAY_META_KEY,))
        return normalize_display(json.loads(row[0]["value"])) if row else dict(DEFAULT_DISPLAY)
    except (ValueError,TypeError,sqlite3.Error):
        return dict(DEFAULT_DISPLAY)

def load_options(db):
    return {**load_automation(db),**load_display(db)}

def save_options(db,settings):
    """Update just the requested settings; older clients do not reset visibility."""
    current=load_options(db)
    if isinstance(settings,dict):
        current.update({k:v for k,v in settings.items() if k in current and type(v) is bool})
    db.write("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",(META_KEY,json.dumps(normalize_automation(current))))
    db.write("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",(DISPLAY_META_KEY,json.dumps(normalize_display(current))))
    return current

FIELD_WIDTH_KEY="practice_battlefield_width"
def load_field_width(db):
    try:
        rows=db.rows("SELECT value FROM meta WHERE key=?",(FIELD_WIDTH_KEY,))
        value=int(rows[0]["value"]) if rows else 0
        return value if value==0 or 40<=value<=340 else 0
    except (ValueError,TypeError,sqlite3.Error):return 0

def save_field_width(db,value):
    if type(value) is not int or (value!=0 and not 40<=value<=340):raise ValueError("Larghezza da 40 a 340 pixel, oppure 0 per Auto.")
    db.write("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)",(FIELD_WIDTH_KEY,str(value)))
    return value
