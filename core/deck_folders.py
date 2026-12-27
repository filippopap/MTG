"""Account-scoped dashboard folders. Removing a folder never deletes decks."""
import sqlite3

class DeckFolders:
    def __init__(self,db):
        self.db=db
        with db.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS deck_folders(id INTEGER PRIMARY KEY, name TEXT NOT NULL, scope TEXT NOT NULL, editor_key TEXT);
            CREATE TABLE IF NOT EXISTS deck_folder_map(deck_id INTEGER PRIMARY KEY REFERENCES decks(id) ON DELETE CASCADE,
                folder_id INTEGER NOT NULL REFERENCES deck_folders(id) ON DELETE CASCADE);
            CREATE INDEX IF NOT EXISTS deck_folder_scope ON deck_folders(scope);
            """)
    def list(self,scope,editor_key=None):
        return [{"id":r["id"],"name":r["name"],"community":r["scope"]=="common","editable":r["scope"]==scope and (scope!="common" or r["editor_key"]==editor_key)} for r in self.db.rows("SELECT * FROM deck_folders WHERE scope IN (?,'common') ORDER BY name COLLATE NOCASE,id",(scope,))]
    def create(self,name,scope,editor_key=None):
        name=self.valid_name(name)
        return self.db.write("INSERT INTO deck_folders(name,scope,editor_key) VALUES(?,?,?)",(name,scope,editor_key if scope=="common" else None))
    @staticmethod
    def valid_name(name):
        name=name.strip()
        if not name or len(name)>100:raise ValueError("Nome cartella: da 1 a 100 caratteri.")
        return name
    def check(self,con,fid,scope,key):
        row=con.execute("SELECT scope,editor_key FROM deck_folders WHERE id=?",(fid,)).fetchone()
        if not row or row["scope"]!=scope or (scope=="common" and row["editor_key"]!=key):raise ValueError("Cartella non modificabile o non disponibile.")
    def rename(self,fid,name,scope,key=None):
        with self.db.connect() as c:
            c.execute("BEGIN IMMEDIATE");self.check(c,fid,scope,key)
            c.execute("UPDATE deck_folders SET name=? WHERE id=?",(self.valid_name(name),fid))
    def delete(self,fid,scope,key=None):
        with self.db.connect() as c:
            c.execute("BEGIN IMMEDIATE");self.check(c,fid,scope,key);c.execute("DELETE FROM deck_folders WHERE id=?",(fid,))
    def move(self,did,fid,scope,key=None):
        with self.db.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT COALESCE(w.scope,'owner') scope,w.editor_key FROM decks d LEFT JOIN web_deck_owner w ON w.deck_id=d.id WHERE d.id=?",(did,)).fetchone()
            if not row or row["scope"]!=scope or (scope=="common" and row["editor_key"]!=key):raise ValueError("Mazzo non modificabile.")
            if fid is None:c.execute("DELETE FROM deck_folder_map WHERE deck_id=?",(did,))
            else:
                self.check(c,fid,scope,key)
                c.execute("INSERT INTO deck_folder_map VALUES(?,?) ON CONFLICT(deck_id) DO UPDATE SET folder_id=excluded.folder_id",(did,fid))
    def mapping(self):
        return {r["deck_id"]:r["folder_id"] for r in self.db.rows("SELECT * FROM deck_folder_map")}
