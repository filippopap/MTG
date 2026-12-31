import { CommonModule } from '@angular/common';
import { AfterViewInit, Component, ElementRef, Input, OnChanges, OnDestroy, effect, inject } from '@angular/core';
import { Studio } from '@core/services/studio.service';
import { ContextDirective } from '@shared/directives/context.directive';
@Component({ selector: 'studio-art', standalone: true, imports: [CommonModule, ContextDirective], templateUrl: './card-art.component.html' })
export class CardArt implements OnChanges, AfterViewInit, OnDestroy {
    @Input()
    card: any;
    @Input()
    quantity = 1;
    @Input()
    face = 0;
    @Input()
    pieceUid?: number;
    @Input()
    version = 0;
    src = '';
    failed = false;
    fallback = '';
    ui = inject(Studio);
    private element = inject(ElementRef);
    private stopPrice?: () => void;
    private sourceKey = '';
    private priceInputKey = '';
    ngAfterViewInit() { this.stopPrice = this.ui.watchPrice(this.element.nativeElement, () => this.pieceUid === undefined ? [this.card] : []); }
    ngOnDestroy() { this.stopPrice?.(); }
    constructor() { effect(() => { this.ui.catalogCards(); this.updateSource(); }); }
    ngOnChanges() { this.updateSource(); const c = this.card, key = [c?.id, c?.price_scope, c?.price_eur, c?.market_checked_at, c?.price_attempted_at].join(":"); if (key !== this.priceInputKey) {
        this.priceInputKey = key;
        this.ui.schedulePrices();
    } }
    updateSource() { const c = this.ui.currentCard(this.card); const v = c?.catalog_revision || 0; const local = this.pieceUid !== undefined ? '/api/practice/piece/' + this.pieceUid + '/image?face=' + this.face + '&v=' + this.version + '-' + v : c?.id && !c.unresolved ? '/api/cards/' + encodeURIComponent(c.id) + '/image?face=' + this.face + '&v=' + v + (c._deck_art && c.printing_id ? '&printing_id=' + encodeURIComponent(c.printing_id) : '') : ''; const r = c?.images?.[this.face] || ''; const remote = r && v ? r + (r.includes('?') ? '&' : '?') + 'v=' + v : r; const key = remote + '|' + local; if (key === this.sourceKey)
        return; this.sourceKey = key; this.src = remote || local; this.fallback = remote ? local : ''; this.failed = false; }
    hold() { if (this.card && !this.card.unresolved && !this.element.nativeElement.closest("studio-details,.hover-preview"))
        this.ui.detail({ card: this.card, uid: this.pieceUid }); }
    fail() { if (this.fallback && this.src !== this.fallback) {
        this.src = this.fallback;
        this.fallback = '';
    }
    else
        this.failed = true; }
}
