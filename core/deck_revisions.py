"""Transactional web edit history and undo/redo for deck entries.
Only the latest contiguous operation of the same actor can be reversed.
A desktop/out-of-band change invalidates snapshots instead of overwriting it.
"""
import json

LIMIT=50

def init(db):
    with db.connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS deck_revisions(id INTEGER PRIMARY KEY AUTOINCREMENT,deck_id INTEGER NOT NULL REFERENCES decks(id) ON DELETE CASCADE,actor TEXT NOT NULL,action TEXT NOT NULL,before_state TEXT NOT NULL,after_state TEXT NOT NULL,undone INTEGER NOT NULL DEFAULT 0);
        CREATE INDEX IF NOT EXISTS deck_revisions_deck ON deck_revisions(deck_id,id);
        CREATE TABLE IF NOT EXISTS deck_card_changes(id INTEGER PRIMARY KEY AUTOINCREMENT,deck_id INTEGER NOT NULL REFERENCES decks(id) ON DELETE CASCADE,actor TEXT NOT NULL,action TEXT NOT NULL,card_id TEXT NOT NULL,card_name TEXT NOT NULL,zone TEXT NOT NULL,old_qty INTEGER NOT NULL,new_qty INTEGER NOT NULL,created TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')));
        CREATE INDEX IF NOT EXISTS deck_card_changes_deck ON deck_card_changes(deck_id,id DESC);
        """)

def snapshot(c,did):
    d=c.execute("SELECT format FROM decks WHERE id=?",(did,)).fetchone()
    if not d:raise ValueError("Mazzo non trovato.")
    return {"format":d["format"],"entries":[list(r) for r in c.execute("SELECT card_id,zone,qty FROM entries WHERE deck_id=? ORDER BY card_id,zone",(did,))]}

def encode(s):return json.dumps(s,sort_keys=True,separators=(",",":"))

def changes(c,did,actor,action,before,after):
    a={(i,z):q for i,z,q in before["entries"]};b={(i,z):q for i,z,q in after["entries"]}
    for i,z in sorted(a.keys()|b.keys()):
        old,new=a.get((i,z),0),b.get((i,z),0)
        if old==new:continue
        row=c.execute("SELECT name FROM cards WHERE id=?",(i,)).fetchone()
        c.execute("INSERT INTO deck_card_changes(deck_id,actor,action,card_id,card_name,zone,old_qty,new_qty) VALUES(?,?,?,?,?,?,?,?)",(did,actor,action,i,row["name"] if row else i,z,old,new))

def adjacent(c,did,redo=False):
    return c.execute("SELECT * FROM deck_revisions WHERE deck_id=? AND undone=? ORDER BY id "+("ASC" if redo else "DESC")+" LIMIT 1",(did,int(redo))).fetchone()

def save(c,did,actor,action,before):
    after=snapshot(c,did)
    if before==after:return False
    last=adjacent(c,did);redo=adjacent(c,did,True)
    if (last and last["after_state"]!=encode(before)) or (not last and redo and redo["before_state"]!=encode(before)):
        c.execute("DELETE FROM deck_revisions WHERE deck_id=?",(did,))
    c.execute("DELETE FROM deck_revisions WHERE deck_id=? AND undone=1",(did,))
    c.execute("INSERT INTO deck_revisions(deck_id,actor,action,before_state,after_state) VALUES(?,?,?,?,?)",(did,actor,action,encode(before),encode(after)))
    c.execute("DELETE FROM deck_revisions WHERE deck_id=? AND id NOT IN (SELECT id FROM deck_revisions WHERE deck_id=? ORDER BY id DESC LIMIT ?)",(did,did,LIMIT))
    changes(c,did,actor,action,before,after)
    return True

def capabilities(c,did,actor):
    state=encode(snapshot(c,did))
    def available(redo):
        r=adjacent(c,did,redo)
        return bool(r and r["actor"]==actor and r["before_state" if redo else "after_state"]==state)
    return {"undo":available(False),"redo":available(True)}

def apply(c,did,actor,redo=False):
    r=adjacent(c,did,redo);before=snapshot(c,did)
    if not r or r["actor"]!=actor or encode(before)!=r["before_state" if redo else "after_state"]:
        raise ValueError("Non puoi annullare/ripetere: lista cambiata o ultima modifica di un altro utente. Aggiorna il mazzo.")
    after=json.loads(r["after_state" if redo else "before_state"])
    c.execute("DELETE FROM entries WHERE deck_id=?",(did,))
    c.executemany("INSERT INTO entries(deck_id,card_id,zone,qty) VALUES(?,?,?,?)",[(did,i,z,q) for i,z,q in after["entries"]])
    c.execute("UPDATE deck_revisions SET undone=? WHERE id=?",(0 if redo else 1,r["id"]))
    c.execute("UPDATE decks SET updated=CURRENT_TIMESTAMP WHERE id=?",(did,))
    action="Redo" if redo else "Undo"
    changes(c,did,actor,action,before,after)
    return action+" · "+r["action"]
