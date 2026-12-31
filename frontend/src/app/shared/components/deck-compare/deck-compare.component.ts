import { CommonModule } from '@angular/common';
import { Component, Input, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { SCOPES, TYPES, ZONES } from '@core/config/studio.constants';
import { Studio } from '@core/services/studio.service';
import { ContextDirective } from '@shared/directives/context.directive';
import { PriceWatch } from '@shared/directives/price-watch.directive';
import { matches, typeMatch } from '@shared/utils/card-utils';
import { listValue, price } from '@shared/utils/deck-value';
@Component({ selector: 'studio-compare', standalone: true, imports: [CommonModule, FormsModule, ContextDirective, PriceWatch], templateUrl: './deck-compare.component.html' })
export class Compare implements OnInit {
    @Input()
    source: any;
    ui = inject(Studio);
    target = '';
    scope = 'Main + Commander';
    scopes = SCOPES;
    types = TYPES;
    filters = ['Tutte', 'In comune', 'Solo A', 'Solo B', 'Quantità diverse', 'Zone diverse', 'Differenze'];
    headings = ['Carta', 'A', 'B', 'Δ B−A', 'Esito', 'Zona A', 'Zona B', 'Possedute', 'Prezzo'];
    choices: any[] = [];
    loading = false;
    result: any;
    tab = 'cards';
    q = '';
    filter = 'Tutte';
    kind = 'Tutte';
    category = 'Tutte';
    price = price;
    seq = 0;
    get ids() { return this.source.commanders || this.source.entries.filter(e => e.zone === 'Comandante').flatMap(e => Array(e.quantity).fill(e.card.id)); }
    ngOnInit() { this.ui.run(async () => { const r = await this.ui.api('/decks'); this.choices = [...(!this.source.source && this.source.format === 'Commander' && this.ids.length ? [{ id: 'typical', name: 'Mazzo tipico · stesso commander' }] : []), ...r.decks.filter(d => d.id !== this.source.id).map(d => ({ id: String(d.id), name: d.name + ' · ' + d.format }))]; this.target = this.choices[0]?.id || ''; if (this.target)
        this.run(); }); }
    run() { if (!this.target)
        return; const seq = ++this.seq; this.loading = true; this.ui.run(async () => { try {
        const r = await this.ui.api('/compare', 'POST', { scope: this.scope, ...(this.source.id ? { source_deck: this.source.id } : { source_commanders: this.ids }), ...(this.target === 'typical' ? { target_commanders: this.ids } : { target_deck: Number(this.target) }) });
        if (seq === this.seq)
            this.result = r;
    }
    finally {
        if (seq === this.seq)
            this.loading = false;
    } }); }
    valueFor(side: string) { return listValue((this.result?.rows || []).map(x => ({ card: this.ui.currentCard(x.card), quantity: x[side] }))); }
    get rows() { return (this.result?.rows || []).filter(x => matches(x, this.q) && typeMatch(x.card, this.kind) && (this.filter === 'Tutte' || this.filter === x.status || this.filter === 'Differenze' && x.status !== 'In comune' || this.filter === 'In comune' && x.common > 0)); }
    zoneLabel(z: any) { return Object.keys(z || {}).map(k => Object.hasOwn(ZONES,k) ? ZONES[k] : k).join(', '); }
    numeric(v: any) { return typeof v === 'number'; }
    peak(g: any) { return Math.max(1, ...g.rows.flatMap(x => [x.a, x.b]).filter(x => typeof x === 'number')); }
    format(v: any, unit: string) { return v == null ? '—' : typeof v === 'number' ? v.toLocaleString('it-IT', { maximumFractionDigits: 2 }) + (unit ? ' ' + unit : '') : String(v); }
    menu(e: any, x: any) { this.ui.context(e, x.card.name, [{ label: 'Dettagli carta e ruling', run: () => this.ui.detail(x, this.rows) }, ...this.ui.cardLinks(x)]); }
}
