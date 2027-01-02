import { CommonModule } from '@angular/common';
import { Component, EventEmitter, Input, Output, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { COLUMNS, ZONES } from '@core/config/studio.constants';
import { Studio } from '@core/services/studio.service';
import { CardArt } from '@shared/components/card-art/card-art.component';
import { Mana } from '@shared/components/mana/mana.component';
import { Ownership } from '@shared/components/ownership/ownership.component';
import { TagDots } from '@shared/components/tag-dots/tag-dots.component';
import { TagFilter } from '@shared/components/tag-filter/tag-filter.component';
import { ContextDirective } from '@shared/directives/context.directive';
import { PriceWatch } from '@shared/directives/price-watch.directive';
import { matches } from '@shared/utils/card-utils';
import { price } from '@shared/utils/deck-value';
import { TagSelection, matchesTags } from '@shared/utils/tag-selection';
// Generic card list/grid, shared by editor, search, collection, EDHREC and typical.
@Component({ selector: 'studio-cards', standalone: true, imports: [CommonModule, FormsModule, CardArt, Mana, ContextDirective, PriceWatch, TagDots, TagFilter, Ownership], templateUrl: './card-list.component.html' })
export class Cards {
    @Input()
    rows: any[] = [];
    @Input()
    navigationRows: any[] | null = null;
    @Input()
    columns: string[] = COLUMNS;
    @Input()
    view = 'Elenco dettagliato';
    @Input()
    selected = '';
    @Input() multiSelect = false;
    @Input() selectedKeys: ReadonlySet<string> = new Set();
    @Output() multiPick = new EventEmitter<any>();
    isSelected(e: any) { return this.multiSelect ? this.selectedKeys.has(this.key(e)) : this.key(e) === this.selected; }
    @Input()
    contextEnabled = true;
    @Input()
    compactSingle = false;
    @Input()
    showRefresh = true;
    @Input()
    showQuantityBadge = false;
    @Input() quickAdd = false;
    @Input() quickBusy = false;
    @Input() deckPresence: Record<string,string> = {};
    @Output() quickPick = new EventEmitter<any>();
    @Input()
    swapPreview = false;
    @Input()
    swapBusy = false;
    @Output()
    swapAction = new EventEmitter<{
        entry: any;
        accept: boolean;
    }>();
    price = price;
    shortName(e: any) { return e.partners?.length ? e.partners.map((p: any) => p.name).join(" + ") : String(this.cell(e, 'Nome') || '').split(' // ')[0]; }
    tagFilter: TagSelection = { labels: [], mode: 'OR' };
    get tagOptions(): string[] { return [...new Set<string>(this.rows.flatMap(e => this.ui.currentCard(e.card)?.role_tags || []))].sort((a, b) => a.localeCompare(b)); }
    get visibleRows() { return this.compactSingle ? this.rows : this.rows.filter(e => matchesTags(this.ui.currentCard(e.card), this.tagFilter)); }
    get orderedColumns() { const cols = [...this.columns]; const i = cols.indexOf('#0'), n = cols.indexOf('Nome'); if (i >= 0 && n >= 0 && i < n) {
        cols.splice(i, 1);
        cols.splice(cols.indexOf('Nome') + 1, 0, '#0');
    } return cols; }
    get compactFields() { return ['In collezione', 'Possedute', 'Inclusione %', 'Affinità', 'Sinergia %'].filter(c => this.columns.includes(c)); }
    @Output()
    pick = new EventEmitter<any>();
    @Output()
    details = new EventEmitter<any>();
    @Output()
    menu = new EventEmitter<{
        event: any;
        entry: any;
    }>();
    ui = inject(Studio);
    choose(e: any, event?: Event) { if (this.multiSelect && (event?.type === 'click' && (event as MouseEvent).ctrlKey)) { event?.preventDefault(); this.multiPick.emit(e); return; } this.ui.setDetailSequence(this.navigationRows || this.rows, e); this.pick.emit(e); }
    holdDetails(e: any) { const rows = this.navigationRows || this.rows; if (e.partners?.length) {
        this.ui.detail({ card: e.partners[0] }, e.partners.map((card: any) => ({ card })));
        return;
    } this.ui.detail(e, rows); }
    showDetails(e: any) { this.ui.setDetailSequence(this.navigationRows || this.rows, e); this.details.emit(e); }
    openMenu(event: any, e: any) { this.ui.setDetailSequence(this.navigationRows || this.rows, e); this.menu.emit({ event, entry: e }); const m = this.ui.menu(); const links = this.ui.cardLinks(e); if (m) {
        this.ui.menu.set({ ...m, items: [...m.items, ...links.filter(i => !m.items.some(x => x.label === i.label))] });
    }
    else if (links.length)
        this.ui.context(event, e.card?.name || e.name, links); }
    key(e: any) { return String(e.key ?? e.card?.id ?? e.name); }
    cell(e: any, col: string) { const c = this.ui.currentCard(e.card) || {}; switch (col) {
        case 'Nome': return c.name || e.name;
        case 'Q.tà': return e.quantity ?? '—';
        case 'Tipo': return c.type || '—';
        case 'Possedute': return e.owned ?? '—';
        case 'Cardmarket €': return price(c);
        case 'Foil €': return price(c, true);
        case 'Game Changer': return c.game_changer === true ? 'Sì' : c.game_changer === false ? 'No' : '—';
        case 'Stampa': return [c.set, c.collector].filter(Boolean).join(' ') || '—';
        case 'Rarità': return c.rarity || '—';
        case 'MV': return c.cmc ?? '—';
        case 'Zona': return Object.hasOwn(ZONES,e.zone) ? ZONES[e.zone] : e.zone;
        case 'Inclusione %': return e.pct == null ? '—' : Number(e.pct).toFixed(1) + '%';
        case 'Lift ×': return e.lift == null ? '—' : Number(e.lift).toFixed(2) + '×';
        case 'Sinergia %': return e.synergy == null ? '—' : Number(e.synergy).toFixed(1) + '%';
        case 'Mazzi': return e.num ?? e.rank?.num_decks ?? '—';
        case 'Nel mazzo': return e.in_deck ?? 0;
        case 'Categoria': return e.group || '—';
        case 'Tag': return (e.tags || e.shared || []).join(' · ') || '—';
        case 'Fonte': return e.tag_source || (e.edhrec ? 'EDHREC' : 'Stimata dal testo');
        case 'Affinità': return e.score == null ? '—' : e.score + '%';
        default: return e[col] ?? '—';
    } }
    hover(ev: MouseEvent, e: any) { if (window.matchMedia('(hover: hover) and (pointer: fine)').matches && e.card && !e.card.unresolved && !e.partners?.length && !this.ui.menu())
        this.ui.preview.set({ card: e.card, x: ev.clientX, y: ev.clientY, reason: e.swap_reason }); }
}
