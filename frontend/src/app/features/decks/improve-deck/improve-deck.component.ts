import { CommonModule } from '@angular/common';
import { Component, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { VIEWS } from '@core/config/studio.constants';
import { Studio } from '@core/services/studio.service';
import { Cards } from '@shared/components/card-list/card-list.component';
import { compactSummary } from '@shared/utils/deck-value';
@Component({ selector: 'studio-improve-deck', standalone: true, imports: [CommonModule, FormsModule, Cards], templateUrl: './improve-deck.component.html' })
export class ImproveDeck {
    ui = inject(Studio);
    source = 'Sideboard';
    result: any;
    pending = false;
    views = VIEWS;
    view = 'Elenco compatto';
    rejected = new Set<string>();
    selected = new Set<string>();
    selectedId = '';
    selectedSwap: any;
    simulation: any = null;
    previewLoading = false;
    previewError = '';
    previewSeq = 0;
    previewTimer: any;
    ngOnDestroy() { clearTimeout(this.previewTimer); this.previewSeq++; }
    reset() { this.result = null; this.rejected = new Set(); this.selected = new Set(); this.selectedId = ''; this.selectedSwap = null; this.invalidatePreview(); }
    invalidatePreview() { clearTimeout(this.previewTimer); this.previewSeq++; this.simulation = null; this.previewLoading = false; this.previewError = ''; }
    get available() { return (this.result?.suggestions || []).filter((r: any) => !this.rejected.has(r.add.id)); }
    get remaining() { return this.available.length; }
    get chosen() { return this.available.filter((r: any) => this.selected.has(r.add.id)); }
    get groups() { if (!this.result)
        return []; const map = new Map(this.result.preview.rows.map((raw: any) => { const e = { ...raw }; if (e.swap_id && this.rejected.has(e.swap_id)) {
        delete e.swap_kind;
        delete e.swap_id;
        delete e.swap_reason;
    }
    else if (e.swap_kind) {
        if (e.swap_kind === 'add')
            e.quantity++;
        e.swap_selected = this.selected.has(e.swap_id);
    } return [e.card.id, e]; })); return this.result.preview.groups.map((g: any) => ({ ...g, rows: this.ui.sortPriceRows(g.ids.map((id: string) => map.get(id)).filter((e: any) => e && e.quantity > 0), this.result.preview.layout) })).filter((g: any) => g.rows.length); }
    get allRows() { return this.groups.flatMap((g: any) => g.rows); }
    summary(rows: any[]) { return compactSummary(this.ui.pricedRows(rows.filter(e => e.swap_kind !== 'add' || e.quantity > 1).map(e => ({ ...e, quantity: e.swap_kind === 'add' ? e.quantity - 1 : e.quantity }))), this.view === 'Elenco compatto' ? this.result.preview.columns : []); }
    pick(e: any) { this.selectedId = e.card.id; this.selectedSwap = e.swap_id ? this.result.suggestions.find((r: any) => r.add.id === e.swap_id) : null; if (!this.selectedSwap)
        this.ui.detail(e, this.allRows); }
    act(x: any) { this.pick(x.entry); if (!this.selectedSwap)
        return; if (x.accept)
        this.toggle(this.selectedSwap);
    else
        this.reject(this.selectedSwap); }
    toggle(r: any) { if (this.selected.has(r.add.id))
        this.selected.delete(r.add.id);
    else
        this.selected.add(r.add.id); this.preview(); }
    acceptAll() { this.selected = new Set(this.available.map((r: any) => r.add.id)); this.preview(); }
    rejectAll() { for (const r of this.available)
        this.rejected.add(r.add.id); this.clearSelection(); this.selectedSwap = null; this.selectedId = ''; }
    clearSelection() { this.selected = new Set(); this.invalidatePreview(); }
    restore() { this.rejected = new Set(); this.preview(); }
    reject(r: any) { this.rejected.add(r.add.id); this.selected.delete(r.add.id); this.selectedId = ''; this.selectedSwap = null; this.ui.preview.set(null); this.preview(); }
    body() { return { source: this.source, revision: this.result.revision, swaps: this.chosen.map((r: any) => ({ add_id: r.add.id, cut_id: r.cut.id })) }; }
    preview() { this.invalidatePreview(); if (!this.selected.size)
        return; const seq = this.previewSeq, did = this.ui.deck().id, body = this.body(); this.previewLoading = true; this.previewTimer = setTimeout(async () => { try {
        const r = await this.ui.api('/decks/' + did + '/improve/preview', 'POST', body, true);
        if (seq === this.previewSeq)
            this.simulation = r;
    }
    catch (e: any) {
        if (seq === this.previewSeq)
            this.previewError = e.message || String(e);
    }
    finally {
        if (seq === this.previewSeq)
            this.previewLoading = false;
    } }, 180); }
    private async fetch(did: number) { const r = await this.ui.api('/decks/' + did + '/improve', 'POST', { source: this.source }); if (this.ui.deck()?.id !== did)
        return; this.result = r; this.view = r.preview.layout.view; this.selectedId = ''; this.selectedSwap = null; }
    calculate() { if (this.pending)
        return; const did = this.ui.deck().id; this.pending = true; this.reset(); this.ui.run(async () => { try {
        await this.fetch(did);
    }
    finally {
        this.pending = false;
    } }); }
    apply() { if (!this.result || this.pending || !this.simulation?.improves || this.previewLoading)
        return; const n = this.chosen.length, token = this.simulation.preview_token; if (!confirm('Applicare ' + n + ' scambi? Power stimato ' + this.simulation.before.value + ' → ' + this.simulation.after.value + '.'))
        return; const did = this.ui.deck().id; this.pending = true; this.ui.preview.set(null); this.ui.run(async () => { try {
        const d = await this.ui.api('/decks/' + did + '/improve/apply-batch', 'POST', { ...this.body(), preview_token: token });
        if (this.ui.deck()?.id !== did)
            return;
        this.ui.deck.set(d);
        const rejected = this.rejected;
        this.reset();
        this.rejected = rejected;
        this.ui.toast(n + ' scambi applicati');
        await this.fetch(did);
    }
    finally {
        this.pending = false;
    } }); }
}
