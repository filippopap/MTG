"""Owner-compatible account scopes. Anonymous preferences are ephemeral."""
import hashlib,json,re
from core.collection_data import CollectionStore

def username(value):
    value=value.strip().lower()
    if not re.fullmatch(r"[a-z0-9_.-]{3,32}",value):
        raise ValueError("Nome utente: 3–32 caratteri (lettere, numeri, _, . e -).")
    return value

class Preferences:
    def __init__(self,db,scope,memory):
        self.db=db;self.scope=scope;self.memory=memory
    def rows(self,sql,args):
        if self.scope=="common":
            return [{"value":self.memory[args[0]]}] if args[0] in self.memory else []
        return self.db.rows(sql,(self.key(args[0]),*args[1:]))
    def key(self,key):return key if self.scope=="owner" else self.scope+":"+key
    def write(self,sql,args):
        if self.scope=="common":self.memory[args[0]]=args[1];return
        return self.db.write(sql,(self.key(args[0]),*args[1:]))

class AccountCollection:
    def __init__(self,db,scope):self.db=db;self.scope=scope
    def counts(self):
        return {r["card_id"]:r["n"] for r in self.db.rows("SELECT card_id,SUM(qty) n FROM web_collection WHERE owner=? GROUP BY card_id",(self.scope,))}
    def stats(self):
        r=self.db.rows("SELECT COUNT(DISTINCT card_id) n,COALESCE(SUM(qty),0) q,COUNT(*) lots FROM web_collection WHERE owner=?",(self.scope,))[0]
        return r["n"],r["q"],r["lots"]
    def lots(self,cid):
        return [(r["lot_id"],json.loads(r["details"]),r["qty"]) for r in self.db.rows("SELECT * FROM web_collection WHERE owner=? AND card_id=?",(self.scope,cid))]
    def add(self,rows,replace=False):
        with self.db.connect() as c:
            if replace:c.execute("DELETE FROM web_collection WHERE owner=?",(self.scope,))
            for card,m in rows:
                identity=[card["id"]]+[str(m.get(k,"")).casefold() for k in ("printing_id","set","collector","foil","language","condition","binder","purchase_price","currency")]
                identity.extend(f"{k}:{str(m[k]).casefold()}" for k in ("misprint","altered") if str(m.get(k,"")).casefold() in ("true","yes","1"))
                ident=hashlib.sha256(json.dumps(identity,ensure_ascii=False).encode()).hexdigest()
                c.execute("INSERT INTO web_collection VALUES(?,?,?,?,?) ON CONFLICT(owner,lot_id) DO UPDATE SET qty=qty+excluded.qty",(self.scope,ident,card["id"],m["quantity"],json.dumps({k:v for k,v in m.items() if k not in ("quantity","line")})))
    def change_lot(self,lid,qty):
        if qty:self.db.write("UPDATE web_collection SET qty=? WHERE owner=? AND lot_id=?",(qty,self.scope,lid))
        else:self.db.write("DELETE FROM web_collection WHERE owner=? AND lot_id=?",(self.scope,lid))
