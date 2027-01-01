import { CommonModule } from '@angular/common';
import { Component, OnDestroy, TemplateRef, ViewChild, effect, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { LAYOUTS, VIEWS, ZONES } from '@core/config/studio.constants';
import { Studio } from '@core/services/studio.service';
import { DeckAnalysis } from '@features/decks/analysis/deck-analysis.component';
import { DrawCalculator } from '@features/decks/draw-calculator/draw-calculator.component';
import { DeckCuts } from '@features/decks/deck-cuts/deck-cuts.component';
import { ImproveDeck } from '@features/decks/improve-deck/improve-deck.component';
import { BulkEdit } from '@features/decks/bulk-edit/bulk-edit.component';
import { Statistics } from '@features/decks/statistics/statistics.component';
import { ArtGallery } from '@shared/components/art-gallery/art-gallery.component';
import { CardArt } from '@shared/components/card-art/card-art.component';
import { Details } from '@shared/components/card-details/card-details.component';
import { CardSearchRequest } from '@shared/utils/card-search-query';
import { AdvancedCardSearch } from '@shared/components/advanced-card-search/advanced-card-search.component';
import { Cards } from '@shared/components/card-list/card-list.component';
import { Compare } from '@shared/components/deck-compare/deck-compare.component';
import { Mana } from '@shared/components/mana/mana.component';
import { TagFilter } from '@shared/components/tag-filter/tag-filter.component';
import { ImportDialog } from '@shared/dialogs/import/import-dialog.component';
import { LayoutDialog } from '@shared/dialogs/layout/layout-dialog.component';
import { SearchDialog } from '@shared/dialogs/search/search-dialog.component';
import { PriceWatch } from '@shared/directives/price-watch.directive';
import { matches } from '@shared/utils/card-utils';
import { compactSummary, listValue } from '@shared/utils/deck-value';
import { params } from '@shared/utils/http-utils';
import { TagSelection, matchesTags } from '@shared/utils/tag-selection';
@Component({ selector: 'studio-editor', standalone: true, imports: [CommonModule, FormsModule, Cards, CardArt, Details, Mana, PriceWatch, TagFilter, ArtGallery, LayoutDialog, SearchDialog, ImportDialog, Statistics, Compare, DeckAnalysis, DrawCalculator, DeckCuts, ImproveDeck, BulkEdit, AdvancedCardSearch], templateUrl: './editor.component.html' })
export class Editor implements OnDestroy {
    compactSummary(rows: any[], columns: string[]) { return compactSummary(this.ui.pricedRows(rows), columns); }
    get deckValue() { return listValue(this.ui.pricedRows((this.ui.deck()?.entries || []).filter(e => e.zone === "Mazzo" || e.zone === "Comandante"))); }
    ui = inject(Studio);
    get zones(): string[] { return this.ui.deck()?.zones || Object.keys(ZONES); }
    get names(): Record<string,string> { return Object.fromEntries(this.zones.map(z => [z,Object.hasOwn(ZONES,z) ? (ZONES as Record<string,string>)[z] : z])); }
    selectedKeys = new Set<string>();
    get selectedEntries() { return (this.ui.deck()?.entries || []).filter(e => e.zone === this.zone && this.selectedKeys.has(e.card.id)); }
    clearSelection() { this.selected = null; this.selectedKeys = new Set(); this.detailsExpanded = false; }
    changeZone(z:string) { this.zone=z; this.clearSelection(); this.tagFilter={labels:[],mode:this.tagFilter.mode}; }
    toggleSelection(e:any) {
        const keys=new Set(this.selectedKeys);
        if(keys.has(e.card.id)) keys.delete(e.card.id); else keys.add(e.card.id);
        this.selectedKeys=keys; this.selected=null; this.detailsExpanded=false;
    }
    addSection() {
        const id=this.ui.deck().id;
        this.ui.form('Nuova sezione', [{key:'name',label:'Nome sezione'}], {name:''}, async v=>{
            const d=await this.ui.api('/decks/'+id+'/sections','POST',v);
            this.ui.deck.set(d);this.ui.close();this.changeZone(d.zones[d.zones.length-1]);
        });
    }
    multiMoveMenu(ev:any) { this.ui.context(ev,'Sposta '+this.selectedEntries.length+' carte',this.zones.filter(z=>z!==this.zone).map(z=>({label:this.names[z],run:()=>this.moveMany(z)}))); }
    async moveMany(target:string) {
        const d=this.ui.deck(), items=this.selectedEntries.map(e=>({card_id:e.card.id,source:e.zone}));
        if(!items.length)return;
        this.ui.deck.set(await this.ui.api('/decks/'+d.id+'/move-batch','POST',{items,target,revision:d.revision}));
        this.clearSelection();await this.ui.loadDecks();
    }
    views = VIEWS;
    layouts = LAYOUTS;
    zone = 'Mazzo';
    q = '';
    selected: any;
    detailsExpanded = false;
    tagFilter: TagSelection = { labels: [], mode: 'OR' };
    revisionFlash: any[] = [];
    revisionTimer: any;
    abs = Math.abs;
    get tagOptions(): string[] { return [...new Set<string>((this.ui.deck()?.entries || []).filter((e: any) => e.zone === this.zone).flatMap((e: any) => this.ui.currentCard(e.card)?.role_tags || []))].sort((a, b) => a.localeCompare(b)); }
    filterIds: Set<string> | null = null;
    filterError = '';
    filterTimer: any;
    filterSeq = 0;
    addQuery = "";
    @ViewChild("bulkTpl") bulkTpl!: TemplateRef<any>;
    @ViewChild("searchTpl") searchTpl!: TemplateRef<any>;
    openCardSearch(query:CardSearchRequest, fromAdvanced=false){if(fromAdvanced)this.ui.close();this.ui.open("Aggiungi carta",this.searchTpl,query);}
    @ViewChild('importTpl')
    importTpl!: TemplateRef<any>;
    @ViewChild('artTpl')
    artTpl!: TemplateRef<any>;
    constructor() { effect(() => { this.ui.deck(); if (this.q.trim())
        this.filter(this.q); }); }
    ngOnDestroy() { clearTimeout(this.revisionTimer); clearTimeout(this.filterTimer); this.filterSeq++; }
    analysisTab = "power";
    failedPortraits = new Set<string>();
    get commanders() { return this.ui.deck().entries.filter(e => e.zone === 'Comandante'); }
    undoRedo(action: 'undo' | 'redo') { const d = this.ui.deck(); if (!d?.undo_state?.[action])
        return; this.ui.run(async () => { const r = await this.ui.api('/decks/' + d.id + '/' + action, 'POST'); this.ui.deck.set(r); this.clearSelection(); this.revisionFlash = r.revision_changes || []; clearTimeout(this.revisionTimer); this.revisionTimer = setTimeout(() => this.revisionFlash = [], 3000); const detail = this.revisionFlash.map(c => (c.new_qty > c.old_qty ? '+' : '−') + Math.abs(c.new_qty - c.old_qty) + ' ' + c.card_name + ' (' + this.names[c.zone] + ')').join(' · '); this.ui.toast((action === 'undo' ? 'Modifica annullata' : 'Modifica ripristinata') + (detail ? ' · ' + detail : '')); }); }
    rename() { const d = this.ui.deck(); this.ui.form('Rinomina mazzo', [{ key: 'name', label: 'Nome' }], { name: d.name }, async (v) => { this.ui.deck.set(await this.ui.api('/decks/' + d.id, 'PUT', { name: v.name, format: d.format })); this.ui.close(); await this.ui.loadDecks(); }); }
    get identity() { return this.ui.deck().entries.filter(e => e.zone === 'Comandante').map(e => e.card.colors || '').join(''); }
    get gc() { return this.ui.deck().entries.filter(e => ['Mazzo', 'Comandante'].includes(e.zone) && e.card.game_changer === true).reduce((n, e) => n + e.quantity, 0); }
    filter(q: string) { this.q = q; clearTimeout(this.filterTimer); const seq = ++this.filterSeq; this.filterError = ''; if (!q.trim()) {
        this.filterIds = null;
        return;
    } this.filterTimer = setTimeout(async () => { try {
        const r = await this.ui.api('/decks/' + this.ui.deck().id + '/filter' + params({ q }));
        if (seq === this.filterSeq)
            this.filterIds = new Set(r.ids);
    }
    catch (e: any) {
        if (seq === this.filterSeq) {
            this.filterError = e.message;
            this.filterIds = new Set();
        }
    } }, 180); }
    importExport(ev: any) { this.ui.context(ev, 'Importa/esporta', [{ label: 'Incolla lista', disabled: !this.ui.deck().editable, run: () => this.ui.open('Importa lista', this.importTpl) }, { label:'Bulk edit', disabled:!this.ui.deck().editable, run:()=>this.ui.open('Bulk edit',this.bulkTpl) }, { label: 'Copia lista', run: () => this.copy() }, { label: 'Esporta TXT', run: () => this.export() }]); }
    get detailList() { return [...new Map<string, any>(this.groups.flatMap(g => g.rows).map(e => [e.zone + ':' + e.card.id, e])).values()]; }
    get groups() { const d = this.ui.deck(); if (!d)
        return []; const map = new Map(d.entries.filter(e => e.zone === this.zone).map(e => { const delta = this.revisionFlash.find(c => c.card_id === e.card.id && c.zone === e.zone); return [e.card.id, delta ? { ...e, revision_kind: delta.new_qty > delta.old_qty ? 'add' : 'remove' } : e]; })); return (d.groups[this.zone] || []).map(g => ({ ...g, rows: this.ui.sortPriceRows(g.ids.map(id => map.get(id)).filter(e => e && (!this.filterIds || this.filterIds.has(e.card.id)) && matchesTags(this.ui.currentCard(e.card), this.tagFilter)), d.layout) })).filter(g => g.rows.length); }
    count(z: string) { return this.ui.deck().entries.filter(e => e.zone === z).reduce((n, e) => n + e.quantity, 0); }
    select(e: any) { this.selectedKeys = new Set([e.card.id]); this.selected = e; if (matchMedia('(max-width: 899px)').matches)
        this.detailsExpanded = true; }
    menu(x: any) { const e = x.entry; if (this.selectedKeys.size > 1 && this.selectedKeys.has(e.card.id)) { this.multiMoveMenu(x.event); return; } this.selectedKeys=new Set([e.card.id]); this.selected = e; this.ui.context(x.event, e.card.name, [{ label: 'Dettagli e ruling', run: () => this.ui.detail(e) }, { label: 'Scegli illustrazione', disabled: !this.ui.deck().editable, run: () => this.ui.open("Scegli illustrazione · " + e.card.name, this.artTpl, e) }, { label: '+1 copia', disabled: !this.ui.deck().editable, run: () => this.qty(e, e.quantity + 1) }, { label: '−1 copia', disabled: !this.ui.deck().editable, run: () => this.qty(e, e.quantity - 1) }, { label: 'Sposta in…', disabled: !this.ui.deck().editable, children: this.moveItems(e) }, { label: 'Rimuovi', disabled: !this.ui.deck().editable, run: () => this.remove(e), danger: true }]); }
    qty(e: any, quantity: number) { return this.ui.run(async () => { const d = await this.ui.api('/decks/' + this.ui.deck().id + '/entries', 'PUT', { card_id: e.card.id, zone: e.zone, quantity: Math.max(0, quantity) }); this.ui.deck.set(d); this.selected = d.entries.find(x => x.card.id === e.card.id && x.zone === e.zone) || null; }); }
    remove(e: any) { this.ui.form('Rimuovi ' + e.card.name, [], {}, async () => { await this.qty(e, 0); this.ui.close(); }, 'Rimuovi'); }
    moveItems(e: any) { return this.zones.filter(z => z !== e.zone).map(z => ({ label: this.names[z], run: () => this.move(e, z) })); }
    moveMenu(ev: any, e: any) { this.ui.context(ev, 'Sposta ' + e.card.name, this.moveItems(e)); }
    async move(e: any, target: string) { const d = await this.ui.api('/decks/' + this.ui.deck().id + '/move', 'POST', { card_id: e.card.id, source: e.zone, target }); this.ui.deck.set(d); this.clearSelection(); await this.ui.loadDecks(); }
    manage(ev: any) { const d = this.ui.deck(); this.ui.context(ev, d.name, [...(d.can_publish ? [{ label: d.public ? 'Rendi privato' : 'Rendi pubblico', run: () => this.ui.visibility(d) }] : []), { label: 'Rinomina / formato', disabled: !d.editable, run: () => this.ui.deckForm(d) }, { label: 'Duplica', disabled: !d.can_duplicate, run: () => this.ui.duplicate(d) }, ...(d.can_delete ? [{ label: 'Elimina', danger: true, run: () => this.ui.deleteDeck(d) }] : [])]); }
    view(view: string) { this.layoutField("view", view); }
    layoutField(key: string, value: string) { this.ui.run(async () => { const d = this.ui.deck(); await this.ui.api("/layout", "PUT", { ...d.layout, [key]: value, columns: d.columns }); await this.ui.refreshDeck(); }); }
    market() { this.ui.run(async () => { const r = await this.ui.api('/decks/' + this.ui.deck().id + '/prices', 'POST'); this.ui.deck.set(r.deck); this.ui.mergeCatalog(r.cards || []); this.ui.toast(r.error ? 'Aggiornamento parziale' : 'Prezzi aggiornati', !!r.error); }); }
    text() { return this.zones.map(z => [Object.prototype.hasOwnProperty.call(ZONES,z)?this.names[z]:"["+z+"]", ...this.ui.deck().entries.filter(e => e.zone === z).map(e => e.quantity + ' ' + e.card.name)].join('\n')).join('\n\n'); }
    copy() { this.ui.run(async () => { try {
        await navigator.clipboard.writeText(this.text());
        this.ui.toast('Lista copiata');
    }
    catch {
        this.ui.form('Copia lista', [{ key: 'text', label: 'Seleziona e copia', type: 'textarea' }], { text: this.text() }, () => this.ui.close(), 'Chiudi');
    } }); }
    export() { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([this.text()], { type: 'text/plain' })); a.download = this.ui.deck().name + '.txt'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000); }
}
