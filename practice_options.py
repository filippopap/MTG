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
