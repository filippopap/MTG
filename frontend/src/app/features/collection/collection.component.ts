import { CommonModule } from '@angular/common';
import { Component, OnDestroy, OnInit, TemplateRef, ViewChild, effect, inject, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { VIEWS } from '@core/config/studio.constants';
import { Studio } from '@core/services/studio.service';
import { Cards } from '@shared/components/card-list/card-list.component';
import { ImportDialog } from '@shared/dialogs/import/import-dialog.component';
import { AddCardSearch } from '@shared/components/add-card-search/add-card-search.component';
import { AdvancedCardSearch } from '@shared/components/advanced-card-search/advanced-card-search.component';
import { CardSearchRequest } from '@shared/utils/card-search-query';
import { listValue } from '@shared/utils/deck-value';
import { params } from '@shared/utils/http-utils';
@Component({ selector: 'studio-collection', standalone: true, imports: [CommonModule, FormsModule, Cards, AddCardSearch, AdvancedCardSearch, ImportDialog], templateUrl: './collection.component.html' })
export class Collection implements OnInit, OnDestroy {
    ui = inject(Studio);
    query = '';
    order = 'name';
    direction = 'asc';
    applyAdvanced(request:CardSearchRequest) { this.query=request.query;this.order=request.order;this.direction=request.direction;this.ui.close();this.load(); }
    view = 'Elenco dettagliato';
    views = VIEWS;
    rows: any[] = [];
    next: number | null = null;
    status = 'Caricamento…';
    pending = false;
    seq = 0;
    loadingAll = false;
    refreshing = false;
    activeQuery = '';
    private stats: any[] = [];
    get columns() { return ['#0', 'Nome', 'Tipo', ...(this.ui.auth() ? ['Possedute'] : []), 'Cardmarket €', 'Game Changer']; }
    ;
    rankQ = '';
    rankOwned = true;
    rankView = 'Elenco dettagliato';
    rankRows: any[] = [];
    rankStatus = '';
    rankNext: number | null = null;
    rankCols = ['Nome', 'Identità', 'Mazzi', 'Tag', 'Fonte', 'Cardmarket €'];
    @ViewChild('importTpl')
    importTpl!: TemplateRef<any>;
    @ViewChild('lotTpl')
    lotTpl!: TemplateRef<any>;
    @ViewChild('rankingTpl')
    rankingTpl!: TemplateRef<any>;
    private lastCollectionRevision = this.ui.collectionRevision();
    constructor() { effect(() => { const revision = this.ui.collectionRevision(); if (revision !== this.lastCollectionRevision) {
        this.lastCollectionRevision = revision;
        untracked(() => this.load());
    } }); }
    ngOnInit() { this.rankOwned = this.ui.auth(); this.ui.run(async () => { this.view = await this.ui.getView("collection", this.view); this.rankView = await this.ui.getView("ranking", this.rankView); }); this.load(); }
    ngOnDestroy() { this.seq++; this.loadingAll = false; }
    get value() { return listValue(this.rows.map(e => ({ ...e, card: this.ui.currentCard(e.card) })), this.ui.auth() ? 'owned' : 'single'); }
    private updateStatus(guest: boolean) { const n = this.rows.length.toLocaleString('it-IT'); this.status = (guest ? 'Scryfall online' : `${this.stats[0] ?? 0} carte diverse · ${this.stats[1] ?? 0} copie in collezione`) + ` · ${n} risultati caricati` + (this.next === null ? ' · lista completa' : '') + (this.loadingAll ? ' · caricamento in corso…' : ''); }
    private async page(seq: number, page: number, append: boolean) { const r = await this.ui.api('/collection' + params({ q: this.activeQuery, page, order:this.order, direction:this.direction, advanced:true })); if (seq !== this.seq)
        return false; const merged = new Map<string, any>((append ? this.rows : []).map(e => [e.card.id, e])); for (const e of r.cards)
        merged.set(e.card.id, e); this.rows = [...merged.values()]; this.next = r.next; this.stats = r.stats || []; this.updateStatus(!!r.guest); return true; }
    load(append = false) { if (append && (this.pending || this.next === null))
        return; const seq = ++this.seq; this.pending = true; this.loadingAll = false; this.status = this.ui.auth() ? 'Caricamento collezione…' : 'Caricamento carte da Scryfall…'; if (!append) {
        this.activeQuery = this.query.trim();
        this.rows = [];
        this.next = null;
    } const page = append ? this.next! : 0; this.ui.run(async () => { try {
        await this.page(seq, page, append);
    }
    catch (e: any) {
        if (seq === this.seq)
            this.status = 'Caricamento non riuscito: ' + e.message;
        throw e;
    }
    finally {
        if (seq === this.seq)
            this.pending = false;
    } }); }
    async loadAll() { if (this.pending || this.next === null || (!this.ui.auth() && !this.activeQuery))
        return; const seq = ++this.seq; this.pending = true; this.loadingAll = true; this.updateStatus(!this.ui.auth()); try {
        while (this.loadingAll && seq === this.seq && this.next !== null) {
            const p = this.next;
            if (!await this.page(seq, p, true))
                break;
            if (this.next === p)
                throw Error('Paginazione non valida. Riprova.');
            await new Promise<void>(resolve => setTimeout(resolve, 0));
        }
    }
    catch (e: any) {
        if (seq === this.seq) {
            this.status = 'Caricamento interrotto · ' + e.message;
            this.ui.toast(e.message, true);
        }
    }
    finally {
        if (seq === this.seq) {
            this.loadingAll = false;
            this.pending = false;
            if (!this.status.startsWith('Caricamento interrotto'))
                this.updateStatus(!this.ui.auth());
        }
    } }
    stopAll() { this.loadingAll = false; this.status = 'Interruzione dopo la pagina in corso…'; }
    async refreshCards() { if (this.refreshing || this.pending)
        return; this.refreshing = true; try {
        await this.ui.refreshCards(this.rows);
    }
    finally {
        this.refreshing = false;
    } }
    importExport(ev: any) { this.ui.context(ev, 'Importa/esporta', [{ label: 'Importa CSV ManaBox', run: () => this.ui.open('Importa CSV ManaBox', this.importTpl) }, { label: 'Esporta CSV ManaBox', run: () => { const link = document.createElement('a'); link.href = '/api/collection/export'; link.download = 'collezione_manabox.csv'; link.click(); } }]); }
    menu(x: any) { this.ui.context(x.event, x.entry.card.name, [{ label: 'Dettagli e ruling', run: () => this.ui.detail(x.entry) }, { label: 'Gestisci copie e stampe', disabled: !this.ui.auth(), run: () => this.lots(x.entry) }, { label: 'Aggiungi copia', disabled: !this.ui.auth(), run: async () => { await this.ui.api('/collection', 'POST', { card_id: x.entry.card.id, quantity: 1 }); this.load(); } }]); }
    lots(e: any) { if (!this.ui.auth()) {
        this.ui.detail(e);
        return;
    } this.ui.run(async () => this.ui.open(e.card.name, this.lotTpl, { ...e, lots: await this.ui.api('/collection/' + encodeURIComponent(e.card.id) + '/lots') })); }
    saveLot(l: any) { this.ui.run(async () => { await this.ui.api('/collection/lots/' + encodeURIComponent(l.id), 'PUT', { quantity: l.quantity }); this.ui.close(); this.load(); }); }
    openRanking() { this.ui.open('Esplora comandanti', this.rankingTpl); this.rank(); }
    rank(append = false) { this.ui.run(async () => { this.rankStatus = 'Caricamento classifica EDHREC…'; const r = await this.ui.api('/commanders' + params({ q: this.rankQ, owned: this.rankOwned, page: append ? this.rankNext : 0 })); this.rankRows = [...(append ? this.rankRows : []), ...r.cards]; this.rankNext = r.next; this.rankStatus = r.source; }); }
    rankMenu(x: any) { this.ui.context(x.event, x.entry.card.name, [{ label: 'Dettagli carta', run: () => this.ui.detail(x.entry) }]); }
}
