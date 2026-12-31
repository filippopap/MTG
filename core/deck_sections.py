"""Persistent auxiliary planning sections, scoped to a deck."""
import re
from core.catalog import ZONES, ZONE_LABELS

def sections(db, did):
    custom = [r["name"] for r in db.rows("SELECT name FROM deck_sections WHERE deck_id=? ORDER BY id", (did,))]
    # Retain previously imported auxiliary zones even if not explicitly registered.
    extra = [r["zone"] for r in db.rows("SELECT DISTINCT zone FROM entries WHERE deck_id=? ORDER BY zone", (did,)) if r["zone"] and r["zone"] not in ZONES and r["zone"] not in custom]
    return [*ZONES, *custom, *extra]

def section_name(name, existing):
    name = name.strip()
    reserved = {x.casefold() for x in (*ZONES, *ZONE_LABELS.values(), "deck", "mainboard", "commanders", "considering", "side", "maybe")}
    if not re.fullmatch(r"[\w][\w .&+()'-]{0,39}", name) or name.casefold() in reserved:
        raise ValueError("Nome sezione non valido o riservato (1–40 caratteri).")
    if name.casefold() in {x.casefold() for x in existing}:
        raise ValueError("Sezione già presente.")
    if len(existing) >= len(ZONES) + 30:
        raise ValueError("Massimo 30 sezioni personalizzate.")
    return name

def rules_zone(zone):
    return zone if zone in ZONES else "Maybeboard"
