import { CommonModule } from '@angular/common';
import { Component, EventEmitter, Input, Output, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { VIEWS, ZONES } from '@core/config/studio.constants';
import { Studio } from '@core/services/studio.service';
import { CardSearchRequest } from '@shared/utils/card-search-query';
import { AdvancedCardSearch } from '@shared/components/advanced-card-search/advanced-card-search.component';
import { Cards } from '@shared/components/card-list/card-list.component';
import { params } from '@shared/utils/http-utils';
@Component({ selector: 'studio-search', standalone: true, imports: [CommonModule, FormsModule, Cards, AdvancedCardSearch], templateUrl: './search-dialog.component.html' })
export class SearchDialog {
    ngOnInit() { if(this.initialRequest){this.query=this.initialRequest.query;this.order=this.initialRequest.order;this.direction=this.initialRequest.direction;this.search();} this.ui.run(async () => { this.view = await this.ui.getView("search_" + this.mode, this.view); }); }
    @Input()
    mode = 'deck';
    @Input()
    zone = 'Mazzo';
    @Output()
    saved = new EventEmitter<void>();
    ui = inject(Studio);
    @Input() initialRequest?: CardSearchRequest;
    advanced = false;
    order = 'name';
    direction = 'asc';
    applyAdvanced(request:CardSearchRequest){this.query=request.query;this.order=request.order;this.direction=request.direction;this.advanced=false;this.search();}
    query = '';
    online = true;
    owned = false;
    view = 'Griglia dettagliata';
    views = VIEWS;
    columns = ['#0', 'Nome', 'Tipo', 'Possedute', 'Cardmarket €', 'Game Changer'];
    rows: any[] = [];
    selected: any;
    qty = 1;
    status = 'Inserisci una ricerca';
    next: number | null = null;
    pending = false;
    seq = 0;
    get quickAdd(){return this.mode==='deck'&&this.zone!=='Comandante'&&!!this.ui.deck()?.editable;}
    get presence():Record<string,string>{
        const result:Record<string,string>={};
        if(this.mode==='deck')for(const e of this.ui.deck()?.entries||[]){
            const label=((ZONES as Record<string,string>)[e.zone]||e.zone)+' ×'+e.quantity;
            result[e.card.id]=[result[e.card.id],label].filter(Boolean).join(' · ');
        }
        return result;
    }
    search(append = false) { const seq = ++this.seq; this.pending = true; this.status = this.ui.auth() ? 'Caricamento carte…' : 'Caricamento carte da Scryfall…'; if (!append) {
        this.rows = [];
        this.selected = null;
    } this.ui.run(async () => { try {
        const r = await this.ui.api('/search' + params({ q: this.query, order:this.order, direction:this.direction, advanced:true, online: this.online, owned: this.owned, page: append ? this.next : 0, ...(this.mode === 'deck' ? { deck_id: this.ui.deck().id, zone: this.zone, include_existing:true } : {}) }));
        if (seq !== this.seq)
            return;
        this.rows = [...this.rows, ...r.cards];
        this.next = r.next;
        this.status = this.rows.length + ' risultati';
    }
    catch (e: any) {
        this.status = e.message;
        throw e;
    }
    finally {
        if (seq === this.seq)
            this.pending = false;
    } }); }
    add(e: any, quick=false) { if(this.pending)return; const qty=quick?1:this.qty,zone=quick?'Mazzo':this.zone; this.ui.run(async () => { if (!Number.isInteger(qty) || qty < 1)
        throw Error('Quantità non valida'); this.pending = true; try {
        if (this.mode === 'deck') {
            const d = this.ui.deck(), old = d.entries.find(x => x.zone === zone && x.card.id === e.card.id)?.quantity || 0;
            this.ui.deck.set(await this.ui.api('/decks/' + d.id + '/entries', 'PUT', { card_id: e.card.id, zone, quantity: old + qty, collection_only: this.owned }));
        }
        else
            await this.ui.api('/collection', 'POST', { card_id: e.card.id, quantity: qty });
        this.saved.emit();
        this.ui.toast('Carta aggiunta');
    }
    finally {
        this.pending = false;
    } }); }
    menu(x: any) { this.selected = x.entry; this.ui.context(x.event, x.entry.card.name, [{ label: 'Dettagli e ruling', run: () => this.ui.detail(x.entry) }, { label: 'Aggiungi ' + this.qty + ' copia/e', run: () => this.add(x.entry) }]); }
}
