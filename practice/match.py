"""Hot-seat tabletop match: independent decks, private hands, round-robin turns."""
from __future__ import annotations
from practice.grid import attachment_kind, position, free_cell
from practice.rehearsal import Rehearsal, FIELD, HAND, LIBRARY, COMMAND, GRAVE, EXILE

MAX_GHOSTS=3
UID_STRIDE=1_000_000_000
PUBLIC_ZONES=(FIELD,COMMAND,GRAVE,EXILE)

class PracticeMatch:
    def __init__(self,name,fmt,entries):
        self.specs=[(name,fmt,list(entries))]
        self.generation=0;self.sources=[]
        self.reset()
    def _seat(self,index,spec):
        name,fmt,entries=spec
        if not any(z=="Mazzo" and q>0 for _,z,q in entries):
            raise ValueError(f"{name}: il mazzo principale è vuoto.")
        if sum(q for _,z,q in entries if z in ("Mazzo","Comandante"))>1000:
            raise ValueError(f"{name}: troppe carte per la prova.")
        game=Rehearsal(entries,fmt,uid_base=(self.generation*4+index)*UID_STRIDE,owner_index=index)
        game.deck_name=name;game.deck_format=fmt
        game.token_requests={};game.token_choices={};game.loyalty_missing=[]
        return game
    def reset(self):
        self.generation+=1
        self.players=[self._seat(i,spec) for i,spec in enumerate(self.specs[:1])]
        self.specs=self.specs[:1];self.sources=self.sources[:1]
        self.active_index=0;self.configured=False;self.opening=True
        self.first_turns=set();self.damage={};self.damage_names={};self.first_draw={}
    @property
    def active(self):return self.players[self.active_index]
    @property
    def active_label(self):return self.label(self.active_index)
    @property
    def round(self):return self.active.turn
    def label(self,i):return "Tu" if i==0 else f"Ghost {i}"
    def __getattr__(self,name):
        if name.startswith("__"):raise AttributeError(name)
        return getattr(self.active,name)
    def configure(self,ghost_specs):
        if not self.opening or self.active_index!=0 or self.active.turn:
            raise ValueError("Configura gli avversari prima di tenere la mano iniziale.")
        if self.configured:raise ValueError("Avversari già configurati. Ricomincia per modificarli.")
        if len(ghost_specs)>MAX_GHOSTS:raise ValueError("Massimo 3 Ghost.")
        specs=[self.specs[0]]+[(n,f,list(e)) for n,f,e in ghost_specs]
        # Preserve the already drawn opening hand of the main player. Validate
        # and construct opponents before changing any match state.
        opponents=[self._seat(i,s) for i,s in enumerate(specs[1:],1)]
        self.players=[self.players[0],*opponents];self.specs=specs;self.configured=True
    def keep(self,selected=(),draw_first=True):
        if not self.opening:raise ValueError("La partita è già iniziata.")
        if not self.configured:self.configure([])
        i=self.active_index
        self.active.keep(selected,draw_first=False if len(self.players)>1 else draw_first,defer_draw=len(self.players)>1 and draw_first)
        self.first_draw[i]=draw_first
        if i+1<len(self.players):
            self.active_index+=1
            return
        self.opening=False;self.active_index=0
        self.first_turns.add(0)
        if len(self.players)>1 and self.first_draw[0]:self.active.draw()
    def next_turn(self,auto_draw=True):
        self.require_started()
        if self.opening:raise ValueError("Prima completa le mani iniziali di tutti i giocatori.")
        self.active.mana={c:0 for c in "WUBRGC"}
        self.active_index=(self.active_index+1)%len(self.players)
        i=self.active_index
        if i not in self.first_turns:
            self.first_turns.add(i)
            self.active.note("Inizia il primo turno.")
            if self.first_draw.get(i,True):self.active.draw()
        else:self.active.next_turn(auto_draw)
    def public_players(self):
        return [(i,p) for i,p in enumerate(self.players) if i!=self.active_index]
    def public_piece(self,uid):
        try:return self.active.locate(uid)[1]
        except ValueError:pass
        for i,p in self.public_players():
            for z in PUBLIC_ZONES:
                for piece in p.zones[z]:
                    if piece.uid==uid:return piece
        raise ValueError("Carta non disponibile.")
    def public_location(self,uid):
        """Locate only cards the active player can already see."""
        try:
            z,p=self.active.locate(uid)
            return self.active_index,self.active,z,p
        except ValueError:pass
        for i,seat in self.public_players():
            for z in PUBLIC_ZONES:
                for p in seat.zones[z]:
                    if p.uid==uid:return i,seat,z,p
        raise ValueError("Carta non disponibile.")
    def all_field(self):
        return [(i,p) for i,seat in enumerate(self.players) for p in seat.zones[FIELD]]
    def reconcile_attachments(self):
        """Keep ownership unchanged; broken links return to the owner's field."""
        field=dict((p.uid,p) for _,p in self.all_field())
        for p in field.values():
            if p.attached_to is not None and p.attached_to not in field:p.attached_to=None
    def battlefield_view(self,index):
        """Return visual positions, including cross-field attachments, no hidden cards."""
        self.reconcile_attachments()
        records={p.uid:(i,p) for i,p in self.all_field()}
        result=[];depth={}
        stack_groups={p.grid_stack:p.grid_group for _,p in records.values() if p.grid_stack is not None and p.grid_group is not None}
        def stack_key(p):return p.grid_group or stack_groups.get(p.grid_stack) or p.grid_stack or p.uid
        # Roots first; attachments rendered after roots and their stack headers.
        roots=[(i,p) for i,p in records.values() if p.attached_to is None]
        for i,p in roots:
            if i!=index:continue
            key=stack_key(p)
            offset=depth.get(key,0);depth[key]=offset+1
            result.append((i,p,p.grid_x,p.grid_y,offset))
        for i,p in records.values():
            if p.attached_to is None:continue
            root=p;seen=set()
            while root.attached_to in records and root.uid not in seen:
                seen.add(root.uid);root=records[root.attached_to][1]
            owner=records[root.uid][0]
            if owner!=index:continue
            key=stack_key(root)
            offset=depth.get(key,0);depth[key]=offset+1
            result.append((i,p,root.grid_x,root.grid_y,offset))
        return result
    def attach_public(self,uid,target_uid):
        self.require_started()
        if self.opening:raise ValueError("Completa prima le mani iniziali.")
        i,seat,z,p=self.public_location(uid);j,other,tz,t=self.public_location(target_uid)
        if z!=FIELD or tz!=FIELD or not attachment_kind(p) or uid==target_uid:
            raise ValueError("Seleziona un'Aura o Equipaggiamento e un altro permanente sul campo.")
        field={q.uid:q for _,q in self.all_field()};root=t;seen={uid}
        while True:
            if root.uid in seen:raise ValueError("Un collegamento circolare non è valido.")
            seen.add(root.uid)
            if root.attached_to not in field:break
            root=field[root.attached_to]
        seat.ungroup_card(uid);p.attached_to=target_uid
        self.active.note(f"{p.name} ({self.label(i)}) assegnato a {t.name} ({self.label(j)})")
    def detach_public(self,uid):
        self.require_started()
        _,seat,z,p=self.public_location(uid)
        if z!=FIELD or p.attached_to is None:raise ValueError("Carta non assegnata.")
        p.attached_to=None;self.active.note(f"{p.name}: assegnazione rimossa")
    def _move_preserving_owner(self,seat,uid,target,*args,**kwargs):
        """A stolen permanent leaves the battlefield for its owner's zone."""
        z,p=seat.locate(uid)
        seat.move(uid,target,*args,**kwargs)
        if z==FIELD and target!=FIELD and not p.token and p.owner_index is not None:
            owner=self.players[p.owner_index]
            if owner is not seat:
                # The single-seat engine has already validated and reset the card.
                seat.zones[target].remove(p)
                bottom=kwargs.get("bottom",args[0] if args else False)
                if target==LIBRARY and not bottom:owner.zones[target].insert(0,p)
                else:owner.zones[target].append(p)
                owner.note(f"{p.name}: torna nella tua zona {target}")
        self.reconcile_attachments()
    def library_position(self,uid,position=1,bottom=False):
        """One-based position in original owner's final library (1 = edge)."""
        self.require_started()
        if self.opening:raise ValueError("Completa prima le mani iniziali.")
        _,seat,z,p=self.public_location(uid)
        owner=self.players[p.owner_index] if p.owner_index is not None else seat
        library=owner.zones[LIBRARY]
        size=len(library)+(0 if p in library else 1)
        if type(position) is not int or not 1<=position<=size:
            raise ValueError(f"Indica una posizione da 1 a {size}.")
        if z!=LIBRARY:self._move_preserving_owner(seat,uid,LIBRARY,bottom=bottom)
        if p.token:return
        library.remove(p)
        library.insert(len(library)+1-position if bottom else position-1,p)
        self.active.note(f"{p.name}: posizione {position} dal {'fondo' if bottom else 'top'} del grimorio")
    def random_hand_to_library(self,uids,bottom=False):
        self.require_started()
        if self.opening:raise ValueError("Completa prima le mani iniziali.")
        ids=list(uids)
        if not ids or len(ids)!=len(set(ids)) or len(ids)>100:
            raise ValueError("Seleziona da 1 a 100 carte distinte dalla mano.")
        found=[self.active.locate(uid) for uid in ids]
        if any(z!=HAND for z,p in found):raise ValueError("Seleziona solo carte della mano attiva.")
        cards=[p for z,p in found]
        self.active.rng.shuffle(cards)
        # No per-card log entries: do not reveal the randomized relative order.
        hand=self.zones[HAND];library=self.zones[LIBRARY]
        for p in cards:hand.remove(p)
        if bottom:library.extend(cards)
        else:library[:0]=cards
        self.active.note(f"{len(cards)} carte in ordine casuale {'in fondo' if bottom else 'in cima'} al grimorio")
    def copy_token(self,uid,quantity=1):
        """Manual copy of printed characteristics; not counters, damage or status."""
        self.require_started()
        if self.opening:raise ValueError("Completa prima le mani iniziali.")
        _,seat,z,p=self.public_location(uid)
        if type(quantity) is not int or not 1<=quantity<=100 or len(self.zones[FIELD])+quantity>1000:
            raise ValueError("Quantità o limite pedine non valido.")
        from copy import deepcopy
        from practice.rehearsal import Piece,default_field_lane
        from practice.metadata import printed_loyalty
        data=deepcopy(p.card)
        data["is_token"]=True;data["copy_of"]=p.card.get("copy_of") or p.card.get("id") or p.name
        created=[]
        for _ in range(quantity):
            self.active.uid+=1
            q=Piece(self.active.uid,deepcopy(data),token=True,owner_index=self.active_index,field_lane=default_field_lane(data))
            q.grid_x,q.grid_y=free_cell(self.zones[FIELD])
            loyalty=printed_loyalty(data)
            if loyalty is not None:q.counters["Loyalty"]=loyalty
            self.zones[FIELD].append(q);created.append(q)
        self.active.note(f"Create {quantity} pedine copia di {p.name}")
        return created
    def move(self,uid,target,*args,**kwargs):
        self._move_preserving_owner(self.active,uid,target,*args,**kwargs)
    def change_control(self,uid,target,grid=None):
        """Transfer only battlefield control; ownership and card state stay intact."""
        self.require_started()
        if self.opening:raise ValueError("Completa prima le mani iniziali.")
        i,seat,z,p=self.public_location(uid)
        if z!=FIELD:raise ValueError("Il controllo si modifica solo sul campo di battaglia.")
        j=self.target_index(target)
        if i==j:return
        dest=self.players[j]
        if len(dest.zones[FIELD])>=1000:raise ValueError("Campo di battaglia pieno.")
        cell=free_cell(dest.zones[FIELD],grid)
        # Separate from any visual group or pile, but preserve real attachments.
        # Removing the card first lets normalization act only on remaining members.
        group,stack=p.grid_group,p.grid_stack
        seat.zones[FIELD].remove(p)
        p.grid_group=p.grid_stack=None
        if group is not None:seat.normalize_group(group)
        seat.normalize_stack(stack)
        p.grid_x,p.grid_y=cell
        dest.zones[FIELD].append(p)
        # Art retry and related-token choices are per controlling seat.
        for key in ("token_requests","token_choices"):
            source=getattr(seat,key);target_map=getattr(dest,key)
            if uid in source:target_map[uid]=source.pop(uid)
        self.active.note(f"{p.name}: controllo da {self.label(i)} a {self.label(j)} (proprietario: {self.label(p.owner_index if p.owner_index is not None else i)})")
        self.reconcile_attachments()
    def take_control(self,uid,grid=None):
        self.change_control(uid,"Tu",grid)
    def return_control(self,uid):
        _,_,z,p=self.public_location(uid)
        if z!=FIELD or p.owner_index is None:raise ValueError("Seleziona un permanente sul campo.")
        self.change_control(uid,f"p{p.owner_index}")
    def public_effect(self,uid,action,target=None,number=0,name="",bottom=False):
        self.require_started()
        if self.opening:raise ValueError("Completa prima le mani iniziali.")
        i,seat,z,p=self.public_location(uid)
        if i==self.active_index:raise ValueError("Usa le azioni del tuo campo.")
        if action=="tap":
            if z!=FIELD:raise ValueError("Seleziona un permanente sul campo.")
            seat.toggle_tap(uid)
        elif action=="counter":
            if z!=FIELD:raise ValueError("Seleziona un permanente sul campo.")
            seat.counter(uid,name,number)
        elif action=="move":
            if target not in (FIELD,GRAVE,EXILE,HAND,LIBRARY,COMMAND):raise ValueError("Zona non valida.")
            self._move_preserving_owner(seat,uid,target,bottom=bottom)
        else:raise ValueError("Effetto non valido.")
        self.active.note(f"{self.label(i)} · {p.name}: {action}"+(f" → {target}" if target else ""))
    def opponent_zone_effect(self,target,action,number=1):
        """Apply blind effects; never return cards in a hidden zone."""
        self.require_started()
        if self.opening:raise ValueError("Completa prima le mani iniziali.")
        i=self.target_index(target)
        if i==self.active_index:raise ValueError("Seleziona un avversario.")
        if type(number) is not int or not 1<=number<=100:raise ValueError("Quantità da 1 a 100.")
        seat=self.players[i]
        if action=="mill":count=len(seat.mill(number))
        elif action=="discard":
            count=min(number,len(seat.zones[HAND]))
            if not count:raise ValueError("La mano è vuota.")
            for _ in range(count):seat.discard_random()
        else:raise ValueError("Effetto non valido.")
        self.active.note(f"{self.label(i)} · {'Macina' if action=='mill' else 'Scarta casualmente'} {count} carta/e")
    def group_public(self,uid,target_uid):
        self.require_started()
        i,seat,z,p=self.public_location(uid);j,other,tz,t=self.public_location(target_uid)
        if i!=j or z!=FIELD or tz!=FIELD:raise ValueError("Raggruppa carte sullo stesso campo.")
        if p.attached_to or t.attached_to:raise ValueError("Scollega prima le carte assegnate.")
        seat.group_cards(uid,target_uid)
    def ungroup_public(self,uid):
        self.require_started()
        _,seat,z,p=self.public_location(uid)
        if z!=FIELD:raise ValueError("Seleziona un permanente sul campo.")
        if p.attached_to:self.detach_public(uid)
        else:seat.ungroup_card(uid)
    def target_index(self,target):
        if target=="Tu":return self.active_index
        if target.startswith("p") and target[1:].isdigit():
            i=int(target[1:])
            if 0<=i<len(self.players):return i
        raise ValueError("Giocatore non valido.")
    def life(self,who,delta):
        self.require_started()
        # Support the old test API's passive target in solo mode only.
        if len(self.players)==1 and who=="Ghost":return self.active.life(who,delta)
        i=self.target_index(who)
        self.players[i].player_life+=delta
        self.active.note(f"{self.label(i)}: {delta:+} punti vita.")
    def attack(self,uid,damage,vigilance=False,target=None):
        self.require_started()
        if len(self.players)==1:
            if target not in (None,"","Ghost"):raise ValueError("Nessun avversario.")
            return self.active.attack(uid,damage,vigilance)
        i=self.target_index(target or "")
        if i==self.active_index:raise ValueError("Scegli un avversario.")
        # Retain the single-player engine's attack/tap validation; account for
        # multiplayer damage separately rather than updating the passive Ghost.
        old_life=self.active.ghost_life;old_damage=self.active.ghost_damage
        old_cd=dict(self.active.commander_damage);old_log=len(self.active.log)
        self.active.attack(uid,damage,vigilance)
        self.active.ghost_life=old_life;self.active.ghost_damage=old_damage
        self.active.commander_damage=old_cd;del self.active.log[old_log:]
        self.players[i].player_life-=damage
        _,p=self.active.locate(uid)
        if p.commander:
            key=(p.owner_index if p.owner_index is not None else self.active_index,i,uid)
            self.damage[key]=self.damage.get(key,0)+damage;self.damage_names[uid]=p.name
        self.active.note(f"{p.name} attacca {self.label(i)}: {damage} danni")
    def received_commander_damage(self,index):
        return [{"from":self.label(src),"commander":self.damage_names.get(uid,"Comandante"),"damage":value}
                for (src,dst,uid),value in self.damage.items() if dst==index]
