"""Non-rules-engine deck rehearsal: isolated, manual board and passive Ghost."""
from dataclasses import dataclass, field
import random
from practice.metadata import printed_loyalty
from practice.grid import valid_cell,free_cell,identity,position

LIBRARY, HAND, FIELD, GRAVE, EXILE, COMMAND = "Biblioteca","Mano","Campo","Cimitero","Esilio","Comando"
ZONES=(LIBRARY,HAND,FIELD,GRAVE,EXILE,COMMAND)
CREATURE_LANE, SUPPORT_LANE, LAND_LANE = "Creature", "Permanenti non creatura", "Terre"
FIELD_LANES=(CREATURE_LANE,SUPPORT_LANE,LAND_LANE)

def default_field_lane(card):
    kind=card.get("type","").split(" // ")[0].split(" — ")[0]
    if "Land" in kind:return LAND_LANE
    if "Creature" in kind:return CREATURE_LANE
    return SUPPORT_LANE
PHASES=("Mantenimento","Pescata","Principale 1","Combattimento","Principale 2","Finale")

@dataclass
class Piece:
    uid:int
    card:dict
    commander:bool=False
    token:bool=False
    tapped:bool=False
    counters:dict=field(default_factory=dict)
    casts:int=0
    attack:bool=False
    damage:int=0
    field_lane:str|None=None
    grid_x:int|None=None
    grid_y:int|None=None
    grid_group:int|None=None
    grid_stack:int|None=None
    attached_to:int|None=None
    owner_index:int|None=None
    @property
    def name(self):return self.card["name"]

