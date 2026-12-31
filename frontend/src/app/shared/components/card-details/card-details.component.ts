import { CommonModule } from '@angular/common';
import { Component, EventEmitter, Input, OnChanges, Output, SimpleChanges, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Studio } from '@core/services/studio.service';
import { ArtGallery } from '@shared/components/art-gallery/art-gallery.component';
import { CardArt } from '@shared/components/card-art/card-art.component';
import { CardTags } from '@shared/components/card-tags/card-tags.component';
import { Mana } from '@shared/components/mana/mana.component';
import { OracleText } from '@shared/components/oracle-text/oracle-text.component';
import { Ownership } from '@shared/components/ownership/ownership.component';
import { canCommand, detailKey } from '@shared/utils/card-utils';
import { price } from '@shared/utils/deck-value';
@Component({ selector: 'studio-details', standalone: true, imports: [CommonModule, FormsModule, CardArt, Mana, OracleText, CardTags, Ownership, ArtGallery], templateUrl: './card-details.component.html' })
export class Details implements OnChanges {
    canCommand = canCommand;
    async refresh() { await this.ui.refreshCards([this.entry]); await this.ngOnChanges(); }
    @Input()
    entry: any;
    @Input()
    sequence: any[] = [];
    @Output()
    navigateEntry = new EventEmitter<any>();
    get shownEntry() { const e = this.entry, d = this.ui.deck(); return e?.deck_id && d?.id === e.deck_id ? d.entries.find((x: any) => x.card.id === e.card.id && x.zone === e.zone) || e : e; }
    get index() { return this.sequence.findIndex(e => detailKey(e) === detailKey(this.entry)); }
    step(n: number) { const i = this.index + n; if (this.index >= 0 && i >= 0 && i < this.sequence.length)
        this.navigateEntry.emit(this.sequence[i]); }
    navTap(e: TouchEvent, n: number) { if (e.cancelable)
        e.preventDefault(); this.step(n); }
    touch: {
        x: number;
        y: number;
    } | null = null;
    touchStart(e: TouchEvent) { const t = e.touches[0]; this.touch = e.touches.length === 1 ? { x: t.clientX, y: t.clientY } : null; }
    touchEnd(e: TouchEvent) { const t = e.changedTouches[0], start = this.touch; this.touch = null; if (!start || !t)
        return; const x = t.clientX - start.x, y = t.clientY - start.y; if (Math.abs(x) > 60 && Math.abs(x) > Math.abs(y) * 1.5)
        this.step(x < 0 ? 1 : -1); }
    artOpen = false;
    saltData: any = null;
    saltLoading = false;
    toggleArt() { this.artOpen = !this.artOpen; }
    async loadSalt(cid: string, seq: number) { this.saltLoading = true; try {
        const r = await this.ui.api('/cards/' + encodeURIComponent(cid) + '/salt', 'GET', undefined, true);
        if (seq === this.seq)
            this.saltData = r;
    }
    catch { }
    finally {
        if (seq === this.seq)
            this.saltLoading = false;
    } }
    price = price;
    face = 0;
    loading = false;
    rulings: any[] | null = null;
    private seq = 0;
    ui = inject(Studio);
    market = "";
    marketBusy = false;
    marketFallback(c: any) { return "https://www.cardmarket.com/en/Magic/Products/Search?searchString=" + encodeURIComponent(c.name); }
    async cardtrader(c: any) { this.marketBusy = true; const tab = window.open("about:blank", "_blank"); if (tab)
        tab.opener = null; try {
        const r = await this.ui.api("/cards/" + encodeURIComponent(c.id) + "/cardtrader");
        if (tab)
            tab.location.href = r.url;
        else
            window.location.href = r.url;
    }
    catch (e: any) {
        tab?.close();
        this.ui.toast(e.message || "CardTrader non disponibile", true);
    }
    finally {
        this.marketBusy = false;
    } }
    async ngOnChanges(changes?: SimpleChanges) { if (changes && !changes['entry'])
        return; const seq = ++this.seq; this.face = 0; this.rulings = null; this.market = ""; this.saltData = null; this.saltLoading = false; this.artOpen = false; const c = this.entry?.card; if (!c?.id || c.unresolved || (c.is_token || this.entry?.token) && !c.copy_of) {
        this.loading = false;
        return;
    } this.loading = true; this.loadSalt(c.id, seq); try {
        const r = await this.ui.api('/cards/' + encodeURIComponent(c.id) + '/details');
        if (seq === this.seq) {
            this.rulings = r.rulings;
            this.market = r.markets?.cardmarket || "";
        }
    }
    catch { }
    finally {
        if (seq === this.seq)
            this.loading = false;
    } }
}
