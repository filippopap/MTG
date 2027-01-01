import { CommonModule } from '@angular/common';
import { Component, ElementRef, HostListener, OnDestroy, OnInit, TemplateRef, ViewChild, effect, inject, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { VIEWS } from '@core/config/studio.constants';
import { MenuItem } from '@core/models/ui.models';
import { Studio } from '@core/services/studio.service';
import { CardArt } from '@shared/components/card-art/card-art.component';
import { Cards } from '@shared/components/card-list/card-list.component';
import { Compare } from '@shared/components/deck-compare/deck-compare.component';
import { ContextDirective } from '@shared/directives/context.directive';
import { PieceCounters } from './components/piece-counters/piece-counters.component';
import { params } from '@shared/utils/http-utils';
@Component({ selector: 'studio-practice', standalone: true, imports: [CommonModule, FormsModule, CardArt, ContextDirective, Compare, Cards, PieceCounters], templateUrl: './practice.component.html' })
export class Practice implements OnInit, OnDestroy {
    ui = inject(Studio);
    game: any;
    ghostCount = 0;
    ghostDeckIds: number[] = [];
    ghostModes: string[] = [];
    ghostQueries: string[] = [];
    ghostResults: any[][] = [];
    ghostCommanders: any[][] = [];
    ghostSearching: boolean[] = [];
    publicItems: any[] = [];
    publicOwner: any;
    publicZoneName = "";
    pending = false;
    selected: number[] = [];
    faces: Record<number, number> = {};
    zoom = 0;
    battlefieldWidth = 0;
    artVersion = 0;
    dragUid: number | null = null;
    dragOffsetX = 0;
    dragOffsetY = 0;
    customSides = 30;
    sides = [2, 4, 6, 8, 10, 12, 20, 100];
    browseItems: any[] = [];
    browseZone = '';
    browseQ = '';
    tokenSpecs: any[] = [];
    tokenUid = 0;
    savedGames: any[] = [];
    savedInfo: any = null;
    guestSaves = false;
    @ViewChild('savedTpl')
    savedTpl!: TemplateRef<any>;
    @ViewChild('shortcutsTpl')
    shortcutsTpl!: TemplateRef<any>;
    keyHelp = [['Spazio / N', 'Prossimo turno'], ['D', 'Pesca'], ['M', 'Macina'], ['Shift + M', 'Mulligan'], ['K', 'Tieni mano'], ['T', 'TAP/STAP'], ['U', 'STAP tutti'], ['P', 'Gioca'], ['E', 'Fase successiva'], ['R', 'Scarta random'], ['S', 'Mescola'], ['G', 'Cimitero'], ['X', 'Esilio'], ['H', 'Mano'], ['F', 'Altra faccia'], ['C', 'Segnalini'], ['A', 'Attacca'], ['O', 'Pedina']];
    @ViewChild('publicTpl')
    publicTpl!: TemplateRef<any>;
    @ViewChild('diceTpl')
    diceTpl!: TemplateRef<any>;
    @ViewChild('browseTpl')
    browseTpl!: TemplateRef<any>;
    @ViewChild('tokensTpl')
    tokensTpl!: TemplateRef<any>;
    commands = [{ label: 'Pesca', run: () => this.act('draw') }, { label: 'Pesca N', run: () => this.number('draw', 'Pesca') }, { label: 'STAP tutti', run: () => this.act('untap') }, { label: '+ Pedina', run: () => this.token() }, { label: 'Macina', run: () => this.act('mill') }, { label: 'Macina N', run: () => this.number('mill', 'Macina') }, { label: 'Dado', run: () => this.ui.open('Lancia dado', this.diceTpl) }, { label: 'Scarta random', run: () => this.act('discard_random') }];
    source: any;
    choice = 'common';
    commanderQ = '';
    commanderOnline = true;
    commanderRows: any[] = [];
    chosenCommanders: any[] = [];
    pickerView = 'Elenco dettagliato';
    views = VIEWS;
    returnToSource() { if (this.source?.id)
        this.ui.run(() => this.ui.openDeck(this.source.id));
    else
        this.ui.navigate("typical"); }
    commanderId(c: any) { return c.id; }
    openCompare(t: TemplateRef<any>) { this.ui.run(async () => { const id = this.ghostDeckIds[this.game.active_index - 1]; const i = this.game.active_index - 1; const source = i >= 0 ? (this.ghostModes[i] === 'typical' ? { name: this.game.deck_name, commanders: this.ghostCommanders[i].map(c => c.id), format: 'Commander', source: 'EDHREC' } : id ? await this.ui.api('/decks/' + id) : this.source) : this.source; this.ui.open('Compare', t, source); }); }
    get ghostChoices() { return this.ui.deckList().filter(d => d.cards > 0); }
    setGhostCount(n: number) { this.ghostCount = n; this.ghostDeckIds = Array.from({ length: n }, (_, i) => this.ghostDeckIds[i] || 0); this.ghostModes = Array.from({ length: n }, (_, i) => this.ghostModes[i] || 'saved'); this.ghostQueries = Array.from({ length: n }, (_, i) => this.ghostQueries[i] || ''); this.ghostResults = Array.from({ length: n }, (_, i) => this.ghostResults[i] || []); this.ghostCommanders = Array.from({ length: n }, (_, i) => this.ghostCommanders[i] || []); this.ghostSearching = Array(n).fill(false); }
    matchId(id: string) { return (c: any) => c.id === id; }
    ghostReady() { return this.ghostDeckIds.every((id, i) => this.ghostModes[i] === 'typical' ? this.ghostCommanders[i].length > 0 : id > 0); }
    async searchGhost(i: number) { if (!this.ghostQueries[i]?.trim() || this.ghostSearching[i])
        return; this.ghostSearching[i] = true; try {
        const r = await this.ui.api('/typical/commanders' + params({ q: this.ghostQueries[i], online: !!this.ui.auth() }));
        if (i < this.ghostCount)
            this.ghostResults[i] = r.cards;
    }
    catch (e: any) {
        this.ui.toast(e.message, true);
    }
    finally {
        this.ghostSearching[i] = false;
    } }
    pickGhostCommander(i: number, c: any) { if (this.ghostCommanders[i].length < 2 && !this.ghostCommanders[i].some(this.matchId(c.id)))
        this.ghostCommanders[i] = [...this.ghostCommanders[i], c]; }
    removeGhostCommander(i: number, id: string) { this.ghostCommanders[i] = this.ghostCommanders[i].filter(c => c.id !== id); }
    async configureGhosts() { if (this.pending || !this.ghostReady())
        return; this.pending = true; try {
        const slots = this.ghostDeckIds.map((deck, i) => this.ghostModes[i] === 'typical' ? { commanders: this.ghostCommanders[i].map(c => c.id) } : { deck });
        this.game = await this.ui.api("/practice/ghosts", "POST", { slots });
        this.selected = [];
        this.faces = {};
    }
    catch (e: any) {
        this.ui.toast(e.message, true);
    }
    finally {
        this.pending = false;
    } }
    seatColor(i: number) { return ['#163d3b', '#3d293d', '#263b58', '#4a3825'][i] || '#163d3b'; }
    ownerLabel(i: number) { return i === 0 ? 'Tu' : 'Ghost ' + i; }
    allPublicFields() { return [{ owner: this.game.active_index, items: this.game.zones.Campo }, ...this.game.opponents.map((o: any) => ({ owner: +o.id.slice(1), items: o.zones.Campo }))]; }
    displayed(i: number) { const pieces = new Map<number, any>(); for (const f of this.allPublicFields())
        for (const p of f.items)
            pieces.set(p.uid, p); return (this.game.battlefields?.[String(i)] || []).filter((v: any) => pieces.has(v.uid)).map((v: any) => ({ ...pieces.get(v.uid), owner: v.owner, visualX: v.x, visualY: v.y, visualOffset: v.offset })); }
    canvasWidth(i: number, compact = false) { const items = this.displayed(i); return Math.max(compact ? 240 : 320, ...items.map((p: any) => compact ? p.visualX * .32 + 85 : p.visualX + Math.max(230, (this.battlefieldWidth || this.zoom || 145) * 1.4 + 30))); }
    canvasHeight(i: number, compact = false) { const items = this.displayed(i); return Math.max(compact ? 92 : 360, ...items.map((p: any) => compact ? p.visualY * .32 + p.visualOffset * 18 + 100 : p.visualY + p.visualOffset * 25 + Math.max(230, (this.battlefieldWidth || this.zoom || 145) * 1.4 + 45) + Object.keys(p.counters || {}).length * 24)); }
    isStolen(p: any) { return Number.isInteger(p.owner_index) && p.owner_index !== (p.owner ?? this.game.active_index); }
    cardTooltip(p: any) { return p.card.name + (p.attached_to ? ' · assegnata' : '') + (this.isStolen(p) ? ' · Proprietario: ' + this.ownerLabel(p.owner_index) + ' · Controllore: ' + this.ownerLabel(p.owner ?? this.game.active_index) : ''); }
    controlItems(p: any, controller: number): MenuItem[] { const out: MenuItem[] = []; if (controller !== this.game.active_index)
        out.push({ label: 'Prendi il controllo', run: () => this.act('take_control', { uid: p.uid }) }); if (Number.isInteger(p.owner_index) && p.owner_index !== controller)
        out.push({ label: 'Restituisci a ' + this.ownerLabel(p.owner_index), run: () => this.act('return_control', { uid: p.uid }) }); return out; }
    fieldMenu(e: any, p: any) { if (p.owner === this.game.active_index)
        this.cardMenu(e, p);
    else
        this.publicMenu(e, this.game.opponents.find((o: any) => +o.id.slice(1) === p.owner), p, 'Campo'); }
    isAttachment(p: any) { return /\b(Aura|Equipment)\b/.test((p.card.type || '').split(' // ')[0]); }
    attachmentMenu(p: any): MenuItem[] { if (!this.isAttachment(p))
        return []; return [{ label: 'Assegna a permanente…', run: () => this.attachTo(p) }, ...(p.attached_to ? [{ label: 'Rimuovi assegnazione', run: () => this.act('detach', { uid: p.uid }) }] : [])]; }
    attachTo(p: any) { const options = this.allPublicFields().flatMap(f => f.items.filter((q: any) => q.uid !== p.uid).map((q: any) => ({ uid: q.uid, label: this.ownerLabel(f.owner) + ' · ' + q.card.name + ' (#' + q.uid % 1000000000 + ')' }))); if (!options.length) {
        this.ui.toast('Nessun bersaglio sul campo', true);
        return;
    } this.ui.form('Assegna ' + p.card.name, [{ key: 'target', label: 'Permanente bersaglio', type: 'select', values: options.map(q => q.label) }], { target: options[0].label }, v => this.closeAct('attach', { uid: p.uid, target_uid: options.find(q => q.label === v.target)?.uid }), 'Assegna'); }
    groupWith(p: any, items: any[]) { const options = items.filter(q => q.uid !== p.uid).map((q, i) => ({ uid: q.uid, label: q.card.name + ' · ' + q.grid_x + ',' + q.grid_y + ' px · ' + (i + 1) })); if (!options.length) {
        this.ui.toast('Nessun altro permanente sul campo', true);
        return;
    } this.ui.form('Raggruppa ' + p.card.name, [{ key: 'target', label: 'Carta di destinazione', type: 'select', values: options.map(q => q.label) }], { target: options[0].label }, v => this.closeAct('group', { uid: p.uid, target_uid: options.find(q => q.label === v.target)?.uid }), 'Raggruppa'); }
    snap(v: number) { return Math.max(0, Math.min(8190, Math.round(v / 5) * 5)); }
    gridMove(p: any) { this.ui.form('Posizione sul campo (px)', [{ key: 'x', label: 'X', type: 'number', min: 0, max: 8190 }, { key: 'y', label: 'Y', type: 'number', min: 0, max: 8190 }], { x: p.grid_x ?? 0, y: p.grid_y ?? 0 }, v => this.closeAct('move', { uid: p.uid, target: 'Campo', grid_x: this.snap(v.x), grid_y: this.snap(v.y) }), 'Sposta'); }
    separationItems(p: any, items: any[]): MenuItem[] { if (!p.grid_group && !p.grid_stack && !p.attached_to)
        return []; const group = items.filter(q => q.uid === p.uid || (p.grid_group && q.grid_group === p.grid_group) || (p.grid_stack && q.grid_stack === p.grid_stack)); return [{ label: 'Separa solo questa carta', run: () => this.act('ungroup', { uid: p.uid }) }, ...(group.length > 1 ? [{ label: 'Separa una carta del gruppo…', run: () => { const options = group.map((q, i) => ({ uid: q.uid, label: q.card.name + ' · ' + (i + 1) })); this.ui.form('Separa dal gruppo', [{ key: 'target', label: 'Carta', type: 'select', values: options.map(q => q.label) }], { target: options[0].label }, v => this.closeAct('ungroup', { uid: options.find(q => q.label === v.target)?.uid }), 'Separa'); } }] : [])]; }
    opponentZoneMenu(e: any, o: any, z: string) { const hand = z === 'Mano', action = hand ? 'opponent_discard' : 'opponent_mill', target = o.id, label = hand ? 'Scarta random' : 'Macina'; this.ui.context(e, o.label + ' · ' + z, [{ label, disabled: !this.game.turn || (hand ? o.hand : o.library) === 0, run: () => this.act(action, { target }) }, { label: label + ' N', disabled: !this.game.turn || (hand ? o.hand : o.library) === 0, run: () => this.ui.form(o.label + ' · ' + label, [{ key: 'number', label: 'Quantità', type: 'number', min: 1, max: 100 }], { number: 1 }, v => this.closeAct(action, { target, number: v.number }), label) }]); }
    fieldSizeDialog() { this.ui.form('Larghezza carte sul campo', [{ key: 'width', label: 'Pixel (0 = automatico, 40–340)', type: 'number', min: 0, max: 340 }], { width: this.battlefieldWidth }, v => { if (!Number.isInteger(v.width) || v.width !== 0 && (v.width < 40 || v.width > 340))
        throw Error('Indica 0 oppure un valore da 40 a 340.'); this.battlefieldWidth = v.width; this.saveDisplay(); this.ui.close(); }, 'Applica'); }
    changeFieldWidth(delta: number) { this.battlefieldWidth = Math.max(40, Math.min(340, (this.battlefieldWidth || 145) + delta)); this.saveDisplay(); }
    shortcuts() { this.ui.open('Scorciatoie da tastiera', this.shortcutsTpl); }
    publicMenu(e: any, o: any, p: any, z: string) { const items: MenuItem[] = [{ label: 'Visualizza carta e ruling', run: () => this.publicDetail(p, o.zones[z] || []) }]; if (this.game.turn) {
        if (z === 'Campo')
            items.push(...this.controlItems(p, +o.id.slice(1)), ...this.attachmentMenu(p), { label: 'TAP / STAP', run: () => this.act('opponent_tap', { uid: p.uid }) }, this.counterMenu(p, true), { label: 'Distruggi (cimitero)', run: () => this.act('opponent_move', { uid: p.uid, target: 'Cimitero' }) }, { label: 'Raggruppa con…', run: () => this.groupWith(p, o.zones.Campo) }, ...this.separationItems(p, o.zones.Campo));
        items.push({ label: 'Esilia', run: () => this.act('opponent_move', { uid: p.uid, target: 'Esilio' }) }, { label: 'Rimanda in mano', run: () => this.act('opponent_move', { uid: p.uid, target: 'Mano' }) }, this.libraryItems(p, true, o), { label: 'Crea pedina copia…', run: () => this.copyToken(p) });
        if (z !== 'Campo')
            items.push({ label: 'Metti sul campo', run: () => this.act('opponent_move', { uid: p.uid, target: 'Campo' }) });
        if (p.commander)
            items.push({ label: 'Zona di comando', run: () => this.act('opponent_move', { uid: p.uid, target: 'Comando' }) });
    } this.ui.context(e, o.label + ' · ' + p.card.name + (Number.isInteger(p.owner_index) && p.owner_index !== +o.id.slice(1) ? ' · Prop. ' + this.ownerLabel(p.owner_index) : ''), items); }
    dragOpponent(e: DragEvent, p: any) { if (!this.game.turn || p.owner === this.game.active_index) {
        e.preventDefault();
        return;
    } this.dragUid = p.uid; this.dragOffsetX = 0; this.dragOffsetY = 0; e.dataTransfer?.setData('text/plain', String(p.uid)); if (e.dataTransfer)
        e.dataTransfer.effectAllowed = 'move'; }
    dropCanvas(e: DragEvent) { e.preventDefault(); e.stopPropagation(); if (this.dragUid === null)
        return; const uid = this.dragUid; this.dragUid = null; const r = (e.currentTarget as HTMLElement).getBoundingClientRect(); const grid = { grid_x: this.snap(e.clientX - r.left - this.dragOffsetX), grid_y: this.snap(e.clientY - r.top - this.dragOffsetY) }; const p = (Object.values(this.game.zones).flat() as any[]).find(q => q.uid === uid); if (!p) {
        if (this.game.opponents.some((o: any) => o.zones.Campo.some((q: any) => q.uid === uid)))
            this.act('take_control', { uid, ...grid });
        return;
    } this.act(['Mano', 'Comando'].includes(this.zone(p)) ? 'play' : 'move', { uid, target: 'Campo', ...grid, auto_stack: false }); }
    publicDetail(p: any, visible?: any[]) {
        if (!p) return;
        const own = Object.values(this.game?.zones || {}) as any[][];
        const others = (this.game?.opponents || []).flatMap((o: any) =>
            ['Campo', 'Comando', 'Cimitero', 'Esilio'].map(z => o.zones[z] || []));
        const rows = visible ?? [...own, ...others].find(list => list.some(q => q.uid === p.uid));
        const detail = (q: any) => ({ card: q.card, token: q.token, uid: q.uid });
        this.ui.detail(detail(p), (rows?.some(q => q.uid === p.uid) ? rows : [p]).map(detail));
    }
    publicZone(o: any, z: string) { this.publicOwner = o; this.publicZoneName = z; this.publicItems = o.zones[z] || []; this.ui.open(o.label + " · " + z, this.publicTpl); }
    get choices() { return this.ui.deckList().filter(d => this.choice === 'common' ? !!d.community : this.choice === 'public' ? !!d.public : !!d.personal); }
    private host = inject(ElementRef<HTMLElement>).nativeElement;
    private touchDrag?: {
        id: number;
        uid: number;
        x: number;
        y: number;
        offsetX: number;
        offsetY: number;
        source: HTMLElement;
        ghost?: HTMLElement;
    };
    private blockTouchClick = 0;
    private touchDown = (e: PointerEvent) => { this.blockTouchClick = 0; if (!e.isPrimary || e.pointerType === 'mouse' || e.button !== 0 || !this.game?.turn || this.pending || !this.host.contains(e.target as Node) || !(e.target instanceof Element))
        return; const source = e.target.closest<HTMLElement>('[data-drag-uid][draggable="true"]'); if (!source || !e.target.closest('.piece-art,.ghost-card,.grid-card-title'))
        return; const r = source.getBoundingClientRect(); const opponent = source.classList.contains('ghost-card'); this.touchDrag = { id: e.pointerId, uid: Number(source.dataset['dragUid']), x: e.clientX, y: e.clientY, offsetX: opponent ? 0 : e.clientX - r.left, offsetY: opponent ? 0 : e.clientY - r.top, source }; };
    private touchMove = (e: PointerEvent) => { const t = this.touchDrag; if (!t || t.id !== e.pointerId)
        return; if (!t.ghost) {
        if (Math.hypot(e.clientX - t.x, e.clientY - t.y) <= 12)
            return;
        const art = t.source.querySelector<HTMLElement>('.piece-art') || t.source;
        const r = art.getBoundingClientRect();
        t.ghost = art.cloneNode(true) as HTMLElement;
        t.ghost.classList.add('touch-drag-preview');
        Object.assign(t.ghost.style, { width: r.width + 'px', height: r.height + 'px', position: 'fixed', margin: '0', transform: 'none' });
        document.body.append(t.ghost);
        t.source.classList.add('touch-drag-source');
        this.dragUid = t.uid;
        this.dragOffsetX = t.offsetX;
        this.dragOffsetY = t.offsetY;
    } e.preventDefault(); t.ghost.style.left = (e.clientX - Math.min(t.ghost.offsetWidth / 2, t.offsetX)) + 'px'; t.ghost.style.top = (e.clientY - Math.min(t.ghost.offsetHeight / 2, t.offsetY)) + 'px'; };
    private touchEnd = (e: PointerEvent) => { const t = this.touchDrag; if (!t || t.id !== e.pointerId)
        return; this.touchDrag = undefined; if (!t.ghost)
        return; t.ghost.remove(); t.source.classList.remove('touch-drag-source'); this.blockTouchClick = Date.now() + 650; e.preventDefault(); if (e.type === 'pointercancel') {
        this.dragUid = null;
        return;
    } const target = document.elementFromPoint(e.clientX, e.clientY); const canvas = target?.closest<HTMLElement>('.free-canvas'); const zone = target?.closest<HTMLElement>('[data-drop-zone]'); const drop = { clientX: e.clientX, clientY: e.clientY, currentTarget: canvas || zone, preventDefault: () => { }, stopPropagation: () => { } } as unknown as DragEvent; if (canvas)
        this.dropCanvas(drop);
    else if (zone)
        this.drop(drop, zone.dataset['dropZone']!); this.dragUid = null; };
    private touchClick = (e: MouseEvent) => { if (Date.now() < this.blockTouchClick) {
        e.preventDefault();
        e.stopImmediatePropagation();
        this.blockTouchClick = 0;
    } };
    ngOnDestroy() { document.removeEventListener('pointerdown', this.touchDown, true); document.removeEventListener('pointermove', this.touchMove, true); document.removeEventListener('pointerup', this.touchEnd, true); document.removeEventListener('pointercancel', this.touchEnd, true); document.removeEventListener('click', this.touchClick, true); this.touchDrag?.ghost?.remove(); this.touchDrag?.source.classList.remove('touch-drag-source'); }
    constructor() { document.addEventListener('pointerdown', this.touchDown, true); document.addEventListener('pointermove', this.touchMove, { capture: true, passive: false }); document.addEventListener('pointerup', this.touchEnd, true); document.addEventListener('pointercancel', this.touchEnd, true); document.addEventListener('click', this.touchClick, true); effect(() => { const request = this.ui.practiceRequest(); if (!request)
        return; untracked(() => { this.ui.practiceRequest.set(null); const start = () => request.deck ? this.startDeck(request.deck) : this.startTypical(request.commanders || []); if (this.pending) {
        this.ui.toast('Attendi la conclusione della richiesta in corso', true);
        return;
    } if (this.game) {
        this.ui.form('Sostituire la partita in corso?', [], {}, async () => { this.ui.close(); await start(); }, 'Inizia nuova partita');
    }
    else
        void start(); }); }); }
    ngOnInit() { this.choice = this.ui.auth() ? 'personal' : 'common'; this.ui.run(async () => { await this.ui.loadDecks(); this.pickerView = await this.ui.getView('practice_picker', this.pickerView); }); }
    async showSaves() { if (this.pending)
        return; this.pending = true; try {
        const r = await this.ui.api('/practice/saves');
        this.savedGames = r.saves;
        this.guestSaves = r.guest;
        this.ui.open('Partite salvate', this.savedTpl);
    }
    catch (e: any) {
        this.ui.toast(e.message, true);
    }
    finally {
        this.pending = false;
    } }
    saveGame() { if (!this.game || this.pending)
        return; const slot = this.savedInfo; const fields: any[] = [{ key: 'name', label: 'Nome del salvataggio' }]; if (slot)
        fields.push({ key: 'update', label: 'Aggiorna il salvataggio corrente (deseleziona per creare una copia)', type: 'checkbox' }); this.ui.form('Salva partita', fields, { name: slot?.name || ((this.source?.name || this.game.deck_name) + ' · ' + (this.game.opening ? 'Mano iniziale' : 'Turno ' + this.game.turn)).slice(0, 100), update: !!slot }, async (v) => { if (this.pending)
        return; this.pending = true; try {
        const draft = this.game.configured ? [] : this.ghostModes.map((mode, i) => mode === 'typical' ? { commanders: this.ghostCommanders[i].map(c => c.id) } : { deck: this.ghostDeckIds[i] || null });
        this.savedInfo = await this.ui.api('/practice/saves' + (slot && v.update ? '/' + encodeURIComponent(slot.id) : ''), slot && v.update ? 'PUT' : 'POST', { name: v.name, selected: this.selected.slice(0, 100), faces: Object.fromEntries(Object.entries(this.faces).slice(0, 1000)), draft });
        this.ui.close();
        this.ui.toast('Partita salvata: ' + this.savedInfo.name);
    }
    finally {
        this.pending = false;
    } }, 'Salva'); }
    resumeGame(s: any) { if (this.pending)
        return; if (this.game) {
        this.ui.form('Riprendere ' + s.name + '?', [], {}, () => this.loadSaved(s), 'Riprendi (perdi le modifiche non salvate)');
    }
    else
        this.ui.run(() => this.loadSaved(s)); }
    async loadSaved(s: any) { if (this.pending)
        return; this.pending = true; try {
        const r = await this.ui.api('/practice/saves/' + encodeURIComponent(s.id) + '/resume', 'POST');
        this.game = r.game;
        this.savedInfo = r.save;
        const sources = r.sources || [];
        const src = sources[0] || {};
        this.source = { name: src.name || this.game.deck_name, format: src.format || this.game.deck_format, id: src.deck, commanders: src.commanders || [], source: src.deck ? 'saved' : 'EDHREC' };
        this.setGhostCount(0);
        const slots = this.game.configured ? sources.slice(1) : r.view?.draft || [];
        this.setGhostCount(slots.length);
        slots.forEach((v: any, i: number) => { this.ghostDeckIds[i] = v.deck || 0; this.ghostModes[i] = v.commanders?.length ? 'typical' : 'saved'; this.ghostCommanders[i] = (v.commanders || []).map((id: string) => ({ id, name: id })); });
        this.faces = r.view?.faces || {};
        this.selected = r.view?.selected || [];
        this.browseItems = [];
        this.publicItems = [];
        this.publicOwner = null;
        this.dragUid = null;
        this.artVersion++;
        this.ui.dialogs.set([]);
        this.ui.menu.set(null);
        this.ui.preview.set(null);
        if (src.deck) {
            try {
                this.ui.deck.set(await this.ui.api('/decks/' + src.deck));
            }
            catch {
                this.ui.deck.set(null);
            }
        }
        else
            this.ui.deck.set(null);
        await this.restoreDisplay();
        this.ui.toast('Partita ripresa: ' + r.save.name);
    }
    finally {
        this.pending = false;
    } }
    deleteSaved(s: any) { this.ui.form('Eliminare ' + s.name + '?', [], {}, async () => { if (this.pending)
        return; this.pending = true; try {
        await this.ui.api('/practice/saves/' + encodeURIComponent(s.id), 'DELETE');
        this.savedGames = this.savedGames.filter(x => x.id !== s.id);
        if (this.savedInfo?.id === s.id)
            this.savedInfo = null;
        this.ui.close();
        this.ui.toast('Salvataggio eliminato');
    }
    finally {
        this.pending = false;
    } }, 'Elimina salvataggio'); }
    async startDeck(id: number) { this.setGhostCount(0); this.pending = true; await this.ui.run(async () => { const d = await this.ui.api('/decks/' + id); this.game = await this.ui.api('/decks/' + id + '/practice', 'POST'); this.savedInfo = null; if (this.game.loyalty_missing?.length)
        this.ui.toast("Loyalty non disponibile: " + this.game.loyalty_missing.join(", "), true); this.ui.deck.set(d); this.source = d; this.selected = []; this.faces = {}; await this.restoreDisplay(); }); this.pending = false; }
    async startTypical(ids: string[]) { this.setGhostCount(0); this.pending = true; await this.ui.run(async () => { this.game = await this.ui.api('/practice/typical', 'POST', { commanders: ids }); this.savedInfo = null; this.source = { name: this.game.deck_name, commanders: ids, format: "Commander", source: "EDHREC" }; this.ui.deck.set(null); this.selected = []; this.faces = {}; await this.restoreDisplay(); }); this.pending = false; }
    chooseDeck() { if (this.game) {
        this.ui.form('Terminare la partita e cambiare mazzo?', [], {}, () => { this.ui.close(); this.clearPractice(); }, 'Cambia mazzo');
        return;
    } this.clearPractice(); }
    clearPractice() { this.ui.expanded.set(false); this.game = null; this.savedInfo = null; this.ui.deck.set(null); this.selected = []; this.chosenCommanders = []; this.ui.run(() => this.ui.loadDecks()); }
    searchCommanders() { this.ui.run(async () => { const r = await this.ui.api('/typical/commanders' + params({ q: this.commanderQ, online: this.commanderOnline })); this.commanderRows = r.cards.map(card => ({ card })); }); }
    pickCommander(c: any) { if (this.chosenCommanders.some(x => x.id === c.id))
        return; this.chosenCommanders = this.chosenCommanders.length >= 2 ? [c] : [...this.chosenCommanders, c]; }
    async restoreDisplay() { const d = await this.ui.api("/practice/display"); this.zoom = d.zoom; this.battlefieldWidth = d.battlefield_width || 0; this.ui.expanded.set(d.expanded); }
    saveDisplay() { this.ui.run(() => this.ui.api("/practice/display", "PUT", { zoom: this.zoom, expanded: this.ui.expanded(), battlefield_width: this.battlefieldWidth })); }
    toggleExpanded() { this.ui.expanded.update(x => !x); this.saveDisplay(); window.scrollTo(0, 0); }
    get selectedPiece() { return (Object.values(this.game?.zones || {}).flat() as any[]).find(p => p.uid === this.selected.at(-1)); }
    get filteredBrowse() { return this.browseItems.filter(p => p.card.name.toLowerCase().includes(this.browseQ.toLowerCase())); }
    field(l: string) { return this.game.zones.Campo.filter(p => p.field_lane === l); }
    zone(p: any) { return Object.keys(this.game.zones).find(z => this.game.zones[z].some(x => x.uid === p.uid)) || 'Biblioteca'; }
    async act(action: string, extra: any = {}) { if (this.pending || (!this.game.configured && action !== 'reset'))
        return; this.pending = true; try {
        const old = this.game.active_index;
        this.game = await this.ui.api('/practice/action', 'POST', { action, ...extra });
        if (old !== this.game.active_index) {
            this.selected = [];
            this.faces = {};
            this.browseItems = [];
            this.publicItems = [];
            this.publicOwner = null;
            this.ui.dialogs.set([]);
            this.ui.menu.set(null);
            this.ui.preview.set(null);
        }
        if (this.publicOwner) {
            this.publicOwner = this.game.opponents.find((o: any) => o.id === this.publicOwner.id);
            this.publicItems = this.publicOwner?.zones[this.publicZoneName] || [];
        }
        this.selected = this.selected.filter(id => (Object.values(this.game.zones).flat() as any[]).some(p => p.uid === id));
        if (this.browseItems.length && this.ui.dialogs().some(d => d.template === this.browseTpl)) {
            this.browseItems = await this.ui.api("/practice/zone" + params({ zone: this.browseZone }));
        }
        return true;
    }
    catch (e: any) {
        this.ui.toast(e.message, true);
        return false;
    }
    finally {
        this.pending = false;
    } }
    async closeAct(a: string, x: any = {}) { if (await this.act(a, x))
        this.ui.close(); }
    keep() { const ids = this.game.bottom_due ? this.selected : []; this.act('keep', { selected: ids }).then(ok => { if (ok)
        this.selected = []; }); }
    clearSelection() { if (this.selected.length)
        this.selected = []; }
    clearBlank(e: MouseEvent) { const target = e.target; if (target instanceof Element && !target.closest('.piece,.ghost-card,.selected-card-panel,.multi-hand-tools,button,input,select,textarea,a,[role="button"]'))
        this.clearSelection(); }
    get handSelection() { return (this.game?.zones?.Mano || []).filter(p => this.selected.includes(p.uid)); }
    select(p: any, e?: MouseEvent) { const hand = this.zone(p) === 'Mano'; if (!this.game.turn && !hand)
        return; if (hand && (this.game.options.ctrl_persistent || e?.ctrlKey)) {
        const ids = this.handSelection.map(p => p.uid);
        this.selected = ids.includes(p.uid) ? ids.filter(x => x !== p.uid) : [...ids, p.uid];
    }
    else
        this.selected = [p.uid]; }
    randomLibrary(bottom: boolean) { const selected = this.handSelection.map(p => p.uid); if (selected.length)
        this.act('random_hand_library', { selected, bottom }).then(ok => { if (ok)
            this.selected = []; }); }
    quick(p: any) { if (!this.game.turn)
        return; if (['Mano', 'Comando'].includes(this.zone(p)))
        this.act('play', { uid: p.uid, auto_stack: true });
    else if (this.zone(p) === 'Campo')
        this.act('tap', { uid: p.uid }); }
    refreshCatalog() { return this.ui.refreshCards(Object.values(this.game?.zones || {}).flat() as any[]); }
    cardItems(p: any, visible?: any[]): MenuItem[] {
        const z = this.zone(p), uid = p.uid, items: MenuItem[] = [{ label: 'Visualizza carta e ruling', run: () => this.publicDetail(p, visible) }];
        if ((p.card.images?.length || 0) > 1)
            items.push({ label: 'Altra faccia', run: () => this.faces = { ...this.faces, [uid]: ((this.faces[uid] || 0) + 1) % p.card.images.length } });
        items.push(...this.ui.cardLinks({ card: p.card, token: p.token }));
        if (!this.game.turn)
            return items;
        if (['Mano', 'Comando'].includes(z))
            items.push({ label: 'Gioca / risolvi', run: () => this.act('play', { uid }) });
        if (z === 'Campo')
            items.push(...this.controlItems(p, this.game.active_index), ...this.attachmentMenu(p), { label: 'TAP / STAP', run: () => this.act('tap', { uid }) }, this.counterMenu(p), { label: 'Raggruppa con…', run: () => this.groupWith(p, this.game.zones.Campo) }, ...this.separationItems(p, this.game.zones.Campo), { label: 'Sposta nella griglia…', run: () => this.gridMove(p) }, ...(this.game.opponents.length ? [{ label: 'Attacca avversario', run: () => this.attack(uid) }] : []));
        if (z === 'Mano')
            items.push({ label: 'Scarta carta random dalla mano', run: () => this.act('discard_random') });
        for (const [i, s] of (p.token_choices || []).entries())
            items.push({ label: 'Crea pedina: ' + s.name + (s.pt ? ' ' + s.pt : ''), run: () => this.directToken(p, s, i) });
        items.push({ label: 'Crea pedina copia…', run: () => this.copyToken(p) }, { label: 'Cerca pedine associate…', run: () => this.tokens(p) }, this.moveItems(p));
        if (z === 'Mano' && this.handSelection.length > 1)
            items.unshift({ label: 'Sposta ' + this.handSelection.length + ' carte nel grimorio', children: [{ label: 'In cima · ordine casuale', run: () => this.randomLibrary(false) }, { label: 'In fondo · ordine casuale', run: () => this.randomLibrary(true) }] });
        if (p.token)
            items.push({ label: 'Ricarica immagine', run: () => this.act('retry_token', { uid }) });
        return items;
    }
    cardMenu(e: any, p: any, visible?: any[]) { if (!this.selected.includes(p.uid))
        this.selected = [p.uid]; this.ui.context(e, p.card.name + (this.isStolen(p) ? ' · Prop. ' + this.ownerLabel(p.owner_index) : ''), this.cardItems(p, visible)); }
    libraryMenu(e: any) { this.ui.context(e, 'Biblioteca · ' + this.game.library, [{ label: 'Pesca', run: () => this.act('draw') }, { label: 'Pesca N', run: () => this.number('draw', 'Pesca') }, { label: 'Macina', run: () => this.act('mill') }, { label: 'Macina N', run: () => this.number('mill', 'Macina') }, { label: 'Mescola', run: () => this.act('shuffle') }, { label: 'Apri zona', run: () => this.browse('Biblioteca') }]); }
    pileMenu(e: any, z: string) { const p = this.game.zones[z].at(-1); this.ui.context(e, z, [{ label: 'Apri zona', run: () => this.browse(z) }, ...(p ? this.cardItems(p) : [])]); }
    browse(z: string) { this.ui.run(async () => { this.browseZone = z; this.browseItems = await this.ui.api('/practice/zone' + params({ zone: z })); this.browseQ = ''; this.ui.open(z + ' · consulta carte', this.browseTpl); }); }
    number(a: string, label: string, extra: any = {}, min = 1) { this.ui.form(label, [{ key: 'number', label: 'Quantità', type: 'number', min, max: 1000 }], { number: min === 0 ? 1 : min }, async (v) => { if (!Number.isInteger(v.number) || v.number < min)
        throw Error('Quantità non valida'); await this.closeAct(a, { ...extra, number: v.number }); }, label); }
    attack(uid: number) { const opponents = this.game.opponents; this.ui.form('Attacca avversario', [{ key: 'target', label: 'Bersaglio', type: 'select', values: opponents.map((o: any) => o.label) }, { key: 'number', label: 'Danni', type: 'number', min: 0, max: 1000 }], { target: opponents[0]?.label, number: 1 }, v => this.closeAct('attack', { uid, target: opponents.find((o: any) => o.label === v.target)?.id, number: v.number }), 'Attacca'); }
    life(who: string, label = who) { this.ui.form('Punti vita · ' + label, [{ key: 'number', label: 'Variazione (+ / −)', type: 'number', min: -1000, max: 1000 }], { number: 1 }, v => this.closeAct('life', { target: who, number: v.number })); }
    counterMenu(p: any, opponent = false): MenuItem { const action = opponent ? 'opponent_counter' : 'counter'; const names = [...new Set(['+1/+1', '-1/-1', 'Loyalty', 'Charge', 'Shield', 'Stun', 'Poison', 'Oil', 'Flying', 'Trample', 'Deathtouch', ...Object.keys(p.counters || {})])]; return { label: 'Aggiungi segnalini', children: [...names.map(name => ({ label: '+1 · ' + name, run: () => this.act(action, { uid: p.uid, name, number: 1 }) })), { label: 'Custom…', run: () => this.counter(p, opponent) }] }; }
    copyToken(p: any) { this.ui.form('Crea pedina copia · ' + p.card.name, [{ key: 'number', label: 'Quantità', type: 'number', min: 1, max: 100 }], { number: 1 }, v => this.closeAct('copy_token', { uid: p.uid, number: v.number }), 'Crea'); }
    libraryItems(p: any, opponent = false, o?: any): MenuItem { const action = opponent ? 'opponent_move' : 'move'; return { label: 'Sposta nel grimorio', children: [{ label: 'In cima', run: () => this.act(action, { uid: p.uid, target: 'Biblioteca' }) }, { label: 'In fondo', run: () => this.act(action, { uid: p.uid, target: 'Biblioteca', bottom: true }) }, { label: 'Posizione dalla cima…', run: () => this.libraryPosition(p, false, o) }, { label: 'Posizione dal fondo…', run: () => this.libraryPosition(p, true, o) }] }; }
    libraryPosition(p: any, bottom: boolean, o?: any) { const owner = p.owner_index, active = this.game.active_index, ownerView = this.game.opponents.find((x: any) => +x.id.slice(1) === owner); const size = (owner === active || owner == null && !o ? this.game.library : ownerView?.library ?? o?.library ?? this.game.library) + (this.zone(p) === 'Biblioteca' && !o ? 0 : 1); this.ui.form('Posizione ' + (bottom ? 'dal fondo' : 'dalla cima') + ' · ' + p.card.name, [{ key: 'position', label: 'Posizione (1 = ' + (bottom ? 'ultima' : 'prima') + ' carta)', type: 'number', min: 1, max: size }], { position: 1 }, v => this.closeAct('library_position', { uid: p.uid, position: v.position, bottom }), 'Sposta'); }
    moveItems(p: any): MenuItem { const z = this.zone(p); return { label: 'Sposta in…', children: [...['Campo', 'Mano', 'Cimitero', 'Esilio', ...(p.commander ? ['Comando'] : [])].filter(target => target !== z).map(target => ({ label: target, run: () => this.act('move', { uid: p.uid, target }) })), this.libraryItems(p)] }; }
    counter(p: any, opponent = false) { this.ui.form('Segnalini · ' + p.card.name, [{ key: 'name', label: 'Tipo di segnalino' }, { key: 'number', label: 'Variazione (+ / −)', type: 'number', min: -1000, max: 1000 }], { name: Object.keys(p.counters)[0] || '+1/+1', number: 1 }, v => this.closeAct(opponent ? 'opponent_counter' : 'counter', { uid: p.uid, ...v })); }
    move(p: any) { const options = ['Campo', 'Mano', 'Cimitero', 'Esilio', 'Cima biblioteca', 'Fondo biblioteca', ...(p.commander ? ['Comando'] : [])]; this.ui.form('Sposta ' + p.card.name, [{ key: 'target', label: 'Zona', type: 'select', values: options }], { target: options[0] }, async (v) => { await this.closeAct('move', { uid: p.uid, target: v.target.includes('biblioteca') ? 'Biblioteca' : v.target, bottom: v.target === 'Fondo biblioteca' }); }); }
    token() { this.ui.form('Crea pedina', [{ key: 'name', label: 'Nome' }, { key: 'kind', label: 'Tipo' }, { key: 'pt', label: 'Forza / costituzione' }, { key: 'number', label: 'Quantità', type: 'number', min: 1, max: 100 }], { name: '', kind: 'Token Creature', pt: '1/1', number: 1 }, v => this.closeAct('token', v), 'Crea'); }
    tokens(p: any) { this.ui.run(async () => { this.tokenUid = p.uid; this.tokenSpecs = await this.ui.api('/practice/tokens' + params({ uid: p.uid })); this.ui.open('Pedine associate', this.tokensTpl); }); }
    directToken(p: any, s: any, index: number) { this.ui.form('Crea ' + s.name, [{ key: 'number', label: 'Quantità', type: 'number', min: 1, max: 100 }, { key: 'pt', label: 'Forza / costituzione' }], { number: s.qty || 1, pt: s.pt || '' }, v => this.closeAct('related_token', { uid: p.uid, spec: index, ...v }), 'Crea'); }
    related(s: any, index: number) { this.ui.form('Crea ' + s.name, [{ key: 'number', label: 'Quantità', type: 'number', min: 1, max: 100 }, { key: 'pt', label: 'Forza / costituzione' }], { number: s.qty || 1, pt: s.pt || '' }, async (v) => { if (await this.act('related_token', { uid: this.tokenUid, spec: index, ...v })) {
        this.ui.close();
        this.ui.close();
    } }, 'Crea'); }
    options() { const labels: any = { draw_first: 'Pesca quando tieni la mano', auto_draw: 'Pesca ad inizio turno', free_mulligan: 'Primo mulligan gratuito', show_mana: 'Mostra barra mana manuale', show_actions: 'Mostra barra azioni carta', show_card_names: 'Mostra nomi sovrapposti alle carte sul campo', ctrl_persistent: 'CTRL persistente (selezione multipla senza tenere premuto CTRL)' }; this.ui.form('Opzioni tavolo di prova', Object.keys(labels).map(key => ({ key, label: labels[key], type: 'checkbox' })), this.game.options, v => this.closeAct('options', { options: v })); }
    reset() { this.ui.form('Ricominciare da una nuova mano?', [], {}, async () => { if (await this.act('reset')) {
        this.savedInfo = null;
        this.selected = [];
        this.faces = {};
        this.setGhostCount(0);
        this.artVersion++;
        this.ui.close();
    } }, 'Ricomincia'); }
    changeZoom(delta: number) { const sizes = [90, 110, 130, 150, 170, 190, 220]; let i = this.zoom ? sizes.indexOf(this.zoom) : 2; this.zoom = sizes[Math.max(0, Math.min(sizes.length - 1, i + delta))]; this.saveDisplay(); }
    async retryImages() { this.artVersion++; for (const p of this.game.zones.Campo.filter(p => p.token && p.card.art_status === 'unavailable'))
        await this.act('retry_token', { uid: p.uid }); }
    drag(e: DragEvent, p: any) { if (!this.game.turn || p.attached_to || (p.owner !== undefined && p.owner !== this.game.active_index)) {
        e.preventDefault();
        return;
    } const r = (e.currentTarget as HTMLElement).getBoundingClientRect(); this.dragOffsetX = e.clientX - r.left; this.dragOffsetY = e.clientY - r.top; this.dragUid = p.uid; e.dataTransfer?.setData('text/plain', String(p.uid)); if (e.dataTransfer)
        e.dataTransfer.effectAllowed = 'move'; }
    allowDrop(e: DragEvent) { if (this.dragUid !== null)
        e.preventDefault(); }
    drop(e: DragEvent, target: string, lane?: string) { e.preventDefault(); if (this.dragUid === null)
        return; const uid = this.dragUid; this.dragUid = null; const p = (Object.values(this.game.zones).flat() as any[]).find(p => p.uid === uid); if (!p)
        return; this.act(target === 'Campo' && ['Mano', 'Comando'].includes(this.zone(p)) ? 'play' : 'move', { uid, target, lane }); }
    @HostListener('document:keydown', ['$event'])
    key(e: KeyboardEvent) { if (this.ui.page() !== 'practice')
        return; if (e.key === 'Escape' && this.ui.expanded() && !this.ui.dialogs().length && !this.ui.menu()) {
        this.toggleExpanded();
        return;
    } if (e.repeat || this.ui.dialogs().length || this.ui.menu() || this.ui.page() !== 'practice' || !this.game || !this.game.configured || ['INPUT', 'SELECT', 'TEXTAREA'].includes((e.target as HTMLElement)?.tagName) || (e.target as HTMLElement)?.isContentEditable || e.ctrlKey || e.altKey || e.metaKey)
        return; const k = e.key.toLowerCase(); if (!this.game.turn) {
        if (k === 'k') {
            e.preventDefault();
            this.keep();
        }
        else if (k === 'm' && e.shiftKey) {
            e.preventDefault();
            this.act('mulligan');
        }
        return;
    } const p = this.selectedPiece; const a: Record<string, string> = { ' ': 'turn', n: 'turn', d: 'draw', m: 'mill', u: 'untap', e: 'phase', r: 'discard_random', s: 'shuffle' }; if (a[k] && !e.shiftKey) {
        e.preventDefault();
        this.act(a[k]);
        return;
    } if (k === 'o') {
        e.preventDefault();
        this.token();
        return;
    } if (!p)
        return; const z = this.zone(p), uid = p.uid, actions: Record<string, () => void> = { t: () => { if (z === 'Campo')
            this.act('tap', { uid }); }, p: () => { if (['Mano', 'Comando'].includes(z))
            this.act('play', { uid }); }, g: () => this.act('move', { uid, target: 'Cimitero' }), x: () => this.act('move', { uid, target: 'Esilio' }), h: () => this.act('move', { uid, target: 'Mano' }), f: () => { if (p.card.images?.length > 1)
            this.faces = { ...this.faces, [uid]: ((this.faces[uid] || 0) + 1) % p.card.images.length }; }, c: () => { if (z === 'Campo')
            this.counter(p); }, a: () => { if (z === 'Campo' && this.game.opponents.length)
            this.attack(uid); } }; if (actions[k] && !e.shiftKey) {
        e.preventDefault();
        actions[k]();
    } }
}
