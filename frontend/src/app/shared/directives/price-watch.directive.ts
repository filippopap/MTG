import { AfterViewInit, Directive, ElementRef, Input, OnChanges, OnDestroy, inject } from '@angular/core';
import { Studio } from '@core/services/studio.service';
@Directive({ selector: '[studioPrice]', standalone: true })
export class PriceWatch implements AfterViewInit, OnChanges, OnDestroy {
    @Input()
    studioPrice: any[] = [];
    private ui = inject(Studio);
    private element = inject(ElementRef);
    private stop?: () => void;
    private inputKey = "";
    ngAfterViewInit() { this.stop = this.ui.watchPrice(this.element.nativeElement, () => this.studioPrice || []); }
    ngOnChanges() { const key = this.studioPrice?.map(c => [c?.id, c?.price_scope, c?.price_eur, c?.market_checked_at, c?.price_attempted_at].join(":")).join("|") || ""; if (key !== this.inputKey) {
        this.inputKey = key;
        this.ui.schedulePrices();
    } }
    ngOnDestroy() { this.stop?.(); }
}
