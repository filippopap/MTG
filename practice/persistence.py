"""Versioned JSON snapshots of the server-side hot-seat match.

The full snapshot is stored only in SQLite. Public responses are projected by
game_state, never by returning this document (which includes private zones).
"""
from dataclasses import asdict
from datetime import datetime, timezone
import json
import random
import secrets
from contextlib import closing

from practice.match import PracticeMatch, MAX_GHOSTS
from practice.rehearsal import Rehearsal, Piece, ZONES, FIELD, LIBRARY

SCHEMA=1
MAX_SAVES=30
MAX_SNAPSHOT_BYTES=32*1024*1024
SEAT_FIELDS=("fmt","uid_base","owner_index","uid","turn","phase","mulligans",
             "bottom_due","player_life","ghost_life","ghost_damage","log",
             "land_plays","last_roll","mana","deck_name","deck_format",
             "loyalty_missing")
INT_MAPS=("commander_damage","token_requests","token_choices")

def snapshot_match(match):
    seats=[]
    for seat in match.players:
        fields={k:getattr(seat,k) for k in SEAT_FIELDS}
        fields.update({k:getattr(seat,k) for k in INT_MAPS})
        fields["rng"]=seat.rng.getstate()
        fields["zones"]={zone:[asdict(piece) for piece in seat.zones[zone]] for zone in ZONES}
        seats.append(fields)
    return {"schema":SCHEMA,"specs":match.specs,"generation":match.generation,
            "active_index":match.active_index,"configured":match.configured,
            "opening":match.opening,"first_turns":sorted(match.first_turns),
            "first_draw":match.first_draw,"damage":[[*k,v] for k,v in match.damage.items()],
            "damage_names":match.damage_names,"players":seats,
            "sources":getattr(match,"sources",[])}

def restore_match(data):
    """Allocate without calling reset/dealing a new hand or querying Scryfall."""
    if not isinstance(data,dict) or data.get("schema")!=SCHEMA:
        raise ValueError("Formato del salvataggio non supportato.")
    try:
        specs=data["specs"];seats=data["players"];active=data["active_index"]
        if not 1<=len(seats)==len(specs)<=1+MAX_GHOSTS or not 0<=active<len(seats):
            raise ValueError("Numero di giocatori non valido.")
        match=PracticeMatch.__new__(PracticeMatch)
        match.specs=[(n,f,[tuple(entry) for entry in entries]) for n,f,entries in specs]
        match.generation=data["generation"]
        match.active_index=active;match.configured=data["configured"];match.opening=data["opening"]
        match.first_turns=set(data["first_turns"]);match.first_draw={int(k):v for k,v in data["first_draw"].items()}
        match.damage={(s,t,uid):v for s,t,uid,v in data["damage"]}
        match.damage_names={int(k):v for k,v in data["damage_names"].items()}
        match.sources=data.get("sources",[])
        match.players=[];seen=set()
        for index,raw in enumerate(seats):
            seat=Rehearsal.__new__(Rehearsal)
            seat.entries=list(match.specs[index][2])
            for k in SEAT_FIELDS:setattr(seat,k,raw[k])
            if seat.owner_index!=index or set(raw["zones"])!=set(ZONES):raise ValueError("Zone non valide.")
            for k in INT_MAPS:setattr(seat,k,{int(uid):v for uid,v in raw[k].items()})
            version,internal,gauss=raw["rng"]
            seat.rng=random.Random();seat.rng.setstate((version,tuple(internal),gauss))
            seat.zones={}
            for zone in ZONES:
                pieces=[]
                for card in raw["zones"][zone]:
                    p=Piece(**card)
                    if p.uid in seen or not isinstance(p.card,dict) or not 0<=p.owner_index<len(seats):raise ValueError("Carta non valida.")
                    seen.add(p.uid);pieces.append(p)
                seat.zones[zone]=pieces
            match.players.append(seat)
        match.reconcile_attachments()
        return match
    except (KeyError,TypeError,ValueError,IndexError,AttributeError,OverflowError) as exc:
        raise ValueError("Salvataggio danneggiato o incompatibile.") from exc

def utc_now():return datetime.now(timezone.utc).isoformat(timespec="microseconds")

class SaveStore:
    def __init__(self,db):self.db=db
    def list(self,owner):
        return [self.info(r) for r in self.db.rows(
            "SELECT id,name,created,updated,summary FROM practice_saves WHERE owner=? ORDER BY updated DESC,id DESC",(owner,))]
    @staticmethod
    def info(row):
        return {k:row[k] for k in ("id","name","created","updated")}|json.loads(row["summary"])
    def save(self,owner,name,match,view,options,sid=None):
        name=name.strip()
        if not name or len(name)>100:raise ValueError("Indica un nome da 1 a 100 caratteri.")
        data=json.dumps({"match":snapshot_match(match),"view":view,"options":options},ensure_ascii=False,separators=(",",":"),allow_nan=False)
        if len(data.encode("utf-8"))>MAX_SNAPSHOT_BYTES:raise ValueError("Partita troppo grande per il salvataggio.")
        summary=json.dumps({"deck_names":[p.deck_name for p in match.players],"turn":match.turn,"phase":match.phase,
                            "active_label":match.active_label,"players":len(match.players),"opening":match.opening},ensure_ascii=False)
        now=utc_now()
        with closing(self.db.connect()) as con,con:
            con.execute("BEGIN IMMEDIATE")
            if sid is None:
                if con.execute("SELECT COUNT(*) FROM practice_saves WHERE owner=?",(owner,)).fetchone()[0]>=MAX_SAVES:
                    raise ValueError(f"Limite di {MAX_SAVES} salvataggi. Elimina uno slot prima di crearne un altro.")
                sid=secrets.token_urlsafe(18)
                con.execute("INSERT INTO practice_saves(id,owner,name,created,updated,summary,snapshot) VALUES(?,?,?,?,?,?,?)",(sid,owner,name,now,now,summary,data))
            elif not con.execute("UPDATE practice_saves SET name=?,updated=?,summary=?,snapshot=? WHERE owner=? AND id=?",(name,now,summary,data,owner,sid)).rowcount:
                return None
            return self.info(con.execute("SELECT id,name,created,updated,summary FROM practice_saves WHERE owner=? AND id=?",(owner,sid)).fetchone())
    def load(self,owner,sid):
        rows=self.db.rows("SELECT id,name,created,updated,summary,snapshot FROM practice_saves WHERE owner=? AND id=?",(owner,sid))
        if not rows:return None
        row=rows[0]
        try:
            raw=json.loads(row["snapshot"])
            return self.info(row),restore_match(raw["match"]),raw.get("view",{}),raw.get("options",{})
        except (ValueError,TypeError,KeyError) as exc:raise ValueError("Salvataggio danneggiato o incompatibile.") from exc
    def delete(self,owner,sid):
        with closing(self.db.connect()) as con,con:
            return bool(con.execute("DELETE FROM practice_saves WHERE owner=? AND id=?",(owner,sid)).rowcount)
