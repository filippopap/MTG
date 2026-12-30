"""Independent local, enriched and owner-declared Commander brackets."""
from services.deck_power import evaluate,BRACKETS
from services.power_scores import fingerprint

def details(db,did,entries,fmt,remote=None):
    if fmt!="Commander":return None
    local=evaluate(entries,fmt)
    suggested=evaluate(entries,fmt,remote) if remote and remote.get("status")=="ok" else None
    rows=db.rows("SELECT * FROM deck_bracket_declarations WHERE deck_id=?",(did,))
    row=dict(rows[0]) if rows else {}
    value=row.get("value")
    return {"estimated":local["bracket"],"estimated_name":local["bracket_name"],"estimated_reasons":local["reasons"],
            "suggested":suggested["bracket"] if suggested else None,"suggested_name":suggested["bracket_name"] if suggested else None,
            "suggested_reasons":suggested["reasons"] if suggested else [],
            "suggested_partial":bool(suggested and (remote.get("bracket_note") or not remote.get("signals"))),
            "suggested_stale":bool(suggested and remote.get("cache_stale")),
            "suggested_at":remote.get("cached_at") if suggested else None,
            "declared":value,"declared_name":BRACKETS.get(value),"declared_at":row.get("updated"),"declared_actor":row.get("actor"),
            "declared_stale":bool(row and row["fingerprint"]!=fingerprint(entries))}

def save(con,did,value,entries,actor):
    if value is None:
        return bool(con.execute("DELETE FROM deck_bracket_declarations WHERE deck_id=?",(did,)).rowcount)
    fp=fingerprint(entries)
    old=con.execute("SELECT value,fingerprint FROM deck_bracket_declarations WHERE deck_id=?",(did,)).fetchone()
    if old and old[0]==value and old[1]==fp:return False
    con.execute("""INSERT INTO deck_bracket_declarations(deck_id,value,fingerprint,actor) VALUES(?,?,?,?)
        ON CONFLICT(deck_id) DO UPDATE SET value=excluded.value,fingerprint=excluded.fingerprint,actor=excluded.actor,
        updated=strftime('%Y-%m-%dT%H:%M:%fZ','now')""",(did,value,fp,actor))
    return True
