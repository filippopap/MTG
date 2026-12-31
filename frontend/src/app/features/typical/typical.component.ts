import { CommonModule } from '@angular/common';
import { Component, ElementRef, HostListener, OnInit, ViewChild, effect, inject, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { LAYOUTS, TYPES, VIEWS } from '@core/config/studio.constants';
import { Studio } from '@core/services/studio.service';
import { Cards } from '@shared/components/card-list/card-list.component';
import { Compare } from '@shared/components/deck-compare/deck-compare.component';
import { Mana } from '@shared/components/mana/mana.component';
import { TagFilter } from '@shared/components/tag-filter/tag-filter.component';
import { LayoutDialog } from '@shared/dialogs/layout/layout-dialog.component';
import { matches, needsCommanderChoice, typeMatch } from '@shared/utils/card-utils';
import { COLOR_IDENTITIES, identityName } from '@shared/utils/color-identities';
import { compactSummary, listValue } from '@shared/utils/deck-value';
import { params } from '@shared/utils/http-utils';
import { TagSelection, matchesTags } from '@shared/utils/tag-selection';
@Component({ selector: 'studio-typical', standalone: true, imports: [CommonModule, FormsModule, Cards, Mana, TagFilter, LayoutDialog, Compare], templateUrl: './typical.component.html' })
export class Typical implements OnInit {
    compactSummary(rows: any[], columns: string[]) { return compactSummary(this.ui.pricedRows(rows), columns); }
    ui = inject(Studio);
    views = VIEWS;
    layouts = LAYOUTS;
    types = TYPES;
    tab = 'search';
    q = '';
    online = true;
    commanders: any[] = [];
    searchRows: any[] = [];
    similar: any;
    searchView = 'Elenco dettagliato';
    similarView = 'Elenco dettagliato';
    similarFilter = 'Tutti';
    filters = ['Tutti', 'Stessa identità', 'Colori condivisi', 'EDHREC'];
    picked: any;
    status = '';
    similarStatus = 'Seleziona un comandante';
    data: any;
    cardQ = '';
    type = 'Tutte';
    searchCols = ['Nome', 'Identità', '#0', 'Tipo', 'Cardmarket €'];
    similarCols = ['Nome', 'Identità', 'Affinità', 'Tag', 'Fonte', 'Cardmarket €'];
    seq = 0;
    loadingKey = '';
    constructor() { effect(() => { const seed = this.ui.typicalSeed(); untracked(() => { if (seed.map(c => c.id).join() !== this.ids.join()) {
        this.commanders = [...seed];
        this.data = null;
        this.similar = null;
        this.loadingKey = '';
        this.seq++;
        if (this.tab === 'similar')
            this.findSimilar();
        this.maybeAutoLoad();
    } }); }); }
    ngOnInit() { this.commanders = [...this.ui.typicalSeed()]; this.maybeAutoLoad(); this.ui.run(async () => { this.searchView = await this.ui.getView("typical_search", this.searchView); this.similarView = await this.ui.getView("typical_similar", this.similarView); }); }
    get ids() { return this.commanders.map(c => c.id); }
    get similarRows() { return (this.similar?.rows || []).filter(r => !(this.similarFilter === 'Stessa identità' && !r.same_identity || this.similarFilter === 'Colori condivisi' && !r.shared_colors || this.similarFilter === 'EDHREC' && !r.edhrec)); }
    get deckValue() { return listValue((this.data?.entries || []).map(e => ({ ...e, card: this.ui.currentCard(e.card) }))); }
    get visibleValue() { return listValue(this.detailList.map(e => ({ ...e, card: this.ui.currentCard(e.card) }))); }
    get total() { return this.data?.entries.reduce((a, e) => a + e.quantity, 0) || 0; }
    get detailList() { return [...new Map<string, any>(this.groups.flatMap(g => g.rows).map(e => [e.zone + ':' + e.card.id, e])).values()]; }
    maybeAutoLoad() { if (this.commanders.length === 2 || this.commanders.length === 1 && !needsCommanderChoice(this.commanders[0]))
        this.load(); }
    tagFilter: TagSelection = { labels: [], mode: 'OR' };
    get tagOptions(): string[] { return [...new Set<string>((this.data?.entries || []).flatMap((e: any) => this.ui.currentCard(e.card)?.role_tags || []))].sort((a, b) => a.localeCompare(b)); }
    tagGroups() { const groups = new Map<string, string[]>(); const original = new Map<string, number>(); for (const g of this.data.groups)
        for (const id of g.ids)
            if (!original.has(id))
                original.set(id, original.size); const entries = [...this.data.entries].sort((a, b) => (original.get(a.zone + ':' + a.card.id) ?? 0) - (original.get(b.zone + ':' + b.card.id) ?? 0)); for (const e of entries) {
        const tags = this.ui.currentCard(e.card)?.role_tags || [];
        for (const t of tags.length ? tags : ['Senza etichetta']) {
            const k = (e.zone === 'Comandante' ? 'Commander · ' : '') + t;
            groups.set(k, [...(groups.get(k) || []), e.zone + ':' + e.card.id]);
        }
    } return [...groups.entries()].sort((a, b) => a[0].localeCompare(b[0])).map(([label, ids]) => ({ label, ids })); }
    get groups() { if (!this.data)
        return []; const map = new Map(this.data.entries.map(e => [e.zone + ':' + e.card.id, e])); const groups = this.data.layout.group === 'Etichetta' ? this.tagGroups() : this.data.groups; return groups.map(g => ({ ...g, rows: this.ui.sortPriceRows(g.ids.map(id => map.get(id)).filter(e => e && matches(e, this.cardQ) && typeMatch(e.card, this.type) && matchesTags(this.ui.currentCard(e.card), this.tagFilter)), this.data.layout) })).filter(g => g.rows.length); }
    @ViewChild('identityMenu')
    identityMenu?: ElementRef<HTMLDetailsElement>;
    randomColors = 'any';
    randomBusy = false;
    identityGroups = COLOR_IDENTITIES;
    identityName = identityName;
    @HostListener('window:resize')
    positionIdentity() { const menu = this.identityMenu?.nativeElement; if (!menu?.open)
        return; const panel = menu.querySelector<HTMLElement>('.identity-options'); if (!panel)
        return; const rect = menu.getBoundingClientRect(); const width = panel.offsetWidth; const left = Math.max(8, Math.min(rect.left, window.innerWidth - width - 8)); panel.style.left = (left - rect.left) + 'px'; panel.style.right = 'auto'; }
    @HostListener('document:click', ['$event'])
    dismissIdentity(e: MouseEvent) { const menu = this.identityMenu?.nativeElement; if (menu?.open && !menu.contains(e.target as Node))
        this.closeIdentity(); }
    closeIdentity(focus = false) { const menu = this.identityMenu?.nativeElement; if (menu) {
        menu.open = false;
        if (focus)
            menu.querySelector('summary')?.focus();
    } }
    selectIdentity(value: string) { this.randomColors = value; this.closeIdentity(true); }
    randomCommander() { this.randomBusy = true; this.ui.run(async () => { try {
        const r = await this.ui.api('/typical/random' + params({ colors: this.randomColors }));
        this.searchRows = [{ card: r.card }];
        this.picked = this.searchRows[0];
        this.status = 'Comandante casuale · Scryfall · ' + (r.card.colors || 'C');
    }
    finally {
        this.randomBusy = false;
    } }); }
    search() { this.status = 'Ricerca comandanti…'; this.ui.run(async () => { const r = await this.ui.api('/typical/commanders' + params({ q: this.q, online: this.online })); this.searchRows = r.cards.map(card => ({ card })); this.status = r.cards.length + ' risultati'; this.picked = null; }); }
    findSimilar() { if (!this.commanders.length) {
        this.similar = null;
        this.similarStatus = 'Seleziona un comandante nella ricerca';
        return;
    } this.similarStatus = 'Ricerca meccaniche in comune…'; this.ui.run(async () => { const r = await this.ui.api('/typical/similar' + params({ commanders: this.ids, online: this.online })); this.similar = r; this.similarStatus = r.source + ' · ' + r.mechanics.join(' · ') + ' · ' + r.total + ' risultati'; this.picked = null; }); }
    choose(c: any, partner = false) { if (partner && (!this.commanders.length || this.commanders[0].id === c.id)) {
        this.ui.toast('Seleziona prima un altro comandante', true);
        return;
    } this.commanders = partner ? [this.commanders[0], c] : [c]; this.ui.typicalSeed.set(this.commanders); this.data = null; this.similar = null; this.loadingKey = ''; this.seq++; if (this.tab === 'similar')
        this.findSimilar(); this.maybeAutoLoad(); }
    menu(x: any) { const c = x.entry.card; this.picked = x.entry; this.ui.context(x.event, c.name, [{ label: 'Imposta comandante', run: () => this.choose(c) }, { label: '+ Partner', run: () => this.choose(c, true) }, { label: 'Dettagli e ruling', run: () => this.ui.detail(x.entry) }]); }
    cardMenu(x: any) { this.ui.context(x.event, x.entry.card.name, [{ label: 'Dettagli e ruling', run: () => this.ui.detail(x.entry) }]); }
    async refreshPrices() { const d = this.data; await this.ui.refreshCards(d.entries); if (this.data === d)
        this.load(); }
    layoutField(k: string, v: string) { this.ui.run(async () => { await this.ui.api("/typical/layout", "PUT", { ...this.data.layout, [k]: v, columns: this.data.columns }); this.load(); }); }
    load(force = false) { const commanders = this.ids, key = commanders.join(); if (!key || this.loadingKey === key && !force)
        return; const seq = ++this.seq; this.loadingKey = key; this.ui.run(async () => { try {
        this.ui.toast('Caricamento mazzo tipico…');
        const r = await this.ui.api('/typical' + params({ commanders, force }));
        if (seq === this.seq)
            this.data = r;
    }
    finally {
        if (seq === this.seq)
            this.loadingKey = '';
    } }); }
    test() { this.ui.requestPractice({ commanders: this.ids }); }
    save() { const d = this.data; this.ui.form(this.ui.auth() ? 'Salva nei miei mazzi' : 'Salva nei mazzi Community', [{ key: 'name', label: 'Nome del mazzo' }], { name: d.name }, async (v) => { await this.ui.api('/typical/save', 'POST', { name: v.name, entries: d.entries.map(e => ({ card_id: e.card.id, zone: e.zone, quantity: e.quantity })) }); this.ui.close(); this.ui.toast('Mazzo salvato nella Dashboard'); }); }
}
