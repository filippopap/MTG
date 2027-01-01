import { CommonModule } from '@angular/common';
import { Component, OnDestroy, OnInit, effect, inject, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { VIEWS } from '@core/config/studio.constants';
import { Studio } from '@core/services/studio.service';
import { CardSearchRequest } from '@shared/utils/card-search-query';
import { AdvancedCardSearch } from '@shared/components/advanced-card-search/advanced-card-search.component';
import { Details } from '@shared/components/card-details/card-details.component';
import { Cards } from '@shared/components/card-list/card-list.component';
import { Mana } from '@shared/components/mana/mana.component';
import { canCommand, matches } from '@shared/utils/card-utils';
import { params } from '@shared/utils/http-utils';
@Component({ selector: 'studio-research', standalone: true, imports: [CommonModule, FormsModule, Cards, Details, Mana, AdvancedCardSearch], templateUrl: './research.component.html' })
export class Research implements OnInit, OnDestroy {
    ui = inject(Studio);
    q = '';
    order = 'edhrec';
    direction = 'asc';
    advanced = false;
    applyAdvanced(request:CardSearchRequest){this.q=request.query;this.order=request.order;this.direction=request.direction;this.advanced=false;void this.search();}
    view = 'Elenco dettagliato';
    views = VIEWS;
    results: any[] = [];
    selected: any;
    detailsExpanded = false;
    data: any;
    tab = 'commanders';
    next: number | null = null;
    searching = false;
    searched = false;
    loading = false;
    seq = 0;
    searchSeq = 0;
    searchCols = ['#0', 'Nome', 'Tipo', 'Cardmarket €', 'Game Changer'];
    commanderCols = ['Identità', 'Nome', 'Mazzi', 'Inclusione %', 'Cardmarket €'];
    detailSequence: any[] = [];
    canCommand = canCommand;
    constructor() { effect(() => { const seed = this.ui.researchSeed(); untracked(() => { if (seed && this.selected?.card?.id !== seed.id) {
        this.q = seed.name;
        this.open({ card: seed });
    } }); }); }
    async ngOnInit() { const seed = this.ui.researchSeed(); if (seed) {
        this.q = seed.name;
        this.open({ card: seed });
    } try {
        this.view = await this.ui.getView('card_research', this.view);
    }
    catch { } }
    ngOnDestroy() { this.seq++; this.searchSeq++; this.ui.preview.set(null); }
    async search(more = false) { if (this.searching)
        return; const seq = ++this.searchSeq; this.searching = true; try {
        const r = await this.ui.api('/research/search' + params({ q: this.q, order: this.order, direction:this.direction, page: more ? this.next : 0, online: true }));
        if (seq !== this.searchSeq)
            return;
        this.results = more ? [...this.results, ...r.cards] : r.cards;
        this.next = r.next;
        this.searched = true;
        if (!more && this.results.length === 1)
            this.open(this.results[0], false, false, this.results);
    }
    catch (e: any) {
        this.ui.toast(e.message, true);
    }
    finally {
        this.searching = false;
    } }
    async open(e: any, force = false, fromNavigation = false, rows?: any[]) { if (e.partners?.length) {
        this.partnerMenu(e);
        return;
    } if (e.card?.unresolved || !e.card?.id) {
        this.q = e.name || e.card?.name;
        this.search();
        return;
    } const seq = ++this.seq; this.selected = e; if (!force && !fromNavigation)
        this.detailSequence = rows || this.ui.sequenceFor(e); if (!force && matchMedia("(max-width: 899px)").matches)
        this.detailsExpanded = true; this.ui.researchSeed.set(e.card); this.data = null; this.loading = true; try {
        const r = await this.ui.api('/cards/' + encodeURIComponent(e.card.id) + '/research' + params({ force }));
        if (seq === this.seq)
            this.data = r;
    }
    catch (e: any) {
        if (seq === this.seq)
            this.ui.toast(e.message, true);
    }
    finally {
        if (seq === this.seq)
            this.loading = false;
    } }
    partnerMenu(e: any, event?: any) { this.ui.context(event || { clientX: innerWidth / 2, clientY: innerHeight / 2 }, e.name || e.card.name, e.partners.map((p: any) => ({ label: 'Esplora ' + p.name, run: () => this.open({ card: p }) }))); }
    showDetails(e: any) { if (e.partners?.length)
        this.partnerMenu(e);
    else
        this.ui.detail(e); }
    menu(x: any) { if (x.entry.partners?.length) {
        this.partnerMenu(x.entry, x.event);
        return;
    } this.ui.context(x.event, x.entry.card?.name || x.entry.name, [{ label: 'Esplora carta', run: () => this.open(x.entry) }, ...(this.ui.canCollect(x.entry.card) ? [{ label: 'Aggiungi alla collezione', run: () => this.ui.addToCollection(x.entry) }] : []), { label: 'Dettagli e ruling', run: () => this.ui.detail(x.entry), disabled: !!x.entry.card?.unresolved }]); }
}