class Rehearsal:
    def __init__(self,entries,fmt="Commander",rng=None,uid_base=0,owner_index=None):
        self.entries=list(entries);self.fmt=fmt;self.rng=rng or random.Random();self.uid_base=uid_base;self.owner_index=owner_index;self.reset()
    def reset(self):
        self.zones={z:[] for z in ZONES}
        self.uid=self.uid_base;self.turn=0;self.phase="Mano iniziale";self.mulligans=0;self.bottom_due=0
        self.player_life=self.ghost_life=40 if self.fmt=="Commander" else 25 if self.fmt=="Brawl" else 20
        self.ghost_damage=0;self.commander_damage={};self.log=[];self.land_plays=0;self.last_roll=""
        self.mana={c:0 for c in "WUBRGC"}
        for card,z,qty in self.entries:
            if z not in ("Mazzo","Comandante"):continue
            for _ in range(qty):
                self.uid+=1;p=Piece(self.uid,card,commander=z=="Comandante",owner_index=self.owner_index)
                self.zones[COMMAND if p.commander else LIBRARY].append(p)
        self.rng.shuffle(self.zones[LIBRARY]);self._draw(7)
        self.note("Mano iniziale: "+str(len(self.zones[HAND]))+" carte. Scegli se tenere o fare mulligan.")
    def note(self,msg):self.log.append(f"T{self.turn} · {msg}")
    def locate(self,uid):
        for z,items in self.zones.items():
            for p in items:
                if p.uid==uid:return z,p
        raise ValueError("Carta non disponibile.")
    def _draw(self,n):
        n=min(n,len(self.zones[LIBRARY]));cards=[self.zones[LIBRARY].pop(0) for _ in range(n)]
        self.zones[HAND].extend(cards);return cards
    def require_started(self):
        if not self.turn:raise ValueError("Prima tieni la mano iniziale.")
    def draw(self,n=1):
        self.require_started()
        c=self._draw(n);self.note(f"Pesca {len(c)} carta/e"+(" — biblioteca esaurita" if len(c)<n else ""));return c
    def mulligan(self,free_first=False):
        if self.turn:raise ValueError("Il mulligan è disponibile solo prima del primo turno.")
        self.zones[LIBRARY].extend(self.zones[HAND]);self.zones[HAND]=[];self.rng.shuffle(self.zones[LIBRARY])
        self._draw(7);self.mulligans+=1
        self.bottom_due=min(len(self.zones[HAND]),max(0,self.mulligans-int(free_first)))
        self.note(f"Mulligan {self.mulligans}: scegli {self.bottom_due} carte da mettere in fondo quando tieni la mano.")
    def keep(self,selected=(),draw_first=True,defer_draw=False):
        if self.turn:raise ValueError("La partita è già iniziata.")
        if len(set(selected))!=self.bottom_due:raise ValueError(f"Seleziona esattamente {self.bottom_due} carte della mano da mettere in fondo.")
        for uid in selected:
            if self.locate(uid)[0]!=HAND:raise ValueError("Seleziona le carte della mano.")
        for uid in selected:
            p=self.locate(uid)[1];self.zones[HAND].remove(p);self.zones[LIBRARY].append(p)
        self.bottom_due=0;self.turn=1;self.phase="Principale 1";self.note("Mano tenuta. Turno 1 — STAP e mantenimento.")
        if draw_first:self.draw()
        elif defer_draw:self.note("Prima pescata rinviata al primo turno effettivo.")
        else:self.note("Prima pescata saltata (automazione disattivata).")
    def next_turn(self,auto_draw=True):
        self.require_started()
        self.turn+=1;self.land_plays=0;self.phase="Principale 1"
        self.mana={c:0 for c in "WUBRGC"}
        for p in self.zones[FIELD]:p.tapped=False;p.attack=False;p.damage=0
        self.note("Nuovo turno — tutti i permanenti STAPpati; danni segnati rimossi; mantenimento.")
        if auto_draw:self.draw()
        else:self.note("Pescata automatica disattivata.")
    def next_phase(self):
        self.require_started()
        if self.phase not in PHASES:self.phase=PHASES[0]
        elif self.phase==PHASES[-1]:raise ValueError("Usa Prossimo turno per iniziare il turno successivo.")
        else:self.phase=PHASES[PHASES.index(self.phase)+1]
        self.mana={c:0 for c in "WUBRGC"};self.note(self.phase)
    def move(self,uid,target,bottom=False,cast=False,field_lane=None,grid=None,auto_stack=False):
        self.require_started();z,p=self.locate(uid)
        if target not in ZONES:raise ValueError("Zona non valida.")
        if target==COMMAND and not p.commander:raise ValueError("Solo un comandante può tornare in zona di comando.")
        if field_lane is not None and (target!=FIELD or field_lane not in FIELD_LANES):raise ValueError("Corsia non valida.")
        if grid is not None:
            if target!=FIELD:raise ValueError("Posizione valida solo sul campo.")
            valid_cell(*grid)
        if z==target:
            if target==FIELD and grid is not None:self.place_grid(uid,*grid)
            elif target==FIELD and field_lane is not None:self.place_field([uid],field_lane)
            return
        cell=None
        if target==FIELD:
            matches=[q for q in self.zones[FIELD] if identity(q)==identity(p) and q.grid_x is not None and q.attached_to is None] if auto_stack and grid is None else []
            same=next((q for q in matches if q.grid_group is None),matches[0] if matches else None)
            cell=position(same) if same else free_cell(self.zones[FIELD],grid)
            if same:
                same.grid_stack=same.grid_stack or same.uid
                p.grid_stack=same.grid_stack
        self.zones[z].remove(p)
        if z==FIELD:self.clear_grid(p)
        if p.token and target!=FIELD:
            self.note(f"{p.name}: pedina rimossa dal campo");return
        if z==FIELD:
            p.tapped=False;p.counters.clear();p.attack=False;p.damage=0;p.field_lane=None
        if cast and z==COMMAND:p.casts+=1
        if target==FIELD:
            p.field_lane=field_lane or default_field_lane(p.card)
            p.grid_x,p.grid_y=cell
            loyalty=printed_loyalty(p.card)
            if loyalty is not None:p.counters["Loyalty"]=loyalty
        if target==LIBRARY and not bottom:self.zones[target].insert(0,p)
        else:self.zones[target].append(p)
        self.note(f"{p.name}: {z} → {target}"+(" (fondo)" if target==LIBRARY and bottom else ""))
    def play(self,uid,field_lane=None,grid=None,auto_stack=False):
        self.require_started();z,p=self.locate(uid)
        if z not in (HAND,COMMAND):raise ValueError("Seleziona una carta in mano o in zona di comando.")
        kind=p.card.get("type","").split(" // ")[0]
        if "Land" in kind:
            if z!=HAND:raise ValueError("Sposta manualmente la carta se non è in mano.")
            self.move(uid,FIELD,field_lane=field_lane,grid=grid,auto_stack=auto_stack);self.land_plays+=1;self.note(f"Terre giocate in questo turno: {self.land_plays}")
        else:
            # Explicit drops in a chosen lane are manual tabletop placement.
            # Ordinary double-click still resolves instants/sorceries to graveyard.
            target=FIELD if field_lane or grid is not None or not ("Instant" in kind or "Sorcery" in kind) else GRAVE
            self.move(uid,target,cast=True,field_lane=field_lane,grid=grid,auto_stack=auto_stack)
    def clear_grid(self,p):
        old=p.grid_group;stack=p.grid_stack;p.grid_group=None;p.grid_stack=None;p.attached_to=None;p.grid_x=p.grid_y=None
        self.normalize_stack(stack)
        if old is not None:self.normalize_group(old)
    def normalize_stack(self,key):
        if key is None:return
        members=[q for q in self.zones[FIELD] if q.grid_stack==key]
        if len(members)<2:
            for q in members:q.grid_stack=None
    def normalize_group(self,key):
        members=[p for p in self.zones[FIELD] if p.grid_group==key]
        if len(members)<2:
            for p in members:p.grid_group=None
        elif not any(p.uid==key for p in members):
            for p in members:p.grid_group=members[0].uid
    def grid_members(self,p):
        return [q for q in self.zones[FIELD] if q.grid_group==p.grid_group] if p.grid_group is not None else [p]
    def place_grid(self,uid,x,y):
        self.require_started();x,y=valid_cell(x,y);z,p=self.locate(uid)
        if z!=FIELD:raise ValueError("Seleziona un permanente sul campo.")
        if p.attached_to is not None:raise ValueError("Rimuovi prima l’assegnazione al permanente.")
        members=self.grid_members(p);ids=[q.uid for q in members]
        if position(p)==(x,y):return
        cell=free_cell(self.zones[FIELD],(x,y),ids)
        for q in members:
            old=q.grid_stack;q.grid_stack=None;q.grid_x,q.grid_y=cell;self.normalize_stack(old)
        self.note(f"Disposizione: {p.name} → {cell[0]}, {cell[1]} px")
    def group_cards(self,uid,target_uid):
        self.require_started()
        z,p=self.locate(uid);tz,t=self.locate(target_uid)
        if z!=FIELD or tz!=FIELD or uid==target_uid:raise ValueError("Seleziona due permanenti distinti sullo stesso campo.")
        a=self.grid_members(p);b=self.grid_members(t)
        if any(q.uid==t.uid for q in a):return
        cell=position(t);valid_cell(*cell)
        key=t.grid_group if t.grid_group is not None else t.uid
        for q in [*a,*b]:
            old=q.grid_stack;q.grid_stack=None;q.grid_group=key;q.grid_x,q.grid_y=cell;self.normalize_stack(old)
        self.note(f"Raggruppa {p.name} con {t.name}")
    def ungroup_card(self,uid):
        self.require_started();z,p=self.locate(uid)
        if z!=FIELD:raise ValueError("Seleziona un permanente sul campo.")
        if p.grid_group is None and p.grid_stack is None:return
        cell=free_cell(self.zones[FIELD],None,(p.uid,))
        key=p.grid_group;stack=p.grid_stack;p.grid_group=None;p.grid_stack=None;p.grid_x,p.grid_y=cell;self.normalize_stack(stack)
        if key is not None:self.normalize_group(key)
        self.note(f"Separa {p.name}")
    def field_cards(self,lane):
        if lane not in FIELD_LANES:raise ValueError("Corsia non valida.")
        return [p for p in self.zones[FIELD] if (p.field_lane or default_field_lane(p.card))==lane]
    def place_field(self,uids,lane,before_uid=None):
        """Rearrange visual lanes without changing the actual battlefield zone."""
        self.require_started()
        if lane not in FIELD_LANES:raise ValueError("Corsia non valida.")
        ids=list(dict.fromkeys(uids))
        if not ids:return
        found=[self.locate(i) for i in ids]
        if any(z!=FIELD for z,p in found):raise ValueError("Seleziona carte sul campo.")
        moved=[p for z,p in found];remaining=[p for p in self.zones[FIELD] if p.uid not in ids]
        target_cards=[p for p in remaining if (p.field_lane or default_field_lane(p.card))==lane]
        insert_at=len(remaining)
        if before_uid is not None:
            target=next((p for p in target_cards if p.uid==before_uid),None)
            if target is not None:insert_at=remaining.index(target)
            elif target_cards:insert_at=remaining.index(target_cards[-1])+1
        elif target_cards:insert_at=remaining.index(target_cards[-1])+1
        for p in moved:p.field_lane=lane
        remaining[insert_at:insert_at]=moved;self.zones[FIELD]=remaining
        self.note(f"Disposizione: {len(moved)} carta/e → {lane}")
    def toggle_tap(self,uid):
        self.require_started();z,p=self.locate(uid)
        if z!=FIELD:raise ValueError("Seleziona un permanente sul campo.")
        p.tapped=not p.tapped;self.note(f"{p.name}: {'TAP' if p.tapped else 'STAP'}")
    def untap_all(self):
        self.require_started()
        for p in self.zones[FIELD]:p.tapped=False
        self.note("STAP manuale di tutti i permanenti.")
    def shuffle(self):
        self.require_started();self.rng.shuffle(self.zones[LIBRARY]);self.note("Biblioteca mescolata.")
    def mill(self,n=1):
        self.require_started()
        if not isinstance(n,int) or n<1:raise ValueError("Numero di carte non valido.")
        cards=list(self.zones[LIBRARY][:n])
        for p in cards:self.move(p.uid,GRAVE)
        self.note(f"Macina {len(cards)} carta/e")
        return cards
    def discard_random(self):
        self.require_started()
        if not self.zones[HAND]:raise ValueError("La mano è vuota.")
        p=self.rng.choice(self.zones[HAND]);self.move(p.uid,GRAVE)
        self.note(f"Scarto casuale: {p.name}")
        return p
    def roll(self,sides=6):
        if not isinstance(sides,int) or not 2<=sides<=1000000:raise ValueError("Scegli da 2 a 1.000.000 facce.")
        value=self.rng.randint(1,sides)
        result=("Testa" if value==1 else "Croce") if sides==2 else str(value)
        self.last_roll=f"{'Moneta' if sides==2 else 'D'+str(sides)}: {result}"
        self.note(self.last_roll)
        return self.last_roll
    def token(self,name,kind,pt,qty=1,details=None):
        self.require_started()
        if not name.strip() or not 1<=qty<=100:raise ValueError("Inserisci nome e quantità da 1 a 100.")
        # Keep a lightweight custom token or retain exact linked token metadata.
        data=dict(details or {})
        data.update(name=name.strip(),type=kind,mana="",pt=pt)
        data.setdefault("oracle","");data["is_token"]=True
        tapped=bool(data.pop("token_tapped",False))
        created=[]
        for _ in range(qty):
            self.uid+=1
            p=Piece(self.uid,dict(data),token=True,tapped=tapped,field_lane=default_field_lane(data),owner_index=self.owner_index)
            loyalty=printed_loyalty(p.card)
            if loyalty is not None:p.counters["Loyalty"]=loyalty
            p.grid_x,p.grid_y=free_cell(self.zones[FIELD]);self.zones[FIELD].append(p);created.append(p)
        self.note(f"Create {qty} pedine {name}"+(f" ({pt})" if pt else ""));return created
    def counter(self,uid,label,delta):
        self.require_started();z,p=self.locate(uid)
        if z!=FIELD:raise ValueError("I segnalini sono gestiti sui permanenti del campo.")
        label=label.strip()
        if not label:raise ValueError("Inserisci un nome per il segnalino.")
        if label.casefold() in ("loyalty","fedeltà","fedelta"):label="Loyalty"
        label=next((k for k in p.counters if k.casefold()==label.casefold()),label)
        value=max(0,p.counters.get(label,0)+delta)
        if value or label=="Loyalty":p.counters[label]=value
        else:p.counters.pop(label,None)
        self.note(f"{p.name}: {label} = {value}")
    def life(self,who,delta):
        self.require_started()
        if who=="Ghost":self.ghost_life+=delta
        else:self.player_life+=delta
        self.note(f"{who}: {'+' if delta>0 else ''}{delta} punti vita.")
    def attack(self,uid,damage,vigilance=False):
        self.require_started();z,p=self.locate(uid)
        if z!=FIELD or "Creature" not in p.card.get("type",""):raise ValueError("Seleziona una creatura sul campo.")
        if p.tapped:raise ValueError("La creatura è TAPpata.")
        if p.attack:raise ValueError("Attacco già registrato in questo turno.")
        if damage<0:raise ValueError("Danno non valido.")
        p.tapped=not vigilance;p.attack=True
        self.ghost_life-=damage;self.ghost_damage+=damage
        if p.commander:self.commander_damage[p.uid]=self.commander_damage.get(p.uid,0)+damage
        self.note(f"{p.name} attacca il Ghost: {damage} danni"+(" (comandante)" if p.commander else ""))
