import { CommonModule } from '@angular/common';
import { Component, Input, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { TYPES, VIEWS, ZONES } from '@core/config/studio.constants';
import { Studio } from '@core/services/studio.service';
import { ManaSimulation } from './mana-simulation.component';
import { Cards } from '@shared/components/card-list/card-list.component';
import { ChartBars } from '@shared/components/chart-bars/chart-bars.component';
import { typeMatch } from '@shared/utils/card-utils';
import { chartRows } from '@shared/utils/chart-utils';
import { params } from '@shared/utils/http-utils';
@Component({ selector: 'studio-statistics', standalone: true, imports: [CommonModule, FormsModule, Cards, ChartBars, ManaSimulation], templateUrl: './statistics.component.html' })
export class Statistics implements OnInit {
    @Input() section: "local"|"history"|"edhrec" = "local";
    ngOnInit(){if(this.section==="history")this.openChanges();else if(this.section==="edhrec")this.tab("comparison");else this.loadMana();}
    @Input()
    deck: any;
    ui = inject(Studio);
    mode = 'local';
    data: any;
    loading = false;
    status = '';
    views = VIEWS;
    types = TYPES;
    presence = ['Tutte', 'Già nel mazzo', 'Suggerite assenti', 'Mie carte senza dato EDHREC'];
    curve = [0, 1, 2, 3, 4, 5, 6, 7];
    chartRows = chartRows;
    colorKeys = ['W', 'U', 'B', 'R', 'G', 'C'];
    changeZone = '';
    changeKind = '';
    changeZones = Object.keys(ZONES);
    changes: any[] = [];
    nextChange: number | null = null;
    changesLoading = false;
    changeSeq = 0;
    get roleRows() { return Object.entries(this.metrics?.role_tags || {}).map(([label, value]) => ({ label, value: Number(value), color: "#e8c34b" })).sort((a, b) => b.value - a.value || a.label.localeCompare(b.label)); }
    get manaRows() { return this.curve.map(i => ({ label: i === 7 ? '7+' : String(i), value: Number(this.metrics.curve[i] || 0) })); }
    openChanges() { this.mode = 'changes'; this.loadChanges(); }
    loadChanges(more = false) { const seq = ++this.changeSeq; this.changesLoading = true; if (!more) {
        this.changes = [];
        this.nextChange = null;
    } this.ui.run(async () => { try {
        const r = await this.ui.api('/decks/' + this.deck.id + '/changes' + params({ zone: this.changeZone, kind: this.changeKind, before: more ? this.nextChange : null }));
        if (seq === this.changeSeq) {
            this.changes = more ? [...this.changes, ...r.changes] : r.changes;
            this.nextChange = r.next_before;
        }
    }
    finally {
        if (seq === this.changeSeq)
            this.changesLoading = false;
    } }); }
    manaTurn:number|null=null;
    manaTapped=false;
    manaFirstDraw=true;
    manaLoading=false;
    manaError='';
    manaResult:any=null;
    private manaSeq=0;
    async loadMana(){
        const seq=++this.manaSeq;this.manaLoading=true;this.manaError='';this.manaResult=null;
        try{
            const data=await this.ui.api('/decks/'+this.deck.id+'/mana-probabilities'+params({
                turn:this.manaTurn,exclude_tapped:this.manaTapped,first_draw:this.manaFirstDraw}));
            if(seq===this.manaSeq)this.manaResult=data;
        }catch(e:any){if(seq===this.manaSeq)this.manaError=e.message;}
        finally{if(seq===this.manaSeq)this.manaLoading=false;}
    }
    readonly manaTurns=Array.from({length:12},(_,i)=>i+1);
    scope = 'Deck';
    scopes = ['Deck', 'Tutte le zone', ...Object.keys(ZONES)];
    zoneNames: any = ZONES;
    localData: any;
    get metrics() { return this.localData?.metrics || this.deck.metrics; }
    get value() { return this.localData?.value || this.deck.value; }
    changeScope(scope: string) { this.scope = scope; this.ui.run(async () => { const r = await this.ui.api('/decks/' + this.deck.id + '/statistics' + params({ scope })); if (this.scope === scope)
        this.localData = r; }); }
    breakdown = [{ key: 'types', label: 'Tipi' }, { key: 'zones', label: 'Zone' }, { key: 'rarities', label: 'Rarità' }, { key: 'missing', label: 'Carte mancanti' }];
    allColumns = ['Nome', 'Inclusione %', 'Lift ×', 'Sinergia %', 'Mazzi', 'Nel mazzo', 'Possedute', 'Categoria', 'Tipo', 'Cardmarket €', 'Game Changer', 'Foil €', 'Stampa', 'Rarità', 'MV'];
    states: any = { comparison: { query: '', type: 'Tutte', presence: 'Tutte', view: 'Elenco dettagliato', selected: null, columns: this.allColumns.slice(0, 11) }, suggestions: { query: '', type: 'Tutte', presence: 'Tutte', view: 'Elenco dettagliato', selected: null, columns: this.allColumns.slice(0, 11).filter(c => c !== 'Nel mazzo') } };
    get availableColumns() { return this.mode === "suggestions" ? this.allColumns.filter(c => c !== "Nel mazzo") : this.allColumns; }
    get state() { return this.states[this.mode]; }
    get commanderNames() { return this.deck.entries.filter(e => e.zone === 'Comandante').map(e => e.card.name).join(' / '); }
    get tags() { return this.data?.tags?.map(x => x[0] + ' (' + x[1] + ')').join(' · ') || ''; }
    get rows() { const s = this.state; return (this.data?.[this.mode] || []).filter(r => r.name.toLowerCase().includes(s.query.toLowerCase()) && typeMatch(r.card, s.type) && (this.mode === 'suggestions' || s.presence === 'Tutte' || s.presence === 'Già nel mazzo' && r.in_deck || s.presence === 'Suggerite assenti' && !r.in_deck || s.presence === 'Mie carte senza dato EDHREC' && r.in_deck && r.pct == null)); }
    peak(v: any) { return Math.max(1, ...Object.values(v || {}).map(Number)); }
    tab(mode: string) { this.mode = mode; if (!this.data && !this.loading)
        this.fetch(); }
    fetch(force = false) { if (this.loading)
        return; this.loading = true; this.ui.run(async () => { try {
        this.data = await this.ui.api('/decks/' + this.deck.id + '/edhrec' + params({ force }));
        for (const key of ['comparison', 'suggestions']) {
            this.states[key].view = this.data.views?.[key] || 'Elenco dettagliato';
            if (this.data.columns?.[key])
                this.states[key].columns = this.data.columns[key];
        }
    }
    catch (e: any) {
        this.status = e.message;
        throw e;
    }
    finally {
        this.loading = false;
    } }); }
    changeView(view: string) { this.state.view = view; this.ui.run(() => this.ui.api('/edhrec/view', 'PUT', { mode: this.mode, view })); }
    toggle(c: string, e: Event) { this.state.columns = (e.target as HTMLInputElement).checked ? this.allColumns.filter(x => x === c || this.state.columns.includes(x)) : this.state.columns.filter(x => x !== c); this.ui.run(() => this.ui.api('/edhrec/columns', 'PUT', { mode: this.mode, columns: this.state.columns })); }
    menu(x: any) { this.state.selected = x.entry; this.ui.context(x.event, x.entry.name, [{ label: 'Dettagli carta e ruling', run: () => this.ui.detail(x.entry), disabled: !x.entry.card }, ...(this.mode === 'suggestions' ? [{ label: '+ Aggiungi al Main', disabled: !this.deck.editable, run: () => this.add(x.entry) }] : [])]); }
    add(e: any) { this.ui.run(async () => { if (!e.card)
        return; const d = await this.ui.api('/decks/' + this.deck.id + '/entries', 'PUT', { card_id: e.card.id, zone: 'Mazzo', quantity: 1 }); this.ui.deck.set(d); this.deck = d; this.localData = null; this.scope = "Deck"; this.data.suggestions = this.data.suggestions.filter(x => x.name !== e.name); const r = this.data.comparison.find(x => x.name === e.name); if (r)
        r.in_deck = 1; this.states.suggestions.selected = null; this.ui.toast('Carta aggiunta'); }); }
}
